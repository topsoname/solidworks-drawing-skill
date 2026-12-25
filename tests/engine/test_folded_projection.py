from math import dist, sqrt
from unittest import TestCase
import review_plan
from dimension_evidence import check


def pt(x, y, z):
    return dict(front=[x, z], plan=[x, y])


def item(points, **kw):
    return dict(id='common', kind='projectors', points=points, **kw)


class Folded(TestCase):
    def test_quadrants_and_boundary_are_not_projection_methods(self):
        sign = [(-1, 1), (1, 1), (1, -1), (-1, -1), (-1, 0), (0, -1), (0, 0)]
        regions = ['I', 'II', 'III', 'IV', 'HP', 'VP', 'XY']
        points = {name: pt(i, y, z) for i, (name, (y, z)) in enumerate(zip(regions, sign))}
        row = check(item(points))
        self.assertFalse(row['issues'])
        for name, p in row['points'].items():
            self.assertEqual(name, p['region'])
        points['IV']['quadrant'] = 'III'
        self.assertEqual(check(item(points))['issues'], ['IV:region_conflict'])

    def test_axis_and_pixel_to_mm_with_inverted_y(self):
        # On a downward projector axis in image space, sheet-up points right.
        row = check(item(dict(a=dict(front=[16, 23], plan=[-2, 23])),
                         axis=[[10, 5], [10, 22]], y_down=True, mm_per_unit=.5))
        self.assertEqual(row['points']['a']['xyz_mm'], [9, -6, 3])
        p = dict(front=[3, 4], plan=[-1, 7])
        row = check(item(dict(a=p), axis=[[0, 0], [3, 4]]))
        self.assertEqual(row['points']['a']['region'], 'HP')
        self.assertEqual(row['points']['a']['xyz_mm'], [5, 5, 0])

    def test_plan_is_shorter_and_trace_is_on_edge(self):
        pts = dict(A=pt(0, -8, -3), B=pt(6, -8, 5), C=pt(6, -2, 5))
        e = dict(ends=['A', 'B'], measure_in='front', compare=dict(true_mm=10))
        case = item(pts, edges=[e], faces=[dict(vertices=['A','B','C'])])
        r = review_plan.review(dict(evidence_checks=[case]))
        self.assertFalse(r['issues'])
        edge = r['evidence'][0]['edges'][0]
        self.assertEqual(edge['values']['plan_mm'], 6)
        self.assertEqual(edge['true_views'], ['front'])
        self.assertEqual(edge['ht']['mode'], 'edge')
        self.assertEqual(edge['ht']['xyz_mm'], [2.25, -8, 0])
        self.assertEqual(edge['vt']['mode'], 'parallel')
        e.update(measure_in='plan', compare=dict(true_mm=6, plan_mm=6, hp_deg=0))
        r = review_plan.review(dict(evidence_checks=[case]))
        self.assertEqual(r['evidence'][0]['issues'], ['edges[0]:foreshortened',
                         'edges[0]:conflict_true_mm', 'edges[0]:conflict_hp_deg'])
        self.assertIn('实长', r['ai_review']['tasks'][0]['reason'])

    def test_profile_line_and_extension_not_finite_crossing(self):
        pts = dict(a=pt(12, -10, 16), b=pt(12, -20, 26), c=pt(16, 0, 0), d=pt(18, 0, 0))
        result = check(item(pts, edges=[dict(ends=['a', 'b']), dict(ends=['c', 'd'])]))
        edge, on_axis = result['edges']
        self.assertEqual(edge['true_views'], ['side'])
        self.assertEqual(edge['ht']['mode'], 'extension')
        self.assertEqual(edge['vt']['xyz_mm'], [12, 0, 6])
        self.assertAlmostEqual(edge['values']['hp_deg'], 45)
        self.assertEqual(on_axis['ht']['mode'], 'contained')
        self.assertEqual(on_axis['vt']['mode'], 'contained')

    def test_planar_face_in_true_size_even_with_three_collinear_points(self):
        pts = dict(a=pt(1, 0, 0), b=pt(3, 0, 0), c=pt(7, 0, 0),
                   d=pt(7, 4, 4), e=pt(1, 4, 4))
        obj = item(pts, faces=[dict(vertices=list(pts))])
        r = check(obj)
        face = r['faces'][0]
        self.assertEqual(face['true_views'], [])
        self.assertAlmostEqual(face['hp_deg'], 45)
        self.assertAlmostEqual(face['vp_deg'], 45)
        for p, q in zip(face['uv_mm'], pts.values()):
            self.assertAlmostEqual(dist(p, face['uv_mm'][0]),
                                   dist(r['points']['a']['xyz_mm'],
                                        [*q['plan'], q['front'][1]]))
        pts['e'] = pt(1, 4, 5)
        self.assertEqual(check(obj)['issues'], ['faces[0]:nonplanar'])

    def test_near_plane_and_misaligned_block_only_dependent_quantities(self):
        pts = dict(a=pt(5, 3, 2), b=pt(7, 4, 6), c=pt(12, .003, 3), d=pt(10, 20, 3))
        pts['d']['front'][0] = 17
        r = check(item(pts, resolution_mm=.01, edges=[dict(ends=['a','b']), dict(ends=['b','c'])]))
        self.assertEqual(r['issues'], ['c:near_plane', 'd:misaligned', 'edges[1]:unresolved_points'])
        self.assertAlmostEqual(r['edges'][0]['values']['true_mm'], sqrt(21))
        self.assertNotIn('values', r['edges'][1])
        self.assertNotIn('region', r['points']['c'])

    def test_wrong_plan_length_conflicts_independently_of_key(self):
        pts = dict(A=pt(0, -11, 0), B=pt(24, 13, 0))
        row = check(item(pts, edges=[dict(ends=['A','B'], compare=dict(dx_mm=24, plan_mm=24))]))
        self.assertEqual(row['issues'], ['edges[0]:conflict_plan_mm'])
        self.assertAlmostEqual(row['edges'][0]['values']['true_mm'], 24*sqrt(2))

    def test_invalid_projection_inputs(self):
        for kw in [dict(axis=[[3, 0], [3, 0]]), dict(edges=[dict(ends=['a','x'])]),
                   dict(mm_per_unit=True), dict(faces=[dict(vertices=['a', 'a', 'a'])]),
                   dict(y_down=1), dict(resolution_mm=0), dict(method='first')]:
            with self.assertRaises(ValueError):
                check(item(dict(a=pt(0, 10, 8)), **kw))
