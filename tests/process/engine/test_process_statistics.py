"""Statistical variation is reported beside, never in place of, worst-case limits."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
from unittest import TestCase

from process_chain import chain
from process_route import review
from process_statistics import _root
from process_stage import stage
from .test_process_turning import bar, blank, profile


def example():
    return dict(terms=[['x', 1], ['z', -1], ['x', -2], ['y', 1], ['z', 1]],
                statistics=dict(variables=dict(x=dict(mean=12, sigma=.05),
                                               y=dict(mean=40, sigma=.12),
                                               z=dict(mean=99, sigma=7)),
                                half_width_sigma=3, independent=True))


class StatisticalTests(TestCase):
    def test_exact_shared_dimensions(self):
        data = example()
        before = deepcopy(data)
        result = chain(data)
        self.assertEqual(data, before)
        self.assertEqual(result['status'], 'estimate_only')
        self.assertFalse(result['released'])
        self.assertNotIn('closed', result)
        self.assertNotIn('feasible', result)
        row = result['statistics']
        self.assertEqual(row['mean'], '28')
        self.assertEqual(row['variance'], '0.0169')
        self.assertEqual(row['sigma_bounds'], ['0.13', '0.13'])
        self.assertEqual(row['interval'], ['27.61', '28.39'])
        self.assertFalse(row['guaranteed'])
        self.assertFalse(row['rounded_outward'])
        data['statistics']['half_width_sigma'] = 6
        row = chain(data)['statistics']
        self.assertEqual(row['interval'], ['27.22', '28.78'])
        self.assertEqual(row['full_width_sigma'], '12')

    def test_no_override_of_an_extreme_or_inverse_limit(self):
        data = example()
        data['target'] = [27.5, 28.5]
        with self.assertRaises(ValueError):
            chain(data)
        data['ranges'] = dict(x=[11.8, 12.2], y=[39.4, 40.6], z=[0, 140])
        result = chain(data)
        self.assertFalse(result['feasible'])
        self.assertEqual(result['closed'], ['27.2', '28.8'])
        self.assertEqual(result['statistics']['interval'], ['27.61', '28.39'])
        del data['ranges']['x']
        data['solve'] = 'x'
        with self.assertRaises(ValueError):
            chain(data)

    def test_pair_signs_and_exact_singular_correlation_matrices(self):
        data = example()
        stats = data['statistics']
        del stats['independent']
        for x, y, z in product((-1, 1), repeat=3):
            stats['correlations'] = [['y', 'x', x*y], ['x', 'z', x*z], ['z', 'y', z*y]]
            result = chain(data)['statistics']
            self.assertEqual(result['sigma_bounds'], ['0.07']*2 if x == y else ['0.17']*2)
        stats['variables']['y']['sigma'] = .05
        self.assertEqual(chain(data)['statistics']['interval'], ['28', '28'])
        stats['correlations'] = [['y', 'x', .6], ['x', 'z', 0], ['z', 'y', .8]]
        self.assertEqual(chain(data)['statistics']['variance'], '0.002')

    def test_no_partial_or_inconsistent_correlations(self):
        data = example()
        stats = data['statistics']
        del stats['independent']
        for bad in (None, [], [['x', 'y', 0]], [['x', 'y', .9], ['x', 'z', .9], ['y', 'z', -.9]],
                    [['x', 'y', 1], ['x', 'z', 0], ['y', 'z', .1]],
                    [['x', 'y', 0], ['x', 'z', 0], ['y', 'z', -1.01]],
                    [['x', 'y', 0], ['y', 'x', 0], ['y', 'z', 0]],
                    [['x', 'x', 0], ['x', 'z', 0], ['y', 'z', 0]]):
            stats['correlations'] = bad
            with self.subTest(case=bad), self.assertRaises(ValueError):
                chain(data)

    def test_no_inferred_dispersions_or_confidence(self):
        for override in (dict(independent=False), dict(independent=1), dict(half_width_sigma=0),
                         dict(correlations=[]), dict(variables={}), dict(fit_probability=.98)):
            data = example()
            data['statistics'].update(override)
            with self.assertRaises(ValueError):
                chain(data)
        data = example()
        data['statistics']['variables']['z']['sigma'] = -.1
        with self.assertRaises(ValueError):
            chain(data)
        del data['statistics']
        with self.assertRaises(ValueError):
            chain(data)

    def test_bounds_contain_true_irrational_root(self):
        for value in (Fraction(0), Fraction(2), Fraction(2, 10**42), Fraction(10**43, 3),
                      Fraction(49, 64), Fraction(1, 3)):
            a, b = _root(value)
            self.assertLessEqual(a*a, value)
            self.assertGreaterEqual(b*b, value)
            self.assertLessEqual(b-a, Fraction(1, 10**12))

    def test_attach_only_to_active_station_terms(self):
        data = profile()
        item = data['operations'][0]['distances'][0]
        stats = item['statistics'] = dict(
            half_width_sigma=3, independent=True,
            variables={'1.1': dict(mean=14, sigma=.006), '1.2': dict(mean=33, sigma=.008)})
        r = stage(data, 'T', blank(), bar(), same_frame=True)
        self.assertEqual(r['status'], 'review_only')
        output = r['distances'][0]
        self.assertEqual(output['size'], ['18.92', '19.08'])
        self.assertEqual(output['statistics']['interval'], ['18.97', '19.03'])
        stats['variables']['stock'] = dict(mean=70, sigma=.02)
        self.assertEqual(review(data)['status'], 'hold')
