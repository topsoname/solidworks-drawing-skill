"""Synthetic operation edges. A projected coincidence is never sufficient."""
from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase

from process_edges import _attributes, matches, resolve
from process_stage import stage
from .test_process_compare import bore, keyway, plane, report
from .test_process_stage import plate, sleeve
from .test_process_layers import blind, blank_with_hole, counter_plan


def circle(d=9.74, z=10, angle=360):
    return [42, 'c', 10, 10, d, angle, 0, [], [], [0, 0, z]]


def blind_plan():
    route, after = blind()
    route['operations'][0]['highlight'] = 'red_thick'
    return stage(route, 'A', plate(), after, same_frame=True)['edge_plan']


class EdgeTests(TestCase):
    def test_highlight_is_optional_and_local_to_the_actual_work(self):
        data, after = blind()
        r = stage(data, 'A', plate(), after, same_frame=True)
        self.assertNotIn('edge_plan', r)
        data['operations'][0]['highlight'] = True
        self.assertEqual(stage(data, 'A', plate(), after, same_frame=True)['status'], 'hold')
        targets = blind_plan()
        self.assertEqual(len(targets), 1)
        self.assertEqual(targets[0]['feature'], 'h')
        self.assertEqual(targets[0]['extent'], [4, 10])
        self.assertEqual(targets[0]['center'], [0, 0, 10])

    def test_same_screen_circle_at_wrong_station_or_on_wrong_faces(self):
        target = blind_plan()[0]
        a, b = plate()['faces'][:2]
        wall = bore(4.87, start=4)
        edges = [wall, b]
        self.assertTrue(matches(target, circle(), edges))
        self.assertTrue(matches(target, circle(), edges[::-1]))
        for adjacent in [[wall, a], [b, b], [b], [b, dict(wall, rev=False)],
                         [b, bore(4.87, start=3)], [b, bore(4.87, x=.001)]]:
            self.assertFalse(matches(target, circle(), adjacent))
        for geom in [circle(d=9.75), circle(z=4), circle(z=9.99), circle(angle=180)]:
            self.assertFalse(matches(target, geom, edges))

    def test_each_shoulder_boundary_has_its_own_axial_origin(self):
        data = counter_plan()
        data['operations'][1]['highlight'] = 'red_thick'
        after = blank_with_hole(True)
        r = stage(data, 'B', blank_with_hole(), after, same_frame=True)
        mouth, shoulder = r['edge_plan']
        top = after['faces'][1]
        pilot, counter, floor = after['faces'][-3:]
        self.assertTrue(matches(mouth, circle(14), [top, counter]))
        self.assertTrue(matches(shoulder, circle(z=7), [pilot, floor]))
        self.assertFalse(matches(shoulder, circle(z=10), [pilot, top]))
        self.assertFalse(matches(shoulder, circle(14, 7), [counter, floor]))
        self.assertFalse(matches(mouth, circle(14, 7), [counter, floor]))

    def test_slot_work_and_later_bore_work_are_distinct(self):
        data = sleeve()
        for op in data['operations']:
            op['highlight'] = 'red_thick'
        outer = dict(bore(20.), rev=False)
        a = report(outer, bore())
        b = report(outer, *keyway())
        c = report(outer, *keyway(8.2))
        targets = stage(data, 'slot', a, b, same_frame=True)['edge_plan']
        self.assertEqual({r['role'] for r in targets}, {'side_minus', 'side_plus', 'floor'})
        for t in targets:
            p, q = t['segment']
            line = [0, 'l', 0, 0, 0, 0, 0, 0, q, p]
            self.assertEqual(sum(bool(matches(t, line, [face, b['faces'][1]]))
                                 for face in b['faces'][-3:]), 1)
            self.assertFalse(matches(t, line, [b['faces'][0], b['faces'][-3]]))
        (finish,) = stage(data, 'finish', b, c, same_frame=True)['edge_plan']
        self.assertLess(finish['sweep'], 360)
        self.assertEqual(finish['feature'], 'h')
        arc = circle(16.4, angle=finish['sweep'])
        self.assertTrue(matches(finish, arc, [c['faces'][1], c['faces'][3]]))
        self.assertFalse(matches(finish, circle(16.4), [c['faces'][1], c['faces'][3]]))

    def test_resolve_rejects_multiple_candidates_unresolved_faces_and_duplicate_targets(self):
        target = blind_plan()
        visible = SimpleNamespace(G={'L': {27: circle()}}, A={'L': {27: [1, 0]}}, E={'L': {27: 'real'}})
        scan = SimpleNamespace(faces=[plate()['faces'][1], bore(4.87, start=4)])
        roles = dict(h='L')
        self.assertEqual(resolve(target, roles, visible, scan)[0], ('L', 'real'))
        with self.assertRaises(ValueError):
            resolve(target+target, roles, visible, scan)
        duplicate = deepcopy(visible)
        duplicate.G['L'][5] = circle()
        duplicate.A['L'][5] = [0, 1]
        with self.assertRaises(ValueError):
            resolve(target, roles, duplicate, scan)
        for bad in ([-1, 0], [0, 0], [], [0, 999]):
            visible.A['L'][27] = bad
            with self.assertRaises(ValueError):
                resolve(target, roles, visible, scan)

    def test_variable_display_records_must_be_complete(self):
        data = [1, 2, 13, 14, 255, 0, -1, 3, -1, 0, 1, .3, .4, .5]
        other = [0, 0, 0, 0, -1, 1, -1, 0, 0]
        self.assertEqual(list(_attributes(['rim', None], data+other)),
                         [('rim', 255, 3), (None, 0, 1)])
        for invalid in ([], [0, .1], [0, -1], [0, 99], data+[0], data[:-1],
                        [*data[:10], float('nan')]):
            with self.assertRaises(ValueError):
                list(_attributes(['rim'], invalid))
