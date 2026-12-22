import unittest
from copy import deepcopy

from process_allowance import allowance


def sample(**changes):
    plan = dict(kind='finish_window', units='mm', surface='outer', piece='A',
                measurement_basis='A 全周记录', adjustment_basis='工艺卡逐件调整',
                span_mm=[-10, 15], final_diameter_mm=[14, 14.020],
                diameter_error_mm=[-.001, .002], diameter_step_mm=.002, max_offset_mm=.001,
                sections=[dict(name='L', span_mm=[-10, 0], radius_bounds_mm=[7.018, 7.022],
                               stock_mm=[.010, .020]),
                          dict(name='R', span_mm=[0, 15], radius_bounds_mm=[7.017, 7.021],
                               stock_mm=[.010, .020])])
    plan.update(changes)
    return plan


class FinishWindowTest(unittest.TestCase):
    def test_common_diameter_across_measured_sections(self):
        plan = sample()
        original = deepcopy(plan)
        row = allowance(plan)
        self.assertEqual(original, plan)
        self.assertEqual(row['status'], 'review_only')
        self.assertTrue(row['feasible'])
        self.assertFalse(row['independent_fits'])
        for key in ('approved', 'applied', 'released'):
            self.assertFalse(row[key])
        for key in ('piece', 'measurement_basis', 'adjustment_basis'):
            self.assertEqual(row[key], plan[key])
        self.assertEqual(row['lower_governing'], [dict(source='section', name='L')])
        self.assertEqual(row['upper_governing'], [dict(source='section', name='R')])
        self.assertEqual(row['setting_interval_mm'], ['14.007', '14.01'])
        self.assertEqual(row['settings_mm'], ['14.008', '14.01'])
        self.assertEqual(row['actual_diameter_mm'], ['14.007', '14.012'])
        left, right = row['sections']
        self.assertEqual(left['independent_stock_mm'], ['0.007', '0.023'])
        self.assertEqual(right['independent_stock_mm'], ['0.006', '0.022'])
        self.assertEqual(left['stock_mm'], ['0.011', '0.0195'])
        self.assertEqual(right['stock_mm'], ['0.01', '0.0185'])

    def test_bore_reverses_radii_but_not_offset_cost(self):
        plan = sample(surface='inner', final_diameter_mm=[14.02, 14.04],
                      diameter_error_mm=[-.002, .001])
        plan['sections'][0]['radius_bounds_mm'] = [6.998, 7.002]
        plan['sections'][1]['radius_bounds_mm'] = [6.999, 7.003]
        row = allowance(plan)
        self.assertEqual(row['settings_mm'], ['14.03', '14.032'])
        self.assertEqual(row['lower_governing'][0]['name'], 'R')
        self.assertEqual(row['upper_governing'][0]['name'], 'L')
        original = allowance(sample())
        for left, right in zip(original['sections'], row['sections']):
            for key in ('stock_mm', 'independent_stock_mm'):
                self.assertEqual(left[key], right[key])

    def test_each_possible_but_no_shared_setting(self):
        plan = sample(diameter_error_mm=[0, 0], diameter_step_mm=.001)
        plan['sections'][1]['radius_bounds_mm'] = [7.023, 7.027]
        for part in plan['sections']:
            self.assertTrue(allowance(dict(plan, sections=[part], span_mm=part['span_mm']))['feasible'])
        row = allowance(plan)
        self.assertEqual(row['status'], 'hold')
        self.assertFalse(row['feasible'])
        self.assertEqual(row['issues'], [dict(kind='no_common_diameter', shortfall_mm='0.002')])
        self.assertNotIn('settings_mm', row)

    def test_offset_can_exhaust_a_single_sections_allowance(self):
        row = allowance(sample(max_offset_mm=.0031))
        self.assertEqual(row['issues'][0]['kind'], 'no_common_diameter')
        left = row['sections'][0]
        self.assertEqual(left['lower_diameter_mm'], '14.0102')
        self.assertEqual(left['upper_diameter_mm'], '14.0098')

    def test_final_limits_and_sections_can_tie(self):
        row = allowance(sample(final_diameter_mm=[14.006, 14.012]))
        self.assertTrue(row['independent_fits'])
        self.assertEqual(row['lower_governing'][0], dict(source='final'))
        self.assertEqual(row['upper_governing'][0], dict(source='final'))
        self.assertEqual(len(row['lower_governing']), 2)
        self.assertEqual(len(row['upper_governing']), 2)

    def test_signed_error_may_be_biased(self):
        row = allowance(sample(diameter_error_mm=[.002, .008], chosen_diameter_mm=14.004))
        self.assertEqual(row['settings_mm'], ['14.004']*2)
        self.assertEqual(row['actual_diameter_mm'], ['14.006', '14.012'])
        self.assertTrue(row['chosen_fits'])
        self.assertEqual(row['sections'][1]['chosen_stock_mm'], ['0.01', '0.019'])

    def test_error_budget_exceeded_before_rounding(self):
        row = allowance(sample(diameter_error_mm=[-.003, '.003000000000000001']))
        self.assertFalse(row['feasible'])
        self.assertEqual(row['issues'], [dict(kind='error_budget', shortfall_mm='0.000000000000000001')])

    def test_no_reachable_positive_grid_point(self):
        for step, error in ((.004, [-.003, .003]), (.002, [15, 15])):
            row = allowance(sample(diameter_step_mm=step, diameter_error_mm=error))
            self.assertFalse(row['feasible'])
            self.assertEqual(row['issues'][0]['kind'], 'grid_miss')
            self.assertNotIn('settings_mm', row)

    def test_invalid_chosen_does_not_clear_hold_or_hide_alternatives(self):
        row = allowance(sample(chosen_diameter_mm=14.009))
        self.assertEqual(row['status'], 'hold')
        self.assertTrue(row['feasible'])
        self.assertFalse(row['chosen_fits'])
        self.assertEqual(row['issues'], [dict(kind='off_grid')])
        row = allowance(sample(chosen_diameter_mm=14.012))
        self.assertEqual(row['issues'], [dict(kind='chosen_outside')])
        self.assertEqual(row['chosen_actual_mm'], ['14.011', '14.014'])
        self.assertEqual(row['sections'][1]['chosen_stock_mm'][0], '0.009')

    def test_no_setting_for_chosen_when_whole_window_is_empty(self):
        row = allowance(sample(chosen_diameter_mm=14.010, max_offset_mm=.012))
        self.assertFalse(row['chosen_fits'])
        self.assertFalse(row['feasible'])
        self.assertNotIn('chosen_actual_mm', row)

    def test_reject_gaps_overlaps_and_empty_sections(self):
        for span in ([-1, 15], [1, 15], [0, 14], [0, 16], [0, 0]):
            plan = sample()
            plan['sections'][1]['span_mm'] = span
            with self.subTest(span=span), self.assertRaises(ValueError):
                allowance(plan)

    def test_measurement_and_authorization_evidence_required(self):
        for field in ('piece', 'adjustment_basis', 'measurement_basis'):
            plan = sample()
            del plan[field]
            with self.assertRaises(ValueError):
                allowance(plan)
            with self.assertRaises(ValueError):
                allowance(sample(**{field: ' '}))

    def test_invalid_or_incomplete_limits(self):
        for key, value in (('sections', []), ('surface', 'hole'), ('units', 'in'),
                           ('max_offset_mm', -.001), ('diameter_step_mm', False),
                           ('diameter_error_mm', [.1, 0]), ('chosen_diameter_mm', 0),
                           ('final_diameter_mm', [0, 1]), ('self_approved', True)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                allowance(sample(**{key: value}))
        for key, value in (('name', 'L'), ('stock_mm', [0, .02]), ('radius_bounds_mm', [5, 4]),
                           ('local_diameter_mm', [7, 7])):
            plan = sample()
            plan['sections'][1][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                allowance(plan)
