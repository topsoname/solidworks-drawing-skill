"""Basic-size schedules are distinct from a guaranteed range of actual radial cuts."""
from copy import deepcopy
from fractions import Fraction
from unittest import TestCase

from process_allowance import allowance
from process_standard_tolerance import width_mm


def grade(code, position):
    return dict(grade=dict(reference='GB/T 1800.1—2020 表 1', code=code, placement=position))


def band(zone):
    return dict(table=dict(reference='GB/T 1800.2-2020', zone=zone))


def plan(surface, *rows):
    return dict(kind='diameter_schedule', units='mm', basis='试算', surface=surface, stages=list(rows))


def output(name, amount, **options):
    return dict(name=name, diameter_allowance_mm=amount, max_offset_mm=0, **options)


def shaft():
    return plan('outer', dict(name='bar', selected_nominal_mm=29, deviations_mm=[-.2, .1]),
                output('rough', 2, **grade('IT12', 'upper_zero')),
                output('turn', 1.3, **grade('IT9', 'upper_zero')),
                output('grind', .2, nominal_mm=25, **band('g7')))


class GradeTests(TestCase):
    def test_two_unit_groups_and_the_exact_upper_boundary(self):
        self.assertEqual(width_mm(180, 'IT11'), (Fraction(1, 4), 120, 180))
        self.assertEqual(width_mm(180, 'IT12'), (Fraction(2, 5), 120, 180))
        self.assertEqual(width_mm(Fraction('180.0000001'), 'IT12'), (Fraction('.46'), 180, 250))
        self.assertEqual(width_mm(3150, 'IT18'), (33, 2500, 3150))
        self.assertEqual(width_mm(3, 'IT01')[0], Fraction('.0003'))
        self.assertEqual(width_mm(3, 'IT0')[0], Fraction('.0005'))
        self.assertEqual(width_mm(500, 'IT0')[0], Fraction('.006'))
        self.assertEqual(width_mm(2200, 'IT11')[0], Fraction('1.1'))
        for size, code in [(501, 'IT01'), (3150, 'IT0'), (0, 'IT7'), (3151, 'IT10'),
                           (12, 'IT00'), (100, 'IT19'), (50, 'H7')]:
            with self.assertRaises(ValueError):
                width_mm(size, code)

    def test_verified_overlap_with_standard_zone_widths(self):
        from process_diameter_fit import zone
        for d in (3, 6, 10, 18, 30, 50, 80, 120, 180, 250, 315, 400, 500):
            for g in range(5, 10):
                q = zone(dict(method='zone', nominal=d, role='hole', **band('H'+str(g))))
                lo, hi = map(Fraction, q['table']['expected_deviations_um'])
                self.assertEqual(width_mm(d, 'IT'+str(g))[0], (hi-lo)/1000)


