"""Check the actual two-axis box, including signs, axis crossings and angle limits."""
from copy import deepcopy
from unittest import TestCase

from process_recheck import recheck


def case(**extra):
    data = dict(method='pitch_coordinates', units='mm', basis='fixture view',
                nominal=[12, 5], x_deviations=[-.007, .007], y_deviations=[-.007, .007],
                direction_deg=[22, 23], target=[12.99, 13.01], equal_step=.001)
    return {**data, **extra}


def fixed(x, y, angle, target=(1, 200)):
    return recheck(case(nominal=[x, y], direction_deg=angle,
                        target=target, x_deviations=[0, 0], y_deviations=[0, 0]))


class PitchCoordinateTests(TestCase):
    def test_whole_box_and_largest_common_step(self):
        data = case()
        old = deepcopy(data)
        r = recheck(data)
        self.assertEqual(data, old)
        self.assertEqual(recheck(data), r)
        self.assertEqual(r['status'], 'review_only')
        self.assertFalse(r['released'] or r['approved'] or r['applied'])
        self.assertEqual(r['nearest'], ['11.993', '4.993'])
        self.assertEqual(r['farthest'], ['12.007', '5.007'])
        self.assertEqual(r['equal_symmetric']['half_width'], '0.007')
        self.assertEqual(r['equal_symmetric']['next_issues'], ['pitch_low', 'pitch_high'])

    def test_rounding_an_axis_moves_both_endpoints(self):
        data = case(nominal=[12.002, 5], x_deviations=[-.007, .007])
        r = recheck(data)
        self.assertEqual(r['issues'], ['pitch_high'])
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['equal_symmetric']['half_width'], '0.006')
        self.assertEqual(r['equal_symmetric']['next_issues'], ['pitch_high'])

    def test_minimum_may_be_on_an_edge(self):
        data = case(nominal=[0, -8], x_deviations=[-2, 1], y_deviations=[-.1, 0],
                    target=[8.01, 9])
        del data['direction_deg']
        r = recheck(data)
        self.assertFalse(r['direction_checked'])
        self.assertEqual(r['issues'], ['pitch_low'])
        self.assertEqual(r['nearest'], ['0', '-8'])
        self.assertEqual(r['farthest'], ['-2', '-8.1'])
        self.assertEqual(r['squared_pitch'], ['64', '69.61'])
        self.assertFalse(r['equal_symmetric']['feasible'])

    def test_coincident_centres_have_no_direction(self):
        data = case(nominal=[1, 1], x_deviations=[-1, 1], y_deviations=[-1, 2],
                    target=[1, 12], direction_deg=[0, 90])
        r = recheck(data)
        self.assertEqual(r['nearest'], ['0', '0'])
        self.assertEqual(r['issues'], ['pitch_low', 'direction'])

    def test_angular_checks_do_not_depend_on_radial_width(self):
        q = case(nominal=[10, 0], target=[9, 11], direction_deg=[359, 361],
                 x_deviations=[-.3, .3], y_deviations=[-.1, .1], equal_step=.01)
        r = recheck(q)
        self.assertEqual(r['issues'], [])
        self.assertEqual(r['equal_symmetric']['half_width'], '0.17')
        self.assertEqual(r['equal_symmetric']['next_issues'], ['direction'])
        s = recheck(dict(q, y_deviations=[-.1, .18]))
        self.assertEqual(s['issues'], ['direction'])

    def test_signed_vectors_in_all_octants_including_boundaries(self):
        for j, (x, y) in enumerate([(1, 0), (1, 1), (0, 1), (-1, 1),
                                    (-1, 0), (-1, -1), (0, -1), (1, -1)]):
            a = 45*j
            with self.subTest(a=a):
                self.assertEqual(fixed(x, y, [a, a])['issues'], [])
                self.assertEqual(fixed(-x, -y, [a, a])['issues'], ['direction'])
                self.assertEqual(fixed(x, y, [a-360, a-180])['issues'], [])
                self.assertEqual(fixed(x, y, [a-2, a-1])['issues'], ['direction'])

    def test_closed_sector_and_strict_quadrant(self):
        for x, y, a in ((2, 1, 26), (-1, 2, 116), (-2, -1, 206), (1, -2, 296)):
            self.assertEqual(fixed(x, y, [a, a+1])['issues'], [])
            self.assertEqual(fixed(x, y, [a+1, a+2])['issues'], ['direction'])
        self.assertEqual(fixed(-2, 0, [0, 180])['issues'], [])
        self.assertEqual(fixed(2, -1, [0, 180])['issues'], ['direction'])

    def test_only_nominal_on_grid_and_exact_tangency(self):
        r = fixed(3, 4, [0, 90], [5, 5])
        self.assertEqual(r['pitch'], ['5', '5'])
        self.assertTrue(r['equal_symmetric']['zero_only'])
        self.assertEqual(r['status'], 'review_only')

    def test_no_rounding_before_exact_comparison(self):
        r = fixed(1, '0.000000000000000001', [0, 90], [1, 1])
        self.assertEqual(r['issues'], ['pitch_high'])
        self.assertEqual(r['squared_pitch'][1], '1.'+'0'*35+'1')

    def test_asymmetric_actual_range_is_separate_from_symmetric_proposal(self):
        q = case(nominal=[11.98, 5], x_deviations=[.02, .021])
        r = recheck(q)
        self.assertEqual(r['status'], 'review_only')
        self.assertFalse(r['equal_symmetric']['feasible'])
        self.assertEqual(r['equal_symmetric']['nominal_issues'], ['pitch_low'])

    def test_no_assumed_direction_or_grid(self):
        q = case()
        del q['direction_deg'], q['equal_step']
        r = recheck(q)
        self.assertFalse(r['direction_checked'])
        self.assertNotIn('equal_symmetric', r)

    def test_reject_bad_inputs(self):
        for change in (dict(units='inch'), dict(basis=' '), dict(nominal=[1]),
                       dict(x_deviations=[1, 0]), dict(y_deviations=[False, 1]),
                       dict(direction_deg=[350, 10]), dict(direction_deg=[-1, 180]),
                       dict(target=[0, 2]), dict(equal_step=0), dict(scale=100)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                recheck(case(**change))
