from copy import deepcopy
from unittest import TestCase

from process_access import access


def dim(basis, a, b=None):
    return dict(basis=basis, value_mm=[a, a if b is None else b])


def sample(**changes):
    p = dict(method='step_depth', units='mm', thickness_mm=[17.8, 18.2],
             entry=dim('back', 7), target=dim('exit', .9, 1.1),
             cut=dim('entry', 8), max_stepdown_mm=5)
    p.update(changes)
    return p


class StepDepthTests(TestCase):
    def test_back_located_step_reuses_same_plate_thickness(self):
        p = sample()
        before = deepcopy(p)
        v = access(p)
        self.assertEqual(p, before)
        self.assertEqual(v, access(p))
        self.assertEqual(v['entry_from_top_mm'], ['10.8', '11.2'])
        self.assertEqual(v['local_wall_mm'], ['7', '7'])
        self.assertEqual(v['common_depth_mm'], dict(top=None, entry=['7.9', '8.1']))
        self.assertEqual(v['actual']['from_top_mm'], ['18.8', '19.2'])
        self.assertEqual(v['actual']['exit_mm'], ['1', '1'])
        self.assertNotIn('remaining_mm', v['actual'])
        self.assertEqual(v['actual']['passes']['last_if_full_first_mm'], ['3', '3'])
        self.assertEqual(v['status'], 'review_only')
        self.assertFalse(v['applied'] or v['approved'] or v['released'])

    def test_fixed_depth_not_interchangeable_with_rezeroing(self):
        v = access(sample(cut=dim('top', 19)))
        self.assertEqual(v['actual']['exit_mm'], ['0.8', '1.2'])
        self.assertEqual(v['issues'], ['no_common_setting', 'target'])
        self.assertFalse(v['feasible'])
        self.assertEqual(v['status'], 'hold')

    def test_local_wall_is_remainder_not_depth(self):
        p = sample(thickness_mm=[18, 18], entry=dim('top', 11),
                   cut=dim('top', 19))
        v = access(p)
        self.assertEqual(v['local_wall_mm'], ['7', '7'])
        self.assertEqual(v['actual']['from_entry_mm'], ['8', '8'])
        self.assertEqual(v['common_depth_mm']['top'], ['18.9', '19.1'])
        p['entry'] = dim('back', 11)
        p['cut'] = dim('entry', 8)
        self.assertEqual(access(p)['issues'], ['target', 'not_through'])

    def test_bottom_from_base_preserves_local_height(self):
        v = access(sample(target=dim('back', 1.8, 2.2), cut=dim('entry', 4.8, 5.2)))
        self.assertTrue(v['feasible'])
        self.assertEqual(v['common_depth_mm']['top'], ['16', '16'])
        self.assertEqual(v['actual']['remaining_mm'], ['1.8', '2.2'])
        self.assertNotIn('exit_mm', v['actual'])
        self.assertEqual(v['actual']['passes']['minimum_count'], [1, 2])
        self.assertIsNone(v['actual']['passes']['last_if_full_first_mm'])

    def test_depth_from_top_is_independent_of_step_when_cut_from_top(self):
        p = sample(entry=dim('top', 2, 3), target=dim('top', 11, 11.1),
                   cut=dim('top', 11))
        v = access(p)
        self.assertEqual(v['common_depth_mm']['top'], ['11', '11.1'])
        self.assertIsNone(v['common_depth_mm']['entry'])
        self.assertEqual(v['actual']['from_entry_mm'], ['8', '9'])
        self.assertEqual(v['actual']['passes']['last_if_full_first_mm'], ['3', '4'])
        self.assertTrue(v['feasible'])

    def test_exact_multiple_and_actual_final_stop(self):
        p = sample(entry=dim('top', 0), target=dim('entry', 10),
                   cut=dim('top', 10))
        v = access(p)
        self.assertEqual(v['actual']['passes']['minimum_count'], [2, 2])
        self.assertEqual(v['actual']['passes']['last_if_full_first_mm'], ['5', '5'])
        p['target'] = dim('entry', 8)
        v = access(p)
        self.assertEqual(v['issues'], ['target'])
        self.assertEqual(v['common_depth_mm']['entry'], ['8', '8'])

    def test_lost_floor_or_cut_above_step(self):
        p = sample(target=dim('entry', 2), cut=dim('entry', 7))
        self.assertEqual(access(p)['issues'], ['target', 'breakthrough'])
        p['cut'] = dim('top', 10.9)
        r = access(p)
        self.assertEqual(r['issues'], ['no_common_setting', 'target', 'entry_not_reached'])
        self.assertEqual(r['common_depth_mm'], dict(top=None, entry=['2', '2']))
        self.assertIsNone(r['actual']['passes'])

    def test_entry_and_top_equal_only_for_unstepped_top(self):
        p = sample(entry=dim('top', 0), target=dim('exit', 0, .4),
                   cut=dim('top', 18.2))
        del p['max_stepdown_mm']
        v = access(p)
        self.assertEqual(v['common_depth_mm']['entry'], ['18.2']*2)
        self.assertEqual(v['common_depth_mm']['entry'], v['common_depth_mm']['top'])
        self.assertNotIn('passes', v['actual'])
        self.assertTrue(v['feasible'])

    def test_bad_bases_and_impossible_targets(self):
        for bad in (dict(units='cm'), dict(entry=dim('entry', 1)),
                    dict(entry=dim('top', 18)), dict(entry=dim('back', 0)),
                    dict(cut=dim('back', 2)), dict(target=dim('entry', 7)),
                    dict(target=dim('top', 11)), dict(target=dim('exit', -.1)),
                    dict(target=dim('back', 0)), dict(cut=dim('top', False)),
                    dict(max_stepdown_mm=0), dict(angle=45)):
            with self.subTest(change=bad), self.assertRaises(ValueError):
                access(sample(**bad))