class CardColumnTests(TestCase):
    def test_card_can_balance_while_exceeding_the_controlled_endpoint(self):
        prior = dict(name='pre',deviations_mm=[-.02,.05],
                     reported=dict(basis='sheet',limits_mm=[40.38,40.45]))
        r = dict(basis='sheet',limits_mm=[39.98,40.03],width_mm=.05,
                 removal=dict(measure='diameter',convention='corresponding_limits',
                              limits_mm=[.4,.42]))
        d = plan('outer',prior,output('finish',.4,nominal_mm=40,deviations_mm=[-.02,0],
                                        reported=r))
        original=deepcopy(d)
        out=allowance(d)
        self.assertEqual(out['status'],'hold')
        self.assertEqual(out['stages'][-1]['limits_mm'],['39.98','40'])
        facts=out['stages'][-1]['card_arithmetic']
        self.assertEqual(facts['printed_minus_control_mm'],['0','0.03'])
        self.assertEqual((facts['below_lower_mm'],facts['above_upper_mm']),('0','0.03'))
        self.assertTrue(facts['width']['matches_card'] and facts['removal']['matches_card'])
        self.assertEqual(out['issues'][-1]['calculated'],['0.4','0.45'])
        self.assertEqual(d,original)

    def test_spread_and_removal_recomputed_from_adjacent_card_rows(self):
        prior = dict(name='pre',deviations_mm=[-.04,.01],
                     reported=dict(basis='sheet',limits_mm=[23.86,23.91]))
        r = dict(basis='sheet',limits_mm=[24,24.02],width_mm=.021,
                 removal=dict(measure='radial',limits_mm=[.034,.092]))
        d=plan('inner',prior,output('bore',.1,nominal_mm=24,deviations_mm=[0,.02],reported=r))
        d['stages'][-1]['max_offset_mm']=.01
        result=allowance(d)
        facts=result['stages'][-1]['card_arithmetic']
        self.assertNotIn('printed_minus_control_mm',facts)
        self.assertFalse(facts['width']['matches_card'] or facts['removal']['matches_card'])
        self.assertEqual(facts['removal']['from_limits']['limits_mm'],['0.035','0.09'])
        self.assertEqual(facts['removal']['max_offset_mm'],'0.01')
        prior['reported']['basis']='other card'
        self.assertNotIn('removal',allowance(d)['stages'][-1]['card_arithmetic'])

    def test_unknown_limit_allows_card_arithmetic_but_never_makes_a_cut(self):
        prior=dict(name='pre',unknown_limits=True,
                   reported=dict(basis='sheet',limits_mm=[31.98,32.04],nominal_mm=32,
                                 deviations_mm=[-.02,.02]))
        r=dict(basis='sheet',limits_mm=[30,30.04],removal=dict(measure='diameter',width_mm=.3))
        d=plan('outer',prior,output('turn',2,nominal_mm=30,unknown_limits=True,reported=r))
        result=allowance(d)
        self.assertEqual(result['cuts'],[])
        self.assertEqual(result['stages'][0]['card_arithmetic']['from_nominal_and_deviations_mm'],
                         ['31.98','32.02'])
        facts=result['stages'][1]['card_arithmetic']
        self.assertEqual(facts['removal']['from_limits']['width_mm'],'0.1')
        self.assertNotIn('limits_mm',result['stages'][1])
        self.assertTrue(result['stages'][1]['removal_pending'])
        prior['reported']['limits_mm'].reverse()
        out=allowance(d)
        self.assertEqual(out['stages'][0]['card_arithmetic']['invalid_limits_mm'],['32.04','31.98'])
        self.assertNotIn('card_arithmetic',out['stages'][1])

    def test_companion_radii_and_spread_preserve_a_half_micron(self):
        d = plan('outer', dict(name='pre',deviations_mm=[-.025,.06]),
                 output('turn',.7,nominal_mm=42,deviations_mm=[-.017,.043]))
        ref = dict(basis='operation table', limits_mm=[41.983,42.043],width_mm=.060,
                   radius_limits_mm=[20.9915,21.0215])
        d['stages'][1]['reported'] = ref
        self.assertEqual(allowance(d)['issues'], [])
        ref['limits_mm'][0] = 42.043
        ref['width_mm'] = .030
        q = allowance(d)
        row = q['stages'][1]
        self.assertEqual(row['conflicting_limits'], ['lower'])
        self.assertEqual(row['diameter_from_reported_radius_mm'], ['41.983','42.043'])
        self.assertEqual([e['field'] for e in q['issues']], ['limits_mm','width_mm'])
        self.assertEqual(q['status'], 'hold')

    def test_unknown_limits_stay_pending_even_if_both_card_columns_exist(self):
        ref = dict(basis='transcript', limits_mm=[32.7,32.8],radius_limits_mm=[16.35,16.39])
        d = plan('outer', dict(name='pre',unknown_limits=True,reported=ref),
                 output('turn',.8,nominal_mm=32,deviations_mm=[0,.02]))
        q = allowance(d)
        self.assertEqual(q['cuts'], [])
        self.assertEqual(q['issues'], [dict(kind='unknown_limits', stage='pre')])
        self.assertTrue(q['stages'][0]['dimension_pending'])
        self.assertEqual(q['stages'][0]['conflicting_limits'], ['upper'])

    @staticmethod
    def example():
        data=plan('outer', dict(name='A', nominal_mm=56, deviations_mm=[0,.40]),
                  dict(name='B',nominal_mm=54, deviations_mm=[0,.19],max_offset_mm=0),
                  dict(name='C',nominal_mm=53, deviations_mm=[0,.12],max_offset_mm=0),
                  dict(name='D',nominal_mm=52.5, deviations_mm=[0,.04],max_offset_mm=.01))
        data['input_mode']='diameters'
        for r,w in zip(data['stages'], [.19,.12,.04]):
            r['reported']=dict(basis='one source',width_mm=w)
        for r,lim in zip(data['stages'][1:], [[.44,.595],[.22,.32]]):
            r['reported']['removal']=dict(measure='radial',limits_mm=lim)
        return data

    def test_shifted_columns_are_matched_independently_without_changing_a_card(self):
        d=self.example()
        initial=deepcopy(d)
        q=allowance(d)
        self.assertEqual(d,initial)
        width,removal=q['adjacent_matches']
        self.assertEqual((width['field'],width['offset'],len(width['rows'])),('width_mm',1,3))
        self.assertEqual((removal['measure'],removal['offset']),('radial',1))
        self.assertEqual([(i['reported_at'],i['equal_to']) for i in removal['rows']],
                         [('B','C'),('C','D')])
        self.assertEqual(q['cuts'][0]['radial_stock_mm'],['0.905','1.2'])
        self.assertEqual(len(q['issues']),5)
        self.assertEqual(q['status'],'hold')

    def test_no_run_across_ambiguous_single_cells_missing_bands_or_different_cards(self):
        d=self.example()
        b=d['stages'][1]
        b['reported']['basis']='different source'
        self.assertNotIn('adjacent_matches',allowance(d))
        b['reported']['basis']='one source'
        b['unknown_limits']=True
        del b['deviations_mm']
        self.assertNotIn('adjacent_matches',allowance(d))
        q=self.example()
        q['stages'][1]['reported']['removal']['limits_mm'][1]=.594
        self.assertEqual([v['field'] for v in allowance(q)['adjacent_matches']],['width_mm'])

    def test_a_backward_shift_does_not_change_source_order(self):
        d=self.example()
        for row in d['stages']:
            row.pop('reported',None)
        for row,w in zip(d['stages'][1:],[.4,.19,.12]):
            row['reported']=dict(basis='same source',width_mm=w)
        q=allowance(d)
        one,=q['adjacent_matches']
        self.assertEqual((one['offset'],len(one['rows'])),(-1,3))
        self.assertEqual([r['name'] for r in q['stages']],list('ABCD'))


