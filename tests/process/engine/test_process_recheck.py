"""An indirect gauge outside a conservative process window may still be in drawing limits."""
from itertools import product
from unittest import TestCase

from process_chain import bounds, chain, number
from process_recheck import recheck


def check(value, length=None):
    readings = {'gage': [value, value]}
    if length is not None:
        readings['overall'] = length
    return dict(terms=[['overall', 1], ['gage', -1]], target=[4.9, 5.1],
                ranges={'overall': [24.95, 25.05]}, readings=readings, indirect='gage')


class Indirect(TestCase):
    def test_hold_and_remeasure_before_scrapping_a_good_part(self):
        initial = recheck(check(20.12))
        self.assertEqual(initial['status'], 'hold')
        self.assertEqual(initial['finding'], 'remeasure')
        self.assertEqual(initial['closed'], ['4.83', '4.93'])
        self.assertEqual(initial['batch'], dict(guaranteed=['19.95', '20.05'],
                                               possible=['19.85', '20.15']))
        limits = initial['further_checks']['overall']
        self.assertEqual(limits['guaranteed'], ['25.02', '25.05'])
        for pair, finding in [([25.02, 25.03], 'within_target'),
                              ([25, 25.01], 'outside_target'),
                              ([25.01, 25.02], 'remeasure')]:
            actual = recheck(check(20.12, pair))
            self.assertFalse(actual['released'])
            self.assertEqual(actual['finding'], finding)
            self.assertEqual(actual['batch'], initial['batch'])
            self.assertEqual(actual['status'] == 'hold', finding != 'within_target')

    def test_intact_and_equal_extremes_inclusive(self):
        for x in (19.95, 20.05):
            self.assertEqual(recheck(check(x))['finding'], 'within_target')
        for x, y in [(19.85, '24.95'), (20.15, '25.05')]:
            trial = recheck(check(x))
            self.assertEqual(trial['finding'], 'remeasure')
            self.assertEqual(trial['further_checks']['overall']['possible'], [y, y])
        for x in ('19.84999999999', '20.15000000001'):
            self.assertEqual(recheck(check(x))['finding'], 'outside_target')

    def test_conflicting_reading_is_not_truncated_to_design_range(self):
        trial = recheck(check(20.1, [25.049, 25.08]))
        self.assertEqual(trial['closed'], ['4.949', '4.98'])
        self.assertEqual(trial['conflicts'], ['overall'])
        self.assertEqual(trial['status'], 'hold')
        self.assertFalse(trial['released'])

    def test_empty_batch_window_can_still_allow_direct_remeasurement(self):
        item = check(20)
        item['target'] = [4.99, 5.01]
        start = recheck(item)
        self.assertIsNone(start['batch']['guaranteed'])
        self.assertEqual(start['batch']['possible'], ['19.94', '20.06'])
        item['readings']['overall'] = [25, 25]
        exact = recheck(item)
        self.assertEqual(exact['finding'], 'within_target')
        self.assertEqual(exact['batch'], start['batch'])

    def test_shared_link_cancels_and_fractional_sensitivity_is_preserved(self):
        item = dict(terms=[['x', 1], ['D', -.5], ['base', 1], ['base', -1]],
                    target=[10, 10.2], ranges={'base': [-10, 10], 'x': [15, 15.1]},
                    readings={'D': [10.01, 10.02]}, indirect='D')
        trial = recheck(item)
        self.assertEqual(trial['coefficients']['base'], '0')
        self.assertNotIn('base', trial['assumed'])
        self.assertNotIn('base', trial['further_checks'])
        self.assertEqual(trial['further_checks']['x']['guaranteed'], ['15.01', '15.1'])
        self.assertEqual(trial['further_checks']['x']['possible'], ['15.005', '15.1'])
        self.assertIsNone(trial['further_checks']['D']['guaranteed'])
        self.assertEqual(trial['further_checks']['D']['possible'], ['10.01', '10.02'])

    def test_inverted_and_amplified_readings_against_forward_extremes(self):
        for k, m in product((-3, -1, -.5, .5, 1, 3), (-2, 1, 2)):
            data = dict(terms=[['x', k], ['v', m]], ranges={'v': [-1, 1]}, target=[-4, 5])
            sample = recheck(dict(data, readings={'x': [0, 0]}, indirect='x'))
            self.assertEqual(sample['batch']['guaranteed'], chain(dict(data, solve='x'))['permitted'])
            for x in range(-16, 17):
                endpoints = [number(k)*x+number(m)*y for y in (-1, 1)]
                expect = ('within_target' if -4 <= min(endpoints) and max(endpoints) <= 5 else
                          'outside_target' if min(endpoints) > 5 or max(endpoints) < -4 else 'remeasure')
                result = recheck(dict(data, readings={'x': [x, x]}, indirect='x'))
                self.assertEqual(result['finding'], expect)
                self.assertEqual(bounds(result['closed']), (min(endpoints), max(endpoints)))

    def test_missing_extra_cancelled_or_nonfinite_input(self):
        for bad in [dict(indirect='missing'), dict(readings={}), dict(readings={'unrelated': [1, 1]}),
                    dict(readings={'gage': [1, 1], 'extra': [1, 2]}), dict(readings={'gage': [1, 0]}),
                    dict(ranges={}), dict(ranges={'overall': [1, 2], 'gage': [1, 2]}),
                    dict(terms=[['gage', 1], ['gage', -1], ['overall', 1]]),
                    dict(readings={'gage': [0, 'NaN']}), dict(statistics={}), dict(increment=.1)]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                recheck(dict(check(20), **bad))
