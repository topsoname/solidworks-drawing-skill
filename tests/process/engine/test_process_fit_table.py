"""Explicit references: don't upgrade a different edition or repair the caller's source."""
from copy import deepcopy
from decimal import Decimal
from unittest import TestCase

from process_fitting import fit
from process_route import review
from .test_process_coating import steps


def table(code, over=10, through=18):
    return dict(reference='GB/T 1800.2-2020', zone=code, over=over, through=through)


def pair(h=27):
    return dict(method='limits', nominal=18,
                hole=dict(deviations_um=[0, h], table=table('H8')),
                shaft=dict(deviations_um=[-34, -16], table=table('f7')))


class TableTests(TestCase):
    def test_historical_printing_mismatch_is_preserved(self):
        data = pair(21)
        original = deepcopy(data)
        check = fit(data)
        self.assertEqual(check['status'], 'hold')
        self.assertFalse(check['feasible'])
        self.assertEqual(check['gap_um'], ['16', '55'])
        self.assertEqual(check['reference_gap_um'], ['16', '61'])
        self.assertTrue(check['shaft']['table']['table_values_verified'])
        self.assertFalse(check['hole']['table']['table_values_verified'])
        self.assertIn('H8', check['reason'])
        self.assertEqual(original, data)
        check = fit(pair())
        self.assertEqual(check['status'], 'review_only')
        self.assertEqual(check['gap_um'], ['16', '61'])
        self.assertTrue(check['hole']['table']['table_values_verified'])
        self.assertFalse(check['released'])

    def test_upper_boundary_is_inclusive_not_rounded_to_next_band(self):
        d = pair()
        r = fit(d)
        self.assertEqual(r['hole']['table']['expected_through'], '18')
        d['nominal'] = Decimal('18.00000001')
        with self.assertRaises(ValueError):
            fit(d)
        d['hole']['table'].update(over=18, through=30)
        d['shaft']['table'].update(over=18, through=30)
        q = fit(d)
        self.assertEqual(q['status'], 'hold')
        self.assertEqual(q['hole']['table']['expected_deviations_um'], ['0', '33'])
        self.assertEqual(q['shaft']['table']['expected_deviations_um'], ['-41', '-20'])
        d['hole']['deviations_um'] = [0, 33]
        d['shaft']['deviations_um'] = [-41, -20]
        self.assertEqual(fit(d)['status'], 'review_only')

    def test_grade_notation_is_insufficient_without_version_and_correct_band(self):
        d = pair()
        d['hole']['table']['reference'] = 'GB / T 1800.2 — 2020 表 6'
        d['shaft']['table']['reference'] += ' 表 20'
        self.assertTrue(fit(d)['hole']['table']['table_values_verified'])
        d['shaft']['table']['reference'] = 'GB/T 1800.2-2020 表 21'
        self.assertIn('表号', fit(d)['reason'])
        d['shaft']['table'] = table('f7', over=8)
        self.assertIn('应查', fit(d)['reason'])
        for title in ('GB/T 1800.2-2009', 'GB/T 1800.2-2020 草案', '企业图样', 'ISO 286-2:2010'):
            d = pair(21)
            d['hole']['table']['reference'] = title
            q = fit(d)['hole']['table']
            self.assertFalse(q['table_values_verified'])
            self.assertNotIn('expected_deviations_um', q)

    def test_limit_dimensions_and_grade_boundaries(self):
        for d, a, b, h, width, shaft, lo, hi in [
                (3, 0, 3, 'H5', 4, 'g5', -6, -2),
                (10, 6, 10, 'H6', 9, 'h6', -9, 0),
                (30, 18, 30, 'H7', 21, 'f6', -33, -20),
                (65, 50, 80, 'H8', 46, 'g7', -40, -10),
                (120, 80, 120, 'H5', 15, 'f8', -90, -36),
                (400, 315, 400, 'H6', 36, 'h8', -89, 0),
                (500, 400, 500, 'H8', 97, 'g6', -60, -20)]:
            q = fit(dict(method='limits', nominal=d,
                         hole=dict(limits_mm=[d, d+width/1000], table=table(h, a, b)),
                         shaft=dict(deviations_um=[lo, hi], table=table(shaft, a, b))))
            self.assertEqual(q['status'], 'review_only', q.get('reason'))
            self.assertTrue(all(q[k]['table']['table_values_verified'] for k in ('hole', 'shaft')))
        for code, d, a, b in [('H0', 18, 10, 18), ('H5', 3151, 3150, 4000)]:
            data = dict(method='limits', nominal=d, hole=dict(deviations_um=[0, 2], table=table(code, a, b)),
                        shaft=dict(deviations_um=[-34, -16]))
            self.assertEqual(fit(data)['hole']['table']['check'], 'outside_verified_subset')

    def test_scope_of_process_proof_includes_the_supplied_mate(self):
        data = steps()
        item = dict(feature=data['operations'][0]['steps'][0]['feature'], nominal=65,
                    hole=dict(deviations_um=[0, 21], table=table('H7', 50, 80)))
        data['operations'][0]['diameter_fits'] = dict(check=item)
        r = review(data)
        self.assertEqual(r['status'], 'hold')
        self.assertIn('H7', r['reason'])
        item['hole']['deviations_um'] = [0, 30]
        self.assertEqual(review(data)['status'], 'review_only')
        item['shaft'] = dict(deviations_um=[-21, 0], table=table('h7', 50, 80))
        self.assertIn('h7', review(data)['reason'])