class CardLimitConventions(TestCase):
    @staticmethod
    def case(**card):
        d = plan('outer', dict(name='rough', nominal_mm=32, deviations_mm=[0, .24]),
                 dict(name='turn', nominal_mm=31.6, deviations_mm=[0, .08], max_offset_mm=.03,
                      reported=dict(basis='工序卡', removal=card)))
        d['input_mode'] = 'diameters'
        return d

    def test_declared_matching_endpoints_do_not_relax_required_stock(self):
        d = self.case(convention='corresponding_limits', measure='diameter',
                      nominal_mm=.4, limits_mm=[.4, .56], width_mm=.16)
        d['stages'][1]['stock_mm'] = [.14, .34]
        first = deepcopy(d)
        q = allowance(d)
        self.assertEqual(d, first)
        cut, = q['cuts']
        self.assertEqual(cut['diameter_difference_mm'], ['0.32', '0.64'])
        self.assertEqual(cut['radial_stock_mm'], ['0.13', '0.35'])
        self.assertEqual(cut['cleanup']['worst_mm'], '0.13')
        self.assertEqual([i['kind'] for i in q['issues']], ['insufficient_stock', 'excess_stock'])
        self.assertEqual(q['status'], 'hold')
        self.assertEqual(q['stages'][1]['removal_comparison']['calculated']['width_mm'], '0.16')

    def test_identify_exact_alternative_only_and_keep_discrepancy(self):
        d = self.case(measure='diameter', limits_mm=[.4, .56], width_mm=.16)
        q = allowance(d)
        self.assertEqual(q['status'], 'hold')
        self.assertEqual([i['field'] for i in q['issues']], ['limits_mm', 'width_mm'])
        cmp = q['stages'][1]['removal_comparison']
        self.assertEqual(cmp['convention'], 'independent')
        self.assertEqual(cmp['possible_convention'], 'corresponding_limits')
        card = d['stages'][1]['reported']['removal']
        card['nominal_mm'] = '.44'
        self.assertNotIn('possible_convention', allowance(d)['stages'][1]['removal_comparison'])
        card.update(nominal_mm=.4, convention='corresponding_limits')
        self.assertEqual(allowance(d)['issues'], [])
        card.update(limits_mm=[.32, .64], width_mm=.32)
        cmp = allowance(d)['stages'][1]['removal_comparison']
        self.assertEqual(cmp['possible_convention'], 'independent')

    def test_bore_lower_to_lower_can_be_larger_and_does_not_include_the_shift(self):
        d = self.case(measure='radial', convention='corresponding_limits',
                      limits_mm=[.12, .20], width_mm=.08)
        d['surface'] = 'inner'
        d['stages'][1]['nominal_mm'] = 32.4
        q = allowance(d)
        self.assertEqual(q['issues'], [])
        cut, = q['cuts']
        tab = cut['corresponding_limits']
        self.assertEqual(tab['lower_to_lower_diameter_mm'], '0.4')
        self.assertEqual(tab['upper_to_upper_diameter_mm'], '0.24')
        self.assertEqual(tab['diameter_difference_mm'], ['0.24', '0.4'])
        self.assertEqual(tab['radial_half_difference_mm'], ['0.12', '0.2'])
        self.assertEqual(cut['radial_stock_mm'], ['0.05', '0.27'])
        self.assertEqual(q['stages'][0]['to_final']['corresponding_limits'], tab)

    def test_equal_tolerances_can_hide_an_impossible_cut(self):
        d = self.case(measure='diameter', convention='corresponding_limits',
                      limits_mm=[.20, .20], width_mm=0)
        d['stages'][1].update(nominal_mm=31.8, deviations_mm=[0, .24])
        q = allowance(d)
        self.assertEqual(q['issues'], [dict(kind='no_positive_stock', after='turn', lower_mm='-0.05')])
        self.assertEqual(q['cuts'][0]['cleanup']['state'], 'target_dependent')
        self.assertEqual(q['cuts'][0]['diameter_width_mm'], '0.48')

    def test_pending_limits_are_never_bridged_for_a_local_card(self):
        d = self.case(measure='diameter', convention='corresponding_limits',
                      limits_mm=[.4, .56], width_mm=.16)
        d['stages'].insert(1, dict(name='pending', nominal_mm=31.7, max_offset_mm=.02,
                                   unknown_limits=True))
        q = allowance(d)
        self.assertEqual(q['cuts'], [])
        self.assertTrue(q['stages'][2]['removal_pending'])
        self.assertNotIn('possible_convention', q['stages'][2]['removal_comparison'])
        self.assertEqual(q['stages'][0]['to_final']['radial_stock_mm'], ['0.11', '0.37'])

    def test_reject_unknown_algorithm_or_empty_report(self):
        for record in [dict(convention='corresponding_limits'),
                       dict(convention='same', nominal_mm=.4),
                       dict(convention=None, width_mm=0)]:
            with self.subTest(record=record), self.assertRaises(ValueError):
                allowance(self.case(measure='diameter', **record))


