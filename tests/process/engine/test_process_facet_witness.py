"""A projected size extension is not a physical edge of a stepped blank."""
from fractions import Fraction
from unittest import TestCase

from process_facet_view import check
from process_visibility import project
from .test_process_visibility import SETUP, faceted


def heel():
    # Both oblique side faces continue through a shallow rear lip.
    # Its intersections with the flanks are well inside the overall width.
    points = dict(a=[0,0,27], b=[18,0,0], c=[29,0,0], d=[41,0,18], e=[41,0,48], f=[0,0,48],
                  g=[0,27,27], h=[41,27,18], i=[41,27,48], k=[0,27,48],
                  m=[12,27,9], n=[35,27,9], p=[12,39,9], q=[35,39,9],
                  r=[29,39,0], s=[18,39,0])
    loops = ['abcdef','gkihnm','bagmps','afkg','feik','edhi','dcrqnh','cbsr','spqr','pmnq']
    return faceted(points, loops)


def measured(view):
    def coords(values):
        return tuple(tuple(map(Fraction, p)) for p in values)
    return [(coords(s['edge_mm']), s['style'], coords(s['line_mm'])) for s in view['strokes']]


class FacetWitnessTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = project(heel(), SETUP)

    def test_actual_intersection_and_material_at_the_rear(self):
        # A continuous through-bevel produces a trapezoid at the rear.
        front_area = 41*48 - 18*27/2 - 12*18/2
        rear_area = (11+23)*9/2
        solid, = self.result['material']['solids']
        self.assertEqual(Fraction(solid['volume_mm3']), front_area*27+rear_area*12)
        front = self.result['views']['F']
        strokes = measured(front)
        rear, = [s for s in strokes if s[1] == 'hidden']
        self.assertEqual(rear, (((12,27,9),(35,27,9)), 'hidden', ((12,9),(35,9))))
        self.assertEqual(check(front, strokes)['visible_runs'], 6)
        top = self.result['views']['U']
        edges = {s[0] for s in measured(top) if s[1] == 'hidden'}
        self.assertEqual(edges, {((x,0,0),(x,39,0)) for x in (18,29)})
        self.assertEqual(check(top, measured(top))['hidden_runs'], 2)

    def test_projected_side_extensions_cannot_create_a_full_width_foot(self):
        front = self.result['views']['F']
        strokes = measured(front)
        for x,z in [(0,27),(41,18)]:
            owner, = [e for e, _, p in strokes if p == ((x,z),(x,48))]
            with self.assertRaisesRegex(ValueError, '超出端点'):
                check(front, strokes+[(owner,'visible',((x,0),(x,z)))])
        fake = ((0,39,9),(41,39,9))
        with self.assertRaisesRegex(ValueError, '来源边改变') as caught:
            check(front, strokes+[(fake,'visible',((0,9),(41,9)))])
        data = caught.exception.details
        self.assertEqual(data['span_mm'], ((12,9),(35,9)))
        self.assertEqual(data['extra_span_mm'], ((0,9),(41,9)))
        self.assertEqual(data['expected_edge_mm'], ((12,27,9),(35,27,9)))
        self.assertEqual((data['style'], data['observed_style']), ('hidden','visible'))

    def test_shortened_extended_or_wrong_depth_line_is_detected(self):
        front = self.result['views']['F']
        strokes = measured(front)
        owner, _, ends = next(s for s in strokes if s[1] == 'hidden')
        others = [s for s in strokes if s[1] != 'hidden']
        far = ((12,39,9),(35,39,9))
        for edge, points in [(owner,((12,9),(34,9))), (owner,((0,9),(41,9))), (far,ends)]:
            with self.subTest(edge=edge, points=points), self.assertRaises(ValueError):
                check(front, others+[(edge,'hidden',points)])