class SingleZoneTests(TestCase):
    def test_symmetric_shaft_query_does_not_invent_a_hole(self):
        spec = dict(method='zone', nominal=38, role='shaft', table=table('js6', 30, 50))
        data = fit(spec)
        self.assertEqual(data['status'], 'review_only')
        self.assertFalse(data['released'])
        self.assertNotIn('gap_mm', data)
        self.assertNotIn('supplied', data)
        self.assertEqual(data['table']['check'], 'reference_only')
        self.assertFalse(data['table']['table_values_verified'])
        self.assertEqual(data['table']['table_number'], 23)
        self.assertEqual(data['table']['expected_limits_mm'], ['37.992', '38.008'])
        del spec['table']['over'], spec['table']['through']
        spec['table']['reference'] += ' 表 23'
        self.assertEqual(fit(spec)['table']['expected_over'], '30')
        spec['limits_mm'] = [37.992, 38.008]
        self.assertTrue(fit(spec)['table']['table_values_verified'])

    def test_bad_decimal_and_nonsymmetric_endpoints_remain_reported(self):
        for given in ([-80, 80], [-8, 9], [-9, 8], [-10, 6]):
            spec = dict(method='zone', nominal=41, role='shaft',
                        table=table('js6', 30, 50), deviations_um=given)
            original = deepcopy(spec)
            result = fit(spec)
            self.assertEqual(result['status'], 'hold')
            self.assertEqual(result['table']['expected_deviations_um'], ['-8', '8'])
            self.assertEqual(result['supplied']['deviations_um'], list(map(str, given)))
            self.assertEqual(original, spec)
            self.assertNotIn('gap_mm', result)

    def test_exact_half_microns_and_both_size_boundaries(self):
        for d, code, role, a, b, low, high in [
                (6, 'js5', 'shaft', 3, 6, '5.9975', '6.0025'),
                (30, 'JS7', 'hole', 18, 30, '29.9895', '30.0105'),
                ('30.00001', 'JS7', 'hole', 30, 50, '29.98751', '30.01251'),
                (50, 'js8', 'shaft', 30, 50, '49.9805', '50.0195'),
                (500, 'JS5', 'hole', 400, 500, '499.9865', '500.0135')]:
            q = fit(dict(method='zone', nominal=d, role=role,
                         table=table(code, a, b), limits_mm=[low, high]))
            self.assertEqual(q['table']['check'], 'matched')
            self.assertEqual(q['table']['table_number'], 7 if role == 'hole' else 23)
            self.assertEqual(q['table']['expected_limits_mm'], [low, high])

    def test_unknown_edition_is_not_silently_upgraded(self):
        spec = dict(method='zone', nominal=12, role='hole', table=table('JS6'),
                    limits_mm=[11.9945, 12.0055])
        for title in ('GB/T 1800.2-2009', '样本', 'ISO 286-2:2010'):
            spec['table']['reference'] = title
            d = fit(spec)
            self.assertEqual(d['status'], 'hold')
            self.assertNotIn('expected_limits_mm', d['table'])
            self.assertEqual(d['supplied']['limits_mm'], ['11.9945', '12.0055'])
        for symbol in ('J6', 'JS10'):
            self.assertEqual(fit(dict(spec, table=table(symbol)))['status'], 'hold')
        spec['table']['reference'] = 'GB/T 1800.2-2020 表 23'
        self.assertIn('表号应为 7', fit(spec)['reason'])

    def test_direction_role_size_and_units(self):
        data = dict(method='zone', nominal=15, role='hole', table=table('JS6'))
        for update in (dict(role='shaft'), dict(role='unknown'), dict(nominal=10),
                       dict(table=table('Js6')), dict(limits_mm=[15, 15.01], deviations_um=[0, 9]),
                       dict(table=dict(reference='GB/T 1800.2-2020', zone='JS6', over=10))):
            with self.assertRaises(ValueError):
                fit(dict(data, **update))
        d = fit(dict(data, nominal='0.002', table=table('JS6', 0, 3)))
        self.assertEqual(d['status'], 'hold')
        self.assertIn('直径下限', d['reason'])

    def test_pair_reuses_the_same_reference_without_changing_the_calculation(self):
        data = dict(method='limits', nominal=38,
                    shaft=dict(deviations_um=[-80, 80], table=table('js6', 30, 50)),
                    hole=dict(deviations_um=[0, 25], table=table('H7', 30, 50)))
        result = fit(data)
        self.assertEqual(result['status'], 'hold')
        self.assertEqual(result['gap_um'], ['-80', '105'])
        self.assertEqual(result['reference_gap_um'], ['-8', '33'])
        data['shaft']['deviations_um'] = [-8, 8]
        self.assertEqual(fit(data)['kind'], 'transition')
        self.assertEqual(fit(data)['status'], 'review_only')


