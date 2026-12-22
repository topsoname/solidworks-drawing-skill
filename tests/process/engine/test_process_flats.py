"""Coverage of a bounded round section at the endpoints of regular flats."""
from copy import deepcopy
from fractions import Fraction as F
from itertools import product
from unittest import TestCase

from process_allowance import allowance


def sample(**patch):
    cfg = dict(kind='flats', units='mm', sides=6, ideal_diameter_mm=[23.5, 24],
               across_mm=[19.9, 20], coverage='sharp', max_offset_mm=.08,
               radial_reserve_mm=.02, diameter_step_mm=.05)
    cfg.update(patch)
    return cfg


def limited(n, **patch):
    return sample(coverage=dict(centered_length_mm=n), **patch)


class FlatCoverageTests(TestCase):
    def test_sharp_enclosure_and_grid(self):
        data = sample()
        original = deepcopy(data)
        r = allowance(data)
        self.assertEqual(r['issues'], [])
        self.assertEqual(r['scope'], 'regular_section_only')
        self.assertEqual(r['available_diameter_mm'], '23.3')
        self.assertTrue(r['sharp_covered'])
        self.assertFalse(r['approved'] or r['released'] or r['applied'])
        self.assertEqual(r['on_grid_mm'], '23.3')
        lb, ub = map(F, r['required_lower_mm'])
        self.assertLessEqual(3*(lb-F('.2'))**2, 1600)
        self.assertGreaterEqual(3*(ub-F('.2'))**2, 1600)
        a, b = map(F, r['centered_length_bound_mm'])
        self.assertLessEqual(3*a*a, F('19.9')**2)
        self.assertGreaterEqual(3*b*b, F('19.9')**2)
        self.assertEqual(data, original)

    def test_shorter_flat_not_full_vertices(self):
        d = dict(sides=4, across_mm=[8, 8], ideal_diameter_mm=[10.2, 10.4])
        r = allowance(limited(6, **d))
        self.assertEqual(r['status'], 'review_only')
        self.assertEqual(r['required_lower_mm'], ['10.2', '10.2'])
        self.assertEqual(r['centered_length_bound_mm'], ['6', '6'])
        self.assertFalse(r['sharp_covered'])
        self.assertEqual(r['on_grid_mm'], '10.2')
        self.assertEqual(allowance(sample(**d))['status'], 'hold')
        self.assertEqual(allowance(limited('6.000000000000000001', **d))['on_grid_mm'], '10.25')

    def test_different_limits_control_side_and_chord(self):
        cfg = limited(6, sides=4, across_mm=[5.99, 8], ideal_diameter_mm=[10.2, 10.4])
        for lower in (10.2, 400):
            cfg['ideal_diameter_mm'] = [lower, lower+1]
            r = allowance(cfg)
            self.assertEqual(r['issues'], [dict(kind='longer_than_flat')])
            self.assertIsNone(r['required_lower_mm'])
            self.assertIsNone(r['on_grid_mm'])
            self.assertEqual(r['centered_length_bound_mm'], ['5.99', '5.99'])
        cfg['across_mm'] = [6, 8]
        cfg['ideal_diameter_mm'] = ['10.199999999999999999', 11]
        self.assertEqual(allowance(cfg)['issues'], [dict(kind='insufficient_coverage')])

    def test_radius_bounds_and_unavailable_center(self):
        data = sample(radius_bounds_mm=[11.75, 12])
        del data['ideal_diameter_mm']
        self.assertEqual(allowance(data), allowance(sample()))
        data['max_offset_mm'] = 40
        r = allowance(data)
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['centered_length_bound_mm'], ['0', '0'])
        self.assertFalse(r['sharp_covered'])
        self.assertEqual(r['available_diameter_mm'], '0')

    def test_classification_independent_of_display_rounding(self):
        # The exact square root lies strictly between adjacent decimal inputs.
        for diameter, expected in [('1.414213562373095048', 'hold'),
                                   ('1.414213562373095049', 'review_only')]:
            r = allowance(sample(sides=4, max_offset_mm=0, radial_reserve_mm=0, across_mm=[1, 1],
                                 ideal_diameter_mm=[diameter, 2], diameter_step_mm='1e-18'))
            self.assertEqual(r['status'], expected)
            self.assertEqual(r['on_grid_mm'], '1.414213562373095049')

    def test_unrounded_offset_and_adjacent_grid(self):
        cfg = limited(3, sides=4, across_mm=[3, 4], max_offset_mm=.027,
                      radial_reserve_mm=.028, diameter_step_mm=.1)
        self.assertEqual(allowance(cfg)['on_grid_mm'], '5.2')
        cfg.pop('diameter_step_mm')
        r = allowance(cfg)
        self.assertIsNone(r['on_grid_mm'])
        self.assertEqual(r['required_lower_mm'], ['5.11', '5.11'])

    def test_small_grid_oracle(self):
        for sides, size, length, offset in product((4, 6), range(2, 7), (0, 1, 2, 3), (0, .1)):
            cfg = sample(sides=sides, across_mm=[size, size], diameter_step_mm=.2,
                         max_offset_mm=offset, radial_reserve_mm=.05)
            if length:
                cfg['coverage'] = dict(centered_length_mm=length)
            limit = F(size*size, 3 if sides == 6 else 1)
            required = F(length**2) if length else limit
            available = [(F(i, 5), F(i, 5)-2*F(str(offset))-F('0.1')) for i in range(1, 60)]
            valid = [d for d, v in available if v >= 0 and required <= limit
                     and v**2-size**2 >= required]
            result = allowance(cfg)
            if valid:
                self.assertEqual(F(result['on_grid_mm']), valid[0])
            else:
                self.assertIsNone(result['on_grid_mm'])

    def test_strict_specs(self):
        for patch in (dict(sides=5), dict(sides=4.0), dict(sides=False),
                      dict(units='in'), dict(radius_bounds_mm=[2, 3]), dict(stock_mm=14),
                      dict(across_mm=[-1, 3]), dict(ideal_diameter_mm=[4, 3]),
                      dict(diameter_step_mm=0), dict(coverage=True), dict(coverage={}),
                      dict(coverage='square'), dict(max_offset_mm=-.1), dict(radial_reserve_mm=-.2),
                      dict(coverage=dict(centered_length_mm=0)),
                      dict(coverage=dict(centered_length_mm=1, radius_mm=1))):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                allowance(sample(**patch))
        for key in ('coverage', 'sides', 'max_offset_mm', 'radial_reserve_mm', 'ideal_diameter_mm'):
            data = sample()
            del data[key]
            with self.assertRaises(ValueError):
                allowance(data)
        with self.assertRaises(ValueError):
            allowance(sample(), source={})
