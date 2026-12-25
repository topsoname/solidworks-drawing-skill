"""Invented two-state and multi-state cards on independently observed turned solids."""
from copy import deepcopy
from unittest import TestCase

from process_rough_limits import GRADE, rough_limits
from process_stock_schedule import check_cards, wall_regions
from process_turning_sheet import _nominal
from test_process_deferred_cone import trial
from test_process_rough_limits import control


def card(d=20, surface='outer', **kw):
    finish = dict(name='finish', nominal_mm=d, deviations_mm=[-.08, .04], max_offset_mm=.05)
    return dict(surface=surface, basis='试算表', stages=[finish], **kw)


def specimen(*cards, reverse=False):
    a = control()
    a['gap'] = trial(reverse, cylinder=True)['gap']
    del a['deferred']
    if cards:
        a['diameter_cards'] = list(cards)
    return a


def precheck(a):
    job = dict(request=a['drawing'], verify={k:v for k,v in a.items() if k != 'drawing'})
    plan = {}
    issues = _nominal(job, plan)
    return issues, plan['diameter_cards']


class Readback(TestCase):
    def test_both_registrations_bind_the_same_wall_without_retyping_the_printed_value(self):
        for reverse in [False, True]:
            a = specimen(card(), reverse=reverse)
            source = deepcopy(a)
            points, preview = precheck(a)
            out = rough_limits(a)
            self.assertEqual((points, out['checkpoints']), ([], []))
            self.assertEqual(source, a)
            self.assertEqual(out['radial'][0]['range_mm'], ['1.9', '2.1'])
            record, = out['diameter_cards']['reports']
            self.assertEqual(record['schedule'], preview['reports'][0]['schedule'])
            self.assertEqual(record['walls'][0]['interval_mm'], [3., 27.])
            self.assertEqual((record['view'],record['name'],record['face']), ('long','diameter',1))
            cut, = record['schedule']['cuts']
            self.assertEqual(cut['radial_stock_mm'], ['1.83', '2.19'])
            self.assertEqual(cut['diameter_difference_mm'], ['3.76', '4.28'])
            self.assertFalse(out['guaranteed'] or out['released'] or out['approved'])

    def test_later_operation_cannot_escape_a_failed_cut_or_change_the_rough_diameter(self):
        c = card()
        c['stages'][0]['stock_mm'] = [.6, 1.4]
        c['stages'].insert(0,dict(name='turn', nominal_mm=21, deviations_mm=[-.1,.1],
                                  max_offset_mm=.1))
        a = specimen(c)
        first, preview = precheck(a)
        point, = first
        out = rough_limits(a)
        item, = out['checkpoints']
        self.assertEqual(item['issues'], point['issues'])
        self.assertEqual(item['issues'][0]['kind'], 'insufficient_stock')
        self.assertEqual(item['issues'][0]['after'], 'finish')
        self.assertEqual((item['face'], item['name'], item['view']), (1, 'diameter', 'long'))
        self.assertIn('selected_edges', item)
        self.assertIn('24', item['printed'])
        self.assertTrue(out['nominal_meets'])
        self.assertFalse(out['complete'])
        q = preview['reports'][0]['schedule']
        self.assertEqual(q['stages'][0]['to_final']['radial_stock_mm'], ['1.73', '2.29'])
        self.assertEqual(q['stages'][0]['limits_mm'], ['23.8', '24.2'])

    def test_crisscrossed_card_evidence_is_available_at_the_native_dimension(self):
        c=card()
        c['stages'][0]['reported']=dict(
            basis='reference', limits_mm=[19.92,20.04], radius_limits_mm=[9.96,10.01],
            removal=dict(measure='diameter',limits_mm=[3.88,4.16]))
        a=rough_limits(specimen(c))
        mark,=a['checkpoints']
        self.assertEqual((mark['view'],mark['name']),('long','diameter'))
        comparison,=mark['comparisons']
        self.assertEqual(comparison['conflicting_limits'],['upper'])
        self.assertEqual(comparison['possible_convention'],'corresponding_limits')
        self.assertEqual(comparison['diameter_from_reported_radius_mm'],['19.92','20.02'])

    def test_one_endpoint_explains_multiple_printed_differences(self):
        c = card()
        c['stages'][0]['reported'] = dict(basis='table',limits_mm=[19.92,20.069],
                                           width_mm=.149)
        a = specimen(c)
        start, _ = precheck(a)
        end = rough_limits(a)['checkpoints']
        self.assertNotIn('name',start[0])
        self.assertEqual((end[0]['view'],end[0]['name']),('long','diameter'))
        for item in (start[0],end[0]):
            self.assertEqual(item['face'],1)
            self.assertEqual(len(item['issues']),2)
            check, = item['comparisons']
            q = check['card_arithmetic']
            self.assertTrue(q['width']['matches_card'])
            self.assertEqual((q['above_upper_mm'],q['below_lower_mm']),('0.029','0'))
        self.assertEqual(start[0]['comparisons'],end[0]['comparisons'])

    def test_missing_or_stale_evidence_never_becomes_zero_tolerance(self):
        c = card()
        del c['stages'][0]['deviations_mm']
        c['stages'][0]['unknown_limits'] = True
        a = specimen(c)
        t = rough_limits(a)
        self.assertEqual(t['checkpoints'][0]['issues'][0]['kind'], 'unknown_limits')
        self.assertEqual(t['diameter_cards']['reports'][0]['schedule']['cuts'], [])
        c.update(finished_digest='c'*64, finished_config='another')
        q = rough_limits(a)
        self.assertEqual(q['checkpoints'][0]['kind'], 'card_product')
        self.assertEqual(q['diameter_cards']['reports'], [])
        for bad in [card(20, 'inner'), card(18), card(rough_diameter_mm=26)]:
            self.assertEqual(rough_limits(specimen(bad))['checkpoints'][0]['kind'], 'unmatched_card')

    def test_taper_is_separate_and_does_not_use_its_large_endpoint(self):
        a = control()
        a['diameter_cards'] = [card()]
        pre, _ = precheck(a)
        post = rough_limits(a)
        self.assertEqual(post['wall_regions'][0]['role'], 'deferred_taper')
        for p in [pre[0], post['checkpoints'][0]]:
            self.assertEqual(p['kind'], 'unmatched_card')
            self.assertEqual(p['reason'], 'deferred_taper')
        self.assertEqual(post['diameter_cards']['reports'], [])
        self.assertEqual(post['deferred'][0]['diameter_mm'], '24')

    def test_malformed_inputs_and_duplicate_drawing_reference(self):
        for c in [dict(card(), stages=[]), dict(card(), offset=0), card(station_mm=True),
                  card(rough_diameter_mm=0), dict(card(), basis='')]:
            with self.subTest(c=c), self.assertRaises(ValueError):
                precheck(specimen(c))
        out = rough_limits(specimen(card(), card(station_mm=10)))
        self.assertEqual(out['checkpoints'][0]['kind'], 'duplicate_card')
        self.assertEqual(len(out['diameter_cards']['reports']), 1)


