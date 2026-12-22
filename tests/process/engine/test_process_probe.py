"""A transient sharing violation must not repeat the CAD job or weaken checks."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from process_views import _relocation_probe
from turret_physical_bores import _main_stages


def locked(folder, code=32):
    exc = PermissionError(13, 'in use', str(folder))
    exc.winerror = code
    return exc


class RelocationProbeTests(TestCase):
    def test_correct_folder_disposed_once_even_on_rebuild_failure(self):
        with TemporaryDirectory() as parent:
            with self.assertRaisesRegex(ValueError, 'rebuild'):
                with _relocation_probe(Path(parent)) as trial:
                    self.assertEqual(trial.parent, Path(parent))
                    (trial/'marker').touch()
                    raise ValueError('rebuild')
            self.assertFalse(trial.exists())

    def test_only_empty_probe_gets_another_rmdir_attempt(self):
        with TemporaryDirectory() as parent:
            folder = Path(parent)/'probe-example'
            folder.mkdir()
            original = Path.rmdir
            calls = []
            def remove(path):
                calls.append(path)
                if len(calls) == 1:
                    raise locked(path)
                original(path)
            with patch('process_views.TemporaryDirectory') as factory, patch('process_views.sleep'), \
                    patch.object(Path, 'rmdir', remove):
                temp = factory.return_value
                temp.name = str(folder)
                temp.cleanup.side_effect = locked(folder)
                with self.assertRaisesRegex(ValueError, 'wrong model'):
                    with _relocation_probe(parent):
                        raise ValueError('wrong model')
                self.assertEqual(calls, [folder, folder])
                temp.cleanup.assert_called_once_with()
            self.assertFalse(folder.exists())

    def test_unrelated_file_or_denied_access_is_not_retried(self):
        folder = Path('probe-example')
        for exc in (locked(folder/'test.SLDPRT'), locked(folder, 5)):
            with patch('process_views.TemporaryDirectory') as factory, patch('process_views.sleep') as sleep:
                temp = factory.return_value
                temp.name = str(folder)
                temp.cleanup.side_effect = exc
                with self.assertRaises(PermissionError):
                    with _relocation_probe(folder.parent):
                        pass
                sleep.assert_not_called()

    def test_persistent_lock_still_fails(self):
        folder = Path('probe-example')
        with patch('process_views.TemporaryDirectory') as factory, patch('process_views.sleep'), \
                patch.object(Path, 'rmdir', side_effect=locked(folder)) as remove:
            temp = factory.return_value
            temp.name = str(folder)
            temp.cleanup.side_effect = locked(folder)
            with self.assertRaises(PermissionError):
                with _relocation_probe(folder.parent):
                    pass
            self.assertGreater(remove.call_count, 0)
            self.assertLess(remove.call_count, 10)


class PipeEvidenceTests(TestCase):
    def test_unknown_pipe_mouth_never_supplies_an_invented_pilot_depth(self):
        row = dict(stages=[], diameter=11.8, bore_depth=None, nominal_bore_depth=26.,
                   origin_offset=None, issues=[])
        tool = dict(kind='pipe', nominal_thread_depth=12., tap_through=False, thread_depth=None,
                    spec='test', bore_through=None)
        _main_stages(row, tool, [], {})
        self.assertTrue(row['issues'])
        before, tip = row['stages']
        self.assertEqual((before['kind'], tip['kind']), ('thread', 'pilot'))
        self.assertIsNone(tip['depth'])
        self.assertEqual(tip['source'], 'unconfirmed')
        self.assertEqual(tip['nominal'], 26.)
        self.assertIsNone(tip['candidate'])

    def test_physical_tip_and_through_conditions_stay_distinct(self):
        for through, depth, source in ((True, None, 'through'), (False, 22., 'retained_tip')):
            row = dict(stages=[], diameter=11.8, bore_depth=depth, nominal_bore_depth=26.,
                       origin_offset=None, issues=[])
            tool = dict(kind='pipe', nominal_thread_depth=None, bore_through=through)
            _main_stages(row, tool, [], {})
            self.assertEqual(row['stages'][0]['depth'], depth)
            self.assertEqual(row['stages'][0]['source'], source)
