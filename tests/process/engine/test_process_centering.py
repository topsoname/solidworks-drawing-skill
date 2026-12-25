"""Radial stock against one common axis. Synthetic sections only."""
from copy import deepcopy
from fractions import Fraction as F
from itertools import product
from unittest import TestCase

from process_allowance import allowance
from process_centering import _compare, _grid


def diameter(d):
    return dict(ideal_diameter_mm=[d, d])


def face(x, before, after, minimum=1):
    return dict(center_mm=[x, 0], center_error_mm=.02, before=diameter(before),
                after=diameter(after), minimum_mm=minimum)


def plan():
    return dict(kind='centering', units='mm', setting_error_mm=.08,
                axis=dict(origin_mm=[0, 0], step_mm=[.1, 0], indices=[0, 42]),
                sections=[dict(name='tube', outer=face(0, 80, 74), inner=face(4.2, 18, 26))])


class CenteringTests(TestCase):
    def test_common_axis_fractional_boundaries_and_replay(self):
        p = plan()
        initial = deepcopy(p)
        r = allowance(p)
        self.assertEqual(r, allowance(p))
        self.assertEqual(initial, p)
        self.assertFalse(r['approved'] or r['released'] or r['applied'])
        self.assertEqual(r['status'], 'review_only')
        self.assertEqual(r['feasible_indices'], [13, 19])
        self.assertEqual(r['index'], 16)
        self.assertEqual(r['evaluated_axis_mm'], ['1.6', '0'])
        self.assertEqual(r['margin_mm'], ['0.3', '0.3'])
        self.assertEqual([c['envelope_mm'] for c in r['checks']], [['1.3', '4.7'], ['1.3', '6.7']])
        self.assertEqual(len(r['limiting']), 2)
        self.assertEqual(r['walls'][0]['incoming_lower_mm'], '26.76')
        self.assertEqual(r['walls'][0]['after_lower_mm'], '24')

    def test_fixed_axis_cannot_recenter(self):
        p = plan()
        p['axis'] = dict(fixed_mm=[0, 0])
        r = allowance(p)
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['evaluated_axis_mm'], ['0', '0'])
        self.assertIsNone(r['feasible_indices'])
        self.assertNotIn('index', r)
        self.assertTrue(r['checks'][0]['within'])
        self.assertEqual(r['checks'][1]['envelope_mm'], ['-0.3', '8.3'])
        self.assertFalse(r['checks'][1]['within'])
        p['axis'] = dict(fixed_mm=[1.9, 0])
        self.assertEqual(allowance(p)['margin_mm'], ['0', '0'])

    def test_only_one_tick_or_no_overlap(self):
        p = plan()
        p['setting_error_mm'] = .38
        self.assertEqual(allowance(p)['feasible_indices'], [16, 16])
        p['setting_error_mm'] = '0.380000000000000001'
        r = allowance(p)
        self.assertEqual(r['issues'], [dict(kind='no_common_axis')])
        self.assertIsNone(r['evaluated_axis_mm'])
        self.assertNotIn('margin_mm', r)
        p['setting_error_mm'] = .38
        p['axis']['origin_mm'][0] = .01
        self.assertEqual(allowance(p)['status'], 'hold')

    def test_common_setting_for_multiple_journals(self):
        p = plan()
        s, = p['sections']
        s.pop('inner')
        p['sections'].append(dict(name='other', outer=face(4.2, 48, 40)))
        self.assertEqual(allowance(p)['index'], 16)
        s['outer']['maximum_mm'] = 4.5
        r = allowance(p)
        self.assertEqual(r['feasible_indices'], [13, 14])
        self.assertEqual(r['index'], 13)
        self.assertEqual(r['margin_mm'], ['0', '0'])
        s['outer']['maximum_mm'] = 4.3
        self.assertEqual(allowance(p)['status'], 'hold')

    def test_unchanged_outer_and_new_bore(self):
        p = plan()
        s, = p['sections']
        s.pop('outer')
        s['retained_outer'] = dict(center_mm=[0, 0], center_error_mm=.02,
                                   before=dict(radius_bounds_mm=[18, 19]))
        s['minimum_wall_mm'] = 3
        r = allowance(p)
        self.assertEqual(r['feasible_indices'], [13, 19])
        self.assertEqual(r['checks'][1]['role'], 'retained_wall')
        self.assertEqual(r['checks'][1]['envelope_mm'], ['3.3', '7.7'])
        self.assertEqual(r['walls'][0]['incoming_lower_mm'], '4.76')
        s['minimum_wall_mm'] = 3.7
        self.assertEqual(allowance(p)['status'], 'hold')

    def test_incoming_and_target_walls_are_independent_of_search(self):
        p = plan()
        s, = p['sections']
        s['minimum_wall_mm'] = 24
        self.assertEqual(allowance(p)['status'], 'review_only')
        s['minimum_wall_mm'] = 24.01
        r = allowance(p)
        self.assertIsNone(r['evaluated_axis_mm'])
        self.assertEqual(r['issues'], [dict(kind='after_wall', section='tube')])
        s['inner']['center_mm'][0] = 30.96
        r = allowance(p)
        self.assertEqual(r['walls'][0]['incoming_lower_mm'], '0')
        self.assertEqual(r['issues'][0]['kind'], 'incoming_wall')

    def test_oblique_grid_with_negative_indices_and_a_tangent(self):
        p = plan()
        s, = p['sections']
        s.pop('inner')
        s['outer']['center_mm'] = [-4, 3]
        s['outer']['before'] = dict(radius_bounds_mm=[43.1, 44])
        p['axis'] = dict(origin_mm=[3, 4], step_mm=[.3, .4], indices=[-100, 100])
        r = allowance(p)
        self.assertEqual(r['feasible_indices'], [-10, -10])
        self.assertEqual(r['evaluated_axis_mm'], ['0', '0'])
        self.assertEqual(r['checks'][0]['distance_mm'], ['5', '5'])
        self.assertEqual(r['checks'][0]['envelope_mm'], ['1', '12.1'])

    def test_refine_display_interval_near_exact_limit(self):
        p = plan()
        s, = p['sections']
        s.pop('inner')
        p['axis'] = dict(fixed_mm=[1, 1])
        s['outer']['minimum_mm'] = '1.485786437626904951'
        r = allowance(p)
        self.assertEqual(r['status'], 'review_only')
        self.assertGreater(F(r['margin_mm'][0]), 0)
        s['outer']['minimum_mm'] = '1.485786437626904952'
        r = allowance(p)
        self.assertEqual(r['status'], 'hold')
        self.assertLess(F(r['margin_mm'][1]), 0)

    def test_large_domain_and_tied_optima(self):
        p = plan()
        p['axis'].update(step_mm=['1e-12', 0], indices=[-10**25, 10**25])
        self.assertEqual(allowance(p)['feasible_indices'], [13*10**11, 19*10**11])
        p['axis'].update(origin_mm=['0.0000000000005', 0])
        self.assertEqual(allowance(p)['index'], 16*10**11-1)
        self.assertEqual(_compare((F(3), F(9)), (F(1), F(1))), 0)
        self.assertLess(_compare((F(5), F(21)), (F(3), F(6))), 0)

    def test_all_disk_indices_match_enumeration(self):
        for x, y, r in product(range(-2, 3), range(-2, 3), range(4)):
            grid = _grid(dict(origin_mm=[.2, -.1], step_mm=[-.4, .3], indices=[-8, 8]))
            steps = [k for k in range(-8, 9)
                     if (10*x-2+4*k)**2+(10*y+1-3*k)**2 <= (10*r)**2]
            expected = [min(steps), max(steps)] if steps else None
            self.assertEqual(grid.window((x, y), F(r)), expected)

    def test_reject_ambiguous_and_incomplete_evidence(self):
        for patch in [dict(axis={}), dict(setting_error_mm=-1), dict(sections=[]),
                      dict(axis=dict(fixed_mm=[0, 0], **plan()['axis'])),
                      dict(axis={**plan()['axis'], 'indices': [.5, 2]}),
                      dict(axis={**plan()['axis'], 'step_mm': [0, 0]}),
                      dict(axis=dict(fixed_mm=[1, 2, 3])),
                      dict(sections=plan()['sections']*2), dict(units='in')]:
            with self.assertRaises(ValueError):
                allowance({**plan(), **patch})
        for patch in [dict(minimum_mm=0), dict(maximum_mm=.9), dict(center_error_mm=-.1),
                      dict(before=dict(two_point_diameter_mm=[80, 80])),
                      dict(after=dict(radius_bounds_mm=[1, 2], **diameter(2)))]:
            p = plan()
            p['sections'][0]['outer'].update(patch)
            with self.assertRaises(ValueError):
                allowance(p)
        p = plan()
        s, = p['sections']
        s['retained_outer'] = {k: s['outer'][k] for k in ('before', 'center_mm', 'center_error_mm')}
        with self.assertRaises(ValueError):
            allowance(p)
        s.pop('outer')
        with self.assertRaises(ValueError):
            allowance(p)
        s.pop('inner')
        with self.assertRaises(ValueError):
            allowance(p)
