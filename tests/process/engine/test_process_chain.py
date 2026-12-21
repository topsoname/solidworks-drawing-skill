"""Synthetic worst-case process dimension checks, independent of CAD and exam data."""
from itertools import product
from fractions import Fraction
from unittest import TestCase

from process_chain import chain, bounds, fmt, number


class SizeTests(TestCase):
    def test_changed_reference_uses_corresponding_limits(self):
        result = chain(dict(terms=[['offset', 1], ['cut', -1]],
                            ranges=dict(offset=[39.9, 40]), target=[8, 8.3], solve='cut'))
        self.assertEqual(result['permitted'], ['31.7', '31.9'])
        self.assertEqual(result['closed'], ['8', '8.3'])
        self.assertTrue(result['feasible'])

    def test_shared_measurement_is_not_independent(self):
        result = chain(dict(terms=[['z', 1], ['size', 1], ['z', -1]],
                            ranges=dict(z=[1, 10], size=[14, 14.01])))
        self.assertEqual(result['closed'], ['14', '14.01'])

    def test_bore_enlargement_contributes_radius_not_diameter(self):
        result = chain(dict(terms=[['slot', 1], ['finish', '.5'], ['rough', '-.5']],
                            ranges=dict(rough=[19.7, 19.8], finish=[20, 20.04]),
                            target=[22.5, 22.7], solve='slot'))
        self.assertEqual(result['other_links'], ['0.1', '0.17'])
        self.assertEqual(result['permitted'], ['22.4', '22.53'])

    def test_negative_budget_never_swaps_endpoints(self):
        result = chain(dict(terms=[['layer', 1], ['outside', '-.5'], ['ground', '.5']],
                            ranges=dict(outside=[22, 22.5], ground=[21, 21.02]),
                            target=[.55, .7], solve='layer'))
        self.assertFalse(result['feasible'])
        self.assertEqual(result['budget'], '-0.11')
        self.assertNotIn('permitted', result)

    def test_two_sided_build_up_grid_and_reverse_substitution(self):
        r = chain(dict(terms=[['core', 1], ['coat', 2]], ranges=dict(coat=[.017, .026]),
                       solve='core', target=[41.98, 42.033], increment=.01))
        self.assertEqual(r['permitted'], ['41.946', '41.981'])
        self.assertEqual(r['on_grid'], ['41.95', '41.98'])
        self.assertEqual(r['closed'], ['41.984', '42.032'])
        self.assertTrue(r['feasible'])
        bad = chain(dict(terms=[['core', 1], ['coat', 2]], ranges=dict(
            core=[41.94, 41.98], coat=[.017, .026]), target=[41.98, 42.033]))
        self.assertFalse(bad['feasible'])

    def test_no_grid_point_and_signed_offsets(self):
        spec = dict(terms=[['shift', -3]], ranges={}, target=[1, 2], solve='shift')
        result = chain(dict(spec, increment=.1))
        self.assertEqual(result['on_grid'], ['-0.6', '-0.4'])
        self.assertEqual(result['closed'], ['1.2', '1.8'])
        bad = chain(dict(spec, increment=1))
        self.assertFalse(bad['feasible'])
        self.assertNotIn('on_grid', bad)
        self.assertNotIn('closed', bad)
        for step in (-.01, 0):
            with self.assertRaises(ValueError):
                chain(dict(spec, increment=step))

    def test_forward_checks_both_limits_not_only_span(self):
        result = chain(dict(terms=[['s', 1]], ranges=dict(s=[.01, .1]), target=[.1, .3]))
        self.assertFalse(result['feasible'])
        self.assertEqual(result['closed'], ['0.01', '0.1'])

    def test_nonterminating_limits_are_exact(self):
        result = chain(dict(terms=[['k', 3]], ranges={}, target=[1, 2], solve='k'))
        self.assertEqual(result['permitted'], ['1/3', '2/3'])
        self.assertEqual(fmt(Fraction(-3, 200)), '-0.015')

    def test_bad_limits_never_coerce_to_zero(self):
        for bad in (None, True, float('inf'), 'NaN', '2.4e-24000', {}, [], '-'):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                number(bad)
        for bad in ([3, 2], '12', [1, 2, 3], [0, .1]):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                bounds(bad, positive=True)

    def test_cannot_solve_unobservable_size_or_ignore_fields(self):
        for spec in (dict(terms=[['a', 1], ['a', -1]], ranges={}, target=[0, 1], solve='a'),
                     dict(terms=[['a', 1]], ranges={'a': [1, 2]}, solve='a', target=[1, 2]),
                     dict(terms=[['a', 1]], ranges={}),
                     dict(terms=[['a', 1]], ranges={'a': [1, 2]}, targets=[0, 1])):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                chain(spec)

    def test_against_independent_endpoint_enumeration(self):
        for k, l, m in product([-1, -.5, .5, 1], repeat=3):
            result = chain(dict(terms=[['a', k], ['b', l], ['c', m]],
                                ranges=dict(a=[-2, 3], b=[10, 11]),
                                solve='c', target=[-2, 8]))
            lo, hi = map(Fraction, result['permitted'])
            ends = [x*k+y*l+float(z)*m for x, y, z in product((-2, 3), (10, 11), (lo, hi))]
            self.assertEqual((min(ends), max(ends)), (-2, 8))
