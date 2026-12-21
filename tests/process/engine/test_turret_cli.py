"""仅模拟独立桌面交换，不连接任何 SW 实例。"""
from contextlib import redirect_stdout, redirect_stderr, nullcontext
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from drawing_delivery import Delivery, DeliveryError, identity
import turret_cli as cli


class CliTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.pool = self.base / '独立桌面'
        self.lease = self.pool / '.sw-broker' / 'lease.json'
        self.task = self.pool / 'scripts' / 'turret_job.json'
        self.model = self.base / '新件 A.SLDPRT'
        self.model.write_bytes(b'part-one')
        self.ref = self.base / 'example.SLDDRW'
        self.ref.write_bytes(b'reference')
        self.template = self.base / '属性.sldstd'
        self.template.write_bytes(b'format')
        self.calls = []
        self.requests = []
        self.failure = ''
        self.review = dict(draft=True, issues=['待核实设计值'])
        mock = patch.multiple(cli, ROOT=self.base, POOL=self.pool, LEASE=self.lease,
                              RUNS=self.base / '登记',
                              startup=lambda *a:nullcontext(False), stale=lambda *a,**k:[],
                              observe=lambda *a:None, retire=lambda *a:'unregistered',
                              invoke=self.invoke, _dependencies=lambda include_recipe=False: ([self.template], [Path(__file__)]))
        mock.start()
        self.addCleanup(mock.stop)

    def _delivery(self, target, proof_dir, policy):
        target.mkdir(parents=True, exist_ok=False)
        m, d = target / self.model.name, target / '本件.SLDDRW'
        m.write_bytes(self.model.read_bytes())
        d.write_bytes(b'test drawing')
        job = Delivery(d, m, Path(str(target) + '.zip'), proof_dir, self.base / '试开',
                       policy=policy, bindings=4)
        job.run(lambda drawing, model, relocated: dict(
            bindings=4, sheets=1, rebuilt=True, dangling=0, drawing=str(drawing), model=str(model)))
        return job

    def invoke(self, operation, *args):
        self.calls.append(operation)
        options = dict(zip(args[::2], args[1::2]))
        if operation == 'acquire':
            self.assertEqual(options['--workroot'], self.pool)
            cli._write_new(self.lease, dict(owner='another' if self.failure == 'lease'
                                           else options['--owner'], lease_id='test',
                                           workroot=str(self.pool)))
            return dict(state='starting')
        self.assertEqual(options['--lease'], self.lease)
        if operation == 'lease':
            return dict(state='ready',lease_id='test')
        if operation == 'shutdown':
            self.lease.unlink()
            return dict(lease_state='released')
        if operation == 'run':
            self.assertEqual(Path(options['--script']), self.task.with_name('bridge.ps1'))
            payload=cli._read(options['--payload'])
            self.assertEqual(payload['source'],str(self.base))
            self.assertRegex(payload['program'],r'^turret_job-[a-f0-9]{32}
            return dict(state='running', id='unique')
        self.assertEqual(operation, 'job')
        self.assertEqual(options['--job-id'], 'unique')
        request = cli._read(self.task)
        self.requests.append(request)
        self.assertEqual(set(request), {'request_key', 'model', 'drawing', 'output', 'cache',
                                        'started', 'policy', 'result'})
        self.assertIsInstance(request['started'], float)
        self.assertEqual(Path(request['model']), self.model)
        self.assertEqual(len(request['request_key']), 64)
        self.assertEqual(len(request['policy']), 64)
        self.assertFalse(Path(request['output']).exists())
        self.assertFalse(Path(request['result']).exists())
        for field in ('output', 'cache', 'result', 'model'):
            self.assertTrue(Path(request[field]).is_absolute())
        if self.failure == 'worker':
            return dict(state='failed')
        job = self._delivery(Path(request['output']), Path(request['cache']), request['policy'])
        key = request['request_key']
        cli._write_new(Path(request['result']), dict(
            success=True, request_key=key if self.failure != 'stale' else 'previous',
            drawing=str(job.drawing), model=str(job.model), record=str(job.record),
            draw_seconds=.015, verify_seconds=.013, **self.review))
        (self.pool / 'task-out.txt').write_text(
            'TURRET_OK ' + (key if self.failure != 'log' else 'previous'), encoding='utf8')
        (self.pool / 'task-err.txt').write_text('', encoding='utf8')
        return dict(state='succeeded')

    def test_argument_parser_and_cache_only_without_cad(self):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(cli.main([str(self.model), '--cache-only']), 2)
            self.assertEqual(cli.main([str(self.ref)]), 1)
            self.assertEqual(cli.main([str(self.model), '--drawing', str(self.model)]), 1)
            with self.assertRaises(SystemExit):
                cli.main([str(self.model), str(self.model)])
        self.assertEqual(self.calls, [])
        self.assertFalse(cli.RUNS.exists())

    def test_default_path_lease_exchange_then_verified_reuse(self):
        result = cli.run(self.model)
        req = self.requests[0]
        self.assertIsNone(req['drawing'])
        self.assertEqual(result['drawing'].parent,
                         self.base / '刀塔箱出图' / (self.model.stem + '_' + req['request_key'][:10]))
        self.assertEqual(self.calls, ['acquire', 'lease', 'run', 'job', 'shutdown'])
        self.assertEqual((result['draft'], result['timing']['mode']), (True, 'rebuild'))
        self.assertEqual(result['timing']['target_seconds'], 600)
        self.assertFalse(result['timing']['complete'])
        self.assertFalse(result['timing']['within_target'])
        self.assertEqual(result['timing']['draft_seconds'], result['timing']['total_seconds'])
        self.assertEqual(result['timing']['draw_seconds'], .015)
        self.assertEqual(result['timing']['verify_seconds'], .013)
        self.assertFalse(self.task.exists())
        self.assertFalse(list(self.task.parent.glob('*.json')))
        self.assertEqual({p.suffix for p in result['drawing'].parent.iterdir()}, {'.SLDPRT', '.SLDDRW'})
        self.calls.clear()
        second = cli.run(self.model)
        self.assertTrue(second['cached'])
        self.assertTrue(second['draft'])
        self.assertEqual(second['timing']['mode'], 'reuse')
        self.assertIsNone(second['timing']['within_target'])
        self.assertEqual(second['timing']['draw_seconds'], 0.)
        self.assertEqual(self.calls, [])
        self.assertEqual(len(list((cli.RUNS / 'timings').glob('*.json'))), 2)
        self.assertEqual(cli.run(self.model, cache_only=True)['drawing'], result['drawing'])
        self.assertEqual(len(list((cli.RUNS / 'timings').glob('*.json'))), 2)

    def test_reference_out_and_preserve_changed_outputs(self):
        output = self.base / '已有'
        output.mkdir()
        (output / '用户文件').write_bytes(b'keep')
        with redirect_stdout(StringIO()):
            self.assertEqual(cli.main([str(self.model), '--drawing', str(self.ref), '--out', str(output)]), 3)
        self.assertEqual(self.requests[0]['drawing'], str(self.ref))
        self.assertEqual(self.requests[0]['output'], str(self.base / '已有_2'))
        first = cli.run(self.model, drawing=self.ref, out=output)
        self.assertTrue(first['cached'])
        first['drawing'].write_bytes(b'user modified')
        second = cli.run(self.model, drawing=self.ref, out=output)
        self.assertFalse(second['cached'])
        self.assertEqual(second['drawing'].parent.name, '已有_3')
        self.assertEqual(first['drawing'].read_bytes(), b'user modified')
        self.assertEqual((output / '用户文件').read_bytes(), b'keep')
        self.assertTrue(cli.run(self.model, drawing=self.ref, out=output)['cached'])
        self.ref.write_bytes(b'changed')
        self.assertIsNone(cli.run(self.model, drawing=self.ref, out=output, cache_only=True))
        self.assertEqual(len(self.requests), 2)

    def test_unregistered_old_job_never_substitutes_for_validated_release(self):
        job = self._delivery(self.base / '已发布', self.base / '验收', identity('old'))
        self.assertIsNone(cli.run(self.model, cache_only=True))
        self.assertEqual(self.calls, [])
        self.review = dict(draft=False, issues=[])
        first = cli.run(self.model)
        self.assertNotEqual(first['drawing'], job.drawing)
        self.calls.clear()
        result = cli.run(self.model)
        self.assertTrue(result['cached'])
        self.assertFalse(result['draft'])
        self.assertEqual(result['drawing'], first['drawing'])
        renamed = self.model.with_name('图号变更.SLDPRT')
        renamed.write_bytes(self.model.read_bytes())
        self.assertIsNone(cli.run(renamed, cache_only=True))
        self.model.write_bytes(b'part-two')
        self.assertIsNone(cli.run(self.model, cache_only=True))
        self.assertEqual(self.calls, [])

    def test_complete_delivery_goal_excludes_any_open_issue(self):
        self.review = dict(draft=False, issues=['少一处安装孔设计位置度'])
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main([str(self.model)]), 3)
        self.assertIn('初稿用时', out.getvalue())
        self.assertNotIn('达标', out.getvalue())
        self.assertNotIn('600 秒', out.getvalue())
        self.assertFalse(cli.run(self.model, cache_only=True)['timing']['complete'])
        self.review = dict(draft=False, issues=[])
        completed = cli.run(self.model, out=self.base / '完整交付')
        self.assertTrue(completed['timing']['complete'])
        self.assertTrue(completed['timing']['within_target'])
        self.assertNotIn('draft_seconds', completed['timing'])
        with patch.object(cli.time, 'perf_counter', side_effect=[0., 1., 30., 598., 600., 600.01]):
            late = cli.run(self.model, out=self.base / '超时交付')
        self.assertTrue(late['timing']['complete'])
        self.assertFalse(late['timing']['within_target'])
        with redirect_stdout(StringIO()):
            with patch.object(cli, 'run', return_value=late):
                self.assertEqual(cli.main([str(self.model)]), 4)
            with patch.object(cli, 'run', return_value=completed):
                self.assertEqual(cli.main([str(self.model)]), 0)

    def test_modified_review_status_cannot_promote_a_draft(self):
        first = cli.run(self.model)
        receipt = Path(self.requests[0]['result'])
        info = cli._read(receipt)
        info.update(draft=False, issues=[])
        receipt.write_text(json.dumps(info), encoding='utf8')
        self.assertIsNone(cli.run(self.model, cache_only=True))
        second = cli.run(self.model)
        self.assertTrue(second['draft'])
        self.assertNotEqual(first['drawing'].parent, second['drawing'].parent)
        self.assertTrue(first['drawing'].exists())
        self.assertEqual(cli._read(receipt), info)

    def test_foreign_lease_and_existing_request_untouched(self):
        self.failure = 'lease'
        with self.assertRaises(DeliveryError):
            cli.run(self.model)
        self.assertNotIn('run', self.calls)
        self.assertNotIn('shutdown', self.calls)
        self.lease.unlink()
        self.failure = ''
        interrupted=self.task
        cli._write_new(interrupted, dict(unknown=True))
        cli.run(self.model)
        self.assertNotEqual(self.task,interrupted)
        self.assertEqual(cli._read(interrupted), dict(unknown=True))
        self.assertIn('run', self.calls)

    def test_failed_worker_or_stale_completion_never_cached(self):
        for failure in ('worker', 'log', 'stale'):
            with self.subTest(failure=failure):
                self.failure = failure
                with self.assertRaises(DeliveryError):
                    cli.run(self.model)
                self.assertFalse(self.task.exists())
                self.assertIsNone(cli.run(self.model, cache_only=True))
                self.assertFalse(list((cli.RUNS / 'index').glob('*.json')))


