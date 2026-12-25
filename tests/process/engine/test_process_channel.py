"""Analytic fixture with 3-4-5 triangles on opposite sides of the recess."""
from copy import deepcopy
from math import acos, dist, pi
from unittest import TestCase

from process_channel_section import project
from process_channel_native import check
from process_section_edges import on_cut


SETUP = dict(front='-Y', up='+Z')


def sample(h=7, inside=False):
    """30 by 20 by 12 stock. Slot depth 4 from the top. Circle at the origin."""
    faces = []

    def add(area, x, y, z, normal=None):
        ranges = [(a, a) if isinstance(a, (int, float)) else a for a in (x, y, z)]
        box = [a for a, _ in ranges]+[b for _, b in ranges]
        if normal is None:
            faces.append(dict(code=[4002, area, box], props=[0, 0, 0, 0, 0, 1000, 5], rev=True))
        else:
            faces.append(dict(code=[4001, area, box], props=list(normal), rev=False))

    w = (-10, 20)
    top = (0, 0, 1)
    lo, hi = (-6, 7) if inside else (-3, 4)
    add(600, w, (-9, 11), 0, (0, 0, -1))
    for x, sign in ((-10, -1), (20, 1)):
        add(240-4*(hi-lo), x, (-9, 11), (0, 12), (sign, 0, 0))
    for at, side, wall, sign, chord in ((lo, -9, -5, -1, 4), (hi, 11, 5, 1, 3)):
        add(360, w, side, (0, 12), (0, sign, 0))
        normal = (0, -sign, 0)
        if inside:
            add(30*abs(side-at), w, sorted((at, side)), 12, top)
            add(120, w, at, (8, 12), normal)
            continue
        theta = acos(abs(at)/5)
        cap = 25*theta-12
        add(30*abs(side-at)-cap, w, sorted((at, side)), 12, top)
        if h >= 4:
            add(4*(10-chord), (-10, -chord), at, (8, 12), normal)
            add(4*(20-chord), (chord, 20), at, (8, 12), normal)
        else:
            add(120-2*chord*h, w, at, (8, 12), normal)
            add(cap, (-chord, chord), sorted((at, wall)), 12-h, top)
        if h <= 4:
            add(10*theta*h, (-chord, chord), sorted((at, wall)), (12-h, 12))
    if h > 4:
        add(25*pi, (-5, 5), (-5, 5), 12-h, top)
        if inside:
            add(10*pi*(h-4), (-5, 5), (-5, 5), (12-h, 8))
            add(390-25*pi, w, (lo, hi), 8, top)
        else:
            add(10*pi*(h-2), (-5, 5), (-5, 5), (12-h, 12))
            cut = (25*pi/2+24)/2
            add(70-cut, (-10, -3), (lo, hi), 8, top)
            add(140-cut, (3, 20), (lo, hi), 8, top)
    elif h == 4:
        add(210+25*pi/2-24, w, (-5, 5), 8, top)
    else:
        add(210, w, (lo, hi), 8, top)
    return dict(action='inspect', model_digest='d'*64, config='A', faces=faces,
                issues=[], holes=[], wizards=[])


def rear(data):
    return {row['kind']: row['ends_mm'] for row in data['rear_visible']}


class ChannelTests(TestCase):
    def test_two_short_ledges_are_not_a_diameter_behind_the_section(self):
        data = project(sample(), SETUP)
        self.assertEqual(data['pocket_relation'], 'deeper')
        self.assertEqual(data['section_area_mm2'], 210)
        self.assertEqual(data['near_chord_mm'], 8)
        self.assertEqual(data['rear_chord_mm'], 6)
        self.assertEqual(len(data['section_boundary']), 8)
        self.assertEqual(len(data['faces']), 15)
        visible = rear(data)
        self.assertEqual(visible['ledge_left'], [[-5, 8], [-3, 8]])
        self.assertEqual(visible['ledge_right'], [[5, 8], [3, 8]])
        self.assertEqual(visible['junction_left'], [[-3, 12], [-3, 8]])
        self.assertNotIn('floor_chord', visible)
        self.assertFalse(data['released'])

    def test_reverse_viewer_changes_chord_and_complements_volume(self):
        data = sample()
        a = project(data, SETUP)
        data['faces'].reverse()
        b = project(data, dict(front='+Y', up='+Z'))
        self.assertEqual(a, project(data, SETUP))
        self.assertEqual(b['rear_chord_mm'], 8)
        self.assertEqual(rear(b)['ledge_left'], [[-5, 8], [-4, 8]])
        self.assertEqual(a['volume_mm3'], b['volume_mm3'])
        self.assertAlmostEqual(a['volume_mm3'], 7200-840-75*pi-4*(25*pi/2-24))
        self.assertAlmostEqual(a['volume_mm3'], a['retained_volume_mm3']+b['retained_volume_mm3'])
        flip = project(data, dict(front='-Y', up='-Z'))
        self.assertEqual(flip['opening_side'], 'bottom')
        self.assertEqual(rear(flip)['land_rim'], [[-3, -12], [3, -12]])

    def test_shallower_pocket_survives_only_behind_the_cut(self):
        data = project(sample(2), SETUP)
        self.assertEqual(data['pocket_relation'], 'shallower')
        self.assertEqual(data['section_area_mm2'], 240)
        self.assertEqual(len(data['section_boundary']), 4)
        self.assertEqual(rear(data)['floor_chord'], [[-3, 10], [3, 10]])
        self.assertNotIn('ledge_right', rear(data))

    def test_flush_floor_never_duplicates_a_material_edge(self):
        data = project(sample(4), SETUP)
        self.assertEqual(data['pocket_relation'], 'flush')
        self.assertEqual(len(data['section_boundary']), 4)
        self.assertEqual(len(rear(data)), 7)
        self.assertNotIn('floor_chord', rear(data))

    def test_inner_pocket_has_no_wall_intersection(self):
        data = project(sample(7, True), SETUP)
        self.assertEqual(data['pocket_relation'], 'inside')
        self.assertIsNone(data['rear_chord_mm'])
        self.assertEqual(rear(data)['inside_rim'], [[-5, 8], [5, 8]])
        self.assertNotIn('junction_left', rear(data))

    def test_wrong_orientation_and_unexplained_faces_stop_the_check(self):
        data = sample()
        for axis in ('+X', '+Z'):
            with self.assertRaises(ValueError):
                project(data, dict(front=axis, up='+Y'))
        for change in (dict(issues=['conflict']), dict(holes=[{}]), dict(faces=data['faces'][:-1])):
            with self.assertRaises(ValueError):
                project(dict(data, **change), SETUP)
        for i in range(len(data['faces'])):
            bad = deepcopy(data)
            bad['faces'][i]['code'][1] += .1
            with self.subTest(face=i), self.assertRaises(ValueError):
                project(bad, SETUP)


