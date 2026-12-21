"""Two solids can have zero common volume and yet touch in three different ways."""
from copy import deepcopy
from fractions import Fraction
from math import dist, sqrt
from unittest import TestCase

from process_body_pair import contact, project, unpack
from process_compare import geometry_signature
from process_facet_view import _coincident, _subspans, _verified, plan
from process_facets import normal, shell
from .test_process_material import box, solid
from .test_process_visibility import SETUP


def fixture(a=None, b=None):
    parts = [a or box(), b or box(4, 7, transform=lambda p: (p[0], p[1]+3, p[2]))]
    faces, groups = [], []
    for _, edges, loops in parts:
        names = {}
        for key, loop in loops.items():
            v = normal(loop)
            area = sqrt(sum(x*x for x in v))/2
            bounds = [float(fn(axis)) for fn in (min, max) for axis in zip(*loop)]
            face = dict(j=len(faces), code=[4001, area, bounds], props=[x/(2*area) for x in v])
            names[key] = geometry_signature([face])
            faces.append(face)
        groups.append([dict(ends=[list(map(float, p)) for p in e],
                            length_mm=dist(*e), faces=[names[k] for k in sides])
                       for e, sides in edges.items()])
    return dict(action='inspect', model_digest='f'*64, config='two',
                faces=faces, holes=[], issues=[], planar_bodies=groups)


