"""Cross-check a 3-4-5 hub groove and a 5-12-13 shaft groove."""
from copy import deepcopy
from math import acos, dist, pi, sqrt
from unittest import TestCase

from process_keyseat_native import check
from process_keyseat_section import project
from .test_process_compare import bore, keyway, plane, report
from .test_process_shaft import shaft


SETUP = dict(front='+X', up='+Y')


def hub(floor=7., outer=10.):
    hole, base, low, high = keyway(5, 6, floor)
    data = report(dict(bore(outer), rev=False), hole, base, low, high)
    removed = (floor-4)*6-(25*acos(.8)-12)
    for i, z in enumerate((0, 10)):
        area = (outer*outer-25)*pi-removed
        data['faces'][i] = plane([0, 0, 2*i-1], [-outer, -outer, z, outer, outer, z], area)
    return data


def rear(plan):
    return {r['kind']: r for r in plan['rear_visible']}


class KeyseatTests(TestCase):
    def test_tangent_is_neither_junction_nor_floor(self):
        data = project(hub(), SETUP)
        self.assertEqual(data['slot_on'], 'bore')
        self.assertEqual(data['junction_projection_mm'], 4)
        self.assertEqual(data['side_height_mm'], 3)
        self.assertEqual(data['tangent_depth_mm'], 2)
        self.assertEqual(data['axis_to_floor_mm'], 7)
        self.assertEqual(data['across_bore_mm'], 12)
        self.assertNotIn('across_shaft_mm', data)
        self.assertAlmostEqual(data['minimum_wall_mm'], 10-sqrt(58))
        self.assertEqual(data['section_area_mm2'], 80)
        back = rear(data)
        self.assertEqual(back['junction']['ends_mm'], [[0, 4], [-10, 4]])
        self.assertEqual(back['low_rim']['projected_mm'], 9)
        self.assertAlmostEqual(back['low_rim']['length_mm'], 5*(pi-acos(.8)))
        self.assertFalse(data['released'])

    def test_view_reversal_selects_the_other_actual_wall(self):
        before = hub()
        a = project(before, SETUP)
        before['faces'].reverse()
        self.assertEqual(a, project(before, SETUP))
        b = project(before, dict(front='-X', up='-Z'))
        self.assertEqual(a['faces']['rear'], b['faces']['near'])
        self.assertNotEqual(a['faces']['rear'], b['faces']['rear'])
        self.assertEqual(rear(a)['junction']['model_ends_mm'], [[-3, 4, 0], [-3, 4, 10]])
        self.assertEqual(rear(b)['junction']['model_ends_mm'], [[3, 4, 0], [3, 4, 10]])
        self.assertEqual(a['retained_volume_mm3'], b['retained_volume_mm3'])

    def test_shaft_groove_leaves_the_bore_unbroken(self):
        a = project(shaft(26, 9, 10), SETUP)
        self.assertEqual(a['slot_on'], 'shaft')
        self.assertEqual(a['across_shaft_mm'], 22)
        self.assertEqual(a['tangent_depth_mm'], 4)
        self.assertEqual(a['junction_projection_mm'], 12)
        self.assertEqual(a['side_height_mm'], 3)
        self.assertEqual(a['minimum_wall_mm'], 3)
        self.assertEqual(a['section_area_mm2'], 100)
        self.assertEqual(rear(a)['low_rim']['projected_mm'], 12)
        self.assertAlmostEqual(rear(a)['low_rim']['length_mm'], 6*pi)
        self.assertNotIn('across_bore_mm', a)

    def test_no_fictitious_opposing_wall_on_a_solid_shaft(self):
        data = shaft(26, 9, 10)
        data['faces'] = [row for row in data['faces'] if not row.get('rev')]
        for f in data['faces'][:2]:
            f['code'][1] += 36*pi
        plan = project(data, SETUP)
        self.assertEqual(len(plan['material']), 1)
        self.assertEqual(len(plan['rear_visible']), 3)
        self.assertEqual(plan['section_area_mm2'], 220)
        self.assertIsNone(plan['minimum_wall_mm'])

    def test_unsupported_features_and_wrong_view_are_blocked(self):
        for axis in ('+Z', '-Y'):
            with self.assertRaisesRegex(ValueError, '槽宽'):
                project(hub(), dict(front=axis, up='+X'))
        for data in (shaft(), hub(7., 7.5), shaft(26, 5, 10),
                     dict(hub(), issues=['warning']), dict(hub(), holes=[{}]),
                     dict(hub(), wizards=[{}])):
            with self.assertRaises(ValueError):
                project(data, SETUP)

    def test_check_every_face_including_wall_normals_and_material_side(self):
        original = hub()
        for i, part in enumerate(original['faces']):
            for what in ('area', 'side'):
                data = deepcopy(original)
                f = data['faces'][i]
                if what == 'area':
                    f['code'][1] += .1
                elif part['code'][0] == 4001:
                    f['props'] = [-v for v in f['props']]
                else:
                    f['rev'] = not part['rev']
                with self.subTest(i=i, bad=what), self.assertRaises(ValueError):
                    project(data, SETUP)


def observed():
    def line(p, q):
        return dict(kind=3001, ends=[q, p], mid=[(x+y)/2 for x, y in zip(p, q)], length=dist(p, q))

    def cut(x, a, b):
        pts = [(x, a, 0), (x, b, 0), (x, b, 10), (x, a, 10)]
        return dict(n=[1, 0, 0], area=10*(b-a), edges=[line(p, q) for p, q in zip(pts, pts[1:]+pts[:1])])

    faces = [cut(0, -10, -5), cut(-3, 4, 7), cut(0, 7, 10)]
    edges = [line((-3, 4, 0), (-3, 4, 10))]
    for z in (10, 0):
        edges.append(line((-3, 4, z), (-3, 7, z)))
        edges.append(dict(kind=3002, ends=[(-3, 4, z), (0, -5, z)],
                          mid=[-15/sqrt(10), -5/sqrt(10), z], length=5*acos(-.8)))
    return dict(faces=faces, edges=edges, volume=5*(75*pi-30+25*acos(.8)))


class NativeKeyseatTests(TestCase):
    def test_rear_wall_and_upper_cut_have_identical_area_and_normal(self):
        plan = project(hub(), SETUP)
        result = check(plan, **observed())
        self.assertEqual(result['cut_face_areas_mm2'], [50, 30])
        self.assertEqual(result['rear_projected_lengths_mm']['junction'], 10)
        self.assertEqual(result['rear_projected_lengths_mm']['low_rim'], 9)
        self.assertFalse(result['released'])

    def test_reject_missing_cut_and_an_arc_from_the_removed_half(self):
        plan = project(hub(), SETUP)
        for error in ('missing', 'extra', 'area', 'span', 'mid', 'length', 'volume'):
            data = observed()
            faces, edges = data['faces'], data['edges']
            if error == 'missing':
                faces.pop()
            elif error == 'extra':
                faces.append(faces[0])
            elif error == 'area':
                faces[0]['area'] += 1
            elif error == 'span':
                edges[0]['ends'][0] = (3, 4, 10)
            elif error == 'volume':
                data['volume'] += .1
            elif error == 'length':
                edges[-1]['length'] -= .1
            else:
                edges[-1]['mid'][0] *= -1
            with self.subTest(error=error), self.assertRaises(ValueError):
                check(plan, **data)
