"""Independent faceted fixtures. A third view can differ by only one line style."""
from collections import defaultdict
from copy import deepcopy
from fractions import Fraction
from itertools import product
from math import dist, sqrt
from types import SimpleNamespace
from unittest import TestCase

from process_compare import geometry_signature
from process_facets import facets, shell
from process_projection import DIRECTIONS
from process_visibility import _covers, _split, _strokes, project


SETUP = dict(front='-Y', up='+Z')


def example(mask=False, width=31):
    # A sloping notch may reach the side wall or leave an obscuring wall in front.
    v = dict(a=[0, 0, 0], b=[width, 0, 0], c=[width, 42, 0], d=[0, 42, 0],
             e=[0, 0, 18], f=[width, 0, 7], g=[width, 42, 18], h=[0, 42, 18],
             i=[19, 0, 18], j=[19, 42, 18], k=[width, 0, 18])
    loops = ['adcb', 'abfie', 'aehd', 'dhjgc', 'eijh', 'fji']
    loops += ['bcgkf', 'jkg', 'jfk'] if mask else ['bcgf', 'jfg']
    return faceted(v, loops, ('b' if mask else 'a')*64)


def faceted(v, loops, digest='c'*64):
    """Build an independent inspection fixture from oriented face loops."""
    faces, edges = [], defaultdict(list)
    for index, loop in enumerate(loops):
        points = [v[ch] for ch in loop]
        # Fan triangulation for area and independent oriented normals.
        p = points[0]
        n = [0]*3
        for a, b in zip(points[1:-1], points[2:]):
            for i, j, k in ((0, 1, 2), (1, 2, 0), (2, 0, 1)):
                n[i] += (a[j]-p[j])*(b[k]-p[k])-(a[k]-p[k])*(b[j]-p[j])
        length = sqrt(sum(t*t for t in n))
        box = [fn(xs) for fn in (min, max) for xs in zip(*points)]
        face = dict(j=index, props=[t/length for t in n], code=[4001, round(length/2, 5), box])
        faces.append(face)
        for x, y in zip(loop, loop[1:]+loop[:1]):
            edges[tuple(sorted((x, y)))].append(geometry_signature([face]))
    rows = [dict(ends=[v[x], v[y]], faces=sides, length_mm=dist(v[x], v[y]))
            for (x, y), sides in edges.items()]
    return dict(action='inspect', config='fixture', model_digest=digest,
                faces=faces, issues=[], holes=[], planar_edges=rows)


