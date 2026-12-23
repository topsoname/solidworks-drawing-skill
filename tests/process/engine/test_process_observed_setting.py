"""Distinguish one fixed setting, a guaranteed readjustment and this part."""
from copy import deepcopy
from fractions import Fraction as F
from unittest import TestCase

from process_recheck import recheck


def trial(step=.05):
    setting = dict(name='cut', limits=[0, 2], error=[-.01, .01])
    if step is not None:
        setting['increment'] = step
    return dict(method='observed_setting', basis='sleeve limits', setting=setting,
                ranges=dict(start=[40.5, 41.5]),
                checks=dict(length=dict(terms=[['start', 1], ['cut', -1]],
                                        minimum=39.94, maximum=40.06)),
                observation=dict(basis='instrument record', errors=dict(start=[-.02, .02]),
                                 values=dict(start=41.12)))


def paired():
    return dict(method='observed_setting', basis='two shoulders',
                setting=dict(name='s', limits=[0, 10], error=[0, 0]),
                ranges=dict(x=[1, 5], y=[1, 3]),
                checks=dict(a=dict(terms=[['s', 1], ['x', -1], ['y', -1]], minimum=0),
                            b=dict(terms=[['x', 1], ['y', 1], ['s', -1]], minimum=-1)),
                observation=dict(basis='gauges', errors=dict(x=[0, .3], y=[-.4, .3])))


