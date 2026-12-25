"""Checks for simultaneous radial form cuts on ideal straight stock."""
from copy import deepcopy
from unittest import TestCase

from process_allowance import allowance


def plan(**options):
    data = dict(kind='plunge', units='mm', surface='outer', blank_diameter_mm=[24, 24.04],
                zero='touch', travel_mm=[0, 5], stroke_error_mm=[-.01, .01], step_mm=.01,
                lands=[
                    dict(name='A', profile_mm=[0, 0], finish_diameter_mm=[19.10, 19.14],
                         max_offset_mm=.01, removal_mm=[2.10, 2.35], stock_mm=[.16, .30]),
                    dict(name='B', profile_mm=[.30, .32], finish_diameter_mm=[19.80, 19.84],
                         max_offset_mm=.01, removal_mm=[1.80, 1.94], stock_mm=[.15, .28])])
    data.update(options)
    return data


class Plunge(TestCase):
    def test_different_lands_limit_the_two_ends(self):
        p = plan()
        snapshot = deepcopy(p)
        r = allowance(p)
        self.assertEqual(p, snapshot)
        self.assertEqual(r, allowance(p))
        self.assertEqual(r['status'], 'review_only')
        self.assertFalse(r['approved'] or r['released'] or r['trial']['applied'])
        self.assertEqual(r['continuous_mm'], ['2.19', '2.21'])
        self.assertEqual(r['on_grid_mm'], r['continuous_mm'])
        limiting = [(x['land'], x['kind']) for x in r['constraints']
                    if x['limits_lower'] or x['limits_upper']]
        self.assertEqual(limiting, [('A', 'stock'), ('B', 'stock')])
        self.assertEqual(r['trial']['stroke_mm'], '2.2')
        a, b = r['trial']['lands']
        self.assertEqual(a['rough_diameter_mm'], ['19.58', '19.66'])
        self.assertEqual(b['rough_diameter_mm'], ['20.18', '20.3'])
        self.assertEqual(a['stock_mm'], ['0.21', '0.29'])
        self.assertEqual(b['stock_mm'], ['0.16', '0.26'])
        for x in (2.19, 2.21):
            self.assertTrue(allowance(plan(stroke_mm=x))['trial']['within'])

    def test_check_requested_stroke_even_when_other_settings_work(self):
        r = allowance(plan(stroke_mm=2.22))
        self.assertEqual(r['status'], 'hold')
        self.assertTrue(r['feasible'])
        self.assertEqual(r['reason'], 'requested_stroke_outside')
        self.assertEqual(r['trial']['basis'], 'requested')
        self.assertEqual(r['trial']['lands'][1]['stock_mm'], ['0.14', '0.24'])
        self.assertFalse(r['trial']['lands'][1]['stock_ok'])
        self.assertTrue(r['trial']['lands'][0]['stock_ok'])

    def test_touch_off_cancels_only_the_common_incoming_radius(self):
        follow = allowance(plan(stroke_mm=2.2))['trial']['lands'][1]
        fixed = allowance(plan(stroke_mm=2.2, zero={'radius_mm': [12, 12.02]}))['trial']['lands'][1]
        self.assertEqual(follow['removal_mm'], ['1.87', '1.91'])
        self.assertEqual(fixed['removal_mm'], ['1.85', '1.93'])
        self.assertEqual(fixed['stock_mm'], follow['stock_mm'])
        self.assertEqual(fixed['rough_diameter_mm'], follow['rough_diameter_mm'])

    def test_internal_tool_and_reversed_profile(self):
        p = plan(surface='inner', blank_diameter_mm=[23.96, 24])
        p['lands'][0].update(finish_diameter_mm=[28.86, 28.90])
        p['lands'][1].update(finish_diameter_mm=[28.16, 28.20], profile_mm=[-.32, -.30])
        r = allowance(p)
        self.assertEqual(r['on_grid_mm'], ['2.19', '2.21'])
        a, b = r['trial']['lands']
        self.assertEqual(a['rough_diameter_mm'], ['28.34', '28.42'])
        self.assertEqual(b['rough_diameter_mm'], ['27.7', '27.82'])
        self.assertEqual(b['stock_mm'], ['0.16', '0.26'])
        self.assertEqual(b['removal_mm'], ['1.87', '1.91'])

    def test_individually_feasible_lands_can_conflict(self):
        p = plan()
        p['lands'][1]['stock_mm'] = [.18, .28]
        for row in p['lands']:
            self.assertTrue(allowance(plan(lands=[row]))['feasible'])
        r = allowance(p)
        self.assertEqual(r['reason'], 'no_common_stroke')
        self.assertNotIn('trial', r)
        self.assertNotIn('continuous_mm', r)
        self.assertNotIn('on_grid_mm', r)

    def test_inverted_budget_must_not_be_sorted(self):
        p = plan(stroke_mm=2.2)
        p['lands'][0]['removal_mm'] = [2.2, 2.21]
        r = allowance(p)
        self.assertEqual(r['reason'], 'no_common_stroke')
        self.assertEqual(r['constraints'][1]['at_least_mm'], '2.21')
        self.assertEqual(r['constraints'][1]['at_most_mm'], '2.2')
        self.assertFalse(r['trial']['within'])

    def test_grid_and_actual_travel_are_distinct(self):
        r = allowance(plan(step_mm=.03, stroke_mm=2.2))
        self.assertEqual(r['on_grid_mm'], ['2.19', '2.19'])
        self.assertFalse(r['trial']['on_grid'])
        self.assertEqual(r['status'], 'hold')
        r = allowance(plan(step_mm=.04, travel_mm=[2.18, 2.205]))
        self.assertEqual(r['reason'], 'no_grid_point')
        self.assertEqual(r['continuous_mm'], ['2.19', '2.195'])
        r = allowance(plan(travel_mm=[2.18, 2.205], stroke_mm=2.2))
        self.assertFalse(r['trial']['travel_ok'])
        self.assertEqual(r['trial']['actual_mm'], ['2.19', '2.21'])
        self.assertEqual(r['status'], 'hold')

    def test_bias_changes_stroke_in_opposite_direction(self):
        r = allowance(plan(stroke_error_mm=[.02, .04]))
        self.assertEqual(r['on_grid_mm'], ['2.16', '2.18'])
        self.assertEqual(r['trial']['actual_mm'], ['2.19', '2.21'])

    def test_no_false_diameter_on_air_cut_or_axis_crossing(self):
        for stroke in (0, 13):
            r = allowance(plan(stroke_mm=stroke))
            self.assertEqual(r['status'], 'hold')
            for row in r['trial']['lands']:
                self.assertFalse(row['positive_radius_and_cut'])
                self.assertNotIn('rough_diameter_mm', row)

    def test_one_exact_point_and_decimal_grid(self):
        p = plan(step_mm='.005', stroke_mm='2.195', stroke_error_mm=[0, 0])
        p['lands'][0]['removal_mm'] = [2.195, 2.195]
        r = allowance(p)
        self.assertEqual(r['on_grid_mm'], ['2.195', '2.195'])
        self.assertTrue(r['trial']['within'])
        p.update(step_mm=.01)
        r = allowance(p)
        self.assertEqual(r['reason'], 'no_grid_point')
        self.assertEqual(r['status'], 'hold')

    def test_requires_explicit_physical_inputs(self):
        for bad in (dict(step_mm=False), dict(stroke_mm=-1), dict(stroke_error_mm=[0, 'inf']),
                    dict(surface='both'), dict(blank_diameter_mm=[0, 9]), dict(travel_mm=[-1, 2]),
                    dict(lands=[]), dict(zero='mixed'), dict(zero={'diameter_mm': [1, 2]}),
                    dict(units='in'), dict(lands=plan()['lands']*2), dict(depth_mm=3)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                allowance(plan(**bad))
        for bad in (dict(name=''), dict(profile_mm=[-12, 0]), dict(removal_mm=[0, 1]),
                    dict(finish_diameter_mm=[16, 9]), dict(stock_mm=[-1, 1]),
                    dict(max_offset_mm=-.02), dict(radius_mm=[2, 3])):
            p = plan()
            p['lands'][0].update(bad)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                allowance(p)
        with self.assertRaises(ValueError):
            allowance(plan(), {})
