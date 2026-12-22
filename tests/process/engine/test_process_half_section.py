"""Independent turned profiles and quarter-cut observations, in model millimetres."""
from copy import deepcopy
from math import atan2, dist, pi, sqrt
from unittest import TestCase
from unittest.mock import patch

from process_compare import geometry_signature
from process_half_section import project
from process_meridian import meridian
from process_projection import DIRECTIONS, frames
from process_section_native import check, prove


SETUP = dict(front='-Y', up='+Z')


def _bind(scan):
    faces = scan['faces']
    for i, edge in enumerate(scan['section_rings']['edges']):
        support = [faces[i-1], faces[i]]
        edge.update(faces=geometry_signature(support),
                    supports=sorted(geometry_signature([f]) for f in support))
    return scan


def fixture(shape='stepped', x=3, y=-2):
    # Independent signed volumes, not computed by the production edge integrator.
    profile = [(0, 20), (40, 20), (40, 6), (10, 6), (10, 10), (0, 10)]
    volume = 13920*pi
    if shape == 'taper':
        profile[1:1] = [(35, 20)]
        profile[2] = (40, 15)
        volume -= pi*5*(400-(400+300+225)/3)
    if shape == 'round':
        profile[3:4] = [(12, 6), (10, 8)]
        # Remove the square annulus except for a quadrant, using its centroid.
        volume -= 56*pi-2*pi*pi*(8-8/(3*pi))
    if shape == 'groove':
        profile[3:3] = [(32, 6), (32, 9), (18, 9), (18, 6)]
        volume -= 14*pi*(81-36)
    return turned(profile, volume, x, y, shape)


def turned(profile, volume, x=0, y=0, shape='stepped'):
    faces, edges = [], []
    for i, ((u, r), (v, s)) in enumerate(zip(profile, profile[1:]+profile[:1])):
        m = max(r, s)
        box = [x-m, y-m, min(u, v), x+m, y+m, max(u, v)]
        rev = u > v
        area = pi*(r+s)*dist((u, r), (v, s))
        if u == v:
            kind, p = 4001, [0, 0, 1 if r > s else -1]
        elif r == s:
            kind, p = 4002, [x, y, u, 0., 0., 1000., r]
        elif shape == 'round':
            kind, p = 4005, [x, y, 12, 0., 0., -1000., 8, 2]
            rev = False
            area = 2*pi*pi*(8-4/pi)
        else:
            kind, p = 4003, [x, y, u, 0., 0., 1000., r, round(1000*atan2(r-s, v-u), 4)]
        faces.append(dict(j=80-i, code=[kind, area, box], props=p, rev=rev))
        edges.append(dict(center=[x, y, u], normal=[0, 0, (-1)**i], sweep=360,
                          diameter=2*r, circumference_mm=2*pi*r))
    return _bind(dict(action='inspect', model_digest='e'*64, config='axial', solid_count=1,
                      holes=[], issues=[], faces=faces, section_rings=dict(
                          area_mm2=sum(f['code'][1] for f in faces), volume_mm3=volume, edges=edges)))


def cut(rounded=False):
    profile = [(0, 20), (0, 10), (10, 10), (10, 6), (40, 6), (40, 20)]
    if rounded:
        profile[3:4] = [(10, 8), (12, 6)]
    area = 520 if not rounded else 520-4+pi
    mass = fixture('round' if rounded else 'stepped')['section_rings']
    faces = []
    for normal, axis in (([0, -1, 0], (1, 0)), ([1, 0, 0], (0, -1))):
        def xyz(z, r):
            return [3+r*axis[0], -2+r*axis[1], z]
        edges = []
        for (u, r), (v, s) in zip(profile, profile[1:]+profile[:1]):
            a, b = xyz(u, r), xyz(v, s)
            line = dict(kind=3001, ends=[a, b], mid=xyz((u+v)/2, (r+s)/2), length=dist(a, b))
            if u != v and r != s:
                line.update(kind=3002, mid=xyz(12-sqrt(2), 8-sqrt(2)), length=pi,
                            radius=2, center=xyz(12, 8), normal=list(normal))
            edges.append(line)
        faces.append(dict(normal=normal, area=area, edges=edges[::-1]))
    return dict(volume=.75*mass['volume_mm3'], area=.75*mass['area_mm2']+2*area, faces=faces)


