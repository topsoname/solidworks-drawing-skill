"""Check continuity in the reading domain independently of the true-space domain."""
from copy import deepcopy
from fractions import Fraction as F
from itertools import product
from unittest import TestCase

from process_fitting import fit


def shims(**kw):
    obj = dict(method='shims', terms=[['space', 1], ['ring', -1]], link='ring',
               ranges={'space': [5, 5.16]}, target=[.02, .12],
               measurement={'basis': '示例读数总误差界限', 'bounded_error_mm': [-.002, .002]})
    obj.update(kw)
    return obj


def check(data, reading):
    measurement = dict(data['measurement'], reading_mm=reading)
    return fit(dict(data, measurement=measurement))


class ShimSelectionTests(TestCase):
    def test_nominal_touch_leaves_open_gap_in_readings(self):
        d = shims(groups=[[4.96, 4.98], [5.04, 5.06]])
        original = deepcopy(d)
        r = check(d, 5.08)
        self.assertEqual(d, original)
        self.assertEqual(r, check(d, 5.08))
        self.assertEqual(r['status'], 'hold')
        self.assertFalse(r['approved'] or r['applied'] or r['released'])
        self.assertTrue(r['nominal_feasible'])
        self.assertEqual(r['covered'], [['5', '5.16']])
        self.assertEqual(r['measurement']['covered'], [['4.998', '5.078'], ['5.082', '5.162']])
        self.assertEqual(r['measurement']['possible_space'], ['5.078', '5.082'])
        self.assertEqual(r['measurement']['eligible_indices'], [])
        for value, index in [(4.998, 1), (5.078, 1), (5.082, 2), (5.162, 2)]:
            r = check(d, value)
            self.assertEqual(r['measurement']['eligible_indices'], [index])
            self.assertFalse(r['feasible'])  # A single good reading cannot clear the series.

    def test_overlap_and_known_end_stops(self):
        d = shims(groups=[[5.036, 5.056], [4.96, 4.98]], ranges={'space': [5, 5.156]})
        r = check(d, 5.078)
        self.assertEqual(r['measurement']['eligible_indices'], [1, 2])
        self.assertTrue(r['feasible'])
        self.assertEqual(r['status'], 'review_only')
        self.assertEqual(r['groups'][0]['accepts_readings'], ['5.078', '5.158'])
        self.assertEqual(r['groups'][1]['accepts_readings'], ['4.998', '5.078'])
        r = check(d, '5.158000001')
        self.assertFalse(r['feasible'])
        self.assertIsNone(r['measurement']['possible_space'])

    def test_signed_bias_does_not_shrink_a_range_when_known_exactly(self):
        d = shims(width=.02)
        for offset in ['0.01', '-0.01', '0']:
            d['measurement']['bounded_error_mm'] = [offset, offset]
            r = check(d, str(float(F('5.08')+F(offset))))
            self.assertEqual(r['count'], 2)
            self.assertEqual(r['measurement']['eligible_indices'], [1, 2])
            self.assertTrue(r['feasible'])

    def test_generated_series_and_asymmetric_error(self):
        d = shims(width=.02)
        d['measurement']['bounded_error_mm'] = [-.001, .003]
        r = fit(d)
        self.assertEqual(r['count'], 3)
        self.assertEqual(r['step'], '0.076')
        self.assertTrue(r['feasible'])
        self.assertEqual(r['measurement']['covered'], [['4.999', '5.163']])
        self.assertEqual(check(d, 5.007)['measurement']['eligible_indices'], [1, 2])
        d['measurement']['bounded_error_mm'] = [0, .08]
        self.assertFalse(fit(d)['feasible'])
        d['ranges']['space'][1] = 5.08
        r = fit(d)
        self.assertTrue(r['feasible'])
        self.assertEqual(r['count'], 1)
        self.assertEqual(r['measurement']['covered'], [['5', '5.16']])

    def test_exact_space_and_unusable_grades(self):
        d = shims(groups=[[5, 5.3], [5.16, 5.19], [4.88, 4.98]], ranges={'space': [5, 5]})
        r = check(d, 5.002)
        self.assertTrue(r['feasible'])
        self.assertIsNone(r['groups'][0]['accepts_readings'])
        self.assertIsNone(r['groups'][1]['accepts_readings'])
        self.assertEqual(r['measurement']['possible_space'], ['5', '5'])
        self.assertEqual(r['measurement']['eligible_indices'], [3])

    def test_generated_series_compact_indices(self):
        d = shims(width='.0959999')
        r = check(d, 5.1)
        self.assertTrue(r['series_only'])
        self.assertEqual(r['count'], 1560000)
        self.assertTrue(r['feasible'])
        self.assertEqual(r['step'], '0.0000001')
        self.assertEqual(r['measurement']['eligible_index_range'], [980000, 980001])
        self.assertEqual(check(d, 4.998)['measurement']['eligible_index_range'], [1, 1])
        n = r['count']
        self.assertEqual(check(d, 5.162)['measurement']['eligible_index_range'], [n, n])

    def test_half_unit_readings_against_explicit_hidden_space_enumeration(self):
        groups = [[7, 8], [8, 9], [10, 11], [6, 12]]
        for e, f in product(range(-2, 1), range(0, 3)):
            d = shims(groups=groups, ranges={'space': [10, 14]}, target=[1, 4],
                      measurement={'basis': 'test', 'bounded_error_mm': [e, f]})
            covered = True
            for k in range((10+e)*2, (14+f)*2+1):
                possible = [x/2 for x in range(20, 29) if e <= (k-x)/2 <= f]
                self.assertTrue(possible)
                allowed = [i for i, g in enumerate(groups, 1)
                           if all(1 <= x-z <= 4 for x, z in product(possible, g))]
                r = check(d, k/2)
                self.assertEqual(r['measurement']['eligible_indices'], allowed)
                covered = covered and bool(allowed)
            self.assertEqual(fit(d)['feasible'], covered)

    def test_bounded_error_must_be_explicit(self):
        good = shims(width=0)['measurement']
        for bad in [None, {}, {'basis': 'x', 'uncertainty': .002},
                    dict(good, basis=''), dict(good, bounded_error_mm=[1, -1]),
                    dict(good, reading_mm=True), dict(good, reading_mm='NaN'),
                    dict(good, resolution=.001), dict(good, basis=3)]:
            with self.assertRaises(ValueError):
                fit(shims(groups=[[1, 2]], measurement=bad))
