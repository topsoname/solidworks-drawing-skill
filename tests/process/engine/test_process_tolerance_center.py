"""Tolerance conversion, signed setting error, and reported radial dependencies."""
from copy import deepcopy
from unittest import TestCase

from process_diameter_schedule import diameter_schedule
from process_recheck import recheck


def single(**fields):
    item = dict(role='shaft', nominal_mm=80, deviations_mm=[-.08, 0])
    item.update(fields)
    return dict(method='tolerance_center', basis='工序尺寸记录', items={'A': item})


def setting(value=79.96, **fields):
    return dict(basis='工序计算书', rule='midpoint', value_mm=value, **fields)


def route():
    return dict(kind='diameter_schedule', units='mm', basis='验证', surface='outer', stages=[
        dict(name='stock', deviations_mm=[-.2, .2]),
        dict(name='rough', diameter_allowance_mm=3, max_offset_mm=0, deviations_mm=[-.2, 0],
             setting=setting(80.9)),
        dict(name='finished', nominal_mm=80, max_offset_mm=0, diameter_allowance_mm=1,
             deviations_mm=[-.08, 0], setting=setting())])


class ToleranceCenterTests(TestCase):
    def test_equal_center_and_equal_width_each_insufficient(self):
        for center, radius, reasons in [(79.96, .04, []), (79.96, .02, ['width_change']),
                                        (79.93, .04, ['center_shift']),
                                        (79.6, .4, ['center_shift', 'width_change'])]:
            spec = single(symmetric=dict(center_mm=center, plus_minus_mm=radius))
            copy = deepcopy(spec)
            r = recheck(spec)
            self.assertEqual(copy, spec)
            self.assertEqual(r['items']['A']['issues'], reasons)
            self.assertEqual(r['items']['A']['limits_mm'], ['79.92', '80'])
            self.assertEqual(r['status'], 'hold' if reasons else 'review_only')
            self.assertFalse(r['released'] or r['approved'] or r['applied'])
        self.assertEqual(r['items']['A']['symmetric']['lower_shift_mm'], '-0.72')

    def test_batch_keeps_valid_rows_and_submicron_digits(self):
        data = single(symmetric=dict(center_mm=80, plus_minus_mm=.04))
        data['items']['B'] = dict(role='length', nominal_mm=20, limits_mm=[19.999, 20.002])
        data['items']['C'] = dict(role='hole', nominal_mm=25,
                                  table=dict(reference='GB/T 1800.2-2020', zone='H7'))
        data['items']['D'] = dict(role='shaft', nominal_mm=36,
                                  table=dict(reference='GB/T 1800.2-2020', zone='js7'))
        r = recheck(data)
        self.assertEqual(r['unresolved'], ['A'])
        self.assertEqual(r['items']['B']['midpoint_mm'], '20.0005')
        self.assertEqual(r['items']['B']['half_width_mm'], '0.0015')
        self.assertEqual(r['items']['C']['midpoint_mm'], '25.0105')
        self.assertEqual(r['items']['D']['half_width_mm'], '0.0125')

    def test_unsupported_or_conflicting_table_does_not_generate_target(self):
        for source, reason in [('GB/T 1800.2-2009', 'unresolved_zone'),
                               ('GB/T 1800.2-2020', 'table_conflict')]:
            data = single(table=dict(reference=source, zone='g6'), setting=setting())
            row = recheck(data)['items']['A']
            self.assertEqual(row['issues'], [reason])
            self.assertNotIn('midpoint_mm', row)
            self.assertNotIn('setting', row)

    def test_same_wrong_origin_can_match_all_offsets(self):
        marks = {'inner': dict(radial_offset_mm=-2, diameter_mm=76),
                 'outer': dict(radial_offset_mm=3, radius_mm=43)}
        r = recheck(single(setting=setting(80, related=marks)))['items']['A']
        self.assertEqual(r['issues'], ['setting_rule', 'related_values'])
        inner, outer = r['setting']['related'].values()
        self.assertEqual((inner['expected_mm'], outer['expected_mm']), ('75.96', '42.98'))
        self.assertTrue(inner['matches_record'] and outer['matches_record'])
        self.assertFalse(inner['matches_rule'] or outer['matches_rule'])
        marks['inner']['diameter_mm'], marks['outer']['radius_mm'] = 75.96, 42.98
        self.assertEqual(recheck(single(setting=setting(related=marks)))['status'], 'review_only')

    def test_center_is_not_mandatory_and_error_is_not_assumed(self):
        rule = dict(rule='basic', basis='按基本值', value_mm=80)
        r = recheck(single(setting=rule))
        self.assertEqual(r['status'], 'review_only')
        out = r['items']['A']['setting']
        self.assertFalse(out['error_checked'])
        self.assertNotIn('actual_mm', out)
        rule['error_mm'] = [-.04, .001]
        r = recheck(single(setting=rule))['items']['A']
        self.assertEqual(r['issues'], ['setting_error'])
        self.assertEqual(r['setting']['upper_margin_mm'], '-0.001')
        self.assertEqual(r['setting']['permitted_mm'], ['79.96', '79.999'])

    def test_signed_bias_and_exact_single_setting(self):
        rule = dict(rule='specified', basis='独立指定', value_mm=79.9, specified_mm=79.9,
                    error_mm=[.02, .1])
        r = recheck(single(setting=rule))['items']['A']
        self.assertEqual(r['issues'], [])
        self.assertEqual(r['setting']['permitted_mm'], ['79.9', '79.9'])
        self.assertEqual(r['setting']['actual_mm'], ['79.92', '80'])
        rule['error_mm'][1] = '.100000000000000001'
        r = recheck(single(setting=rule))['items']['A']
        self.assertIsNone(r['setting']['permitted_mm'])
        self.assertEqual(r['issues'], ['setting_error'])

    def test_invalid_dimensions_or_relationships(self):
        related = {'p': dict(diameter_mm=79.96, radial_offset_mm=0)}
        for extra in [dict(role='length', setting=setting(related=related)),
                      dict(related=related), dict(symmetric=None), dict(setting=None),
                      dict(symmetric=dict(center_mm=79.96, plus_minus_mm=-.04)),
                      dict(limits_mm=[79, 80]), dict(deviations_mm=[0, -.08]),
                      dict(setting=setting(specified_mm=79.96)),
                      dict(setting=setting(related={})),
                      dict(setting=setting(related={'x': dict(related['p'], radius_mm=1)})),
                      dict(setting=setting(related={'x': dict(related['p'], radial_offset_mm=-44)}))]:
            with self.assertRaises(ValueError):
                recheck(single(**extra))

    def test_reporting_setting_preserves_basic_sizes_and_process_stock(self):
        data = route()
        ref = deepcopy(data)
        for row in ref['stages']:
            row.pop('setting', None)
        r = diameter_schedule(data)
        self.assertEqual(r['status'], 'review_only')
        self.assertEqual(r['cuts'], diameter_schedule(ref)['cuts'])
        self.assertEqual(r['stages'][1]['nominal_mm'], '81')
        data['stages'][1]['setting']['value_mm'] = 81
        bad = diameter_schedule(data)
        self.assertEqual(bad['status'], 'hold')
        self.assertIn(dict(stage='rough', kind='setting_rule'), bad['issues'])
        self.assertEqual(r['cuts'], bad['cuts'])

    def test_missing_limits_do_not_justify_setting(self):
        data = route()
        rough = data['stages'][1]
        del rough['deviations_mm']
        rough['unknown_limits'] = True
        r = diameter_schedule(data)
        self.assertEqual(r['status'], 'hold')
        self.assertTrue(r['stages'][1]['setting_pending'])
        self.assertNotIn('setting', r['stages'][1])
        self.assertEqual(r['cuts'], [])