class BodyPairTests(TestCase):
    def test_shared_edge_two_valid_owners_and_one_stroke(self):
        src = fixture()
        analysis = project(src, SETUP)
        self.assertFalse(analysis['released'])
        touch, = analysis['body_pairs']
        self.assertFalse(touch['single_solid'])
        self.assertEqual(touch['common_mm3'], '0')
        self.assertEqual(touch['kind'], 'line')
        self.assertEqual(touch['segments'], [
            dict(ends_mm=[['4', '3', '0'], ['4', '3', '3']], length_mm=['3', '3'])])
        self.assertEqual(touch['points_mm'], [])
        proof = plan(src, SETUP, analysis, two_bodies=True, six=True)
        spec = proof['facet_views']
        self.assertEqual(len(spec['edges']), 23)
        self.assertEqual([len(group) for group in spec['body_edges']], [12, 12])
        src['planar_bodies'].reverse()
        src['faces'].reverse()
        self.assertEqual(project(src, SETUP), analysis)
        shape, sources = _verified({}, src['faces'], src, spec)
        self.assertEqual((len(shape[1]), len(sources)), (23, 24))
        pairs = [ids for e, ids in sources if e == ((4, 3, 0), (4, 3, 3))]
        self.assertEqual(len(pairs), 2)
        self.assertTrue(set(pairs[0]).isdisjoint(pairs[1]))
        spec['contact']['kind'] = 'face'
        with self.assertRaises(ValueError):
            _verified({}, src['faces'], src, spec)

    def test_face_area_uses_both_denominators_without_counting_boundary_edges(self):
        # The top plane rises 1 in 1. The second solid covers a quarter of it.
        a = box(height=lambda x, y: 4+x)
        b = box(1, 2, floor=0, height=lambda x, y: 2,
                transform=lambda p: (p[0], p[1], p[2]+4+p[0]))
        touch = contact([a, b])
        self.assertEqual(touch['kind'], 'face')
        patch, = touch['patches']
        self.assertEqual(patch['fractions'], ['0.25', '1'])
        lo, hi = map(Fraction, patch['area_mm2'])
        self.assertLess(lo**2, 18)
        self.assertGreater(hi**2, 18)
        self.assertNotIn('segments', touch)

    def test_line_on_concave_face_does_not_bridge_the_gap(self):
        a = solid([(0, 0), (5, 0), (5, 4), (4, 4), (4, 1), (1, 1), (1, 4), (0, 4)])
        b = box(-1, 6, transform=lambda p: (p[0], p[1]+2, p[2]+3+p[1]))
        for parts in ([a, b], [b, a]):
            touch = contact(parts)
            self.assertEqual(touch['kind'], 'line')
            self.assertEqual([s['ends_mm'] for s in touch['segments']], [
                [['0', '2', '3'], ['1', '2', '3']], [['4', '2', '3'], ['5', '2', '3']]])

    def test_point_on_interior_or_corner_clearance_and_interference(self):
        for dx, dy in ((1, 1), (4, 3)):
            b = box(transform=lambda p: (p[0]+dx, p[1]+dy, sum(p)+3))
            touch = project(fixture(b=b), SETUP)['body_pairs'][0]
            self.assertEqual(touch['kind'], 'point')
            self.assertEqual(touch['points_mm'], [[str(dx), str(dy), '3']])
        gap = box(transform=lambda p: (p[0], p[1], p[2]+3+Fraction(1, 10000)))
        self.assertEqual(project(fixture(b=gap), SETUP)['body_pairs'][0]['kind'], 'separate')
        with self.assertRaisesRegex(ValueError, '干涉'):
            project(fixture(b=box(3, 7)), SETUP)

    def test_two_models_require_explicit_common_frame(self):
        a, b = fixture(), fixture(b=box(4, 7))
        with self.assertRaises(ValueError):
            project(a, SETUP, b)
        r = project(a, SETUP, b, same_frame=True)
        self.assertEqual([x['kind'] for x in r['body_pairs']], ['line', 'face'])
        self.assertIn('U', r['distinguishing_views'])
        with self.assertRaises(ValueError):
            plan(a, SETUP, r, two_bodies=True)

    def test_lost_reassigned_or_duplicated_faces_and_mixed_traces(self):
        original = fixture()
        with self.assertRaises(ValueError):
            shell(original)
        for mode in range(8):
            src = deepcopy(original)
            a, b = src['planar_bodies']
            if mode == 0:
                src['planar_edges'] = a
            elif mode == 1:
                b[0]['faces'][0] = a[0]['faces'][0]
            elif mode == 2:
                a.pop()
            elif mode == 3:
                src['planar_bodies'].append(a)
            elif mode == 4:
                a[0]['faces'] = None
            elif mode == 5:
                src['issues'] = ['incomplete']
            elif mode == 6:
                src['faces'].pop()
            else:
                src['holes'] = [{}]
            with self.assertRaises(ValueError):
                unpack(src)

    def test_coincidence_requires_two_disjoint_pairs_and_identical_extents(self):
        owner = ((4, 3, 0), (4, 3, 3))
        a = (owner, 'hidden', [(4., 0.), (4., 3.)], ('a', 'b'))
        b = (owner, 'hidden', [(4., 3.), (4.+1e-13, 0.)], ('c', 'd'))
        self.assertEqual(list(_coincident([a, b])), [a[:3]])
        for bad in ([a, a], [a, b, b], [a, (*b[:3], ('a', 'c'))]):
            with self.assertRaises(ValueError):
                list(_coincident(bad))
        for other in [(owner, 'visible', *b[2:]), (owner, 'hidden', [(4, 1), (4, 3)], b[3])]:
            self.assertEqual(len(list(_coincident([a, other]))), 2)

    def test_partial_shared_edge_keeps_both_whole_owners(self):
        b = box(4, 7, floor=1, height=lambda x, y: 2,
                transform=lambda p: (p[0], p[1]+3, p[2]))
        src = fixture(b=b)
        r = project(src, SETUP)
        pair = r['body_pairs'][0]
        self.assertEqual(pair['kind'], 'line')
        self.assertEqual(pair['segments'][0]['length_mm'], ['1', '1'])
        spans = pair['projection_spans']
        self.assertEqual([len(s['owners']) for s in spans], [1, 2, 1])
        self.assertEqual([s['span_mm'] for s in spans], [
            [['4', '3', str(k)], ['4', '3', str(k+1)]] for k in range(3)])
        self.assertEqual([v['edge_mm'] for v in spans[1]['owners']],
                         [[['4', '3', '0'], ['4', '3', '3']], spans[1]['span_mm']])
        proof = plan(src, SETUP, r, two_bodies=True)
        shape, sources = _verified({}, src['faces'], src, proof['facet_views'])
        self.assertEqual(len(shape[1]), 25)
        (owner, parts), = [value for value in sources.values() if value[1]]
        self.assertEqual(len(parts), 3)
        for basis in [('+X', '+Z', '-Y'), ('-X', '-Z', '-Y')]:
            sgn = 1 if basis[0][0] == '+' else -1
            pts = [(4*sgn, 2.5*sgn), (4*sgn, .5*sgn)]
            seen = list(_subspans(basis, owner, 'visible', pts, parts))
            self.assertEqual([edge for edge, _, _ in seen], list(parts))
            self.assertEqual([dist(*line) for _, _, line in seen], [.5, 1, .5])
            for bad in [[(0, 1), (0, 3)], [(4, -1), (4, 3)], [(4, 2)]*2]:
                with self.assertRaises(ValueError):
                    list(_subspans(basis, owner, 'visible', bad, parts))

    def test_mismatched_counts_also_block_bare_and_single_body_paths(self):
        from process_compare import compare
        from .test_process_visibility import example
        for count in [2, 3, 0, False, '1']:
            bad = dict(example(), solid_count=count)
            with self.assertRaises(ValueError):
                shell(bad)
            with self.assertRaises(ValueError):
                compare(bad, example(), same_frame=True)
