"""Verify non-interchangeable fits by independent extreme and coverage checks."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
from unittest import TestCase

from process_fitting import fit


def repair(sign=1, **kw):
    return dict(method='repair', terms=[['length', sign], ['ref', -sign]], link='length',
                ranges={'ref': [80, 80.12]}, target=[.02, .05], **kw)


def shims(**kw):
    return dict(method='shims', terms=[['shaft', 1], ['gear', -1], ['ring', -1]], link='ring',
                ranges={'shaft': [60, 60.14], 'gear': [52.9, 53]}, target=[.04, .14], **kw)


class AssemblyTests(TestCase):
    def test_positive_link_and_minimum_scraping_stock(self):
        d = repair(width=.09, min_removal=.06)
        old = deepcopy(d)
        r = fit(d)
        self.assertEqual(d, old)
        self.assertEqual(r['stock'], ['80.2', '80.29'])
        self.assertEqual(r['before'], ['0.08', '0.29'])
        self.assertEqual(r['max_required_removal'], '0.24')
        self.assertEqual(r['after'], ['0.02', '0.05'])
        self.assertFalse(r['capacity_checked'])
        self.assertTrue(r['individual_fit'])
        self.assertFalse(r['released'])

    def test_removing_material_from_negative_link_increases_gap(self):
        d = repair(-1, width=.04, min_removal=.02, max_removal=.15)
        r = fit(d)
        self.assertEqual(r['stock'], ['80.09', '80.13'])
        self.assertEqual(r['before'], ['-0.13', '0.03'])
        self.assertEqual(r['max_required_removal'], '0.15')
        self.assertEqual(r['effect'], 'increase')
        self.assertTrue(r['capacity_checked'])
        self.assertTrue(r['feasible'])
        self.assertFalse(fit(dict(d, max_removal=.149))['feasible'])

    def test_existing_blank_must_not_need_added_material(self):
        for sign, size in [(1, [80.14, 80.24]), (-1, [80.07, 80.13])]:
            bad = fit(repair(sign, stock=size, min_removal=.01))
            self.assertIn('补料', bad['reason'])
            self.assertNotIn('after', bad)
        d = repair(stock=[80.29, 80.38], min_removal=.01)
        self.assertEqual(fit(d)['after'], ['0.05', '0.05'])
        self.assertFalse(fit(dict(d, max_removal=.32))['feasible'])

    def test_no_complete_loss_of_the_fitted_member(self):
        d = repair(stock=[.1, .3], min_removal=.1)
        d.update(ranges={'ref': [0, 0]}, target=[0, .3])
        self.assertEqual(fit(d)['status'], 'hold')
        d.update(stock=[.2, .3], target=[-.2, 0])
        self.assertEqual(fit(d)['status'], 'hold')

    def test_shims_round_count_up_and_prove_the_whole_interval(self):
        data = shims(width=.03)
        r = fit(data)
        self.assertEqual(r['other_links'], ['7', '7.24'])
        self.assertEqual(r['step'], '0.07')
        self.assertEqual(r['count'], 4)
        self.assertEqual(r['covered'], [['7', '7.24']])
        for row in r['groups']:
            for gap, shim in product(row['accepts'], row['thickness']):
                closed = Fraction(gap)-Fraction(shim)
                self.assertLessEqual(Fraction('.04'), closed)
                self.assertLessEqual(closed, Fraction('.14'))
        values = [row['thickness'] for row in r['groups']]
        self.assertTrue(fit(shims(groups=values[::-1]))['feasible'])
        self.assertFalse(fit(shims(groups=values[1:]))['feasible'])

    def test_two_good_ends_do_not_cover_an_interior_gap(self):
        # Each group individually fits some assemblies. The unserved interval
        # is 0.001 wide even though the first and last positions are covered.
        d = shims(groups=[[6.94, 6.96], [7.021, 7.041], [7.10, 7.12]])
        r = fit(d)
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['covered'], [['7', '7.08'], ['7.081', '7.24']])
        d['groups'][1][1] = 7.04
        self.assertEqual(fit(d)['status'], 'review_only')

    def test_single_exact_position_and_zero_coverage_width(self):
        d = shims(width=.1)
        self.assertFalse(fit(d)['feasible'])
        d.update(ranges={'shaft': [60, 60], 'gear': [53, 53]})
        self.assertEqual(fit(d)['covered'], [['7', '7']])
        self.assertFalse(fit(dict(d, width=.1001))['feasible'])
        d.update(groups=[[6, 6.5]])
        del d['width']
        self.assertFalse(fit(d)['feasible'])

    def test_small_space_and_infeasible_positive_thickness(self):
        d = shims(width=.01)
        d.update(ranges={'shaft': [53.06, 53.07], 'gear': [53, 53]})
        self.assertEqual(fit(d)['first'], ['0.01', '0.02'])
        self.assertFalse(fit(dict(d, width=.02))['feasible'])

    def test_large_series_is_exact_without_allocating_one_row_per_grade(self):
        r = fit(shims(width='.0999999'))
        self.assertTrue(r['series_only'])
        self.assertTrue(r['feasible'])
        self.assertEqual(r['count'], 2400000)
        self.assertEqual(r['last'], ['7.1', '7.1999999'])

    def test_link_must_represent_material_removed_or_a_subtracted_spacer(self):
        d = repair(width=.1, min_removal=.1)
        for invalid in (dict(d, link='z'), dict(d, terms=d['terms'] + [['length', -1]]),
                        dict(d, width=-1), dict(d, stock=[80, 81]), dict(d, min_removal=-1),
                        dict(d, max_removal=.08), dict(d, ranges={'ref': [1, 2], 'length': [3, 4]}),
                        shims(), shims(width=-.1), shims(width=.01, groups=[]),
                        shims(groups=[[1, 0]]), dict(shims(width=.1), link='shaft'),
                        dict(d, method='unknown')):
            with self.subTest(data=invalid), self.assertRaises(ValueError):
                fit(invalid)