class VisibilityTests(TestCase):
    def test_only_the_right_view_changes_its_dashes(self):
        result = project(example(), SETUP, example(True), same_frame=True)
        self.assertEqual(result['distinguishing_views'], ['R'])
        self.assertIn('U', result['only_source_changed'])
        self.assertTrue(all(v['same_lines'] for v in result['views'].values()))
        edge, = [d for d in result['views']['R']['changes'] if d['change'] == 'visibility']
        self.assertEqual(edge['line_mm'], [['0', '7'], ['42', '18']])
        self.assertEqual(edge['before']['style'], 'visible')
        self.assertEqual(edge['after']['style'], 'hidden')
        self.assertIn(['19', '42', '18'], edge['after']['edge_mm'])
        self.assertIn(['31', '42', '18'], edge['before']['edge_mm'])
        self.assertFalse(result['released'])

    def test_face_order_end_order_and_number_do_not_identify_an_edge(self):
        orig = example(True)
        other = deepcopy(orig)
        other['faces'].reverse()
        for j, face in enumerate(other['faces']):
            face.update(j=j, ft='another name')
        other['planar_edges'].reverse()
        for edge in other['planar_edges']:
            edge['ends'].reverse()
            edge['faces'].reverse()
        self.assertEqual(project(orig, SETUP), project(other, SETUP))
        result = project(orig, SETUP, other, same_frame=True)
        self.assertFalse(any(v['changes'] for v in result['views'].values()))

    def test_all_mountings_select_the_same_physical_view(self):
        left, right = example(), example(True)
        for front, up in product(DIRECTIONS, repeat=2):
            if front[1] == up[1]:
                continue
            with self.subTest(front=front, up=up):
                result = project(left, dict(front=front, up=up), right, same_frame=True)
                role, = result['distinguishing_views']
                self.assertEqual(result['views'][role]['basis'][2], '+X')

    def test_changes_in_extent_are_distinct_from_changes_in_visibility(self):
        a, b = example(), example(width=38)
        result = project(a, SETUP, b, same_frame=True)
        self.assertFalse(result['views']['U']['same_lines'])
        self.assertIn('F', result['distinguishing_views'])
        self.assertIn('added', {x['change'] for x in result['views']['F']['changes']})
        with self.assertRaisesRegex(ValueError, '核实'):
            project(a, SETUP, b)

    def test_intersections_overlaps_and_only_part_of_one_edge_obscured(self):
        # Obscuring face covers 2 < x < 6. A transverse edge crosses at x=7/2.
        p = lambda x, y: (Fraction(x), Fraction(y))
        span = (p(0, 0), p(8, 0))
        rim = (p(2, -2), p(6, -2), p(6, 2), p(2, 2))
        lines = [span, (p(1, 0), p(3, 0)), (p(3, -1), p(4, 1)),
                 (p(2, -2), p(2, 2)), (p(6, -2), p(6, 2))]
        cuts = _split(lines)
        self.assertEqual([x for x, y in cuts[span]], [0, 1, 2, 3, Fraction(7, 2), 6, 8])
        target = [(span, 0, 0, 'back', ('end', 'side')), (span, 1, 1, 'front', ('end', 'base'))]
        cover = dict(screen=((0, 0, -1), -3, rim))
        found = _strokes(target, cover, cuts)
        self.assertEqual([s for s, _ in found.values()], ['visible', 'visible', 'hidden',
                                                           'hidden', 'hidden', 'visible'])
        self.assertEqual({edge for _, edge in found.values()}, {'front'})
        self.assertTrue(_covers(p(2, 0), rim))
        # Concavity at the top must not act as a cover.
        self.assertFalse(_covers(p(4, 1), rim[:3]+(p(4, 0), rim[-1])))

    def test_incomplete_or_inconsistent_scans_cannot_produce_visibility(self):
        cases = [lambda a: a.pop('planar_edges'),
                 lambda a: a['faces'][0].update(j=1),
                 lambda a: a['faces'][0]['code'].__setitem__(1, 80),
                 lambda a: a.update(issues=['unresolved']),
                 lambda a: a['planar_edges'].pop(),
                 lambda a: a['planar_edges'].append(a['planar_edges'][0]),
                 lambda a: a['planar_edges'][1].update(length_mm=52),
                 lambda a: a['planar_edges'][1].update(faces=['a', 'b']),
                 lambda a: a['faces'][0].update(props=[0, 0, 1])]
        for change in cases:
            report = example()
            change(report)
            with self.assertRaises(ValueError):
                shell(report)

    @staticmethod
    def _native():
        src = example()
        indices = {geometry_signature([f]): f['j'] for f in src['faces']}
        edges = []
        for row in src['planar_edges']:
            a, b = row['ends']
            params = SimpleNamespace(StartPoint=a, EndPoint=b, UMinValue=0, UMaxValue=1)
            curve = SimpleNamespace(Identity=3001, IsLine=True,
                                    GetLength3=lambda lo, hi, length=row['length_mm']: length/1000)
            edges.append(SimpleNamespace(GetCurve=curve, GetCurveParams3=params,
                                         adj=[indices[x] for x in row['faces']]))
        scan = SimpleNamespace(faces=src['faces'], adj=lambda e: e.adj)
        doc = SimpleNamespace(GetBodies2=lambda *a: [SimpleNamespace(GetEdges=edges)])
        api = SimpleNamespace(vector=lambda a, n: a, call=lambda x: x)
        return src, doc, scan, api, edges

    def test_optional_native_trace_is_all_or_nothing(self):
        src, doc, scan, api, edges = self._native()
        result = facets(doc, scan, api)
        self.assertEqual(len(result['planar_edges']), len(edges))
        self.assertEqual(shell(src)[1], shell(dict(src, **result))[1])
        edges[0].GetCurve.IsLine = False
        self.assertEqual(facets(doc, scan, api), {})
        edges[0].GetCurve.IsLine = True
        edges[1].adj = [-5, 1]
        self.assertEqual(facets(doc, scan, api), {})

    def test_actual_plane_intersection_can_be_returned_as_spcurve(self):
        src, doc, scan, api, edges = self._native()
        edge = edges[0]
        edge.GetCurve.Identity = 3006
        edge.GetCurve.IsLine = False
        a, b = src['planar_edges'][0]['ends']
        def at(t, order):
            return [x+t*t*(y-x) for x, y in zip(b, a)]
        edge.Evaluate2 = at
        result = facets(doc, scan, api)
        self.assertEqual(shell(src)[1], shell(dict(src, **result))[1])
        record, = [e for e in result['planar_edges'] if 'intersection' in e]
        self.assertEqual(len(record['intersection']['points']), 9)
        record['intersection']['points'][4][2] += .01
        with self.assertRaises(ValueError):
            shell(dict(src, **result))

    def test_unproved_spcurve_must_not_be_treated_as_a_chord(self):
        src, doc, scan, api, edges = self._native()
        edge = edges[0]
        edge.GetCurve.Identity = 3006
        edge.GetCurve.IsLine = False
        a, b = src['planar_edges'][0]['ends']
        def at(t, order):
            return [x+t*(y-x) for x, y in zip(a, b)]
        for wrong in [lambda t: [x+(.01 if t == .5 else 0) for x in at(t, 0)],
                      lambda t: at(1-t if t == .25 else t, 0),
                      lambda t: at(t*.99, 0)]:
            edge.Evaluate2 = lambda t, order: wrong(t)
            self.assertEqual(facets(doc, scan, api), {})
        edge.Evaluate2 = at
        edge.GetCurve.Identity = 3004
        self.assertEqual(facets(doc, scan, api), {})
        edge.GetCurve.Identity = 3006
        i, j = edge.adj
        scan.faces[i]['props'] = scan.faces[j]['props']
        self.assertEqual(facets(doc, scan, api), {})
