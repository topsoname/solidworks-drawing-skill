"""Explicit references: don't upgrade a different edition or repair the caller's source."""
from copy import deepcopy
from decimal import Decimal
from unittest import TestCase

from process_fitting import fit
from process_route import review
from .test_process_coating import steps


def table(code, over=10, through=18):
    return dict(reference='GB/T 1800.2-2020', zone=code, over=over, through=through)


def pair(h=27):
    return dict(method='limits', nominal=18,
                hole=dict(deviations_um=[0, h], table=table('H8')),
                shaft=dict(deviations_um=[-34, -16], table=table('f7')))


class TableTests(TestCase):
    def test_historical_printing_mismatch_is_preserved(self):
        data = pair(21)
        original = deepcopy(data)
        check = fit(data)
        self.assertEqual(check['status'], 'hold')
        self.assertFalse(check['feasible'])
        self.assertEqual(check['gap_um'], ['16', '55'])
        self.assertEqual(check['reference_gap_um'], ['16', '61'])
        self.assertTrue(check['shaft']['table']['table_values_verified'])
        self.assertFalse(check['hole']['table']['table_values_verified'])
        self.assertIn('H8', check['reason'])
        self.assertEqual(original, data)
        check = fit(pair())
        self.assertEqual(check['status'], 'review_only')
        self.assertEqual(check['gap_um'], ['16', '61'])
        self.assertTrue(check['hole']['table']['table_values_verified'])
        self.assertFalse(check['released'])

    def test_upper_boundary_is_inclusive_not_rounded_to_next_band(self):
        d = pair()
        r = fit(d)
        self.assertEqual(r['hole']['table']['expected_through'], '18')
        d['nominal'] = Decimal('18.00000001')
        with self.assertRaises(ValueError):
            fit(d)
        d['hole']['table'].update(over=18, through=30)
        d['shaft']['table'].update(over=18, through=30)
        q = fit(d)
        self.assertEqual(q['status'], 'hold')
        self.assertEqual(q['hole']['table']['expected_deviations_um'], ['0', '33'])
        self.assertEqual(q['shaft']['table']['expected_deviations_um'], ['-41', '-20'])
        d['hole']['deviations_um'] = [0, 33]
        d['shaft']['deviations_um'] = [-41, -20]
        self.assertEqual(fit(d)['status'], 'review_only')

    def test_grade_notation_is_insufficient_without_version_and_correct_band(self):
        d = pair()
        d['hole']['table']['reference'] = 'GB / T 1800.2 — 2020 表 6'
        d['shaft']['table']['reference'] += ' 表 20'
        self.assertTrue(fit(d)['hole']['table']['table_values_verified'])
        d['shaft']['table']['reference'] = 'GB/T 1800.2-2020 表 21'
        self.assertIn('表号', fit(d)['reason'])
        d['shaft']['table'] = table('f7', over=8)
        self.assertIn('应查', fit(d)['reason'])
        for title in ('GB/T 1800.2-2009', 'GB/T 1800.2-2020 草案', '企业图样', 'ISO 286-2:2010'):
            d = pair(21)
            d['hole']['table']['reference'] = title
            q = fit(d)['hole']['table']
            self.assertFalse(q['table_values_verified'])
            self.assertNotIn('expected_deviations_um', q)

    def test_limit_dimensions_and_grade_boundaries(self):
        for d, a, b, h, width, shaft, lo, hi in [
                (3, 0, 3, 'H5', 4, 'g5', -6, -2),
                (10, 6, 10, 'H6', 9, 'h6', -9, 0),
                (30, 18, 30, 'H7', 21, 'f6', -33, -20),
                (65, 50, 80, 'H8', 46, 'g7', -40, -10),
                (120, 80, 120, 'H5', 15, 'f8', -90, -36),
                (400, 315, 400, 'H6', 36, 'h8', -89, 0),
                (500, 400, 500, 'H8', 97, 'g6', -60, -20)]:
            q = fit(dict(method='limits', nominal=d,
                         hole=dict(limits_mm=[d, d+width/1000], table=table(h, a, b)),
                         shaft=dict(deviations_um=[lo, hi], table=table(shaft, a, b))))
            self.assertEqual(q['status'], 'review_only', q.get('reason'))
            self.assertTrue(all(q[k]['table']['table_values_verified'] for k in ('hole', 'shaft')))
        for code, d, a, b in [('H9', 18, 10, 18), ('H5', 501, 500, 630)]:
            data = dict(method='limits', nominal=d, hole=dict(deviations_um=[0, 2], table=table(code, a, b)),
                        shaft=dict(deviations_um=[-34, -16]))
            self.assertEqual(fit(data)['hole']['table']['check'], 'outside_verified_subset')

    def test_scope_of_process_proof_includes_the_supplied_mate(self):
        data = steps()
        item = dict(feature=data['operations'][0]['steps'][0]['feature'], nominal=65,
                    hole=dict(deviations_um=[0, 21], table=table('H7', 50, 80)))
        data['operations'][0]['diameter_fits'] = dict(check=item)
        r = review(data)
        self.assertEqual(r['status'], 'hold')
        self.assertIn('H7', r['reason'])
        item['hole']['deviations_um'] = [0, 30]
        self.assertEqual(review(data)['status'], 'review_only')
        item['shaft'] = dict(deviations_um=[-21, 0], table=table('h7', 50, 80))
        self.assertIn('h7', review(data)['reason'])
