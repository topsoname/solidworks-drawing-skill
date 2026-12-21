"""Initial chart signals, individual specifications and source consistency."""
from copy import deepcopy
from fractions import Fraction
from unittest import TestCase

from process_fitting import fit
from process_route import review
from process_sequence import sequence
from .test_process_coating import model, steps


def readings(rows, **params):
    return fit(dict(method='samples', groups_mm=rows, **params))


def claims(**changes):
    return dict(dict(stable=True, normal=True, independent_samples=True, sufficient_data=True), **changes)


class SampleTests(TestCase):
    def test_in_control_means_can_hide_individuals_beyond_both_limits(self):
        rows = [[8, 12, 10], [9, 11, 10], [10, 9, 11], [11, 10, 9]]
        r = readings(rows, limits_mm=[9, 11])
        self.assertEqual(r['status'], 'hold')
        self.assertFalse(r['released'] or r['stability_verified'])
        self.assertEqual(r['issues'], ['outside_spec'])
        self.assertEqual(r['screening']['mean_signals'], [])
        self.assertEqual(r['means_mm'], ['10']*4)
        self.assertEqual(r['ranges_mm'], ['4', '2', '2', '2'])
        self.assertEqual(r['outside_spec'], [
            dict(group=1, member=1, value_mm='8', side='lower', excess_mm='1'),
            dict(group=1, member=2, value_mm='12', side='upper', excess_mm='1')])

    def test_mean_shift_with_every_reading_inside_the_specification(self):
        rows = [[9, 11]]*7 + [[15, 17]]
        r = readings(rows, limits_mm=[9, 17], capability=claims())
        self.assertEqual(r['outside_spec'], [])
        self.assertEqual(r['screening']['mean_signals'], [8])
        self.assertEqual(r['issues'], ['mean_signals'])
        self.assertEqual(r['capability'], dict(status='not_applicable', unmet=['mean_signals']))

    def test_chronological_moving_ranges_use_later_sample_indices(self):
        r = fit(dict(method='samples', individuals_mm=[7, 7, 7, 10, 10, 10, 10, 10]))
        self.assertEqual(r['chart'], 'I-MR')
        self.assertEqual(r['screening']['range_start'], 2)
        self.assertEqual(r['screening']['range_signals'], [4])
        self.assertEqual(r['ranges_mm'], ['0', '0', '3', '0', '0', '0', '0'])
        self.assertIsNone(r['outside_spec'])
        self.assertIsNone(r['specification_mm'])
        self.assertEqual(r['screening']['factors']['d2'], '1.128')
        self.assertNotIn('A2_table', r['screening']['factors'])

    def test_reporting_intervals_do_not_change_underlying_inputs(self):
        data = dict(method='samples', groups_mm=[[4, 5, 5], [5, 5, 6], [3, 5, 5]],
                    reported=dict(means_mm=[4.67, 5.33, 2.33], ranges_mm=[1, 1, 2.01],
                                  resolution_mm=.01))
        saved = deepcopy(data)
        r = fit(data)
        self.assertEqual(saved, data)
        self.assertEqual(r['issues'], ['reported_mismatch'])
        self.assertEqual(r['reported']['mismatches'], [
            dict(index=3, field='means_mm', reported='2.33', computed='13/3'),
            dict(index=3, field='ranges_mm', reported='2.01', computed='2')])
        self.assertEqual(r['screening']['center_mm'], '43/9')
        data['reported'].update(means_mm=[4.67, 5.33, 4.33], ranges_mm=[1, 1, 2])
        self.assertEqual(fit(data)['status'], 'review_only')

    def test_source_precision_ties_and_bad_grid(self):
        report = dict(means_mm=[-.1, 0], resolution_mm=.1)
        d = [[-.1, 0], [-.1, 0]]
        self.assertEqual(readings(d, reported=report)['reported']['mismatches'], [])
        report['means_mm'][0] = -.05
        self.assertIn('reported_mismatch', readings(d, reported=report)['issues'])

    def test_range_factor_source_sensitivity(self):
        for n, r, other in [(3, '2.5745', '2.574'), (5, '2.1145', '2.114')]:
            values = [Fraction(r), 3-Fraction(r), 0]
            rows = [[-float(v/2), float(v/2)] + [0]*(n-2) for v in values]
            report = readings(rows)
            chart = report['screening']
            self.assertEqual(chart['mean_range_mm'], '1')
            self.assertEqual(chart['range_signals'], [])
            self.assertEqual(chart['range_sensitive'], [1])
            self.assertEqual(chart['factors']['D4_MIT'], other)
            self.assertEqual(report['status'], 'hold')

    def test_mean_factor_rounding_close_to_threshold(self):
        r = readings([[0, 0, 1, 1], [1.4576, 1.4576, 2.4576, 2.4576]])
        c = r['screening']
        self.assertEqual(c['mean_signals'], [1, 2])
        self.assertEqual(c['mean_sensitive'], [1, 2])
        self.assertEqual(c['range_signals'], [])
        self.assertEqual(r['status'], 'hold')

    def test_zero_range_is_insufficient_even_if_displays_agree(self):
        r = readings([[4, 4], [5, 5]], limits_mm=[3, 6], capability=claims())
        self.assertEqual(r['issues'], ['zero_mean_range'])
        self.assertNotIn('lcl_mm', r['screening'])
        self.assertIn('positive_variance', r['capability']['unmet'])
        self.assertNotIn('cpk', r['capability'])

    def test_capability_is_conditional_and_based_on_individual_variation(self):
        rows = [[9.436, 10.564]]*30
        base = dict(limits_mm=[7, 13])
        self.assertNotIn('capability', readings(rows, **base))
        for key in claims():
            c = readings(rows, **base, capability=claims(**{key: False}))['capability']
            self.assertEqual(c['unmet'], [key])
        r = readings(rows, **base, capability=claims())
        self.assertEqual(r['screening']['sigma_mm'], '1')
        self.assertEqual(r['observations'], 60)
        self.assertEqual(r['capability']['cpk'], ['1', '1'])
        self.assertEqual(r['capability']['status'], 'estimate_only')
        self.assertFalse(r['stability_verified'])

    def test_nonzero_lower_range_boundary_for_larger_groups(self):
        for n in range(2, 11):
            r = readings([[2]*n]+[[1, 3]+[2]*(n-2)]*8)
            self.assertEqual(r['screening']['range_signals'], [] if n <= 6 else [1])

    def test_caller_must_supply_ordered_compatible_arrays_and_assumptions(self):
        good = dict(method='samples', individuals_mm=[0, 1, 2])
        for d in [dict(groups_mm=[[1, 2]]*2), dict(individuals_mm=[1]),
                  dict(individuals_mm=[1, True]), dict(reported={}),
                  dict(reported=dict(resolution_mm=1, ranges_mm=[1, 1, 1])),
                  dict(reported=dict(resolution_mm=0, means_mm=[0, 1, 2])),
                  dict(capability=claims()), dict(limits_mm=[0, 5], capability=claims(normal=1)),
                  dict(limits_mm=[0, 5], capability=claims(sufficient_data='true'))]:
            with self.assertRaises(ValueError):
                fit(dict(good, **d))
        for rows in [[], [[]]*2, [[1, 2], [1]], [[1]*11]*3, [[1]]*3, [1, [1, 2]]]:
            with self.assertRaises(ValueError):
                readings(rows)

    def test_actual_readings_against_the_complete_mate_band(self):
        data = dict(method='limits', nominal=40, target_mm=[0, .02],
                    hole=dict(limits_mm=[40, 40.01]), shaft=dict(limits_mm=[39.99, 40]))
        for role, values, expected in [('hole', [40.002, 40.008, 40.006], ['2', '18']),
                                       ('shaft', [39.993, 39.995, 39.997], ['3', '17'])]:
            samples = dict(role=role, individuals_mm=values)
            out = fit(dict(data, samples=samples))
            self.assertEqual(out['gap_um'], ['0', '20'])
            self.assertEqual(out['samples']['observed_fit']['gap_um'], expected)
            self.assertFalse(out['samples']['mate_measured'])
            self.assertEqual(out['status'], 'review_only')
        samples = dict(role='shaft', individuals_mm=[39.998, 40, '40.000000000000000001'])
        out = fit(dict(data, samples=samples))
        self.assertEqual(out['status'], 'hold')
        self.assertTrue(out['calculated_fit_feasible'])
        self.assertFalse(out['feasible'])
        self.assertEqual(out['samples']['issues'], ['outside_spec', 'observed_fit'])
        self.assertIn('第3组第1件', out['reason'])
        for invalid in [dict(role='both'), {}, dict(role='hole', individuals_mm=[0, 2])]:
            with self.assertRaises(ValueError):
                fit(dict(data, samples=invalid))

    def test_sequence_preserves_model_work_and_sample_results_separately(self):
        data = steps()
        scans = [model(), model(65.1), model(65.025), model(65.025, 37.9), model(65.025, 37.975)]
        spec = dict(feature='h', nominal=38, shaft=dict(deviations_um=[-50, -40]),
                    target_mm=[.01, .03], samples=dict(role='hole', groups_mm=[
                        [37.972, 37.978], [37.974, 37.976], [37.974, 37.976]]))
        data['operations'][-1]['diameter_fits'] = dict(bore=spec)
        result = sequence(data, scans, same_frame=True)
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        out = result['operations'][-1]['diameter_fits']['bore']
        self.assertEqual(out['result']['gap_um'], ['10', '30'])
        self.assertEqual(out['model_fit']['gap_um'], ['15', '25'])
        self.assertEqual(out['samples']['observed_fit']['gap_um'], ['12', '28'])
        spec['samples']['role'] = 'shaft'
        self.assertIn('role', review(data)['reason'])
        spec['samples']['role'] = 'hole'
        spec['samples']['groups_mm'][0][1] = 37.981
        failed = sequence(data, scans, same_frame=True)
        self.assertEqual(failed['failed'], 'finish_id')
        self.assertEqual(len(failed['operations']), 3)
        self.assertIn('第1组第2件', failed['reason'])

    def test_current_signal_is_not_absorbed_into_a_fixed_baseline(self):
        baseline = dict(reference='pilot', subgroup_size=2, center_mm=10, mean_range_mm=1.128)
        rows = [[16, 17], [15.8, 17.1]]
        self.assertEqual(readings(rows)['issues'], [])
        result = readings(rows, baseline=baseline)
        self.assertEqual(result['screening']['center_mm'], '10')
        self.assertEqual(result['mean_mm'], '16.475')
        self.assertFalse(result['screening']['preliminary'])
        self.assertEqual(result['screening']['mean_signals'], [1, 2])

    def test_weco_rules_need_complete_windows_and_are_opt_in(self):
        rows = [[7.8, 8.8], [7.9, 8.9]]
        baseline = dict(reference='set A', subgroup_size=2, center_mm=10, mean_range_mm=1.128)
        q = readings(rows, baseline=baseline, weco=True)
        self.assertEqual(q['screening']['zone_events'], [])
        baseline['tail_mm'] = [10]
        self.assertEqual(readings(rows, baseline=baseline)['status'], 'review_only')
        r = readings(rows, baseline=baseline, weco=True)
        self.assertEqual(r['issues'], ['zone_events'])
        self.assertEqual(r['screening']['zone_events'], [
            dict(side='lower', end=2, window=3, hits=2, required=2, sigma_multiple=2, from_history=1)])

    def test_fixed_moving_range_carries_last_individual_and_excludes_old_windows(self):
        data = dict(method='samples', weco=True, individuals_mm=[12],
                    baseline=dict(reference='pilot', subgroup_size=1, center_mm=10,
                                  mean_range_mm=1.128, tail_mm=[14]*6+[7]))
        result = fit(data)
        self.assertEqual(result['ranges_mm'], ['5'])
        self.assertEqual(result['screening']['range_start'], 1)
        self.assertEqual(result['screening']['range_signals'], [1])
        self.assertTrue(all(x['end'] == 1 for x in result['screening']['zone_events']))
        self.assertNotIn(3, [x['window'] for x in result['screening']['zone_events']])
        del data['baseline']['tail_mm']
        self.assertEqual(fit(data)['ranges_mm'], [])

    def test_exact_zone_boundaries_and_opposite_sides_do_not_count(self):
        d = dict(method='samples', weco=True, baseline=dict(reference='act', subgroup_size=1,
                 center_mm=0, mean_range_mm=1.128))
        for values in [[3, 2, 2], [1, 1, 1, 1, 1], [0]+[.2]*7, [2.5, -2.5, 0]]:
            c = fit(dict(d, individuals_mm=values))['screening']
            self.assertEqual(c['zone_events'], [])
            self.assertEqual(c['mean_signals'], [])
        for values, window in [([1.01, 1.1, 0, 1.1, 1.1], 5), ([-.3]*8, 8)]:
            c = fit(dict(d, individuals_mm=values))['screening']
            self.assertEqual(c['zone_events'][0]['window'], window)
            self.assertEqual(c['zone_events'][0]['end'], window)

    def test_wrong_subgroup_or_ambiguous_reference_cannot_be_adopted(self):
        d = dict(reference='pilot', subgroup_size=2, center_mm=10, mean_range_mm=.1)
        for change in [dict(reference=''), dict(subgroup_size=1), dict(subgroup_size=True),
                       dict(mean_range_mm=0), dict(tail_mm=[1]*8)]:
            with self.assertRaises(ValueError):
                readings([[10, 10.1]], baseline=dict(d, **change))
        with self.assertRaises(ValueError):
            readings([[10, 10.1]], baseline=d, weco=1)
        with self.assertRaises(ValueError):
            readings([[10, 10.1]], baseline=d, capability=claims(), limits_mm=[9, 11])
