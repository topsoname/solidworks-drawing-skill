"""Independent checks of the joint wall and axis constraints in a symmetric V."""
from copy import deepcopy
from decimal import Decimal
from itertools import product
from math import hypot, radians, sin
from unittest import TestCase

from process_allowance import allowance


def plan(**kwargs):
    data = dict(kind='vee_bore', units='mm', outer_diameter_mm=[40, 40.2],
                bore_diameter_mm=[28, 28.2], included_deg=60, min_wall_mm=5.6,
                height_error_mm=[-.02, .02], lateral_mm=[-.12, .1])
    data.update(kwargs)
    return data


class VeeBoreTests(TestCase):
    def test_height_window_uses_one_od_for_stock_and_centre(self):
        # The larger OD permits an extra 0.1 radial shift. Taking a single
        # cap from the smaller OD would falsely exclude 39.84.
        p = plan(lateral_mm=[0, 0], height_mm=39.84)
        result = allowance(p)
        self.assertEqual(result['status'], 'review_only')
        self.assertEqual(result['wall_window']['permitted_mm'], ['39.82', '40.28'])
        self.assertEqual(result['cases'][1]['least_wall_mm'], ['5.62']*2)
        self.assertFalse(result['released'] or result['approved'])
        self.assertNotIn('coaxial_window', result)

    def test_axis_zone_is_diametral_and_joint_offset_is_radial(self):
        p = plan(coaxial_diameter_mm=.4, height_mm=40.06)
        before = deepcopy(p)
        result = allowance(p)
        self.assertEqual(p, before)
        self.assertEqual(result['status'], 'review_only')
        self.assertEqual(result['common_window']['permitted_mm'], ['40.06', '40.14'])
        self.assertEqual(result['actual_height_mm'], ['40.04', '40.08'])
        self.assertEqual(result['cases'][1]['worst_offset_mm'], ['0.2', '0.2'])
        self.assertEqual(result['cases'][1]['least_wall_mm'], ['5.8', '5.8'])
        p['height_mm'] = '40.059999999999999999'
        self.assertEqual(allowance(p)['issues'], [dict(reason='height_outside_window')])

    def test_wall_only_pass_is_not_evidence_of_coaxiality(self):
        p = plan(lateral_mm=[0, 0], height_mm=40.1)
        self.assertEqual(allowance(p)['status'], 'review_only')
        p['coaxial_diameter_mm'] = .2
        result = allowance(p)
        self.assertEqual(result['status'], 'hold')
        self.assertEqual(result['wall_window']['state'], 'available')
        self.assertIsNone(result['coaxial_window']['permitted_mm'])
        self.assertTrue(all(c['coaxial_window']['permitted_mm'] for c in result['cases']))

    def test_disjoint_and_negative_budget_have_different_causes(self):
        result = allowance(plan(included_deg=90, outer_diameter_mm=[40, 42],
                                lateral_mm=[0, 0], min_wall_mm=5.8, height_step_mm=.01))
        self.assertEqual(result['issues'], [dict(reason='disjoint')])
        self.assertTrue(all(c['wall_window']['permitted_mm'] for c in result['cases']))
        for minimum in [5.79, 6.1]:
            r = allowance(plan(min_wall_mm=minimum))
            self.assertEqual(r['issues'], [dict(reason='radial_budget')])
            self.assertEqual(r['status'], 'hold')

    def test_grid_never_rounds_an_infeasible_height_into_the_window(self):
        p = plan(coaxial_diameter_mm=.4, height_step_mm=.05)
        self.assertEqual(allowance(p)['grid_window']['permitted_mm'], ['40.1']*2)
        self.assertNotIn('height_mm', allowance(p))
        self.assertEqual(allowance(dict(p, height_mm=40.07))['issues'], [dict(reason='off_grid')])
        result = allowance(dict(p, height_step_mm=.2))
        self.assertEqual(result['status'], 'hold')
        self.assertEqual(result['issues'], [dict(reason='no_grid_point')])
        self.assertEqual(result['common_window']['state'], 'available')

    def test_exact_point_and_unresolved_boundary(self):
        p = plan(coaxial_diameter_mm=0, outer_diameter_mm=[40, 40],
                 height_error_mm=[0, 0], lateral_mm=[0, 0])
        self.assertEqual(allowance(p)['common_window']['permitted_mm'], ['40']*2)
        p['included_deg'] = 90
        r = allowance(p)
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['common_window']['state'], 'boundary_review')
        self.assertIsNone(r['common_window']['permitted_mm'])
        self.assertEqual(len(r['cases']), 1)

    def test_independent_corner_sweep_and_signed_reading_errors(self):
        p = plan(included_deg=[89.5, 90.25], height_mm=28.38,
                 height_error_mm=[-.03, -.01], lateral_mm=[-.055, -.02])
        r = allowance(p)
        for case, d in zip(r['cases'], p['outer_diameter_mm']):
            offsets = [hypot(x, p['height_mm']+e-d/(2*sin(radians(a/2))))
                       for a, x, e in product(p['included_deg'], p['lateral_mm'],
                                              p['height_error_mm'])]
            for key, expected in [('worst_offset_mm', max(offsets)),
                                  ('least_wall_mm', (d-28.2)/2-max(offsets))]:
                lower, upper = map(float, case[key])
                self.assertLessEqual(lower, expected+1e-13)
                self.assertGreaterEqual(upper, expected-1e-13)
                self.assertLess(upper-lower, 3e-12)

    def test_do_not_extend_exact_limits_for_readability(self):
        p = plan(outer_diameter_mm=[40, 40], height_error_mm=[0, 0],
                 lateral_mm=[0, 0], min_wall_mm='5.899999999999999997')
        r = allowance(p)
        lo, hi = map(Decimal, r['wall_window']['permitted_mm'])
        self.assertEqual(hi-lo, Decimal('6E-18'))
        self.assertEqual(allowance(dict(p, height_mm=str(hi)))['status'], 'review_only')

    def test_invalid_inputs_and_foreign_source_fail_closed(self):
        for change in (dict(units='in'), dict(outer_diameter_mm=[40.2, 40]),
                       dict(bore_diameter_mm=[0, 28]), dict(lateral_mm=0),
                       dict(height_error_mm=[1, -1]), dict(height_mm=True),
                       dict(included_deg=[0, 90]), dict(included_deg=180),
                       dict(coaxial_diameter_mm=-.1), dict(min_wall_mm=0),
                       dict(height_step_mm=0), dict(offset=0)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                allowance(plan(**change))
        with self.assertRaises(ValueError):
            allowance(plan(), {})
        p = plan()
        del p['height_error_mm']
        with self.assertRaises(ValueError):
            allowance(p)