class ScheduleTests(TestCase):
    def test_card_distinguishes_nominal_limits_and_spread_after_stock_selection(self):
        d = shaft()
        card = dict(measure='diameter', nominal_mm=2.5, limits_mm=[2.3, 2.81], width_mm=.51)
        d['stages'][1]['reported'] = dict(basis='工序单', removal=card)
        initial = deepcopy(d)
        q = allowance(d)
        self.assertEqual(q['status'], 'review_only')
        self.assertEqual(d, initial)
        self.assertEqual(q['stages'][1]['reported']['removal']['limits_mm'], ['2.3', '2.81'])
        self.assertEqual(q['cuts'][0]['diameter_width_mm'], '0.51')
        self.assertEqual(q['stages'][0]['to_final']['diameter_width_mm'], '0.321')
        card.update(nominal_mm=2, limits_mm=[2.81, 2.3], width_mm=.255)
        q = allowance(d)
        self.assertEqual(q['status'], 'hold')
        self.assertEqual([x['field'] for x in q['issues']], ['nominal_mm', 'limits_mm', 'width_mm'])
        self.assertEqual(q['issues'][0]['calculated'], '2.5')
        self.assertEqual(q['issues'][1]['reported'], ['2.81', '2.3'])
        self.assertEqual(q['issues'][2]['measure'], 'diameter')

    def test_bore_single_side_includes_offset_but_diameter_does_not(self):
        card = dict(measure='radial', nominal_mm=.25, limits_mm=[.15, .3], width_mm=.15)
        d = plan('inner', dict(name='pre', deviations_mm=[0, .14]),
                 dict(name='finish', max_offset_mm=.03, nominal_mm=20, radial_allowance_mm=.25,
                      deviations_mm=[0, .04], reported=dict(basis='工艺卡', removal=card)))
        q = allowance(d)
        self.assertEqual(q['issues'], [])
        self.assertEqual(q['cuts'][0]['diameter_difference_mm'], ['0.36', '0.54'])
        self.assertEqual(q['cuts'][0]['diameter_width_mm'], '0.18')
        self.assertEqual(q['cuts'][0]['radial_width_parts_mm'],
                         dict(before='0.07', after='0.02', axis_offset='0.06'))
        card['width_mm'] = .09
        self.assertEqual(allowance(d)['issues'], [
            dict(kind='reported_removal', stage='finish', measure='radial', field='width_mm',
                 reported='0.09', calculated='0.15')])

    def test_missing_predecessor_keeps_adjacent_reports_pending_and_later_rows_aligned(self):
        d = shaft()
        d['stages'][1] = output('unplaced', 2, unknown_limits=True)
        for stage in d['stages'][1:]:
            stage['reported'] = dict(basis='样卡', removal=dict(measure='diameter', width_mm=1))
        d['stages'][1]['reported']['removal']['nominal_mm'] = 2
        q = allowance(d)
        self.assertEqual(q['status'], 'hold')
        self.assertTrue(q['stages'][1]['removal_pending'])
        self.assertTrue(q['stages'][2]['removal_pending'])
        self.assertNotIn('removal_pending', q['stages'][3])
        diffs = [(x['stage'], x['field']) for x in q['issues'] if x['kind'] == 'reported_removal']
        self.assertEqual(diffs, [('unplaced', 'nominal_mm'), ('grind', 'width_mm')])
        self.assertEqual([cut['after'] for cut in q['cuts']], ['grind'])

    def test_malformed_or_unlabelled_card_removal_is_rejected(self):
        for index, record in [(0, dict(measure='radial', nominal_mm=1)),
                              (1, dict(width_mm=1)), (1, dict(measure='diameter')),
                              (1, dict(measure='radius', nominal_mm=1)),
                              (1, dict(measure='diameter', limits_mm='12')),
                              (1, dict(measure='radial', limits_mm=[1])),
                              (1, dict(measure='diameter', width_mm=True))]:
            d = shaft()
            d['stages'][index]['reported'] = dict(basis='样卡', removal=record)
            with self.subTest(record=record), self.assertRaises(ValueError):
                allowance(d)

    def test_inner_and_outer_grinding_or_reaming_do_not_presume_half_the_nominal(self):
        hole = plan('inner', dict(name='drill', **grade('IT12', 'lower_zero')),
                    output('bore', 1.8, **grade('IT10', 'lower_zero')),
                    output('ream', .2, nominal_mm=25, **band('H8')))
        q = allowance(hole)
        self.assertEqual(q['status'], 'review_only')
        self.assertFalse(q['approved'] or q['released'] or q['applied'])
        self.assertEqual([row['nominal_mm'] for row in q['stages']], ['23', '24.8', '25'])
        self.assertEqual(q['cuts'][-1]['radial_stock_mm'], ['0.058', '0.1165'])
        s = allowance(shaft())
        self.assertEqual(s['cuts'][-1]['radial_stock_mm'], ['0.0775', '0.114'])
        self.assertEqual(q['stages'][-1]['nominal_radial_allowance_mm'], '0.1')
        self.assertEqual(s['stages'][-1]['nominal_radial_allowance_mm'], '0.1')

    def test_selected_stock_only_changes_first_cut_and_does_not_mutate_input(self):
        d = shaft()
        initial = deepcopy(d)
        q = allowance(d)
        self.assertEqual(q['status'], 'review_only')
        self.assertEqual(d, initial)
        a, b, c, e = q['stages']
        self.assertEqual(a['theoretical_nominal_mm'], '28.5')
        self.assertEqual(a['nominal_mm'], '29')
        self.assertEqual(b['nominal_diameter_allowance_mm'], '2.5')
        self.assertEqual(b['allowance_adjustment_mm'], '0.5')
        self.assertEqual(b['to_final']['radial_stock_mm'], ['0.6485', '0.764'])
        self.assertEqual(c['allowance_adjustment_mm'], '0')
        self.assertNotIn('to_final', e)
        d['stages'][0]['selected_nominal_mm'] = 30
        u = allowance(d)
        self.assertEqual(q['stages'][2:], u['stages'][2:])
        self.assertEqual(u['stages'][1]['nominal_diameter_allowance_mm'], '3.5')
        self.assertEqual(q['cuts'][1:], u['cuts'][1:])
        d['stages'][0]['selected_nominal_mm'] = 26.5
        self.assertIn('nonpositive_nominal_allowance', [x['kind'] for x in allowance(d)['issues']])

    def test_actual_grade_uses_each_stage_nominal_and_selected_size(self):
        d = plan('inner', dict(name='raw', selected_nominal_mm=29, **grade('IT16', 'symmetric')),
                 output('rough', 5, **grade('IT11', 'lower_zero')),
                 output('finish', .5, nominal_mm=36, **band('H7')))
        q = allowance(d)
        a, b, _ = q['stages']
        self.assertEqual(a['theoretical_nominal_mm'], '30.5')
        self.assertEqual(a['grade']['through_mm'], '30')
        self.assertEqual(a['limits_mm'], ['28.35', '29.65'])
        self.assertEqual(b['grade']['through_mm'], '50')
        self.assertEqual(b['nominal_diameter_allowance_mm'], '6.5')
        self.assertEqual(q['status'], 'review_only')

    def test_single_side_input_retains_offsets_without_summing_cut_extrema(self):
        d = shaft()
        row = d['stages'][-1]
        del row['diameter_allowance_mm']
        row.update(radial_allowance_mm=.1, max_offset_mm=.01, stock_mm=[.07, .13])
        d['stages'][-2]['max_offset_mm'] = .005
        q = allowance(d)
        self.assertEqual(q['status'], 'hold')
        self.assertEqual(q['issues'][0]['kind'], 'insufficient_stock')
        self.assertEqual(q['cuts'][-1]['radial_stock_mm'], ['0.0675', '0.124'])
        self.assertEqual(q['stages'][1]['to_final']['max_offset_sum_mm'], '0.015')
        self.assertEqual(q['stages'][1]['to_final']['radial_stock_mm'], ['0.6335', '0.779'])

    def test_known_after_unknown_is_checked_without_bridging_or_defaulting(self):
        d = shaft()
        d['stages'][1] = output('unknown', 2, unknown_limits=True)
        q = allowance(d)
        self.assertEqual(q['status'], 'hold')
        self.assertEqual(q['issues'], [dict(kind='unknown_limits', stage='unknown')])
        self.assertNotIn('limits_mm', q['stages'][1])
        self.assertEqual([x['after'] for x in q['cuts']], ['grind'])
        d['stages'][-1]['table']['reference'] = 'GB/T 1800.2-2009'
        r = allowance(d)
        self.assertEqual(r['issues'][-1]['kind'], 'unresolved_zone')
        self.assertNotIn('radial_stock_mm', r['stages'][0]['to_final'])
        self.assertEqual(r['cuts'], [])

    def test_existing_reference_does_not_redefine_input_limits(self):
        d = shaft()
        d['stages'][1]['reported'] = dict(basis='旧卡', nominal_mm=26.5,
                                           limits_mm=[26.25, 26.5], deviations_mm=[0, -.21])
        q = allowance(d)
        self.assertEqual(q['status'], 'hold')
        self.assertEqual(q['stages'][1]['limits_mm'], ['26.29', '26.5'])
        self.assertEqual(q['stages'][1]['reported']['deviations_mm'], ['0', '-0.21'])
        self.assertEqual({x['field'] for x in q['issues']}, {'deviations_mm', 'limits_mm'})
        d['stages'][1]['reported'].update(limits_mm=[26.29, 26.5], deviations_mm=[-.21, 0])
        self.assertEqual(allowance(d)['status'], 'review_only')

    def test_nominal_stock_does_not_guarantee_cleanup(self):
        d = shaft()
        d['stages'][2] = output('turn', 1.3, **grade('IT12', 'upper_zero'))
        q = allowance(d)
        self.assertEqual(q['status'], 'hold')
        self.assertEqual(q['issues'][-1], dict(kind='no_positive_stock', after='grind', lower_mm='-0.0015'))

    def test_missing_or_ambiguous_data_are_rejected(self):
        for i, extra in [(0, dict(max_offset_mm=0)), (0, dict(deviations_mm=[.1, -.1])),
                         (1, dict(radial_allowance_mm=1)), (1, dict(max_offset_mm=-.01)),
                         (1, dict(grade=dict(code='IT12', reference='GB/T 1800.1-2020'))),
                         (2, dict(grade=dict(code='IT9', reference='试算', placement='upper_zero'))),
                         (2, dict(nominal_mm=18)), (2, dict(deviations_mm=[0, 0])),
                         (2, dict(reported=dict(basis='表'))), (2, dict(name='rough')),
                         (2, dict(selected_nominal_mm=35)), (3, dict(nominal_mm=0)),
                         (3, dict(diameter_allowance_mm=0)), (3, band('H7'))]:
            d = shaft()
            d['stages'][i].update(extra)
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                allowance(d)
        with self.assertRaises(ValueError):
            allowance(plan('inner', dict(name='drill', unknown_limits=True),
                           output('ream', 25, nominal_mm=25, **band('H8'))))


