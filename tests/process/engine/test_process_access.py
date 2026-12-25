"""Portal clearance is checked separately during tool entry, lateral shift and cutting."""
from copy import deepcopy
from itertools import product
from math import acos, cos, hypot, pi, sin
from unittest import TestCase

from process_access import access


def sample():
    return dict(method='undercut', passage=dict(state='before_tap', diameter=[10, 10],
                length=[12, 12], side=[0, 0], up=[1, 1]),
                arc=dict(radius=[6, 6], lip_height=[2, 2], first_face=[20, 20], tip_depth=[30, 30]),
                cutter=dict(head_diameter=[8, 8], head_width=[3, 3], neck_diameter=[3, 3],
                            neck_length=[13, 13], shank_diameter=[8, 8]))


class PassageTests(TestCase):
    def test_shank_collides_while_head_enters_and_neck_fits(self):
        spec = sample()
        saved = deepcopy(spec)
        result = access(spec)
        self.assertEqual(spec, saved)
        self.assertFalse(result['released'])
        self.assertEqual(result['status'], 'hold')
        self.assertEqual(result['entry_head_gap'], '1')
        self.assertEqual(result['max_center_offset'], ['3', '3'])
        self.assertEqual(result['neck_gap_lower'], '0.5')
        self.assertEqual(result['shank_gap_if_engaged_lower'], '-2')
        self.assertEqual(result['shank_setback'], '-14')
        self.assertEqual(result['neck_length_threshold'], '27')
        self.assertFalse(result['threshold_inclusive'])
        self.assertIn('刀柄', result['reason'])
        spec['cutter']['neck_length'] = [27, 27]
        self.assertEqual(access(spec)['status'], 'hold')
        spec['cutter']['neck_length'] = ['27.000000000000001', 28]
        self.assertEqual(access(spec)['status'], 'review_only')
        spec['min_axial_gap'] = 1
        self.assertFalse(access(spec)['feasible'])
        spec['cutter']['neck_length'] = [28, 29]
        self.assertTrue(access(spec)['feasible'])

    def test_shank_may_enter_if_it_clears_the_sweep(self):
        spec = sample()
        spec['cutter']['shank_diameter'] = [3.4, 3.5]
        spec['min_radial_gap'] = .25
        self.assertTrue(access(spec)['feasible'])
        spec['min_radial_gap'] = .2500001
        self.assertIn('刀柄', access(spec)['reason'])
        spec['cutter']['neck_diameter'] = [3, 3.25]
        spec['cutter']['neck_length'] = [29, 29]
        spec['min_radial_gap'] = .38
        self.assertIn('刀颈', access(spec)['reason'])

    def test_head_has_to_leave_the_bore_before_shifting(self):
        spec = sample()
        spec['cutter']['neck_length'] = [29, 29]
        spec['arc']['first_face'] = [16, 16]
        spec['min_axial_gap'] = .5
        self.assertTrue(access(spec)['feasible'])
        spec['passage']['length'] = [12, 12.001]
        self.assertIn('横移', access(spec)['reason'])
        spec['passage']['diameter'] = [8, 12]
        self.assertIn('直进', access(spec)['reason'])
        spec['passage']['state'] = 'threaded'
        r = access(spec)
        self.assertIn('已攻丝', r['reason'])
        self.assertNotIn('entry_head_gap', r)

    def test_overall_length_is_not_a_stickout(self):
        spec = sample()
        spec['passage']['diameter'] = [16, 16]
        self.assertFalse(access(spec)['stickout_checked'])
        spec['cutter']['stickout'] = [29, 33]
        r = access(spec)
        self.assertTrue(r['stickout_checked'])
        self.assertEqual(r['holder_setback'], '-1')
        self.assertIn('夹头', r['reason'])

    def test_missing_top_arc_can_put_the_limit_at_a_lip(self):
        spec = sample()
        spec['passage'].update(side=[0, 0], up=[-2, -2])
        r = access(spec)
        self.assertEqual(r['limiting_direction'], 'lip')
        low, high = map(float, r['max_center_offset'])
        value = (8+8/3)**.5
        self.assertTrue(low <= value <= high)
        self.assertLess(high, 4)
        self.assertAlmostEqual(float(r['opening_width'][0]), 2*32**.5, places=10)

    def test_all_radius_extremes_and_intermediate_cut_positions(self):
        for height in (-2, 1):
            spec = sample()
            spec['arc'].update(radius=[5.9, 6.2], lip_height=[1.8, 2.2])
            spec['passage'].update(side=[-.4, .6], up=[height-.2, height+.15])
            spec['cutter'].update(head_diameter=[7.8, 8.1])
            limit = float(access(spec)['max_center_offset'][1])
            farthest = 0
            for r, h, dia, u, v in product((5.9, 6, 6.2), (1.8, 2, 2.2), (7.8, 8.1),
                                           (-.4, .2, .6), (height-.2, height, height+.15)):
                lo = acos(h/r)
                for j in range(101):
                    a = lo+(2*pi-2*lo)*j/100
                    d = hypot((r-dia/2)*sin(a)-u, (r-dia/2)*cos(a)-v)
                    farthest = max(farthest, d)
            self.assertLessEqual(farthest, limit+1e-12)
            self.assertAlmostEqual(farthest, limit, places=3)

    def test_invalid_or_incompatible_geometry(self):
        for group, key, value in [('passage', 'state', 'unknown'), ('arc', 'tip_depth', [10, 29]),
                                  ('arc', 'lip_height', [1, 7]), ('cutter', 'stickout', [15, 35]),
                                  ('cutter', 'neck_diameter', [3, 8]), ('cutter', 'neck_length', [0, 3])]:
            spec = sample()
            spec[group][key] = value
            with self.assertRaises(ValueError):
                access(spec)
        spec = sample()
        spec['cutter']['head_diameter'] = [9, 12.00001]
        self.assertEqual(access(spec)['status'], 'hold')
