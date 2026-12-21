"""A rounded plane junction can create a spurious change in an orthographic view."""
from collections import defaultdict
from fractions import Fraction as Q
from math import dist, sqrt
from unittest import TestCase

from process_compare import geometry_signature
from process_facet_view import _live_sources
from process_facets import _intersection_point, _plane_ratio, cycle, normal, shell
from process_visibility import project
from .test_process_visibility import SETUP, example


def pyramid(height=Q(20, 7), places=7):
    rim = [(0, 0, 0), (12, 0, 0), (12, 8, 0), (0, 8, 0)]
    top = (3, 5, height)

    def captured(pt):
        return [round(float(x), places) for x in pt]

    sides = defaultdict(list)
    faces = []
    for i, loop in enumerate([rim[::-1]]+[[a, b, top] for a, b in cycle(rim)]):
        n = normal(loop)
        size = sqrt(sum(t*t for t in n))
        box = [float(f(k)) for f in (min, max) for k in zip(*loop)]
        face = dict(j=i, code=[4001, size/2, box], props=[x/size for x in n])
        faces.append(face)
        for a, b in cycle(loop):
            sides[tuple(sorted((a, b)))].append(geometry_signature([face]))
    edges = [dict(ends=[captured(a), captured(b)], faces=adj, length_mm=dist(a, b))
             for (a, b), adj in sides.items()]
    return dict(action='inspect', config='prism', model_digest='c'*64, issues=[], holes=[],
                faces=faces, planar_edges=edges)


class JunctionTests(TestCase):
    def test_concurrent_planes_restore_one_fractional_vertex(self):
        report = pyramid()
        data = project(report, SETUP)
        self.assertEqual(data['plane_intersections'], [
            dict(source_index=0, recorded_mm=['3', '5', '2.8571429'],
                 reconstructed_mm=['3', '5', '20/7'])])
        self.assertEqual(data['material']['solids'][0]['volume_mm3'], '640/7')
        self.assertEqual(data['face_projection']['status'], 'review_only')
        report['planar_edges'].reverse()
        for item in report['planar_edges']:
            item['ends'].reverse()
        self.assertEqual(data, project(report, SETUP))

    def test_same_owner_requires_recorded_endpoints_and_both_faces(self):
        r = pyramid()
        _, edges, _ = shell(r)
        rows = r['planar_edges']
        live = _live_sources(edges, rows)
        self.assertEqual(len(live), 8)
        self.assertEqual(sum((3, 5, 20/7) in pair for pair, ids in live.values()), 4)
        rows[0]['ends'][0][0] += 1e-7
        with self.assertRaises(ValueError):
            _live_sources(edges, rows)
        rows = pyramid()['planar_edges']
        rows[0]['faces'][0] = 'other'
        with self.assertRaises(ValueError):
            _live_sources(edges, rows)

    def test_no_inconsistent_or_nearly_parallel_solution(self):
        x, y, z = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
        self.assertIsNone(_intersection_point([(x, 0), (y, 1), (z, 2), (x, 1)]))
        self.assertIsNone(_intersection_point([(x, 1), (y, 1), ((1, 0, Q(1, 10000)), 0)]))
        self.assertIsNone(_plane_ratio({'props': [1, 1e-15, 0]}))
        self.assertIsNone(_plane_ratio({'props': [1, sqrt(2), 0]}))

    def test_never_widen_the_capture_interval_or_round_a_genuine_change(self):
        r = pyramid()
        for entry in r['planar_edges']:
            for p in entry['ends']:
                if p[2]:
                    p[2] -= .0000001
        self.assertNotIn('plane_intersections', project(r, SETUP))
        self.assertNotIn('plane_intersections', project(pyramid(places=9), SETUP))
        a, b = example(), example(width=31.0000001)
        data = project(a, SETUP, b, same_frame=True)
        self.assertNotIn('plane_intersections', data)
        self.assertIn('F', data['distinguishing_views'])
        self.assertIn('U', data['distinguishing_views'])