def observed():
    def line(a, b):
        return dict(kind=3001, ends=[b, a], mid=[(x+y)/2 for x, y in zip(a, b)], length=dist(a, b))

    pts = [(-10, 0, 8), (-5, 0, 8), (-5, 0, 5), (5, 0, 5),
           (5, 0, 8), (20, 0, 8), (20, 0, 0), (-10, 0, 0)]
    contour = [line(a, b) for a, b in zip(pts, pts[1:]+pts[:1])]
    edges = [dict(kind=3002, ends=[(-3, 4, 12), (3, 4, 12)], mid=[0, 5, 12], length=10*acos(.8))]
    for sign, end in ((-1, -10), (1, 20)):
        u = sign*3
        edges.extend([line((end, 4, 8), (end, 4, 12)), line((end, 4, 12), (u, 4, 12)),
                      line((u, 4, 12), (u, 4, 8))])
        edges.append(dict(kind=3002, ends=[(u, 4, 8), (sign*5, 0, 8)],
                          mid=[sign*20**.5, 5**.5, 8], length=5*acos(.6)))
    volume = 30*11*12-30*4*4-25*pi*1.5-4*(25*acos(.8)-12)
    return dict(area=210, volume=volume, section=contour, edges=edges)


class NativeEvidence(TestCase):
    def test_actual_length_differs_from_the_apparent_ledge(self):
        result = check(project(sample(), SETUP), **observed())
        self.assertEqual(result['boundary_segments'], 8)
        self.assertAlmostEqual(result['rear_edge_lengths_mm']['ledge_left'], 5*acos(.6))
        self.assertEqual(result['rear_projected_lengths_mm']['ledge_left'], 2)
        self.assertEqual(result['rear_projected_lengths_mm']['land_rim'], 6)
        self.assertFalse(result['released'])

    def test_parallel_wall_cannot_substitute_for_the_cut_face(self):
        basis = project(sample(), SETUP)['basis']
        section = observed()['section']
        self.assertTrue(on_cut(section, basis, 0))
        self.assertFalse(on_cut([], basis, 0))
        self.assertFalse(on_cut(section, basis, -4))
        section[0]['mid'][1] = 4
        self.assertFalse(on_cut(section, basis, 0))

    def test_apparent_edge_is_checked_against_the_measured_projection(self):
        plan = project(sample(), SETUP)
        plan['rear_visible'][0]['ends_mm'][0][0] += .1
        with self.assertRaisesRegex(ValueError, '投影端点'):
            check(plan, **observed())

    def test_wrong_depth_extra_cut_edge_duplicate_and_chord_are_rejected(self):
        data = project(sample(), SETUP)
        for key in ('depth', 'area', 'volume', 'extra', 'duplicate', 'missing', 'mid', 'chord'):
            rows = observed()
            edges = rows['edges']
            if key in ('area', 'volume'):
                rows[key] += .1
            elif key == 'extra':
                rows['section'].append(edges[1])
            elif key == 'duplicate':
                edges.append(edges[0])
            elif key == 'missing':
                edges.pop()
            elif key == 'mid':
                edges[-1]['mid'][0] += .1
            elif key == 'chord':
                edges[-1]['kind'] = 3001
            else:
                edges[0]['ends'][0] = (-3, -4, 12)
            with self.subTest(error=key), self.assertRaises(ValueError):
                check(data, **rows)
