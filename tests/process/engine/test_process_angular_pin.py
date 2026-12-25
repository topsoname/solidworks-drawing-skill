"""Centred part with one eccentric round pin. Seating precedes angular checks."""
from copy import deepcopy
from math import asin, degrees
from unittest import TestCase

from process_fitting import fit
from .test_process_fit_table import pair


def sample(mode='fixed_round', work=(60, 60), pin=(60, 60), **options):
    data = pair()
    data['angular_locator'] = dict(mode=mode, work_radius_mm=list(work), pin_radius_mm=list(pin),
                                   datum_error_arcmin=[-5, 5], **options)
    return data


class PinTests(TestCase):
    def test_positive_diameter_clearance_can_fail_at_the_fixed_pitch(self):
        data = sample(work=(59.95, 60.05))
        original = deepcopy(data)
        result = fit(data)
        self.assertEqual(data, original)
        self.assertEqual(result['gap_um'], ['16', '61'])
        self.assertEqual(result['status'], 'hold')
        check = result['angular_locator']
        self.assertFalse(check['seating_guaranteed'])
        self.assertEqual(check['worst_radial_mismatch_mm'], '0.05')
        self.assertEqual(check['seating_margin_mm'], '-0.042')
        self.assertNotIn('total_span_arcmin', check)

    def test_fixed_equal_radii_use_the_chord_not_an_arc_approximation(self):
        result = fit(sample(allowed_error_arcmin=[-20, 20]))
        self.assertEqual(result['status'], 'review_only')
        self.assertFalse(result['released'])
        check = result['angular_locator']
        self.assertEqual(check['radial_clearance_mm'], ['0.008', '0.0305'])
        low, high = map(float, check['one_side_bounds_arcmin'])
        exact = degrees(2*asin(.0305/120))*60
        self.assertLessEqual(low, exact)
        self.assertGreaterEqual(high, exact)
        self.assertAlmostEqual(float(check['total_span_arcmin']), 10+2*exact, places=8)
        self.assertIn('ideal_angular_locator', result['scope'])

    def test_slide_adapts_to_each_piece_but_needs_enough_travel(self):
        data = sample('radial_slide', (59.95, 60.05), (59.9, 60.1))
        check = fit(data)['angular_locator']
        self.assertEqual(check['seating_margin_mm'], '0.008')
        leading = 60*degrees(asin(.0305/59.95))
        self.assertAlmostEqual(float(check['play_span_arcmin']), 2*leading, places=8)
        data['angular_locator']['pin_radius_mm'] = [59.958, 60.042]
        self.assertEqual(fit(data)['angular_locator']['seating_margin_mm'], '0')
        data['angular_locator']['pin_radius_mm'][1] = '60.0419999999'
        self.assertEqual(fit(data)['status'], 'hold')

    def test_pin_manufacturing_range_is_not_a_slide(self):
        data = sample('fixed_round', (60, 60), (59.99, 60.01))
        self.assertFalse(fit(data)['feasible'])
        data['angular_locator']['mode'] = 'radial_slide'
        self.assertTrue(fit(data)['feasible'])

    def test_shifted_reference_can_fail_despite_adequate_width(self):
        data = sample(allowed_error_arcmin=[-7, 7], max_span_arcmin=14)
        self.assertEqual(fit(data)['status'], 'review_only')
        data['angular_locator']['datum_error_arcmin'] = [-3, 7]
        result = fit(data)
        self.assertEqual(result['status'], 'hold')
        check = result['angular_locator']
        self.assertGreater(float(check['span_margin_arcmin']), 0)
        self.assertLess(float(check['margins_arcmin'][1]), 0)

    def test_no_default_fraction_of_tolerance(self):
        data = sample(allowed_error_arcmin=[-20, 20])
        check = fit(data)['angular_locator']
        self.assertTrue(check['feasible'])
        self.assertNotIn('span_margin_arcmin', check)
        data['angular_locator']['max_span_arcmin'] = '13.3333333333'
        self.assertEqual(fit(data)['status'], 'hold')

    def test_fit_conflict_blocks_angular_conclusions(self):
        data = sample()
        data.update(pair(21))
        result = fit(data)
        self.assertEqual(result['status'], 'hold')
        self.assertEqual(result['angular_locator']['status'], 'blocked')
        self.assertNotIn('seating_guaranteed', result['angular_locator'])

    def test_interference_zero_and_exact_contact(self):
        data = sample(max_span_arcmin=10)
        data.update(hole={'limits_mm': [18, 18]}, shaft={'limits_mm': [18, 18]})
        self.assertEqual(fit(data)['angular_locator']['total_span_arcmin'], '10')
        data['shaft']['limits_mm'][1] = 18.001
        self.assertFalse(fit(data)['angular_locator']['seating_guaranteed'])
        data.update(shaft={'limits_mm': [17.99, 17.99]})
        data['angular_locator']['pin_radius_mm'] = [60.005, 60.005]
        self.assertEqual(fit(data)['angular_locator']['one_side_bounds_arcmin'], ['0', '0'])

    def test_edge_stationary_point_and_exact_angular_limit(self):
        data = sample('radial_slide', (10, 11), (8, 12), max_span_arcmin=3610)
        data.update(nominal=8, hole={'limits_mm': [12, 12]}, shaft={'limits_mm': [2, 2]})
        result = fit(data)
        self.assertTrue(result['feasible'])
        self.assertEqual(result['angular_locator']['one_side_bounds_arcmin'], ['1800', '1800'])
        data['angular_locator']['max_span_arcmin'] = '3609.99999999999999'
        self.assertFalse(fit(data)['feasible'])

    def test_invalid_or_missing_evidence(self):
        for key, bad in (('mode', 'diamond'), ('datum_error_arcmin', [2, 1]),
                         ('work_radius_mm', [0, 1]), ('max_span_arcmin', -1),
                         ('pin_radius_mm', [5, 2]), ('extra', True)):
            data = sample()
            data['angular_locator'][key] = bad
            with self.assertRaises(ValueError):
                fit(data)
        data = sample()
        del data['angular_locator']['mode']
        with self.assertRaises(ValueError):
            fit(data)