class TestObservedSetting(TestCase):
    def test_one_reading_reused_for_all_constraints(self):
        q = paired()
        saved = deepcopy(q)
        r = recheck(q)
        self.assertEqual(q, saved)
        self.assertFalse(r['fixed']['feasible'])
        self.assertEqual(r['critical']['lower_check'], 'a')
        self.assertEqual(r['critical']['upper_check'], 'b')
        self.assertEqual(r['critical']['width'], '0')
        self.assertTrue(r['guaranteed'])
        self.assertEqual(r['status'], 'review_only')
        self.assertFalse(r['applied'] or r['approved'] or r['released'])
        self.assertNotIn('current', r)

    def test_do_not_average_uncertainty_or_clip_unobserved_dimensions(self):
        q = paired()
        del q['observation']['errors']['y']
        r = recheck(q)
        self.assertEqual(r['reason'], 'no_common_setting')
        self.assertEqual(r['critical']['width'], '-1.3')
        self.assertIsNone(r['fixed']['common'])
        q = paired()
        q['observation']['errors']['x'] = [0, .301]
        self.assertEqual(recheck(q)['critical']['width'], '-0.001')

    def test_grid_touch_versus_close_miss(self):
        r = recheck(trial(.06))
        self.assertEqual(r['critical']['width'], '0.06')
        self.assertTrue(r['guaranteed'])
        self.assertEqual(r['current']['usable'], ['1.14', '1.14'])
        q = trial('0.060000000000000001')
        r = recheck(q)
        self.assertFalse(r['guaranteed'])
        self.assertEqual(r['reason'], 'between_grid_points')
        a, b = map(F, r['grid_conflict']['bracketing_grid'])
        self.assertLess(a, F(r['grid_conflict']['lower']))
        self.assertLess(F(r['grid_conflict']['upper']), b)

    def test_an_individual_success_does_not_clear_the_route(self):
        r = recheck(trial(.1))
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['current']['usable'], ['1.1', '1.1'])
        proof = r['grid_conflict']
        self.assertEqual(proof['readings'], {'start': '40.55'})
        self.assertEqual(proof['bracketing_grid'], ['0.5', '0.6'])
        self.assertEqual((proof['lower'], proof['upper']), ('0.52', '0.58'))

    def test_biased_gauge_and_independent_motion_error(self):
        q = trial(None)
        q['observation'].update(errors=dict(start=[.03, .05]), values=dict(start=40.54))
        q['setting']['error'] = [-.02, .01]
        r = recheck(q)
        self.assertEqual(r['current']['conditional_ranges']['start'], ['40.5', '40.51'])
        self.assertEqual(r['current']['usable'], ['0.47', '0.55'])
        self.assertEqual(r['critical']['width'], '0.07')
        q['observation']['values']['start'] = 40.52
        held = recheck(q)
        self.assertTrue(held['guaranteed'])
        self.assertEqual(held['current']['reason'], 'inconsistent_readings')
        self.assertEqual(held['status'], 'hold')

    def test_error_width_exceeding_incoming_range(self):
        q = trial(.01)
        q['observation']['errors']['start'] = [-.2, 1]
        r = recheck(q)
        self.assertFalse(r['guaranteed'])
        self.assertEqual(r['critical']['width'], '-0.9')
        self.assertEqual(r['current']['reason'], 'single_constraint')

    def test_limit_can_control_a_one_sided_bound(self):
        q = trial(None)
        del q['checks']['length']['minimum']
        q['setting']['limits'][1] = 1.4
        r = recheck(q)
        self.assertEqual(r['critical']['width'], '-0.05')
        self.assertIsNone(r['critical']['upper_check'])
        self.assertEqual(r['critical']['lower_check'], 'length')
        q['setting']['limits'][1] = 1.45
        self.assertTrue(recheck(q)['guaranteed'])

    def test_grid_origin_nonzero_and_no_grid_in_machine_travel(self):
        q = trial(.1)
        q['ranges'] = dict(start=[40.54, 40.55])
        q['observation']['values']['start'] = 40.55
        q['setting'].update(limits=[.54, .56], zero=.05)
        self.assertTrue(recheck(q)['guaranteed'])
        q['setting']['zero'] = -.03
        self.assertEqual(recheck(q)['reason'], 'between_grid_points')

    def test_both_ends_may_be_good_with_an_interior_gap(self):
        q = trial(.1)
        q['setting']['error'] = [0, 0]
        q['ranges']['start'] = [40.5, 40.6]
        q['observation']['errors']['start'] = [0, 0]
        q['checks']['length'].update(minimum=39.99, maximum=40.01)
        for value in (40.5, 40.6):
            q['observation']['values']['start'] = value
            r = recheck(q)
            self.assertEqual(r['current']['status'], 'review_only')
            self.assertFalse(r['guaranteed'])
            y = F(r['grid_conflict']['readings']['start'])
            self.assertTrue(F('40.51') < y < F('40.59'))

    def test_mixed_slopes_are_not_independent_settings(self):
        q = paired()
        q['observation']['errors'] = dict(x=[0, 0], y=[0, 0])
        q['setting'].update(limits=[-10, 20], increment=1, zero=-.1)
        q['checks']['b'].update(terms=[['x', 2], ['y', .5], ['s', -1]], minimum=-.5)
        r = recheck(q)
        self.assertEqual(r['critical']['width'], '0')
        self.assertEqual(r['reason'], 'between_grid_points')
        q['checks']['b']['minimum'] = -.49
        self.assertEqual(recheck(q)['reason'], 'no_common_setting')

    def test_shared_terms_and_a_fixed_violation(self):
        q = trial()
        q['checks']['length']['terms'] += [['cut', 2], ['cut', -2]]
        q['checks']['fixed'] = dict(terms=[['start', 1], ['cut', 1], ['cut', -1]], maximum=41.3)
        r = recheck(q)
        self.assertFalse(r['guaranteed'])
        self.assertEqual(r['reason'], 'independent_failure')
        self.assertEqual(r['impossible'], ['fixed'])
        self.assertTrue(r['current']['feasible'])

    def test_errors_and_readings_must_refer_to_the_same_input(self):
        for errors in ({}, dict(start=[.02, -.02]), dict(unverified=[0, 0]), dict(cut=[0, 0])):
            q = trial()
            q['observation'].update(errors=errors)
            with self.assertRaises(ValueError):
                recheck(q)
        for values in ({}, None, dict(start=False), dict(start=41, other=42)):
            q = trial()
            q['observation']['values'] = values
            with self.assertRaises(ValueError):
                recheck(q)
        q = trial()
        q['setting']['value'] = 1.1
        with self.assertRaises(ValueError):
            recheck(q)