class OffsetZoneTests(TestCase):
    def lookup(self, code, nominal, given=None, source='GB/T 1800.2-2020'):
        spec = dict(method='zone', nominal=nominal, role='hole' if code.isupper() else 'shaft',
                    table=dict(reference=source, zone=code))
        if given is not None:
            spec['deviations_um'] = given
        return fit(spec)

    def test_basic_hole_and_shaft_from_one_to_eighteen(self):
        bands = [
            (3, 1, 0, 3, '0.8'), ('3.000000000000000001', 1, 3, 6, '1'),
            (8, 4, 6, 10, '4'), (25, 10, 18, 30, '84'),
            (25, 11, 18, 30, '130'), (25, 12, 18, 30, '210'),
            (250, 13, 180, 250, '720'), (500, 16, 400, 500, '4000'),
            ('500.000000000000000001', 5, 500, 630, '32'),
            (1250, 15, 1000, 1250, '4200'), (2500, 17, 2000, 2500, '17500'),
            (3150, 18, 2500, 3150, '33000')]
        for size, grade, a, b, width in bands:
            for letter, t, offsets in [('H', 6, ['0', width]), ('h', 22, ['-'+width, '0'])]:
                zone = letter+str(grade)
                data = self.lookup(zone, size, offsets, 'GB/T 1800.2-2020 表 '+str(t))
                self.assertEqual(data['status'], 'review_only', data.get('reason'))
                row = data['table']
                self.assertEqual((row['expected_over'], row['expected_through']), (str(a), str(b)))
                self.assertEqual(row['expected_deviations_um'], offsets)
                self.assertTrue(row['table_values_verified'])

    def test_first_band_footnotes_and_blank_cells(self):
        for letter in 'Hh':
            for grade in (14, 15, 16):
                zone = letter+str(grade)
                self.assertIn('脚注', self.lookup(zone, 1)['reason'])
                for size in ('1.000000000000000001', 3):
                    self.assertEqual(self.lookup(zone, size)['table']['expected_over'], '1')
            for grade in (17, 18):
                zone = letter+str(grade)
                for size in (1, 2, 3):
                    check = self.lookup(zone, size)
                    self.assertIn('未列', check['reason'])
                    self.assertNotIn('expected_limits_mm', check['table'])
                check = self.lookup(zone, '3.000000000000000001')
                self.assertEqual(check['status'], 'review_only')
                self.assertEqual(check['table']['expected_over'], '3')
        self.assertEqual(self.lookup('H13', 1)['status'], 'review_only')
        self.assertIn('下限须为正', self.lookup('h13', '.14')['reason'])

    def test_basic_zone_range_and_table_number_do_not_leak(self):
        for zone, size in [('H7', '3150.0000001'), ('h10', 3200), ('g6', 501),
                           ('J6', 800), ('H0', 18), ('h01', 18), ('JS10', 18)]:
            self.assertEqual(self.lookup(zone, size)['table']['check'], 'outside_verified_subset')
        wrong = self.lookup('H12', 80, source='GB/T 1800.2-2020 表 22')
        self.assertEqual(wrong['status'], 'hold')
        self.assertIn('表号应为 6', wrong['reason'])
        self.assertEqual(self.lookup('h12', 50, [-.25, 0])['status'], 'hold')

    def test_tool_label_cannot_rescue_an_overlapping_process_band(self):
        from process_diameter_schedule import diameter_schedule
        stages = [
            dict(name='pilot', table=table('H12', 10, 18)),
            dict(name='finish', nominal_mm=16, table=table('H9'), max_offset_mm=.005,
                 diameter_allowance_mm=.15)]
        data = dict(kind='diameter_schedule', basis='示例', units='mm', surface='inner', stages=stages)
        r = diameter_schedule(data)
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['cuts'][0]['radial_stock_mm'], ['-0.02', '0.1015'])
        self.assertEqual(r['issues'][0]['kind'], 'no_positive_stock')
        stages[0]['table']['zone'] = 'H11'
        r = diameter_schedule(data)
        self.assertEqual(r['status'], 'review_only')
        self.assertEqual(r['cuts'][0]['radial_stock_mm'], ['0.015', '0.1015'])

    def test_both_basic_zones_in_large_diameter_fit(self):
        r = fit(dict(method='limits', nominal=630,
                     hole=dict(table=table('H11', 500, 630)),
                     shaft=dict(table=table('h12', 500, 630))))
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        self.assertEqual(r['gap_um'], ['0', '1140'])
        self.assertEqual(r['hole']['limits_mm'], ['630', '630.44'])
        self.assertEqual(r['shaft']['limits_mm'], ['629.3', '630'])

    def test_upper_and_lower_case_j_are_not_symmetric_by_default(self):
        for code, d, table_no, a, b in (
                ('J6', 16, 8, -5, 6), ('j6', 16, 24, -3, 8),
                ('J7', 6, 8, -6, 6), ('j7', 6, 24, -4, 8),
                ('J8', 50, 8, -15, 24), ('j5', 120, 24, -9, 6),
                ('j6', 250, 24, -13, 16), ('j6', 251, 24, -16, 16),
                ('j8', 3, 24, -6, 8)):
            found = self.lookup(code, d, [a, b])
            self.assertTrue(found['table']['table_values_verified'])
            self.assertEqual(found['table']['table_number'], table_no)
        self.assertEqual(self.lookup('j8', '3.0001')['table']['check'], 'conflict')
        self.assertEqual(self.lookup('J5', 25)['table']['check'], 'outside_verified_subset')
        shifted = self.lookup('J6', 16, [-3, 8])
        self.assertEqual(shifted['table']['check'], 'conflict')
        self.assertEqual(shifted['supplied']['deviations_um'], ['-3', '8'])

    def test_R_and_r_use_their_own_subdivisions(self):
        for code, d, start, stop, low, high in (
                ('r5', 3, 0, 3, 10, 14), ('R7', 3, 0, 3, -20, -10),
                ('R7', '3.01', 3, 6, -23, -11), ('R8', '3.01', 3, 6, -33, -15),
                ('r6', 65, 50, 65, 41, 60), ('r6', '65.0001', 65, 80, 43, 62),
                ('R6', 65, 50, 65, -54, -35), ('R6', 66, 65, 80, -56, -37),
                ('R5', 225, 200, 225, -94, -74), ('R7', 355, 315, 355, -144, -87),
                ('r7', 356, 355, 400, 114, 171), ('R8', 500, 450, 500, -229, -132)):
            row = self.lookup(code, d, [low, high])['table']
            self.assertEqual(row['check'], 'matched', row)
            self.assertEqual(row['table_number'], 11 if code.isupper() else 27)
            self.assertEqual(row['expected_over'], str(start))
            self.assertEqual(row['expected_through'], str(stop))

    def test_mating_features_can_reference_different_size_steps(self):
        query = dict(method='limits', nominal=64,
                     hole=dict(table=table('H7', 50, 80), deviations_um=[0, 30]),
                     shaft=dict(table=table('r6', 50, 65), deviations_um=[41, 60]))
        self.assertEqual(fit(query)['gap_um'], ['-60', '-11'])
        self.assertEqual(fit(query)['status'], 'review_only')
        query['shaft']['table']['through'] = 80
        self.assertEqual(fit(query)['status'], 'hold')
        self.assertEqual(fit(query)['shaft']['table']['expected_through'], '65')

    def test_F_and_G_have_the_same_clearance_as_mirrored_shaft_zones(self):
        for letter, n, low, high, num in (
                ('F', 20, 20, 41, 4), ('G', 128, 14, 54, 5)):
            h = self.lookup(letter+'7', n, [low, high])['table']
            s = self.lookup(letter.lower()+'7', n, [-high, -low])['table']
            self.assertEqual(h['table_number'], num)
            self.assertTrue(h['table_values_verified'] and s['table_values_verified'])
        self.assertEqual(self.lookup('F8', 80, [30, 76])['table']['check'], 'matched')
        self.assertEqual(self.lookup('G5', 500, [20, 47])['table']['check'], 'matched')

    def test_hole_correction_limits_and_shaft_grade_switch(self):
        cases = [
            ('K8', 3, 8, -14, 0), ('K8', '3.0001', 8, -13, 5),
            ('M5', 10, 9, -10, -4), ('N7', 50, 9, -33, -8),
            ('N8', 500, 9, -103, -6), ('P6', 3, 10, -12, -6),
            ('P7', 50, 10, -42, -17), ('P8', 50, 10, -65, -26),
            ('k7', 50, 24, 2, 27), ('k8', 50, 24, 0, 39),
            ('m8', 50, 25, 9, 48), ('n8', 50, 25, 17, 56),
            ('n5', 80, 25, 20, 33), ('p8', 500, 26, 68, 165)]
        for code, size, n, low, high in cases:
            with self.subTest(code=code, nominal=size):
                result = self.lookup(code, size, [low, high])
                self.assertEqual(result['status'], 'review_only')
                self.assertEqual(result['table']['table_number'], n)
                self.assertTrue(result['table']['table_values_verified'])
                self.assertFalse(result['released'])

    def test_M6_specified_exception_does_not_extend_to_neighbours(self):
        for size, low, high in [(250, -37, -8), ('250.0001', -41, -9),
                                (315, -41, -9), ('315.0001', -46, -10)]:
            table_data = self.lookup('M6', size)['table']
            self.assertEqual(table_data['expected_deviations_um'], [str(low), str(high)])
        q = self.lookup('M6', 280, [-43, -11])
        self.assertEqual(q['status'], 'hold')
        self.assertEqual(q['table']['expected_limits_mm'], ['279.959', '279.991'])
        self.assertEqual(q['supplied']['deviations_um'], ['-43', '-11'])
        self.assertEqual(self.lookup('M5', 280, [-36, -13])['table']['check'], 'matched')
        self.assertEqual(self.lookup('m6', 280, [20, 52])['table']['check'], 'matched')

    def test_empty_cells_are_neither_zero_nor_extrapolated(self):
        for code, start in [('m8', 11), ('n8', 20)]:
            data = dict(method='limits', nominal=65,
                        hole=dict(deviations_um=[0, 30], table=table('H7', 50, 80)),
                        shaft=dict(deviations_um=[start, start+46], table=table(code, 50, 80)))
            for q in (self.lookup(code, '50.000001'), self.lookup(code, 500), fit(data)):
                self.assertEqual(q['status'], 'hold')
                self.assertIn('未列', q['reason'])
                self.assertNotIn('expected_deviations_um', q.get('shaft', q)['table'])
                self.assertNotIn('reference_gap_um', q)
            self.assertEqual(self.lookup(code.upper(), 65)['status'], 'review_only')
            self.assertEqual(self.lookup(code[0]+'7', 65)['status'], 'review_only')
            route = steps()
            data['feature'] = route['operations'][0]['steps'][0]['feature']
            del data['method']
            route['operations'][0]['diameter_fits'] = dict(check=data)
            self.assertEqual(review(route)['status'], 'hold')
            self.assertIn(code, review(route)['reason'])

    def test_pair_uses_signed_limits_and_exact_edition(self):
        data = dict(method='limits', nominal=46,
                    hole=dict(deviations_um=[0, 25], table=table('H7', 30, 50)),
                    shaft=dict(deviations_um=[9, 25], table=table('m6', 30, 50)))
        q = fit(data)
        self.assertEqual((q['kind'], q['gap_um']), ('transition', ['-25', '16']))
        self.assertTrue(q['shaft']['table']['table_values_verified'])
        data['shaft'] = dict(deviations_um=[26, 42], table=table('p6', 30, 50))
        q = fit(data)
        self.assertEqual((q['kind'], q['gap_um']), ('interference', ['-42', '-1']))
        self.assertTrue(q['shaft']['table']['table_values_verified'])
        historical = self.lookup('p6', 50, [26, 42], 'GB/T 1800.2-2009')
        self.assertEqual(historical['status'], 'hold')
        self.assertNotIn('expected_limits_mm', historical['table'])
        self.assertIn('表号应为 26', self.lookup('p6', 50, source='GB/T 1800.2-2020 表 25')['reason'])

    def test_matching_gap_does_not_validate_another_size(self):
        data = dict(method='limits', nominal=28, target_mm=['0.019', '0.079'],
                    hole=dict(deviations_um=[0, 33], table=table('H8', 18, 30)),
                    shaft=dict(deviations_um=[-41, -20], table=table('f7', 18, 30)))
        self.assertEqual(fit(data)['status'], 'review_only')
        data['nominal'] = 68
        for role in ('hole', 'shaft'):
            data[role]['table'].update(over=50, through=80)
        q = fit(data)
        self.assertEqual(q['gap_um'], ['20', '74'])
        self.assertEqual(q['reference_gap_um'], ['30', '106'])
        self.assertEqual(q['status'], 'hold')


