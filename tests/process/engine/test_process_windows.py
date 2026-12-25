"""Independent scans for windows, blind recesses and a second solid behind a face."""
from collections import defaultdict
from copy import deepcopy
from fractions import Fraction as Q
from math import dist
from unittest import TestCase

from process_body_pair import contact, outline
from process_compare import geometry_signature
from process_facets import shell
from process_projection import frames
from process_visibility import _view, project
from .test_process_material import solid
from .test_process_visibility import SETUP


def rectangle(x, y, w, h):
    return [(x, y), (x+w, y), (x+w, y+h), (x, y+h)]


def frame(*openings, floor=0):
    """CCW rectangular profiles. Area, outward normal and edge use are independent."""
    outside = rectangle(0, 0, 10, 8)
    rows, faces = defaultdict(list), []

    def side(n, a, *rings):
        pts = [p for path in rings for p in path]
        bounds = [f(x) for f in (min, max) for x in zip(*pts)]
        face = dict(j=len(faces), props=n, code=[4001, a, bounds])
        for path in rings:
            for a, b in zip(path, path[1:]+path[:1]):
                rows[tuple(sorted((a, b)))].append(geometry_signature([face]))
        faces.append(face)

    def level(poly, z):
        return [(x, y, z) for x, y in poly]

    def area(poly):
        return dist(*poly[:2])*dist(*poly[1:3])

    missing = sum(map(area, openings))
    side([0, 0, 1], 80-missing, level(outside, 4), *(level(p, 4) for p in openings))
    if floor:
        side([0, 0, -1], 80, level(outside, 0))
        for p in openings:
            side([0, 0, 1], area(p), level(p, floor))
    else:
        side([0, 0, -1], 80-missing, level(outside, 0), *(level(p, 0) for p in openings))
    for i, poly in enumerate((outside, *openings)):
        z = floor if i else 0
        for a, b in zip(poly, poly[1:]+poly[:1]):
            d = dist(a, b)
            sign = -1 if i else 1
            n = [sign*(b[1]-a[1])/d, sign*(a[0]-b[0])/d, 0]
            side(n, (4-z)*d, level([a, b], z)+level([b, a], 4))
    edges = [dict(ends=[list(a), list(b)], faces=ids, length_mm=dist(a, b))
             for (a, b), ids in rows.items()]
    return dict(action='inspect', config='fixture', model_digest='f'*64,
                faces=faces, issues=[], holes=[], planar_edges=edges)


OPENING = rectangle(2, 2, 5, 4)


