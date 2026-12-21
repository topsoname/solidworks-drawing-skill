"""Support at a verified planar floor, independent of the plate thickness."""
from itertools import product
from math import pi, sqrt
from unittest import TestCase

from process_ball_gauge import on_paper, seated
from process_chain import bounds
from process_compare import geometry_signature
from process_route import review
from process_stage import stage
from process_through import _record, join
from .test_process_ball_gauge import ball
from .test_process_compare import bore, plane
from .test_process_layers import blind
from .test_process_stage import plate


def example(**kw):
    route, model = blind()
    g = dict(feature='h', contact='opposed_in_diameter', near=ball(6, -.591),
             far=dict(diameter=[4, 4], seat='flat_bottom'),
             bottom_depth=[6, 6], zero_correction=[-.02, .02])
    g['from'] = 'top'
    g.update(kw)
    route['operations'][0].update(ball_gauge=g, inspect_from=['top'])
    return route, model


def proof():
    d, model = example()
    result = stage(d, 'A', plate(), model, same_frame=True)
    if result['status'] != 'review_only':
        raise AssertionError(result.get('reason'))
    return result


class FloorTests(TestCase):
    def test_seated_ball_uses_the_floor_and_reuses_no_false_exit(self):
        r = proof()
        self.assertNotIn('through_edges', r)
        self.assertNotIn('breakthrough', r)
        self.assertNotIn('edge_plan', r)
        self.assertEqual([e['center'][2] for e in r['seat_edges']], [10, 4])
        g = r['ball_gauge']
        self.assertEqual(g['model']['wall'], '6')
        self.assertEqual(g['model']['diameter'], '9.74')
        self.assertEqual(g['inferred']['center_depths'][1], ['3.98', '4.02'])
        self.assertEqual(g['inferred']['over_balls'], ['6.591', '6.591'])
        self.assertEqual(g['inferred']['bottom_depth'], ['5.98', '6.02'])
        self.assertLess(float(g['model']['near_top_depth'][1]), 0)
        self.assertFalse(g['contact_verified'])

    def test_swapping_sizes_preserves_stack_but_not_contact_stations(self):
        a = seated(ball(7, 2), dict(diameter=[5, 5], seat='flat_bottom'),
                   [12, 12], bounds([0, 0]), bounds([12, 12]))
        b = seated(ball(5, 2), dict(diameter=[7, 7], seat='flat_bottom'),
                   [12, 12], bounds([0, 0]), bounds([12, 12]))
        self.assertEqual(a['diameter'], b['diameter'])
        self.assertNotEqual(a['center_depths'], b['center_depths'])
        self.assertEqual(a['center_difference'], ['4', '4'])

    def test_correlated_far_radius_and_depth_match_all_extremes(self):
        a, b, x, h = [5.95, 6.05], [4.98, 5.02], [1.92, 2.08], [10.8, 11]
        data = seated(dict(diameter=a, top_depth=x), dict(diameter=b, seat='flat_bottom'),
                      h, bounds([-.1, .1]), bounds([10, 12]))
        values = []
        for da, db, reading, depth in product(a, b, x, h):
            r = (da+db)/2
            z = depth-db/2-(reading+da/2)
            values.append(r+sqrt(r*r-z*z))
        lo, hi = map(float, data['diameter'])
        self.assertAlmostEqual(lo, min(values), places=10)
        self.assertAlmostEqual(hi, max(values), places=10)
        self.assertLessEqual(lo, min(values))
        self.assertGreaterEqual(hi, max(values))
        self.assertEqual(data['over_balls'], ['8.72', '9.08'])

    def test_rule_failures_do_not_reach_the_next_operation(self):
        for defect in ('tip', 'no_depth', 'back', 'two_heights', 'seat', 'zero',
                       'base', 'swap', 'uncertain_order', 'outside', 'diameter', 'through'):
            d, _ = example()
            op = d['operations'][0]
            step, g = op['steps'][0], op['ball_gauge']
            if defect == 'tip':
                step['point_angle'] = [145, 145]
            elif defect == 'no_depth':
                del g['bottom_depth']
            elif defect == 'back':
                op['inspect_from'] = ['base']
                g['from'] = 'base'
            elif defect == 'two_heights':
                g['far']['top_depth'] = [2, 2]
            elif defect == 'seat':
                g['far']['seat'] = 'tip'
            elif defect == 'zero':
                g['zero_correction'] = [-.101, 0]
            elif defect == 'base':
                g['bottom_depth'] = [6.08, 6.09]
            elif defect == 'swap':
                g['near']['top_depth'] = [0, .5]
            elif defect == 'uncertain_order':
                g['near']['top_depth'] = [-4, -3]
            elif defect == 'outside':
                g['near']['top_depth'] = [-3.1, -3]
            elif defect == 'diameter':
                g['near']['top_depth'] = [-1, -1]
            else:
                step['end'] = 'through'
                step.pop('depth')
            with self.subTest(defect=defect):
                r = review(d)
                self.assertEqual(r['status'], 'hold')
                self.assertEqual(r['pending'], ['B'])

    def test_contact_must_fit_both_input_and_model(self):
        from process_ball_gauge import bind
        g = dict(seat='flat_bottom', feature='h', end='+Z',
                 inferred=dict(balls=[['6', '6'], ['4', '4']]))
        with self.assertRaisesRegex(ValueError, '超出模型孔口'):
            bind(g, dict(h=dict(axis='Z', diameter=8,
                 flat_bottom=dict(depth=6, entry='+Z'))), {'Z': [0, 12]})
        d, m = example()
        face = next(f for f in m['faces'] if f['code'][0] == 4001 and f['code'][2][2] == 4)
        face['code'][1] -= 1
        self.assertEqual(stage(d, 'A', plate(), m, same_frame=True)['status'], 'hold')

    def test_native_rims_share_a_wall_and_side_view_confirms_the_same_floor(self):
        p = proof()
        targets = p['seat_edges']
        r = 4.87
        wall = bore(r, start=4)
        top = plane([0, 0, 1], [-32, -24, 10, 32, 24, 10], 64*48-pi*r*r)
        floor = plane([0, 0, 1], [-r, -r, 4, r, r, 4], pi*r*r)
        model = {}
        for i, item in enumerate((top, floor)):
            shape = [0, 'c', 145, 300, 2*r, 360, None, None, None, targets[i]['center']]
            _record(targets, [i, 2], [item, wall], shape, model)
        shown = {('+Z', 'h'): dict(faces=geometry_signature([top, wall]), xy_mm=[145, 300])}
        openings = join(targets, model, shown, 'F', 2)
        self.assertNotIn('exit_center', openings[0])
        edge = dict(view='R', form='flat_bottom', faces=geometry_signature([wall, floor]),
                    depth_mm=6, needs_review=False)
        g = p['ball_gauge']
        read = on_paper(g, openings, {'h': edge})
        self.assertEqual(read['depth_view'], 'R')
        self.assertEqual(read['floor_center'], [0, 0, 4])
        self.assertEqual(read['center_stations'][1], ['5.98', '6.02'])
        self.assertTrue(on_paper(g, openings, {'h': dict(edge, needs_review=True)})['needs_review'])
        for bad in (None, {}, {'h': dict(edge, view='F')}, {'h': dict(edge, faces='bad')},
                    {'h': dict(edge, depth_mm=6.001)}, {'h': dict(edge, form='drill_point')}):
            with self.assertRaises(ValueError):
                on_paper(g, openings, bad)
        model['h', True]['wall'] = 7
        with self.assertRaises(ValueError):
            join(targets, model, shown, 'F', 2)
