"""Verify source claims independently of the full closing range or inverse interval."""
from copy import deepcopy
from unittest import TestCase

from process_chain import chain
from process_route import review
from process_sequence import sequence
from .test_process_shaft import plan, shaft


def ground():
    return dict(terms=[['span', 1], ['rough', '-0.5'], ['finish', '0.5']],
                ranges={'rough': [28.4, 28.5], 'finish': [28.008, 28.024]},
                target=['23.907', '24.016'], solve='span')


def route():
    data = plan()
    mill, finish = data['operations']
    step = mill['steps'][0]
    del step['depth']
    step['across_shaft'] = ['24.153', '24.204']
    finish['steps'][0]['slot_target'] = dict(feature='K', across_shaft=ground()['target'])
    finish['chains'] = dict(span=dict(
        terms=ground()['terms'], target=ground()['target'],
        bind=dict(rough=['incoming', 'shaft', 'diameter'], finish=['outgoing', 'shaft', 'diameter'],
                  span=['incoming', 'K', 'across_shaft']),
        reported=dict(basis='独立复核', closed=ground()['target'], meets_target=True)))
    return data


class SourceReviewTests(TestCase):
    def test_width_fits_but_lower_endpoint_does_not(self):
        data = dict(terms=[['width', 1], ['parts', -2]],
                    ranges=dict(width=[41, 41.015], parts=[20.44, 20.47]),
                    target=['0.10', '0.18'],
                    reported=dict(basis='示例记录', closed=['.06', '.135'], meets_target=True))
        q = chain(data)
        self.assertEqual(q['budget'], '0.005')
        self.assertEqual(q['lower_margin'], '-0.04')
        self.assertEqual(q['upper_margin'], '0.045')
        self.assertTrue(q['reported']['closed_matches'])
        self.assertFalse(q['reported']['decision_matches'])
        self.assertFalse(q['feasible'])
        self.assertIn('下限不足 0.04', q['reason'])
        data['reported']['meets_target'] = False
        rejected = chain(data)
        self.assertTrue(rejected['reported']['decision_matches'])
        self.assertFalse(rejected['feasible'])

    def test_narrower_working_band_is_forward_checked_without_editing_the_input(self):
        data = dict(ground(), reported=dict(
            basis='工序卡', component=['24.16', '24.20'], closed=['23.914', '24.012'], meets_target=True))
        original = deepcopy(data)
        q = chain(data)
        self.assertTrue(q['feasible'])
        self.assertEqual(q['permitted'], ['24.153', '24.204'])
        self.assertEqual(q['closed'], ['23.907', '24.016'])
        self.assertEqual(q['reported']['recomputed_closed'], ['23.914', '24.012'])
        self.assertTrue(q['reported']['closed_matches'])
        self.assertEqual(data, original)
        data['reported']['component'] = ['24.1529', '24.209']
        q = chain(data)
        self.assertFalse(q['feasible'])
        self.assertTrue(q['calculated_feasible'])
        self.assertFalse(q['reported']['decision_matches'])
        self.assertFalse(q['reported']['closed_matches'])
        self.assertEqual(q['reported']['recomputed_closed'], ['23.9069', '24.021'])
        self.assertEqual(q['reported']['upper_margin'], '-0.005')
        self.assertEqual(q['reported']['lower_margin'], '-0.0001')

    def test_reverse_direction_and_grid_are_checked_separately(self):
        data = dict(terms=[['start', 1], ['cut', -1]], ranges=dict(start=[39.9, 40]),
                    target=[8, 8.3], solve='cut', increment='.01',
                    reported=dict(basis='小数位', component=['31.705', '31.9'], meets_target=True))
        q = chain(data)
        self.assertFalse(q['reported']['on_grid'])
        self.assertTrue(q['reported']['calculated_meets_target'])
        self.assertEqual(q['reported']['recomputed_closed'], ['8', '8.295'])
        self.assertFalse(q['feasible'])
        data['reported']['component'] = [31.71, 31.9]
        self.assertTrue(chain(data)['feasible'])
        narrow = chain(dict(data, increment='1'))
        self.assertFalse(narrow['feasible'])
        self.assertNotIn('closed', narrow)
        self.assertEqual(narrow['reported']['recomputed_closed'], ['8', '8.29'])
        impossible = chain(dict(data, target=[8, 8.01]))
        self.assertFalse(impossible['feasible'])
        self.assertNotIn('permitted', impossible)
        self.assertIn('上限超出', impossible['reason'])

    def test_reversed_source_and_false_rejection_are_visible(self):
        base = dict(terms=[['a', 1]], ranges=dict(a=[3, 5]))
        row = dict(basis='原表', closed=[5, 3])
        q = chain(dict(base, reported=row))
        self.assertEqual(q['reported']['closed'], ['5', '3'])
        self.assertFalse(q['feasible'])
        self.assertIn('颠倒', q['reason'])
        row = dict(basis='原表', meets_target=False)
        q = chain(dict(base, reported=row, target=[2, 6]))
        self.assertTrue(q['calculated_feasible'])
        self.assertFalse(q['feasible'])
        self.assertIn('结论', q['reason'])

    def test_invalid_references_and_missing_context(self):
        source = dict(basis='检查表', component=[23, 24])
        for item in [dict(ground(), reported=dict(basis='表')), dict(ground(), reported=None),
                     dict(ground(), reported=dict(source, meets_target='true')),
                     dict(ground(), reported=dict(source, component=[24, 23])),
                     dict(ground(), reported=dict(source, closed=[24])),
                     dict(ground(), reported=dict(source, units='inch')),
                     dict(terms=[['a', 1]], ranges=dict(a=[2, 4]), reported=source),
                     dict(terms=[['a', 1]], ranges=dict(a=[2, 4]), reported=dict(basis='表', meets_target=True))]:
            with self.assertRaises(ValueError):
                chain(item)

    def test_stage_readings_stay_separate_from_batch_extremes(self):
        data = route()
        scans = [shaft(), shaft(floor=9.955), shaft(28.016, 9.955)]
        r = sequence(data, scans, same_frame=True)
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        final = r['operations'][-1]
        check = final['chains']['span']
        self.assertIn('K', check['shared_keyseats'])
        self.assertTrue(check['reported']['decision_matches'])
        self.assertEqual(check['closed'], ['23.907', '24.016'])
        self.assertEqual(final['measured_chains']['span']['closed'], ['23.963', '23.963'])
        data['operations'][-1]['chains']['span']['reported']['closed'] = ['23.963', '23.963']
        self.assertIn('所报封闭环', review(data)['reason'])
        q = sequence(data, scans, same_frame=True)
        self.assertEqual(q['failed'], data['operations'][-1]['id'])
        self.assertEqual(len(q['operations']), 1)

    def test_first_failure_names_the_controlled_span_and_linked_depth(self):
        data = route()
        q = sequence(data, [shaft(28.5), shaft(28.5, 9.9029), shaft(28.008, 9.9029)], same_frame=True)
        self.assertEqual(q['failed'], data['operations'][0]['id'])
        self.assertIn('低于下限 0.0001', q['reason'])
        self.assertIn('高于上限 0.0001', q['reason'])
        self.assertLess(q['reason'].index('对侧母线跨距'), q['reason'].index('槽深'))

    def test_changed_input_and_goal_explain_a_plausible_but_unusable_solution(self):
        data = dict(terms=[['seat', 1], ['bush', 1], ['shank', -1]],
                    ranges=dict(seat=[19.5, 20.5], shank=[65, 65.1]), solve='bush', target=[1.5, 2],
                    reported=dict(basis='转录', component=[46.4, 46.8], closed=[1, 1.8], meets_target=True,
                                  ranges=dict(seat=[19.7, 20]), target=[1, 1.8]))
        original = deepcopy(data)
        q = chain(data)
        r = q['reported']
        self.assertEqual(data, original)
        self.assertEqual(q['budget'], '-0.6')
        self.assertFalse(q['calculated_feasible'])
        self.assertNotIn('permitted', q)
        self.assertFalse(q['feasible'])
        self.assertEqual(r['recomputed_closed'], ['0.8', '2.3'])
        self.assertFalse(r['givens_match'] or r['closed_matches'] or r['decision_matches'])
        self.assertEqual(r['changed_ranges']['seat']['closed_shift'], ['0.2', '-0.5'])
        self.assertEqual(r['changed_target']['original'], ['1.5', '2'])
        self.assertEqual(r['as_printed'], dict(closed=['1', '1.8'], closed_matches=True,
                                              target=['1', '1.8'], calculated_meets_target=True,
                                              decision_matches=True))

    def test_negative_shared_coefficient_moves_only_the_opposite_endpoint(self):
        q = chain(dict(terms=[['s', 1], ['w', -1.5], ['w', .5]], ranges=dict(s=[40.8, 41.25], w=[40, 40.4]),
                       reported=dict(basis='表', ranges=dict(w=[39.9, 40.4]), closed=[.4, 1.35])))
        r = q['reported']
        self.assertEqual(q['closed'], ['0.4', '1.25'])
        self.assertEqual(r['changed_ranges']['w']['closed_shift'], ['0', '0.1'])
        self.assertTrue(r['as_printed']['closed_matches'])
        self.assertFalse(r['closed_matches'])
        self.assertFalse(q['feasible'])

    def test_substitutions_are_flagged_even_if_their_effects_cancel(self):
        data = dict(terms=[['a', .5], ['b', -.5], ['c', 2], ['c', -2]],
                    ranges=dict(a=[5, 6], b=[3, 4], c=[1, 4]), target=[.5, 1.5])
        row = dict(basis='卡', closed=[.5, 1.5], meets_target=True,
                   ranges=dict(a=[6, 7], b=[4, 5], c=[2, 3]))
        q = chain(dict(data, reported=row))
        self.assertTrue(q['calculated_feasible'])
        self.assertFalse(q['feasible'])
        r = q['reported']
        self.assertTrue(r['decision_matches'] and r['closed_matches'])
        self.assertEqual(set(r['changed_ranges']), set('abc'))
        self.assertEqual(r['changed_ranges']['c']['closed_shift'], ['0', '0'])
        row.update(ranges=dict(c=[1, 4], a=['5.00', 6]), target=[.5, '1.50'])
        self.assertTrue(chain(dict(data, reported=row))['feasible'])
        row['target'] = [.6, 1.6]
        r = chain(dict(data, reported=row))['reported']
        self.assertFalse(r['as_printed']['decision_matches'])
        self.assertTrue(r['decision_matches'])
        self.assertFalse(r['givens_match'])

    def test_shoulder_limiting_a_clamp_is_checked_from_the_printed_sign(self):
        data = dict(terms=[['table', 1], ['jaw', -1], ['boss', -1]],
                    ranges=dict(table=[26.9, 27.2], jaw=[9.5, 10]), solve='boss', target=[4.5, 5.5],
                    reported=dict(basis='图样', component=[12.2, 12.4], closed=[4.5, 5.5],
                                  marking=dict(nominal=12, upper='.4', lower='-.2')))
        q = chain(data)
        self.assertFalse(q['feasible'])
        self.assertTrue(q['calculated_feasible'])
        d = q['reported']['marking']
        self.assertFalse(d['matches'] or d['feasible'])
        self.assertEqual(d['limits'], ['11.8', '12.4'])
        self.assertEqual(d['recomputed_closed'], ['4.5', '5.9'])
        self.assertEqual(d['upper_margin'], '-0.4')
        data['reported']['marking']['lower'] = '+.20'
        self.assertTrue(chain(data)['feasible'])

    def test_inverted_deviations_are_not_silently_sorted(self):
        row = dict(basis='终值', component=[25.5, 25.7], marking=dict(nominal=27, upper=.5, lower=.7))
        data = dict(terms=[['groove', 1], ['fork', -1], ['ring', -1]],
                    ranges=dict(fork=[24.5, 25], ring=[1.7, 2]), solve='groove',
                    target=[.5, 1.5], reported=row)
        q = chain(data)
        self.assertTrue(q['calculated_feasible'])
        self.assertFalse(q['feasible'])
        r = q['reported']
        self.assertEqual(r['recomputed_closed'], ['-1.5', '-0.5'])
        self.assertTrue(r['marking']['reversed'])
        self.assertEqual(r['marking']['limits'], ['27.7', '27.5'])
        self.assertNotIn('recomputed_closed', r['marking'])
        row.update(component=[27.5, 27.7], marking=dict(nominal=28, upper=-.3, lower=-.5))
        self.assertTrue(chain(data)['feasible'])
        row['marking']['lower'] = -.499
        q = chain(dict(data, increment='.01'))
        self.assertTrue(q['reported']['on_grid'])
        self.assertFalse(q['reported']['marking']['on_grid'])

    def test_direct_marking_and_target_only_replay(self):
        row = dict(basis='拟标', marking=dict(nominal=5, upper=0, lower=-.2))
        data = dict(terms=[['w', 1]], ranges=dict(w=[4.8, 5]), reported=row, target=[4.8, 5])
        self.assertTrue(chain(data)['feasible'])
        row.update(target=[4.9, 5], meets_target=False)
        q = chain(data)
        self.assertTrue(q['reported']['as_printed']['decision_matches'])
        self.assertFalse(q['reported']['decision_matches'])
        self.assertFalse(q['feasible'])
        row.clear()
        row.update(basis='仅标注', marking=dict(nominal=5, upper=0, lower=-.1))
        self.assertFalse(chain(data)['feasible'])

    def test_invalid_replay_cannot_invent_a_control_or_override_a_coupled_chain(self):
        for update in [dict(ranges={}), dict(ranges=[]), dict(ranges=dict(span=[1, 2])),
                       dict(ranges=dict(rough=[2, 1])), dict(target=[5, 4]), dict(ranges=dict(x=[2, 3])),
                       dict(marking=dict(nominal=1, upper=.2)), dict(marking=dict(nominal=True, upper=0, lower=0))]:
            with self.assertRaises(ValueError):
                chain(dict(ground(), reported=dict(basis='校对', component=[24.16, 24.2], **update)))
        with self.assertRaises(ValueError):
            chain(dict(terms=[['d', 1]], ranges={'d': [3, 4]}, reported=dict(basis='表', target=[3, 4])))
        data = route()
        data['operations'][-1]['chains']['span']['reported']['ranges'] = dict(rough=[28.4, 28.5])
        self.assertIn('关联量', review(data)['reason'])