class WindowTests(TestCase):
    def test_through_window_has_two_rims_and_no_model_bridges(self):
        src = frame(OPENING)
        proof = project(src, SETUP)
        self.assertEqual(proof['material']['solids'], [
            dict(vertices=16, edges=24, faces=10, volume_mm3='240')])
        upper = geometry_signature(src['faces'][:1])
        analysis = proof['face_projection']
        face = analysis['faces'][upper]['normal_view']
        self.assertEqual(face['area_mm2'], ['60', '60'])
        inner, = face['inner_outlines']
        self.assertEqual(len(inner), 4)
        self.assertEqual(inner[0]['x_mm'], ['2', '2'])
        self.assertEqual(inner[0]['y_mm'], ['2', '2'])
        self.assertEqual(len(face['face_outline']), 4)
        self.assertEqual(len(proof['views']['U']['strokes']), 8)
        self.assertEqual([r['between_mm3'] for r in analysis['thickness']], ['80', '80', '0'])

    def test_pocket_floor_can_be_invisible_to_the_top_projection(self):
        blind, through = frame(OPENING, floor=1), frame(OPENING)
        data = project(blind, SETUP, through, same_frame=True)
        volume = data['material']
        self.assertEqual(volume['common_mm3'], '240')
        self.assertEqual(volume['removed_mm3'], '20')
        self.assertEqual(volume['added_mm3'], '0')
        self.assertEqual(data['distinguishing_views'], ['F', 'R', 'B', 'L', 'D'])
        self.assertFalse(data['views']['U']['changes'])
        self.assertEqual(project(blind, SETUP)['face_projection']['thickness'][2]
                         ['footprint_mm2'], '80')

    def test_shared_surfaces_exclude_the_removed_opening(self):
        before, after = frame(), frame(OPENING)
        data = project(before, SETUP, after, same_frame=True)['material']
        top = data['before_faces'][geometry_signature(before['faces'][:1])]
        self.assertEqual(top['common_fraction'], '0.75')
        retained = data['after_faces'][geometry_signature(after['faces'][:1])]
        self.assertEqual(retained['common_fraction'], '1')
        self.assertEqual(data['removed_mm3'], '80')

    def test_two_nonparallel_openings_survive_order_and_winding_changes(self):
        src = frame(rectangle(1, 1, 2, 2), [(5, 3), (6, 1), (8, 2), (7, 4)])
        data = project(src, SETUP)
        self.assertEqual(data['material']['solids'][0]['volume_mm3'], '284')
        top = data['face_projection']['faces'][geometry_signature(src['faces'][:1])]
        self.assertEqual(top['normal_view']['area_mm2'], ['71', '71'])
        self.assertEqual(len(top['normal_view']['inner_outlines']), 2)
        other = deepcopy(src)
        other['planar_edges'].reverse()
        for e in other['planar_edges']:
            e['ends'].reverse()
            e['faces'].reverse()
        other['faces'].reverse()
        self.assertEqual(project(other, SETUP), data)

    def test_second_body_is_visible_through_a_window_but_not_a_blind_floor(self):
        back = solid(rectangle(3, 3, 2, 2), floor=-2, height=lambda x, y: -1)
        for edge, sides in back[1].items():
            back[1][edge] = tuple(sides)
        for floor, style in ((0, 'visible'), (1, 'hidden')):
            body = shell(frame(OPENING, floor=floor))
            view = _view([outline([body, back])], frames(SETUP)['U'])
            ink = [r['style'] for r in view['strokes'] if Q(r['edge_mm'][0][2]) == -1]
            self.assertEqual(ink, [style]*4)

    def test_contact_is_limited_to_support_material_in_either_order(self):
        plate = shell(frame(OPENING))
        bridge = solid(rectangle(1, 3, 8, 2), floor=4, height=lambda x, y: 6)
        # One unit of support on the left, two on the right, both two wide.
        for parts in ([bridge, plate], [plate, bridge]):
            result = contact(parts)
            self.assertEqual(result['kind'], 'face')
            patch, = result['patches']
            self.assertEqual(patch['area_mm2'], ['6', '6'])
            self.assertEqual(set(patch['fractions']), {'0.1', '0.375'})

    def test_coplanar_bottom_of_a_smaller_insert_is_not_a_contact_patch(self):
        plate = shell(frame(OPENING))
        insert = solid(rectangle(3, 3, 2, 2), floor=4, height=lambda x, y: 6)
        for parts in ([plate, insert], [insert, plate]):
            self.assertEqual(contact(parts)['kind'], 'separate')

    def test_boundary_contact_inside_the_window_is_not_material_interference(self):
        plate = shell(frame(OPENING))
        fitting = solid(rectangle(2, 3, 2, 2), floor=0, height=lambda x, y: 4)
        patch, = contact([plate, fitting])['patches']
        self.assertEqual(patch['area_mm2'], ['8', '8'])
        bad = solid(rectangle(1, 3, 2, 2), floor=0, height=lambda x, y: 4)
        with self.assertRaisesRegex(ValueError, '重叠'):
            contact([plate, bad])

    def test_crossing_tangent_nested_or_external_rims_do_not_define_a_face(self):
        for extra in [rectangle(5, 4, 3, 3), rectangle(7, 3, 1, 1),
                      rectangle(4, 3, 1, 1), rectangle(12, 1, 2, 2)]:
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, '轮廓|内环'):
                shell(frame(OPENING, extra))

    def test_net_area_not_enclosing_area_must_match_the_scan(self):
        report = frame(OPENING)
        top = report['faces'][0]
        old = geometry_signature([top])
        top['code'][1] = 80
        for edge in report['planar_edges']:
            edge['faces'] = [geometry_signature([top]) if f == old else f for f in edge['faces']]
        with self.assertRaisesRegex(ValueError, '面积'):
            shell(report)