def span(lo, hi, d, target, face=1, surface='outer', role='wall'):
    return dict(face=face, surface=surface, target=target, role=role, interval_mm=[lo, hi],
                rough_mm='24', finished_mm=[d, d], name='D', view='side')


def run_card(cards, walls, route=None):
    gap = dict(finished_config='p', finished_digest='a'*64)
    return check_cards(cards, walls, route or {}, gap, GRADE)


class IsolatedLands(TestCase):
    def setUp(self):
        self.walls = [span(3, 8, 20, 6), span(9, 11, 16, 8, role='annular_groove'),
                      span(12, 19, 20, 10)]
        self.route = dict(recesses=[dict(product_face=8, role='annular_groove',
                                         same_diameter=True, lip_mm=[8,12], restore_diameter_mm=20)])

    def test_only_two_proved_lips_join_the_selection_never_the_floor(self):
        r = run_card([card()], self.walls, self.route)
        self.assertTrue(r['complete'])
        self.assertEqual([w['target'] for w in r['reports'][0]['walls']], [6, 10])
        q = run_card([card(16)], self.walls, self.route)
        self.assertEqual(q['checkpoints'][0]['reason'], 'annular_groove')
        self.assertEqual(q['reports'], [])
        for change in [dict(same_diameter=False), dict(lip_mm=[8,13]),
                       dict(restore_diameter_mm=19), dict(role='controlled_neck')]:
            route = dict(recesses=[dict(self.route['recesses'][0], **change)])
            out = run_card([card()], self.walls, route)
            self.assertEqual(out['checkpoints'][0]['kind'], 'ambiguous_card')

    def test_station_resolves_only_a_real_interior_and_keeps_distinct_rough_faces(self):
        self.walls[-1]['face'] = 3
        t = run_card([card()], self.walls, self.route)
        self.assertEqual(t['checkpoints'][0]['kind'], 'ambiguous_card')
        t = run_card([card(station_mm=4),card(station_mm=14)], self.walls, self.route)
        self.assertEqual([r['face'] for r in t['reports']], [1,3])
        self.assertTrue(t['complete'])
        for x, why in [(8,'station_on_boundary'), (10,'annular_groove'),
                       (12,'station_on_boundary'), (21,'outside_straight_walls')]:
            q = run_card([card(station_mm=x)], self.walls, self.route)
            self.assertEqual(q['checkpoints'][0]['reason'], why)

    def test_shared_dimension_name_does_not_merge_faces_or_move_between_sides(self):
        rows = [dict(face=i, side='inner', name='D', view='side', printed_mm='24') for i in (1,2)]
        zones = dict(D=[dict(usual, kind=4002, diameters_mm=usual['finished_mm']) for usual in
                        [span(3, 8, 28, 6), span(11, 20, 28, 10, face=2)]])
        pairs = {1:dict(targets=[6],finished_mm=28),2:dict(targets=[10],finished_mm=28)}
        walls = wall_regions(rows, zones, pairs, set(), {})
        self.assertEqual(len(walls),2)
        c = card(28,'inner',station_mm=16)
        r = run_card([c],walls)['reports'][0]
        self.assertEqual((r['face'],r['walls'][0]['target']),(2,10))
        self.assertEqual(r['schedule']['cuts'][0]['radial_stock_mm'], ['1.81','2.17'])
        self.assertEqual(run_card([card(28,'outer')],walls)['reports'], [])
        pairs[2]['targets'] = [42]
        walls = wall_regions(rows, zones, pairs, set(), {})
        self.assertEqual(run_card([c],walls)['checkpoints'][0]['reason'], 'other_overlap')
