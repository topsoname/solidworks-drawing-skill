"""A view can have the right lines but the wrong source edges."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_facet_view import check, plan
from process_projection import DIRECTIONS
from process_views import _outline_shift, view_plan
from process_visibility import project
from .test_process_visibility import example, SETUP


EDGE = ((4, 2, 3), (4, 10, 9))
OTHER = ((2, 2, 3), (2, 10, 9))
EXPECTED = dict(basis=('+Y', '+Z', '+X'), strokes=[
    dict(line_mm=((2, 3), (4, '9/2')), style='visible', edge_mm=EDGE),
    dict(line_mm=((4, '9/2'), (6, 6)), style='visible', edge_mm=EDGE),
    dict(line_mm=((6, 6), (10, 9)), style='hidden', edge_mm=EDGE)])
CORRECT = [(EDGE, 'visible', [(2, 3), (6, 6)]),
           (EDGE, 'hidden', [(10, 9), (8, 7.5)]),
           (EDGE, 'hidden', [(6, 6), (8, 7.5)])]


class FacetViews(TestCase):
    def test_default_three_and_the_only_direction_that_distinguishes(self):
        a, b = example(), example(True)
        for front, up in product(DIRECTIONS, repeat=2):
            if front[1] == up[1]:
                continue
            setup = dict(front=front, up=up)
            analysis = project(a, setup, b, same_frame=True)
            proof = plan(b, setup, analysis)
            self.assertEqual(proof['status'], 'review_only')
            self.assertFalse(proof['released'])
            spec = proof['facet_views']
            keys = spec['views']
            direction, = spec['distinguishing']
            self.assertEqual(set(keys), set('FRU') | {direction})
            result = view_plan([31, 42, 18], {}, setup, {}, projection_views=keys)
            self.assertEqual(set(result['basis']), set(keys))
            self.assertEqual(result['basis'][direction][2], '+X')
            self.assertFalse(result['feature_views'])

    def test_foreign_part_setup_or_missing_principal_views(self):
        a, b = example(), example(True)
        analysis = project(a, SETUP, b, same_frame=True)
        with self.assertRaises(ValueError):
            plan(a, SETUP, analysis)
        with self.assertRaises(ValueError):
            plan(b, dict(front='+Y', up='+Z'), analysis)
        with self.assertRaises(ValueError):
            view_plan([31, 42, 18], {}, SETUP, {}, projection_views=['F', 'L'])
        simple = project(b, SETUP)
        self.assertEqual(plan(b, SETUP, simple)['facet_views']['views'], list('FRU'))
        six = plan(b, SETUP, simple, six=True)['facet_views']['views']
        self.assertEqual(set(six), set('FRUBLD'))

    def test_harmless_splits_merge_only_by_source_and_style(self):
        result = check(EXPECTED, reversed(CORRECT))
        self.assertEqual(result, dict(source_edges=1, visible_runs=1, hidden_runs=1))
        other = [(EDGE, 'hidden', [(6, 6), (10, 9)]), (EDGE, 'visible', [(6, 6), (2, 3)])]
        self.assertEqual(check(EXPECTED, other), result)

    def test_missing_piece_wrong_owner_extra_ink_and_occlusion(self):
        for bad in [CORRECT[1:], CORRECT+CORRECT[:1], [], CORRECT[:2],
                    [(OTHER, *CORRECT[0][1:])]+CORRECT[1:],
                    [(EDGE, 'hidden', CORRECT[0][2])]+CORRECT[1:],
                    [(EDGE, 'visible', [(2, 3), (6, 6.01)])]+CORRECT[1:],
                    [(EDGE, 'visible', [(2, 3), (5, 5.25)]),
                     (EDGE, 'hidden', [(5, 5.25), (10, 9)])],
                    [(EDGE, 'visible', [(4, 4.5), (4, 4.5)])]+CORRECT]:
            with self.assertRaises(ValueError):
                check(EXPECTED, bad)
        bad = deepcopy(CORRECT)
        bad[2][2][1] = (7.99, 7.4925)
        with self.assertRaises(ValueError):
            check(EXPECTED, bad)

    def test_end_view_can_only_collapse_at_the_right_point(self):
        owner = ((0, 4, 5), (12, 4, 5))
        expected = check(EXPECTED, CORRECT)
        self.assertEqual(check(EXPECTED, CORRECT+[(owner, 'hidden', [(4, 5)]*2)]), expected)
        for points in [[(5, 4)]*2, [(4, 5), (4, 5.002)]]:
            with self.assertRaises(ValueError):
                check(EXPECTED, CORRECT+[(owner, 'hidden', points)])

    def test_fit_actual_outlines_without_changing_scale_or_alignment(self):
        rectangles = [(808, 519, 1112, 837), (78, 519, 382, 837),
                      (428, 519, 762, 837), (808, 139, 1112, 474)]
        dx, dy = _outline_shift(rectangles)
        self.assertEqual(dx, 0)
        self.assertEqual(dy, -22.5)
        moved = [(a+dx, b+dy, c+dx, d+dy) for a, b, c, d in rectangles]
        self.assertEqual(_outline_shift(moved), [0, 0])
        self.assertIsNone(_outline_shift([(0, 200, 1150, 300)]))
        self.assertIsNone(_outline_shift([(140, 110, 240, 300), (201, 120, 251, 258)]))

    def test_smaller_scale_retains_only_requested_views(self):
        roles = list('FRUB')
        args = dict(span=[60, 54, 48], setup=dict(front='-X', up='+Z'), projection_views=roles)
        a = view_plan(**args)
        b = view_plan(**args, after_denominator=a['denominator'])
        self.assertGreater(b['denominator'], a['denominator'])
        self.assertEqual(a['basis'], b['basis'])
        self.assertEqual(b['centers']['F'][0], b['centers']['U'][0])
        self.assertEqual(b['centers']['B'][1], b['centers']['R'][1])
        with self.assertRaises(ValueError):
            view_plan(**args, after_denominator=100)
