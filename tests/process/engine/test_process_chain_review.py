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
