"""Independent checks for Xbar-S, historical summaries and worksheet labels."""
from copy import deepcopy
from fractions import Fraction
from math import gamma, sqrt
from unittest import TestCase

from process_fitting import fit
from .test_process_samples import claims, readings


def s(rows, **params):
    return readings(rows, chart='Xbar-S', **params)


def base(n=3, **params):
    return dict(reference='trial', subgroup_size=n, center_mm=10, mean_std_mm=1, **params)


class DeviationTests(TestCase):
    def near(self, bracket, target):
        a, b = map(Fraction, bracket)
        self.assertLessEqual(a, b)
        self.assertAlmostEqual(float(a), target, places=9)
        self.assertAlmostEqual(float(b), target, places=9)

    def test_factors_from_gamma_and_clamped_lower_dispersion(self):
        for n in (2, 3, 4, 5, 6, 10, 25, 50, 99, 120):
            r = s([[8, 12]+[10]*(n-2)], baseline=base(n))
            chart = r['screening']
            c = sqrt(2/(n-1))*gamma(n/2)/gamma((n-1)/2)
            d = 3*sqrt(1-c*c)/c
            self.near(chart['factors']['c4'], c)
            self.near(chart['factors']['A3'], 3/c/sqrt(n))
            self.near(chart['sigma_mm'], 1/c)
            self.near(chart['std_lcl_mm'], max(0, 1-d))
            self.near(chart['std_ucl_mm'], 1+d)
            self.near(chart['lcl_mm'], 10-3/c/sqrt(n))
            self.near(chart['ucl_mm'], 10+3/c/sqrt(n))
            self.assertNotIn('range_signals', chart)

    def test_unbiased_sample_variance_not_population_or_pooled(self):
        rows = [[9, 10, 11], [8, 10, 12], [7, 10, 13]]
        report = s(rows)
        self.assertEqual(report['std_mm'], [['1', '1'], ['2', '2'], ['3', '3']])
        self.assertEqual(report['ranges_mm'], ['2', '4', '6'])
        self.assertEqual(report['chart'], 'Xbar-S')
        self.assertTrue(report['screening']['preliminary'])
        self.assertEqual(report['screening']['mean_std_mm'], ['2', '2'])
        self.assertEqual(report['status'], 'review_only')
        self.assertFalse(report['released'] or report['stability_verified'])
        self.assertEqual(readings(rows)['chart'], 'Xbar-R')

    def test_small_variation_is_a_signal_only_when_lower_bound_positive(self):
        for n in (5, 6, 10):
            r = s([[10]*n], baseline=base(n), limits_mm=[9, 11])
            self.assertEqual(r['screening']['std_signals'], [1] if n >= 6 else [])
            self.assertEqual(r['outside_spec'], [])
            self.assertEqual(r['screening']['mean_signals'], [])

    def test_fixed_summary_rows_use_their_own_spread_and_exclude_new_observations(self):
        history = dict(reference='A', subgroup_size=3, means_mm=[9, 11, 10], std_mm=[.8, 1, 1.2])
        rows = [[9, 10, 11], [12, 13, 14], [7, 10, 13]]
        saved = deepcopy(history)
        report = s(rows, baseline=history)
        self.assertEqual(history, saved)
        self.assertEqual(report['observations'], 9)
        self.assertEqual(report['mean_mm'], '11')
        c = report['screening']
        self.assertEqual(c['historical_groups'], 3)
        self.assertEqual(c['prior_points'], 0)
        self.assertEqual(c['center_mm'], '10')
        self.assertEqual(c['mean_std_mm'], ['1', '1'])
        self.assertEqual(c['mean_signals'], [2])
        self.assertEqual(c['std_signals'], [3])
        self.assertEqual(report['issues'], ['mean_signals', 'std_signals'])
        history['ranges_mm'] = history.pop('std_mm')
        c = readings(rows, baseline=history)['screening']
        self.assertEqual(c['mean_range_mm'], '1')
        self.assertEqual(c['range_signals'], [3])

    def test_sample_rounding_and_negative_dispersion(self):
        rows = [[1, 1, 2], [2, 2, 2]]
        r = s(rows, reported=dict(std_mm=[.58, 0], resolution_mm=.01))
        self.assertEqual(r['reported']['mismatches'], [])
        r = s(rows, reported=dict(std_mm=[.57, -.01], resolution_mm=.01))
        self.assertEqual([q['index'] for q in r['reported']['mismatches']], [1, 2])
        for shown in (1, 2):
            self.assertEqual(s([[0, 1.5, 3]], baseline=base(), reported=dict(
                std_mm=[shown], resolution_mm=1))['reported']['mismatches'], [])

    def test_reversed_labels_retained_and_never_redefine_limits(self):
        for method, key, limit, basis in (
            ('Xbar-S', 'std_mm', 2.568, base()),
            ('Xbar-R', 'range_mm', 2.575, dict(reference='A', subgroup_size=3,
                                              center_mm=10, mean_range_mm=1)),
        ):
            for labels, reason in (([limit, 0], 'reversed_limits'),
                                   ([0, limit], None), ([-1, limit], 'negative_dispersion'),
                                   ([0, limit+.001], 'check_values_or_rounding')):
                report = readings([[9, 10, 11]], chart=method, baseline=basis,
                                  reported_limits={'resolution_mm': .001, key: labels})
                messages = report['reported_limits']['mismatches']
                if reason:
                    self.assertEqual(messages[0]['reason'], reason)
                    self.assertEqual(list(map(float, messages[0]['reported'])), labels)
                    self.assertEqual(report['issues'], ['reported_limits_mismatch'])
                else:
                    self.assertEqual(messages, [])
                    self.assertEqual(report['issues'], [])

    def test_zone_history_exact_and_rounded_factor_sensitivity(self):
        r = s([[10.4, 11.4, 12.4]]*2, baseline=base(tail_mm=[10]), weco=True)
        self.assertEqual(r['screening']['zone_events'][0]['from_history'], 1)
        self.assertEqual(r['issues'], ['zone_events'])
        cases = [([10.9542, 11.9542, 12.9542], 'mean_sensitive'),
                 ([7.4319, 10, 12.5681], 'std_sensitive')]
        for row, key in cases:
            r = s([row], baseline=base())
            self.assertEqual(r['issues'], [key])
            self.assertEqual(r['screening'][key], [1])

    def test_capability_encloses_both_signs_and_requires_sample_checks(self):
        rows = [[9, 10, 11]]*40
        for limits in ([7, 13], [11, 15], [6, 9]):
            r = s(rows, limits_mm=limits, capability=claims())
            c = r['capability']
            c4 = sqrt(3.141592653589793)/2
            self.near(c['cp'], (limits[1]-limits[0])*c4/6)
            self.near(c['cpk'], min(10-limits[0], limits[1]-10)*c4/3)
        r = s(rows, limits_mm=[7, 13], capability=claims(),
              reported_limits=dict(mean_mm=[11.954, 8.046], resolution_mm=.001))
        self.assertIn('reported_limits_mismatch', r['capability']['unmet'])
        self.assertNotIn('cp', r['capability'])
        r = s([[10]*4]*3, limits_mm=[9, 11], capability=claims())
        self.assertEqual(r['issues'], ['zero_mean_std'])
        self.assertNotIn('cpk', r['capability'])
        self.assertNotIn('ucl_mm', r['screening'])

    def test_current_specs_and_mate_check_not_overwritten_by_chart(self):
        spec = dict(method='limits', nominal=40, target_mm=[0, .02],
                    hole=dict(limits_mm=[40, 40.01]), shaft=dict(limits_mm=[39.99, 40]))
        samples = dict(role='shaft', chart='Xbar-S', groups_mm=[[39.992, 39.995, 39.998]]*4,
                       reported_limits=dict(std_mm=[.008, 0], resolution_mm=.001))
        result = fit(dict(spec, samples=samples))
        self.assertEqual(result['status'], 'hold')
        self.assertIn('上下限顺序相反', result['samples']['reason'])
        self.assertFalse(result['samples']['outside_spec'])
        self.assertTrue(result['samples']['observed_fit']['feasible'])
        samples.pop('reported_limits')
        samples['groups_mm'] = [[39.995]*3]*4
        result = fit(dict(spec, samples=samples))
        self.assertIn('平均标准差为零', result['samples']['reason'])
        samples['baseline'] = dict(reference='A', subgroup_size=3, center_mm=39.995, mean_std_mm=.001)
        samples['groups_mm'] = [[39.992, 39.995, 39.998]]
        result = fit(dict(spec, samples=samples))
        self.assertIn('标准差越界', result['samples']['reason'])

    def test_wrong_chart_and_historical_columns_rejected(self):
        raw = dict(method='samples', groups_mm=[[9, 10, 11]]*3, chart='Xbar-S')
        old = dict(reference='A', subgroup_size=3)
        for params in (
            dict(chart='I-MR'), dict(chart='XBar'), dict(baseline=base(4)),
            dict(baseline=dict(old, means_mm=[10], std_mm=[1])),
            dict(baseline=dict(old, means_mm=[10, 10], std_mm=[1])),
            dict(baseline=dict(old, means_mm=[10, 10], std_mm=[2, -.5])),
            dict(baseline=dict(old, means_mm=[10, 10], std_mm=[0, 0])),
            dict(baseline=dict(old, center_mm=10, mean_range_mm=1)),
            dict(baseline=dict(base(), means_mm=[10, 10], std_mm=[1, 1])),
            dict(reported_limits=dict(range_mm=[0, 1], resolution_mm=1)),
            dict(reported_limits=dict(std_mm=[1], resolution_mm=1)),
            dict(reported_limits=dict(std_mm=[0, 1], resolution_mm=0)),
            dict(reported_limits=dict(mean_mm=[False, 1], resolution_mm=1)),
            dict(baseline=base(), capability=claims(), limits_mm=[9, 11]),
        ):
            with self.subTest(params=params), self.assertRaises(ValueError):
                fit(dict(raw, **params))
        with self.assertRaises(ValueError):
            fit(dict(method='samples', chart='Xbar-S', individuals_mm=[1, 2, 3]))