class HalfSectionTests(TestCase):
    def test_real_material_shoulder_and_visible_continuation(self):
        r = project(fixture(), SETUP, 'right')
        self.assertEqual((r['status'], r['released']), ('review_only', False))
        self.assertEqual(r['divider'], dict(kind='symmetry_axis', line_style='thin_chain',
                         ends_mm=[['3', '0'], ['3', '40']], is_material_edge=False))
        self.assertEqual(r['axis_point_mm'], ['3', '-2', '0'])
        self.assertEqual(r['cut_plane_depth_mm'], '2')
        self.assertEqual(r['section_area_mm2'], 520)
        self.assertAlmostEqual(r['volume_mm3'], 13920*pi)
        self.assertAlmostEqual(r['surface_area_mm2'], 2888*pi)
        self.assertEqual(len(r['outer_rims']), 2)
        self.assertEqual(len(r['rear_visible']), 3)
        row = r['rear_visible'][1]
        self.assertEqual(row['ends_mm'], [['3', '10'], ['9', '10']])
        self.assertEqual([a['radius_mm'] for a in row['rims']], ['6', '10'])
        self.assertIn([['9', '10'], ['13', '10']], [p['ends_mm'] for p in r['section_boundary']])
        self.assertTrue(all(float(x) > 3 for p in r['section_boundary'] for x, _ in p['ends_mm']))
        self.assertEqual(r['exterior'][0]['ends_mm'], [['-17', '0'], ['-17', '40']])

    def test_face_order_and_circle_direction_do_not_control_output(self):
        a = fixture('groove')
        before = project(a, SETUP, 'left')
        self.assertEqual(before['section_area_mm2'], 478)
        self.assertEqual([v['rims'][0]['station_mm'] for v in before['rear_visible']], ['0', '10', '18', '32', '40'])
        a['faces'].reverse()
        a['section_rings']['edges'].reverse()
        for f in a['section_rings']['edges']:
            f['normal'][2] *= -1
            f['supports'].reverse()
        self.assertEqual(project(a, SETUP, 'left'), before)

    def test_quarter_round_and_taper_are_not_radial_steps(self):
        rounded = project(fixture('round'), SETUP, 'right')
        self.assertAlmostEqual(rounded['section_area_mm2'], 516+pi)
        arc, = [e for e in rounded['section_boundary'] if e['kind'] == 'quarter_arc']
        self.assertEqual(arc['center_mm'], ['11', '12'])
        self.assertEqual(arc['radius_mm'], '2')
        self.assertEqual(arc['ends_mm'], [['9', '12'], ['11', '10']])
        self.assertEqual([r['rims'][0]['station_mm'] for r in rounded['rear_visible']], ['0', '10', '40'])
        self.assertEqual(rounded['smooth_joints'][0]['station_mm'], '12')
        tapered = project(fixture('taper'), SETUP, 'left')
        self.assertEqual(tapered['section_area_mm2'], 507.5)
        self.assertEqual([e['ends_mm'][1][0] for e in tapered['outer_rims']], ['23', '23', '18'])
        self.assertEqual(tapered['exterior'][-1]['ends_mm'], [['23', '35'], ['18', '40']])

    def test_all_orthogonal_setups_and_cut_sides(self):
        good = 0
        scan = fixture('round', -28, 7)
        for front in DIRECTIONS:
            for up in DIRECTIONS:
                if front[1] == up[1]:
                    continue
                setup = dict(front=front, up=up)
                for side in ('left', 'right', 'top', 'bottom'):
                    with self.subTest(front=front, up=up, side=side):
                        vertical = up[1] == 'Z'
                        if front[1] == 'Z' or vertical != (side in ('left', 'right')):
                            with self.assertRaises(ValueError):
                                project(scan, setup, side)
                            continue
                        good += 1
                        plan = project(scan, setup, side)
                        self.assertEqual(plan['basis'], list(frames(setup)['F']))
                        k = 0 if vertical else 1
                        center = float(plan['divider']['ends_mm'][0][k])
                        sign = 1 if side in ('right', 'top') else -1
                        for key, direction in [('section_boundary', sign), ('exterior', -sign)]:
                            self.assertTrue(all((float(p[k])-center)*direction > 0
                                                for e in plan[key] for p in e['ends_mm']))
                        self.assertAlmostEqual(plan['section_area_mm2'], 516+pi)
        self.assertEqual(good, 32)

    def test_incomplete_or_ambiguous_inputs_stop(self):
        for change in (dict(solid_count=2), dict(solid_count=True), dict(section_rings=None),
                       dict(issues=['hole']), dict(holes=[{}]), dict(config=''),
                       dict(model_digest='bad'), dict(wizards=[{}]), dict(action='audit')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                project(dict(fixture(), **change), SETUP, 'right')
        for field in ('volume_mm3', 'area_mm2'):
            scan = fixture()
            scan['section_rings'][field] += 1
            with self.assertRaises(ValueError):
                meridian(scan)
        for key, value in [('sweep', 270), ('diameter', 30), ('circumference_mm', 99),
                           ('faces', 'wrong'), ('supports', ['a', 'b']), ('center', [4, -2, 0]),
                           ('normal', [1, 0, 0]), ('normal', [0, 0, 1000])]:
            scan = fixture()
            scan['section_rings']['edges'][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                meridian(scan)
        scan = fixture()
        scan['section_rings']['edges'].pop()
        with self.assertRaises(ValueError):
            meridian(scan)

    def test_wrong_material_location_or_curvature(self):
        for shape, index, key, value in [
                ('stepped', 1, 'props', [0, 0, -1]),
                ('stepped', 3, 'props', [0, 0, 1]),
                ('stepped', 2, 'rev', False),
                ('stepped', 0, 'j', 79),
                ('stepped', 0, 'props', [3, -2, 0, 0, 0, 1000, 18]),
                ('taper', 1, 'props', [3, -2, 35, 0, 0, 1000, 20, 45]),
                ('taper', 1, 'props', [3, -2, 35, 0, 0, -1000, 20, 785.3982]),
                ('round', 3, 'rev', True),
                ('round', 3, 'props', [3, -2, 12, 0, 0, 1000, 8, 3])]:
            scan = fixture(shape)
            scan['faces'][index][key] = value
            with self.subTest(shape=shape, key=key, value=value), self.assertRaises(ValueError):
                meridian(_bind(scan))

    def test_native_planes_match_in_either_order_with_reversed_edges(self):
        for rounded in [False, True]:
            plan = project(fixture('round' if rounded else 'stepped'), SETUP, 'right')
            observed = cut(rounded)
            observed['faces'].reverse()
            for f in observed['faces']:
                for e in f['edges']:
                    e['ends'].reverse()
            proof = check(plan, observed)
            self.assertEqual(proof['status'], 'geometry_checked')
            self.assertFalse(proof['released'])
            self.assertEqual([row['matched_edges'] for row in proof['cut_faces']], [6+rounded]*2)
            with self.assertRaises(ValueError):
                check(project(fixture('round' if rounded else 'stepped'), SETUP, 'left'), observed)

    def test_same_area_is_not_a_contour_proof(self):
        plan = project(fixture('round'), SETUP, 'right')
        for change in [dict(kind=3001), dict(mid=[11, -2, 10]), dict(center=[11, -2, 11]),
                       dict(radius=2.1), dict(normal=[0, 0, 1]), dict(length=3*pi),
                       dict(ends=[[11, -2, 11], [9, -2, 13]])]:
            result = cut(True)
            arc, = [e for e in result['faces'][0]['edges'] if e['kind'] == 3002]
            arc.update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                check(plan, result)
        for what in ('missing', 'extra', 'duplicate', 'depth', 'shoulder', 'area', 'direction', 'volume'):
            result = cut(True)
            face = result['faces'][1]
            edges = face['edges']
            if what == 'missing':
                edges.pop()
            elif what == 'extra':
                edges.append(dict(kind=3001, ends=[[3, -2, 0], [3, -2, 40]]))
            elif what == 'duplicate':
                edges.append(deepcopy(edges[0]))
            elif what == 'depth':
                edges[0]['ends'][0][0] += .02
            elif what == 'shoulder':
                edges[-3]['ends'][0][2] += 1
            elif what == 'area':
                face['area'] += .01
            elif what == 'direction':
                face['normal'][0] *= -1
            else:
                result['volume'] += .5
            with self.subTest(what=what), self.assertRaises(ValueError):
                check(plan, result)

    @patch('process_section_native._observe')
    def test_native_cut_only_after_confirming_the_same_geometry(self, inspect):
        scan = fixture()
        plan = project(scan, SETUP, 'right')
        request = dict(setup=SETUP, cut_side='right', expected=plan)
        for changed in (dict(config='B'), dict(model_digest='a'*64), fixture('round')):
            with self.assertRaises(ValueError):
                prove(None, None, dict(scan, **changed), request)
        inspect.assert_not_called()
        inspect.return_value = cut()
        proof = prove(None, None, scan, request)
        self.assertEqual(proof['source'], plan['source'])
        self.assertEqual(proof['cut_side'], 'right')
        inspect.assert_called_once_with(None, None, plan)
