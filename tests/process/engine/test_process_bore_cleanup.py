import unittest
from copy import deepcopy
from fractions import Fraction

from process_allowance import allowance


def sample():
    return dict(kind='bore_cleanup', units='mm', length_mm=30,
                entry_mm=[0.025, 0], exit_mm=[0.025, 0.027],
                normal_diameter_mm=[22.88, 23.08], target_diameter_mm=[23.54, 23.67],
                rigid_shift_mm=0.01, minimum_mm=0.18)


class BoreCleanupTest(unittest.TestCase):
    def test_offset_location_and_drift_are_vectors(self):
        spec = sample()
        before = deepcopy(spec)
        row = allowance(spec)
        self.assertEqual(spec, before)
        self.assertTrue(row['feasible'])
        self.assertEqual(row['status'], 'review_only')
        for flag in ('applied', 'released', 'approved'):
            self.assertFalse(row[flag])
        self.assertEqual(row['governing'], 'exit')
        self.assertEqual(row['entry']['least_stock_mm'], ['0.195', '0.195'])
        self.assertEqual(row['least_stock_mm'], ['0.183200744377', '0.183200744378'])
        self.assertEqual(row['required_diameter_mm'], ['23.533598511244', '23.533598511246'])
        spec.update(minimum_mm=0.19)
        held = allowance(spec)
        self.assertTrue(held['entry']['sufficient'])
        self.assertTrue(held['exit']['inside_target'])
        self.assertFalse(held['exit']['sufficient'])
        self.assertEqual(held['status'], 'hold')
        self.assertIn('出口', held['reason'])
        self.assertNotIn('入口', held['reason'])

    def test_parallel_pilot_and_radial_shift(self):
        spec = sample()
        spec.update(entry_mm=[-.03, .04], exit_mm=[-.03, .04], minimum_mm=0.17)
        row = allowance(spec)
        self.assertTrue(row['feasible'])
        self.assertEqual(row['major_radius_mm'], ['11.54']*2)
        self.assertEqual(row['governing'], 'both')
        self.assertEqual(row['least_stock_mm'], ['0.17']*2)
        self.assertEqual(row['required_diameter_mm'], ['23.54']*2)
        spec['rigid_shift_mm'] = '0.010000000000000001'
        self.assertFalse(allowance(spec)['feasible'])

    def test_coaxial_exact_change_of_sign(self):
        spec = sample()
        spec.update(entry_mm=[0, 0], exit_mm=[0, 0], rigid_shift_mm=0,
                    normal_diameter_mm=[9, 10], target_diameter_mm=[10, 11])
        row = allowance(spec)
        self.assertEqual(row['least_stock_mm'], ['0']*2)
        self.assertTrue(row['entry']['inside_target'])
        self.assertFalse(row['feasible'])
        spec.update(normal_diameter_mm=[9, 10.001])
        row = allowance(spec)
        self.assertEqual(row['least_stock_mm'], ['-0.0005']*2)
        self.assertFalse(row['entry']['inside_target'])
        self.assertIn('超出目标孔', row['reason'])

    def test_perpendicular_slice_is_not_a_circle(self):
        # Direction (3,0,4) gives a 5 by 4 ellipse. Both centres
        # are 1.5 off axis. A circular approximation would accept.
        spec = sample()
        spec.update(length_mm=4, entry_mm=[-1.5, 0], exit_mm=[1.5, 0],
                    normal_diameter_mm=[8, 8], target_diameter_mm=[12, 12.1],
                    rigid_shift_mm=0, minimum_mm=.3)
        row = allowance(spec)
        self.assertEqual(row['governing'], 'both')
        self.assertFalse(row['feasible'])
        self.assertEqual(row['major_radius_mm'], ['5']*2)
        self.assertEqual(row['least_stock_mm'], ['-0.5']*2)
        self.assertEqual(row['required_diameter_mm'], ['13.6']*2)
        spec.update(target_diameter_mm=[13.6, 13.6])
        self.assertTrue(allowance(spec)['feasible'])

    def test_minor_axis_offset_extremum_away_from_both_axes(self):
        spec = sample()
        spec.update(length_mm=4, entry_mm=[0, 1.25], exit_mm=[3, 1.25],
                    normal_diameter_mm=[8, 8], target_diameter_mm=[18, 18],
                    rigid_shift_mm=0, minimum_mm=.2)
        lo, hi = map(Fraction, allowance(spec)['entry']['farthest_radius_mm'])
        expected2 = 25+Fraction(25, 16)*25/9
        self.assertLessEqual(lo*lo, expected2)
        self.assertGreaterEqual(hi*hi, expected2)
        self.assertLess(hi, 6)
        self.assertGreater(lo, Fraction(21, 4))
        spec.update(entry_mm=[0, 2.25], exit_mm=[3, 2.25])
        self.assertEqual(allowance(spec)['entry']['farthest_radius_mm'], ['6.25']*2)

    def test_exact_non_axis_tangency(self):
        # Pilot axis (72,35,-96) through (1,-.875,0), radius 4.
        # At (6,0,0) the pilot normal is (.8,0,.6) so its transverse
        # tangent is perpendicular to X. Neither principal axis is X.
        spec = sample()
        spec.update(length_mm=.96, entry_mm=[1, -.875], exit_mm=[.28, -1.225],
                    normal_diameter_mm=[8, 8], target_diameter_mm=[12.4, 12.42],
                    rigid_shift_mm=0, minimum_mm=.2)
        row = allowance(spec)
        self.assertTrue(row['feasible'])
        self.assertEqual(row['governing'], 'entry')
        self.assertEqual(row['least_stock_mm'], ['0.2']*2)
        spec['minimum_mm'] = '0.200000000000000001'
        self.assertFalse(allowance(spec)['feasible'])
        spec['minimum_mm'] = '0.199999999999999999'
        self.assertTrue(allowance(spec)['feasible'])

    def test_numerically_close_limit_refines_the_display(self):
        spec = sample()
        spec['minimum_mm'] = '0.1832007443775'
        row = allowance(spec)
        a, b = map(Fraction, row['least_stock_mm'])
        wanted = Fraction(spec['minimum_mm'])
        self.assertTrue(a > wanted or b < wanted)
        self.assertEqual(row['feasible'], a > wanted)

    def test_reflect_and_reverse(self):
        spec = sample()
        a = allowance(spec)
        spec.update(entry_mm=[-.027, .025], exit_mm=[0, .025])
        b = allowance(spec)
        self.assertEqual(b['governing'], 'entry')
        for field in ('least_stock_mm', 'required_diameter_mm', 'major_radius_mm'):
            self.assertEqual(a[field], b[field])

    def test_reject_unsupported_geometry_and_unconfirmed_data(self):
        for change in (dict(units='cm'), dict(entry_mm=[0]), dict(exit_mm=[True, 2]),
                       dict(length_mm=0), dict(normal_diameter_mm=[10, 8]), dict(approved=True),
                       dict(rigid_shift_mm=-1), dict(target_diameter_mm=[0, 3]),
                       dict(minimum_mm=0), dict(length_mm=[10, 11]), dict(taper=1),
                       dict(axis_error_mm=0.1), dict(method='ream')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                allowance(dict(sample(), **change))
        with self.assertRaises(ValueError):
            allowance(sample(), source={})
