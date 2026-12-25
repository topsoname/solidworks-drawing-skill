"""Synthetic parallel dimensions. No key selection or functional release."""
from copy import deepcopy
from decimal import Decimal
from unittest import TestCase

from process_fitting import fit


def part(code, source='GB/T 1800.2-2020', **values):
    return dict(table=dict(reference=source, zone=code), **values)


def check(nominal=12, **parts):
    return fit(dict(method='key_width', nominal=nominal, **parts))


class WidthTests(TestCase):
    def test_internal_slots_external_key_and_signed_total_width(self):
        data = dict(key=part('h9'), shaft_slot=part('N9', limits_mm=[11.957, 12]),
                    hub_slot=part('JS9', deviations_um=[-21.5, 21.5]))
        original = deepcopy(data)
        r = check(**data)
        self.assertEqual(data, original)
        self.assertEqual(r['status'], 'review_only')
        self.assertEqual(r['scope'], 'parallel_widths_only')
        self.assertFalse(r['released'] or r['approved'])
        self.assertEqual(r['parts']['key']['size_type'], 'external')
        self.assertEqual(r['parts']['key']['table']['check'], 'reference_only')
        for slot in ('shaft_slot', 'hub_slot'):
            self.assertEqual(r['parts'][slot]['size_type'], 'internal')
            self.assertTrue(r['parts'][slot]['table']['table_values_verified'])
            self.assertEqual(r['slot_minus_key'][slot]['kind'], 'transition')
        self.assertEqual(r['slot_minus_key']['shaft_slot']['gap_um'], ['-43', '43'])
        self.assertEqual(r['slot_minus_key']['hub_slot']['gap_um'], ['-21.5', '64.5'])

    def test_current_product_conflict_even_if_the_general_table_agrees(self):
        for code, low, expected in [('h8', -27, 'review_only'), ('h9', -43, 'hold')]:
            key = part(code, deviations_um=[low, 0], product_reference='GB/T 1096—2003 表 1')
            data = dict(key=key, shaft_slot=part('N9'), hub_slot=part('JS9'))
            original = deepcopy(data)
            r = check(14, **data)
            self.assertEqual(r['status'], expected)
            self.assertEqual(data, original)
            item = r['parts']['key']
            self.assertEqual(item['table']['check'], 'matched')
            self.assertEqual(item['product']['expected_zone'], 'h8')
            if code == 'h9':
                self.assertEqual(item['product']['given_zone'], 'h9')
                self.assertEqual(item['product']['check'], 'conflict')
                self.assertEqual(r['slot_minus_key'], {})
            else:
                self.assertEqual(r['slot_minus_key']['hub_slot']['gap_um'], ['-21.5', '48.5'])

    def test_unknown_product_does_not_fall_back_to_ordinary_keys(self):
        for name in ('GB/T 1096-1979', 'GB/T 1096', 'GB/T 1097-2003', 'GB/T 1096-2003 表 2'):
            r = check(key=part('h8', product_reference=name), shaft_slot=part('N9'))
            self.assertEqual(r['parts']['key']['product']['check'], 'unverified')
            self.assertEqual(r['slot_minus_key'], {})
            self.assertEqual(r['status'], 'hold')
        with self.assertRaises(ValueError):
            check(shaft_slot=part('N9', product_reference='GB/T 1096-2003'))
        self.assertNotIn('product', check(key=part('h9'))['parts']['key'])

    def test_nominal_width_is_a_discrete_series_not_a_continuous_band(self):
        key = part('h8', product_reference='GB/T 1096-2003')
        for d in [2, 4, 10, 22, 25, 45, 63, 100]:
            self.assertEqual(check(d, key=key)['status'], 'review_only')
        for d in [1, 7, 9, 22.1, 24, 55, 99, 110]:
            r = check(d, key=key)
            self.assertEqual(r['status'], 'hold')
            self.assertIn('公称宽度', r['reason'])

    def test_discrepancies_in_product_and_deviation_are_both_reported(self):
        key = part('h9', deviations_um=[-27, 0], product_reference='GB/T 1096-2003')
        r = check(14, key=key, shaft_slot=part('N9'))
        self.assertEqual(r['status'], 'hold')
        self.assertIn('h8', r['reason'])
        self.assertIn('-43', r['reason'])
        self.assertEqual(r['slot_minus_key'], {})

    def test_single_width_and_no_implicit_key(self):
        r = check(20, key=part('h9'))
        self.assertEqual(list(r['parts']), ['key'])
        self.assertEqual(r['parts']['key']['table']['expected_limits_mm'], ['19.948', '20'])
        self.assertEqual(r['slot_minus_key'], {})
        r = check(20, shaft_slot=part('P9'), hub_slot=part('JS9'))
        self.assertEqual(r['slot_minus_key'], {})
        self.assertEqual(r['parts']['shaft_slot']['table']['expected_deviations_um'], ['-74', '-22'])

    def test_single_bad_record_cannot_be_replaced_with_reference(self):
        r = check(key=part('h9'), shaft_slot=part('N9'), hub_slot=part('JS9', deviations_um=[-21, 21]))
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(list(r['slot_minus_key']), ['shaft_slot'])
        self.assertIn('hub_slot', r['reason'])
        self.assertEqual(r['parts']['hub_slot']['supplied']['limits_mm'], ['11.979', '12.021'])
        self.assertEqual(r['parts']['hub_slot']['table']['expected_limits_mm'], ['11.9785', '12.0215'])
        for source in ['GB/T 1800.2-2020 表 6', 'GB/T 1800.2-1998', 'other']:
            r = check(key=part('h9', source), shaft_slot=part('N9'), hub_slot=part('D10'))
            self.assertEqual(r['status'], 'hold')
            self.assertEqual(r['slot_minus_key'], {})

    def test_nonpositive_width_reports_the_right_dimension(self):
        self.assertIn('宽度下限', check(.01, key=part('h9'))['reason'])
        with self.assertRaisesRegex(ValueError, '宽度'):
            check(.01, key=part('h9', deviations_um=[-25, 0]))

    def test_n9_first_applicable_interval_and_transitions(self):
        for width in (.8, 1):
            r = check(width, hub_slot=part('N9'))
            self.assertEqual(r['status'], 'hold')
            self.assertIn('脚注', r['reason'])
        for width, lower, upper, expected in [
                ('1.000001', 1, 3, [-29, -4]), (3, 1, 3, [-29, -4]),
                ('3.000001', 3, 6, [-30, 0]), (50, 30, 50, [-62, 0]),
                (500, 400, 500, [-155, 0])]:
            item = part('N9', deviations_um=expected)
            item['table'].update(over=lower, through=upper)
            self.assertEqual(check(width, shaft_slot=item)['status'], 'review_only')
        self.assertEqual(check('500.00001', shaft_slot=part('N9'))['status'], 'hold')

    def test_two_digit_grade_and_nonzero_minimum_width_difference(self):
        for width, lo, hi in [(2, 20, 60), (6, 30, 78), (10, 40, 98), (18, 50, 120),
                              (20, 65, 149), (35, 80, 180), (80, 100, 220), (450, 230, 480)]:
            slot = part('D10', 'GB/T 1800.2-2020 表 3', deviations_um=[lo, hi])
            r = check(width, key=part('h9'), shaft_slot=part('H9'), hub_slot=slot)
            self.assertEqual(r['status'], 'review_only')
            self.assertEqual(r['slot_minus_key']['shaft_slot']['gap_um'][0], '0')
            self.assertEqual(r['slot_minus_key']['hub_slot']['gap_um'][0], str(lo))
            self.assertEqual(r['slot_minus_key']['hub_slot']['kind'], 'clearance')

    def test_single_zone_uses_identical_limits_and_unlisted_codes_still_hold(self):
        for code, lo, hi in [('P9', -61, -18), ('JS9', -21.5, 21.5), ('N9', -43, 0),
                             ('h9', -43, 0), ('H9', 0, 43), ('D10', 50, 120)]:
            spec = dict(method='zone', nominal=Decimal('18.0'),
                        role='hole' if code.isupper() else 'shaft', **part(code, deviations_um=[lo, hi]))
            self.assertEqual(fit(spec)['table']['check'], 'matched')
        bad = fit(dict(method='zone', nominal=18, role='hole', **part('H9', deviations_um=[0, 2])))
        self.assertEqual(bad['table']['check'], 'conflict')
        for code in ['D9', 'D7', 'N10', 'JS10', 'K9', 'M9', 'H01']:
            self.assertEqual(check(18, hub_slot=part(code))['status'], 'hold')

    def test_wrong_sign_mixed_case_unverified_parameters_and_wrong_features(self):
        for args in [{}, dict(key=part('H9')), dict(shaft_slot=part('h9')),
                     dict(hub_slot=part('Js9')), dict(key=part('h9', deviations_um=[1, 12])),
                     dict(shaft_slot=part('N9', limits_mm=[11.95, 12], deviations_um=[-43, 0])),
                     dict(key=part('h9', height=8)), dict(hub=part('JS9'))]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                check(**args)
