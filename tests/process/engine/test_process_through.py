"""The drawing shows a through hole. Apex travel is a separate setup check."""
from copy import deepcopy
from math import radians, tan
from unittest import TestCase

from process_route import review
from process_stage import stage
from process_through import _record, check, join
from .test_process_compare import bore, plane
from .test_process_guide import GUIDE
from .test_process_route import REAM, TAP
from .test_process_stage import plan, plate


def route(**changes):
    d = plan()
    t = d['operations'][0]['steps'][0]
    spec = dict(tool_diameter=[9.72, 9.74], point_angle=[90, 90],
                approach=[1, 2], full_exit=[.2, .8], clear_below=[7, 8], min_gap=1)
    t['breakthrough'] = dict(spec, **changes)
    return d


def result(d):
    r = review(d)
    if r['status'] != 'review_only':
        raise AssertionError(r.get('reason'))
    return r['operations'][0]['changes'][0]['breakthrough']


class ThroughTests(TestCase):
    def test_exit_referenced_clearance_does_not_add_wall_tolerance_twice(self):
        d = route()
        before = deepcopy(d)
        a = result(d)
        self.assertEqual(a['point_height'], ['4.86', '4.87'])
        self.assertEqual(a['tip_beyond_back'], ['5.06', '5.67'])
        self.assertEqual(a['backing']['remaining'], ['1.33', '2.94'])
        self.assertEqual(a['total_travel'], ['16.04', '17.69'])
        self.assertEqual(d, before)
        self.assertFalse(a['released'])
        row = review(d)['operations'][0]
        self.assertNotIn('h', row['depths'])
        self.assertEqual(set(row['outgoing']['h']), {'kind', 'entry', 'diameter', 'end', 'xy'})
        self.assertNotIn('breakthrough', review(d)['operations'][1]['changes'][0])

    def test_fixed_apex_uses_thick_wall_for_cut_and_thin_wall_for_collision(self):
        a = result(route(tip_from_entry=[15.09, 15.64], min_gap=1.34))
        self.assertEqual(a['full_exit'], ['0.2', '0.8'])
        self.assertEqual(a['backing']['remaining'], ['1.34', '2.93'])
        self.assertEqual(a['total_travel'], ['16.09', '17.64'])
        for z in ([15.08999, 15.64], [15.09, 15.64001]):
            self.assertEqual(review(route(tip_from_entry=z))['status'], 'hold')
        d = route(tip_from_entry=[15.09, 15.64], min_gap=1.34001)
        self.assertIn('背面障碍', review(d)['reason'])

    def test_breakout_unknown_clearance_and_zero_contact(self):
        d = route(full_exit=[0, 0], clear_below=[4.87, 5], min_gap=0)
        self.assertEqual(review(d)['status'], 'hold')
        spec = d['operations'][0]['steps'][0]['breakthrough']
        del spec['clear_below'], spec['min_gap']
        self.assertEqual(result(d)['backing']['status'], 'unknown')
        del d['planes']
        self.assertIn('壁厚', review(d)['reason'])

    def test_independent_feed_limits_and_one_pass(self):
        for dia, angle, w, start, stop in [(12, 118, 46, 1, 2), (8, 120, 22, 0, 1)]:
            spec = dict(tool_diameter=[dia]*2, point_angle=[angle]*2, approach=[start]*2,
                        full_exit=[stop]*2, rpm=[350, 600], feed_per_rev=[.12, .25])
            value = check(spec, dict(end='through', diameter=[dia, dia+.3]), (w, w))
            length = w+start+stop+dia/(2*tan(radians(angle/2)))
            lo, hi = map(float, value['feed_seconds'])
            self.assertLessEqual(lo, 60*length/(600*.25))
            self.assertGreaterEqual(hi, 60*length/(350*.12))
            self.assertAlmostEqual(lo, 60*length/(600*.25), 7)
            self.assertAlmostEqual(hi, 60*length/(350*.12), 7)

    def test_invalid_setup_cannot_complete_that_step(self):
        for kw in (dict(rpm=[500, 500]), dict(feed_per_rev=[.12, .14]),
                   dict(tool_diameter=[9, 9.81]), dict(point_angle=[75, 180]),
                   dict(full_exit=[-.2, .2]), dict(approach=[-1, 1]),
                   dict(min_gap=-1), dict(clear_below=[2, 1]), dict(depth=[1, 1])):
            r = review(route(**kw))
            self.assertEqual((r['status'], r['operations']), ('hold', []), kw)
        for key in ('clear_below', 'min_gap', 'tool_diameter', 'point_angle', 'approach', 'full_exit'):
            d = route()
            del d['operations'][0]['steps'][0]['breakthrough'][key]
            self.assertEqual(review(d)['status'], 'hold')

    def test_guide_and_travel_have_independent_diameters(self):
        d = route()
        first = d['operations'][0]['steps'][0]
        first['guide'] = deepcopy(GUIDE)
        a = review(d)['operations'][0]['changes'][0]
        self.assertEqual(a['guide']['end_at'], 'exit')
        self.assertNotEqual(a['guide']['guided_diameter'], a['breakthrough']['tool_diameter'])
        first.update(end='blind', depth=[2, 3])
        self.assertIn('直通孔', review(d)['reason'])

    def test_later_cut_must_not_erase_the_edge_evidence(self):
        for extra in (REAM, TAP, {'method': 'face', 'feature': 'top',
                                   'from': 'base', 'size': [8, 8.1]}):
            d = route()
            d['operations'][0]['steps'].append(deepcopy(extra))
            self.assertEqual(review(d)['status'], 'hold')
        d = route()
        spec = d['operations'][0]['steps'][0].pop('breakthrough')
        d['operations'][0]['steps'].append(dict(REAM, breakthrough=spec))
        self.assertIn('钻孔工步', review(d)['reason'])

    def test_reverse_setup_recomputes_with_actual_plate_and_keeps_drill_spec(self):
        for reverse in (True, False):
            d = route(tip_from_entry=[15.09, 15.64])
            if reverse:
                d['planes'].update(top='-Z', base='+Z')
            r = stage(d, 'A', plate(), plate(bore(4.87)), same_frame=True)
            self.assertEqual(r['status'], 'review_only', r.get('reason'))
            self.assertEqual(r['changes'][0]['breakthrough']['wall'], ['9.98', '10.02'])
            self.assertEqual(r['breakthrough']['h']['wall'], ['10', '10'])
            self.assertEqual(r['breakthrough']['h']['full_exit'], ['0.22', '0.78'])
            a, b = r['through_edges']
            self.assertEqual(a['center'][2], 0 if reverse else 10)
            self.assertEqual(b['center'][2], 10 if reverse else 0)
            self.assertEqual((a['entry'], b['entry']), (d['planes']['top'], d['planes']['base']))
            self.assertNotIn('edge_plan', r)
            self.assertNotIn('depth_views', r)

    def test_native_rims_require_opposite_normals_and_same_cylindrical_face(self):
        r = stage(route(), 'A', plate(), plate(bore(4.87)), same_frame=True)
        targets, model = r['through_edges'], {}
        for i, (z, sign) in enumerate(((10, 1), (0, -1))):
            face = plane([0, 0, sign], [-32, -24, z, 32, 24, z], 2400)
            geom = [0, 'c', 20., 15., 9.74, 360., 0., None, None, [0., 0., z]]
            wrong = dict(face, props=[0, 0, -sign])
            _record(targets, [i, 4], [wrong, bore(4.87)], geom, model)
            self.assertEqual(len(model), i)
            _record(targets, [i, 4], [face, bore(4.87)], geom, model)
            with self.assertRaises(ValueError):
                _record(targets, [4, i], [bore(4.87), face], geom, model)
        visible = {('+Z', 'h'): model['h', False]}
        records = join(targets, model, visible, 'F', 1)
        self.assertEqual(records[0]['wall_mm'], 10)
        self.assertEqual(records[0]['exit_source'], 'model')
        for bad in (dict(wall=5), dict(plane=0), dict(xy_mm=[20, 16]),
                    dict(center=[0, 0, 20]), dict(center=[1, 0, 0]), dict(diameter=9.71)):
            changed = deepcopy(model)
            changed['h', True].update(bad)
            with self.assertRaises(ValueError):
                join(targets, changed, visible, 'F', 1)
        for shown in ({}, {('+Z', 'h'): model['h', True]}):
            with self.assertRaises(ValueError):
                join(targets, model, shown, 'F', 1)