def code_only(code, edition='GB/T 1800.2-2020', **kw):
    return dict(table=dict(reference=edition, zone=code, **kw))


class PairedZoneTests(TestCase):
    def test_independent_pair_lookup_traces_the_two_subtractions(self):
        for dia, h, s, gap, kind in [(16, 'H7', 'f7', ['16', '52'], 'clearance'),
                                     (40, 'H7', 'g6', ['9', '50'], 'clearance'),
                                     (46, 'H7', 'm6', ['-25', '16'], 'transition'),
                                     (11, 'H8', 'f7', ['16', '61'], 'clearance'),
                                     (46, 'H7', 'p6', ['-42', '-1'], 'interference'),
                                     (38, 'JS7', 'h6', ['-12.5', '28.5'], 'transition')]:
            data = dict(method='limits', nominal=dia, hole=code_only(h), shaft=code_only(s))
            initial = deepcopy(data)
            q = fit(data)
            self.assertEqual(initial, data)
            self.assertEqual((q['gap_um'], q['kind']), (gap, kind))
            self.assertEqual(q['gap_basis'], 'table_limits')
            self.assertEqual(q['status'], 'review_only')
            self.assertFalse(q['released'])
            for role in ['hole', 'shaft']:
                row = q[role]
                self.assertTrue(row['from_table'])
                self.assertEqual(row['table']['check'], 'reference_only')
                self.assertFalse(row['table']['table_values_verified'])
            for key, expected in zip(('minimum', 'maximum'), gap):
                a, b = map(Decimal, q['gap_terms_um'][key])
                self.assertEqual(a-b, Decimal(expected))

    def test_arithmetic_and_target_conflicts_both_survive(self):
        data = dict(method='limits', nominal=16, hole=code_only('H7'), shaft=code_only('f7'),
                    reported_gap_mm=[.016, .054], target_mm=[.02, .05])
        q = fit(data)
        self.assertEqual(q['gap_terms_um'], dict(minimum=['0', '-16'], maximum=['18', '-34']))
        self.assertEqual(q['status'], 'hold')
        self.assertFalse(q['calculated_fit_feasible'])
        self.assertIn('超出', q['reason'])
        self.assertIn('所报', q['reason'])
        data['target_mm'] = [.016, .052]
        q = fit(data)
        self.assertTrue(q['calculated_fit_feasible'])
        self.assertFalse(q['feasible'])

    def test_unknown_and_conflicting_table_rows_do_not_create_limits(self):
        for row in [code_only('g6', 'GB/T 1800.2-2009'), code_only('g6', '企业表'),
                    code_only('g6', 'GB/T 1800.2-2020 表 20'), code_only('g6', over=25, through=50),
                    code_only('j8'), code_only('g12')]:
            q = fit(dict(method='limits', nominal=40, hole=code_only('H7'), shaft=row))
            self.assertEqual(q['status'], 'hold')
            self.assertIn('轴', q['reason'])
            self.assertNotIn('limits_mm', q['shaft'])
            self.assertEqual(q['hole']['limits_mm'], ['40', '40.025'])
            self.assertNotIn('gap_um', q)
        with self.assertRaises(ValueError):
            fit(dict(method='limits', nominal=40, hole=code_only('H7'), shaft=code_only('G6')))

    def test_one_table_and_one_supplied_range_never_replace_a_conflicting_input(self):
        data = dict(method='limits', nominal=18, hole=pair(21)['hole'], shaft=code_only('f7'))
        q = fit(data)
        self.assertEqual(q['status'], 'hold')
        self.assertEqual(q['gap_basis'], 'mixed_limits')
        self.assertEqual(q['gap_um'], ['16', '55'])
        self.assertEqual(q['reference_gap_um'], ['16', '61'])
        self.assertNotIn('from_table', q['hole'])
        data['hole'] = dict(limits_mm=[18, 18.021])
        q = fit(data)
        self.assertEqual(q['status'], 'review_only')
        self.assertEqual(q['gap_um'], ['16', '55'])

    def test_adding_a_recorded_limit_still_checks_the_same_table(self):
        data = dict(method='limits', nominal=40, hole=code_only('H7'), shaft=code_only('g6'))
        data['shaft']['deviations_um'] = [-25, -9]
        q = fit(data)
        self.assertTrue(q['shaft']['table']['table_values_verified'])
        self.assertEqual(q['gap_um'], ['9', '50'])
        data['shaft']['deviations_um'][1] = -10
        q = fit(data)
        self.assertEqual(q['status'], 'hold')
        self.assertEqual(q['gap_um'], ['10', '50'])
        self.assertEqual(q['reference_gap_um'], ['9', '50'])
        data['shaft']['table']['reference'] = '另一版'
        with self.assertRaises(ValueError):
            fit(data)

    def test_other_member_can_use_a_finer_step_at_a_shared_boundary(self):
        q = fit(dict(method='limits', nominal=65, hole=code_only('H7', over=50, through=80),
                     shaft=code_only('r6', over=50, through=65)))
        self.assertTrue(q['feasible'])
        self.assertEqual(q['hole']['table']['expected_through'], '80')
        self.assertEqual(q['shaft']['table']['expected_through'], '65')

    def test_operation_and_measured_diameter_keep_the_full_counterpart_zone(self):
        from process_sequence import sequence
        from .test_process_coating import model
        route = steps()
        spec = dict(feature='shaft', nominal=65, hole=code_only('H7'), shaft=code_only('n6'),
                    target_mm=[-.039, .01])
        route['operations'][1]['diameter_fits'] = dict(pivot=spec)
        route['operations'] = route['operations'][:2]
        r = sequence(route, [model(), model(65.10), model(65.025)], same_frame=True)
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        q = r['operations'][-1]['diameter_fits']['pivot']
        self.assertEqual(q['declared_fit']['gap_um'], ['-39', '10'])
        self.assertEqual(q['result']['gap_um'], ['-30', '10'])
        self.assertEqual(q['model_fit']['gap_um'], ['-25', '5'])
        self.assertFalse(q['mate_measured'])
        spec['target_mm'][0] = -.03
        self.assertIn('全公差带', review(route)['reason'])
        spec['hole'] = code_only('H7', 'GB/T 1800.2-2009')
        self.assertIn('H7', review(route)['reason'])