def direct_plan(surface, before, after, offset=0):
    data = plan(surface, dict(name='A', nominal_mm=48, deviations_mm=before),
                dict(name='B', nominal_mm=48, deviations_mm=after, max_offset_mm=offset))
    data['input_mode'] = 'diameters'
    return data


class CardDiameterTests(TestCase):
    def test_equal_basic_diameters_are_not_a_cut_specification(self):
        d = direct_plan('outer', [-.062, 0], [-.016, 0])
        before = deepcopy(d)
        result = allowance(d)
        self.assertEqual(d, before)
        self.assertEqual(result['status'], 'hold')
        self.assertEqual(result['cuts'][0]['cleanup'], dict(
            state='some_inputs_fail', best_mm='0.008', worst_input_best_target_mm='-0.023', worst_mm='-0.031'))
        self.assertEqual(result['issues'], [dict(kind='no_positive_stock', after='B', lower_mm='-0.031')])
        self.assertEqual(result['stages'][1]['nominal_diameter_allowance_mm'], '0')
        self.assertNotIn('planned_diameter_allowance_mm', result['stages'][1])
        self.assertNotIn('allowance_adjustment_mm', result['stages'][1])

    def test_symmetric_cases_include_contact_at_each_boundary(self):
        for inside in (True, False):
            def flip(v):
                return [-v[1], -v[0]] if inside else v
            for low, high, offset, state in [
                    (-.01, 0, 0, 'no_pair'), (-.01, .01, 0, 'some_inputs_fail'),
                    (.01, .02, .005, 'some_inputs_fail'), (.01, .03, .00499, 'target_dependent'),
                    (.03, .04, .005, 'target_dependent'), (.03, .04, .004999, 'all_pairs')]:
                p = direct_plan('inner' if inside else 'outer', flip([low, high]), flip([0, .02]), offset)
                with self.subTest(surface=p['surface'], low=low, state=state):
                    r = allowance(p)
                    cut = r['cuts'][0]
                    self.assertEqual(cut['cleanup']['state'], state)
                    self.assertEqual(cut['cleanup']['worst_mm'], cut['radial_stock_mm'][0])
                    self.assertEqual(r['status'] == 'review_only', state == 'all_pairs')

    def test_reversed_card_is_measurable_without_inventing_a_planned_cut(self):
        d = direct_plan('outer', [0, .02], [0, .03])
        d['stages'][1].update(nominal_mm=49, reported=dict(
            basis='card', removal=dict(measure='radial', nominal_mm=.5)))
        r = allowance(d)
        self.assertEqual(r['stages'][1]['nominal_diameter_allowance_mm'], '-1')
        self.assertEqual(r['cuts'][0]['cleanup']['state'], 'no_pair')
        self.assertEqual(r['cuts'][0]['cleanup']['best_mm'], '-0.49')
        self.assertEqual([x['kind'] for x in r['issues']], ['no_positive_stock', 'reported_removal'])

    def test_positive_cleanup_does_not_excuse_insufficient_grinding_stock(self):
        d = direct_plan('inner', [-.3, -.2], [0, .015], .02)
        d['stages'][1]['stock_mm'] = [.081, .18]
        r = allowance(d)
        self.assertEqual(r['cuts'][0]['cleanup']['state'], 'all_pairs')
        self.assertEqual(r['cuts'][0]['radial_stock_mm'], ['0.08', '0.1775'])
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['issues'][0]['kind'], 'insufficient_stock')

    def test_unknown_limits_block_local_pairs_but_leave_other_checks_intact(self):
        d = direct_plan('outer', [.22, .24], [-.05, 0], .01)
        d['stages'][1:1] = [dict(name='X', nominal_mm=48.2, unknown_limits=True, max_offset_mm=.03),
                            dict(name='Y', nominal_mm=48.1, max_offset_mm=.02, deviations_mm=[0, .07])]
        r = allowance(d)
        self.assertEqual(r['status'], 'hold')
        self.assertEqual([c['after'] for c in r['cuts']], ['B'])
        self.assertEqual(r['cuts'][0]['cleanup']['worst_mm'], '0.04')
        self.assertEqual(r['stages'][0]['to_final']['radial_stock_mm'], ['0.05', '0.205'])

    def test_direct_and_back_calculated_schedules_give_the_same_limits(self):
        d = shaft()
        r = allowance(d)
        d['input_mode'] = 'diameters'
        for row, target in zip(d['stages'], r['stages']):
            row.pop('selected_nominal_mm', None)
            row.pop('diameter_allowance_mm', None)
            row['nominal_mm'] = target['nominal_mm']
        t = allowance(d)
        self.assertEqual(t['cuts'], r['cuts'])
        self.assertEqual(t['issues'], r['issues'])
        self.assertEqual(t['stages'][0]['to_final'], r['stages'][0]['to_final'])

    def test_direct_card_cannot_overrule_a_failed_cut_before_a_keyseat_transfer(self):
        d = direct_plan('inner', [0, .02], [0, .01])
        d['keyseat'] = dict(feature='K', section='center', cut_after='A', floor_preserved=True,
                            width_mm=[8, 8.01], control=dict(measure='across_bore', limits_mm=[51, 51.2]),
                            target=dict(measure='across_bore', limits_mm=[51, 51.3]))
        r = allowance(d)
        self.assertEqual(r['keyseat']['unconfirmed_cut'], ['B'])
        self.assertNotIn('dimensional_window_mm', r['keyseat'])

    def test_reject_mixed_modes_and_invalid_direct_rows(self):
        for extra in [dict(input_mode='auto'), dict(input_mode=True), dict(input_mode='allowances')]:
            d = direct_plan('inner', [-.12, -.09], [0, .03])
            d.update(extra)
            with self.assertRaises(ValueError):
                allowance(d)
        for idx, key, v in [(0, 'selected_nominal_mm', 49), (1, 'radial_allowance_mm', .1),
                            (1, 'diameter_allowance_mm', .2), (1, 'max_offset_mm', -.1),
                            (0, 'nominal_mm', 0), (0, 'nominal_mm', None), (1, 'max_offset_mm', None)]:
            d = direct_plan('inner', [-.12, -.09], [0, .03])
            if v is None:
                del d['stages'][idx][key]
            else:
                d['stages'][idx][key] = v
            with self.subTest(idx=idx, key=key), self.assertRaises(ValueError):
                allowance(d)