if __name__ == '__main__':
    unittest.main()
)
            self.task=self.task.with_name(payload['program']+'.json')
            return dict(state='running', id='unique')
        self.assertEqual(operation, 'job')
        self.assertEqual(options['--job-id'], 'unique')
        request = cli._read(self.task)
        self.requests.append(request)
        self.assertEqual(set(request), {'request_key', 'model', 'drawing', 'output', 'cache',
                                        'started', 'policy', 'result'})
        self.assertIsInstance(request['started'], float)
        self.assertEqual(Path(request['model']), self.model)
        self.assertEqual(len(request['request_key']), 64)
        self.assertEqual(len(request['policy']), 64)
        self.assertFalse(Path(request['output']).exists())
        self.assertFalse(Path(request['result']).exists())
        for field in ('output', 'cache', 'result', 'model'):
            self.assertTrue(Path(request[field]).is_absolute())
        if self.failure == 'worker':
            return dict(state='failed')
        job = self._delivery(Path(request['output']), Path(request['cache']), request['policy'])
        key = request['request_key']
        cli._write_new(Path(request['result']), dict(
            success=True, request_key=key if self.failure != 'stale' else 'previous',
            drawing=str(job.drawing), model=str(job.model), record=str(job.record),
            draw_seconds=.015, verify_seconds=.013, **self.review))
        (self.pool / 'task-out.txt').write_text(
            'TURRET_OK ' + (key if self.failure != 'log' else 'previous'), encoding='utf8')
        (self.pool / 'task-err.txt').write_text('', encoding='utf8')
        return dict(state='succeeded')

    def test_argument_parser_and_cache_only_without_cad(self):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(cli.main([str(self.model), '--cache-only']), 2)
            self.assertEqual(cli.main([str(self.ref)]), 1)
            self.assertEqual(cli.main([str(self.model), '--drawing', str(self.model)]), 1)
            with self.assertRaises(SystemExit):
                cli.main([str(self.model), str(self.model)])
        self.assertEqual(self.calls, [])
        self.assertFalse(cli.RUNS.exists())

    def test_default_path_lease_exchange_then_verified_reuse(self):
        result = cli.run(self.model)
        req = self.requests[0]
        self.assertIsNone(req['drawing'])
        self.assertEqual(result['drawing'].parent,
                         self.base / '刀塔箱出图' / (self.model.stem + '_' + req['request_key'][:10]))
        self.assertEqual(self.calls, ['acquire', 'lease', 'run', 'job', 'shutdown'])
        self.assertEqual((result['draft'], result['timing']['mode']), (True, 'rebuild'))
        self.assertEqual(result['timing']['target_seconds'], 600)
        self.assertFalse(result['timing']['complete'])
        self.assertFalse(result['timing']['within_target'])
        self.assertEqual(result['timing']['draft_seconds'], result['timing']['total_seconds'])
        self.assertEqual(result['timing']['draw_seconds'], .015)
        self.assertEqual(result['timing']['verify_seconds'], .013)
        self.assertFalse(self.task.exists())
        self.assertFalse(list(self.task.parent.glob('*.json')))
        self.assertEqual({p.suffix for p in result['drawing'].parent.iterdir()}, {'.SLDPRT', '.SLDDRW'})
        self.calls.clear()
        second = cli.run(self.model)
        self.assertTrue(second['cached'])
        self.assertTrue(second['draft'])
        self.assertEqual(second['timing']['mode'], 'reuse')
        self.assertIsNone(second['timing']['within_target'])
        self.assertEqual(second['timing']['draw_seconds'], 0.)
        self.assertEqual(self.calls, [])
        self.assertEqual(len(list((cli.RUNS / 'timings').glob('*.json'))), 2)
        self.assertEqual(cli.run(self.model, cache_only=True)['drawing'], result['drawing'])
        self.assertEqual(len(list((cli.RUNS / 'timings').glob('*.json'))), 2)

    def test_reference_out_and_preserve_changed_outputs(self):
        output = self.base / '已有'
        output.mkdir()
        (output / '用户文件').write_bytes(b'keep')
        with redirect_stdout(StringIO()):
            self.assertEqual(cli.main([str(self.model), '--drawing', str(self.ref), '--out', str(output)]), 3)
        self.assertEqual(self.requests[0]['drawing'], str(self.ref))
        self.assertEqual(self.requests[0]['output'], str(self.base / '已有_2'))
        first = cli.run(self.model, drawing=self.ref, out=output)
        self.assertTrue(first['cached'])
        first['drawing'].write_bytes(b'user modified')
        second = cli.run(self.model, drawing=self.ref, out=output)
        self.assertFalse(second['cached'])
        self.assertEqual(second['drawing'].parent.name, '已有_3')
        self.assertEqual(first['drawing'].read_bytes(), b'user modified')
        self.assertEqual((output / '用户文件').read_bytes(), b'keep')
        self.assertTrue(cli.run(self.model, drawing=self.ref, out=output)['cached'])
        self.ref.write_bytes(b'changed')
        self.assertIsNone(cli.run(self.model, drawing=self.ref, out=output, cache_only=True))
        self.assertEqual(len(self.requests), 2)

    def test_unregistered_old_job_never_substitutes_for_validated_release(self):
        job = self._delivery(self.base / '已发布', self.base / '验收', identity('old'))
        self.assertIsNone(cli.run(self.model, cache_only=True))
        self.assertEqual(self.calls, [])
        self.review = dict(draft=False, issues=[])
        first = cli.run(self.model)
        self.assertNotEqual(first['drawing'], job.drawing)
        self.calls.clear()
        result = cli.run(self.model)
        self.assertTrue(result['cached'])
        self.assertFalse(result['draft'])
        self.assertEqual(result['drawing'], first['drawing'])
        renamed = self.model.with_name('图号变更.SLDPRT')
        renamed.write_bytes(self.model.read_bytes())
        self.assertIsNone(cli.run(renamed, cache_only=True))
        self.model.write_bytes(b'part-two')
        self.assertIsNone(cli.run(self.model, cache_only=True))
        self.assertEqual(self.calls, [])

    def test_complete_delivery_goal_excludes_any_open_issue(self):
        self.review = dict(draft=False, issues=['少一处安装孔设计位置度'])
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main([str(self.model)]), 3)
        self.assertIn('初稿用时', out.getvalue())
        self.assertNotIn('达标', out.getvalue())
        self.assertNotIn('600 秒', out.getvalue())
        self.assertFalse(cli.run(self.model, cache_only=True)['timing']['complete'])
        self.review = dict(draft=False, issues=[])
        completed = cli.run(self.model, out=self.base / '完整交付')
        self.assertTrue(completed['timing']['complete'])
        self.assertTrue(completed['timing']['within_target'])
        self.assertNotIn('draft_seconds', completed['timing'])
        with patch.object(cli.time, 'perf_counter', side_effect=[0., 1., 30., 598., 600., 600.01]):
            late = cli.run(self.model, out=self.base / '超时交付')
        self.assertTrue(late['timing']['complete'])
        self.assertFalse(late['timing']['within_target'])
        with redirect_stdout(StringIO()):
            with patch.object(cli, 'run', return_value=late):
                self.assertEqual(cli.main([str(self.model)]), 4)
            with patch.object(cli, 'run', return_value=completed):
                self.assertEqual(cli.main([str(self.model)]), 0)

    def test_modified_review_status_cannot_promote_a_draft(self):
        first = cli.run(self.model)
        receipt = Path(self.requests[0]['result'])
        info = cli._read(receipt)
        info.update(draft=False, issues=[])
        receipt.write_text(json.dumps(info), encoding='utf8')
        self.assertIsNone(cli.run(self.model, cache_only=True))
        second = cli.run(self.model)
        self.assertTrue(second['draft'])
        self.assertNotEqual(first['drawing'].parent, second['drawing'].parent)
        self.assertTrue(first['drawing'].exists())
        self.assertEqual(cli._read(receipt), info)

    def test_foreign_lease_and_existing_request_untouched(self):
        self.failure = 'lease'
        with self.assertRaises(DeliveryError):
            cli.run(self.model)
        self.assertNotIn('run', self.calls)
        self.assertNotIn('shutdown', self.calls)
        self.lease.unlink()
        self.failure = ''
        cli._write_new(self.task, dict(unknown=True))
        with self.assertRaises(FileExistsError):
            cli.run(self.model)
        self.assertEqual(cli._read(self.task), dict(unknown=True))
        self.assertNotIn('run', self.calls)

    def test_failed_worker_or_stale_completion_never_cached(self):
        for failure in ('worker', 'log', 'stale'):
            with self.subTest(failure=failure):
                self.failure = failure
                with self.assertRaises(DeliveryError):
                    cli.run(self.model)
                self.assertFalse(self.task.exists())
                self.assertIsNone(cli.run(self.model, cache_only=True))
                self.assertFalse(list((cli.RUNS / 'index').glob('*.json')))


if __name__ == '__main__':
    unittest.main()
