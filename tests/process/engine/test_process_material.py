"""Material balances must survive concave profiles, reordering and partial overlaps."""
from collections import defaultdict
from fractions import Fraction as Q
from unittest import TestCase

from process_facets import cycle
from process_material import _overlap, _surface, describe
from process_visibility import project
from .test_process_visibility import SETUP, example


def solid(profile, floor=0, height=lambda x, y: 3, transform=lambda p: p):
    """Extrude a CCW footprint, allowing affine heights and proper frame transforms."""
    low, high = [[tuple(map(Q, transform((x, y, z(x, y))))) for x, y in profile]
                 for z in (lambda x, y: floor, height)]
    loops = {'base': low[::-1], 'top': high}
    for i, ((a, b), (c, d)) in enumerate(zip(cycle(low), cycle(high))):
        loops[f'side{i}'] = [a, b, d, c]
    edges = defaultdict(list)
    for face, points in loops.items():
        for p, q in cycle(points):
            edges[tuple(sorted((p, q)))].append(face)
    return {}, edges, loops


def box(lo=0, hi=4, **kwargs):
    return solid([(lo, 0), (hi, 0), (hi, 3), (lo, 3)], **kwargs)


def surfaces(shape):
    return {name: _surface(loop) for name, loop in shape[2].items()}


class MaterialTests(TestCase):
    def test_identical_totals_can_hide_opposite_slopes(self):
        a = box(height=lambda x, y: 2+x)
        b = box(height=lambda x, y: 6-x)
        report = describe([a, b])
        self.assertEqual([s['volume_mm3'] for s in report['solids']], ['48', '48'])
        self.assertEqual(report['common_mm3'], '36')
        self.assertEqual(report['removed_mm3'], '12')
        self.assertEqual(report['added_mm3'], '12')
        self.assertEqual(report['after_faces']['top']['common_fraction'], '0')
        self.assertEqual(report['before_faces']['side0']['common_fraction'], '0.75')
        self.assertEqual(report['before_faces']['base']['by_face'], {'base': '1'})
        for axis in range(3):
            self.assertEqual(_overlap(surfaces(a), surfaces(b), axis), 36)

    def test_touching_reversed_normals_and_disjoint_coplanar_faces(self):
        for start in (4, 10):
            r = describe([box(), box(start, start+4)])
            self.assertEqual(r['common_mm3'], '0')
            self.assertEqual(r['added_mm3'], '36')
            self.assertTrue(all(x['by_face'] == {} for x in r['after_faces'].values()))

    def test_common_area_uses_each_faces_own_denominator(self):
        r = describe([box(), box(1, 3)])
        self.assertEqual(r['common_mm3'], '18')
        self.assertEqual(r['added_mm3'], '0')
        self.assertEqual(r['after_faces']['top']['by_face'], {'top': '1'})
        self.assertEqual(r['before_faces']['top']['by_face'], {'top': '0.5'})
        self.assertEqual(r['after_faces']['side3']['by_face'], {})

    def test_one_old_wall_can_survive_as_two_separate_walls(self):
        after = solid([(0, 0), (4, 0), (4, 3), (3, 3), (3, 1), (1, 1), (1, 3), (0, 3)])
        r = describe([box(), after])
        self.assertEqual(r['before_faces']['side2']['by_face'], {'side2': '0.25', 'side6': '0.25'})
        self.assertEqual(r['after_faces']['side2']['by_face'], {'side2': '1'})
        self.assertEqual(r['after_faces']['side6']['by_face'], {'side2': '1'})
        self.assertEqual(r['solids'][1]['volume_mm3'], '24')
        self.assertEqual(r['removed_mm3'], '12')
        self.assertEqual(r['added_mm3'], '0')

    def test_concave_and_oblique_frames_without_a_common_positive_origin(self):
        def frame(point):
            x, y, z = point
            x += 3*y
            z += x+2*y
            y += z
            return y+113, z-29, x-61
        u = [(0, 0), (4, 0), (4, 3), (3, 3), (3, 1), (1, 1), (1, 3), (0, 3)]
        a = solid(u, transform=frame)
        b = solid([(x+1, y) for x, y in u], 1, lambda x, y: 5, frame)
        r = describe([a, b])
        self.assertEqual([x['volume_mm3'] for x in r['solids']], ['24', '32'])
        self.assertEqual(r['common_mm3'], '6')
        self.assertEqual(r['removed_mm3'], '18')
        self.assertEqual(r['added_mm3'], '26')
        for axis in range(3):
            self.assertEqual(_overlap(surfaces(a), surfaces(b), axis), 6)

    def test_submicrometre_and_nonterminating_coordinates_are_not_rounded_together(self):
        small = Q(1, 10**7)
        r = describe([box(), box(small, 4+small)])
        self.assertEqual(r['added_mm3'], '0.0000009')
        self.assertEqual(r['removed_mm3'], '0.0000009')
        r = describe([box(), box(Q(1, 7), 4)])
        self.assertEqual(r['removed_mm3'], '9/7')
        self.assertEqual(r['before_faces']['top']['common_fraction'], '27/28')

    def test_no_invented_material_verdict_for_inexact_planarity(self):
        b = box()
        b[2]['top'][1] = (Q(4), Q(0), 3+Q(1, 10**8))
        result = describe([box(), b])
        self.assertEqual(result['status'], 'hold')
        self.assertNotIn('common_mm3', result)
        self.assertIn('共面', result['reason'])

    def test_project_retains_topology_but_never_certifies_process_or_stock(self):
        one = project(example(), SETUP)['material']
        self.assertEqual(one['solids'][0]['faces'], 8)
        self.assertNotIn('common_mm3', one)
        r = project(example(), SETUP, example(True), same_frame=True)['material']
        self.assertGreater(Q(r['added_mm3']), 0)
        self.assertEqual(r['removed_mm3'], '0')
        self.assertFalse(r['released'])
