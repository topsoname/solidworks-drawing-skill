"""Independent checks for shoulder levels, arc adjacency and actual supports."""
from copy import deepcopy
from math import sqrt
from unittest import TestCase

from process_profile import plan, project
from process_profile_view import unproject
from process_virtual_sharp import _transition, analyze
from .test_process_blank import part


SETUP = dict(front='+Z', up='+Y')


def shoulder(double=False):
    # Radius 5. Tangent through (1, -3) with direction (3, -4) meets y=-5 at x=2.5.
    arc = dict(sweep=53.130102354)
    pts = [[5, 0], [1, -3], [5, -5], [5-sqrt(5), -2*sqrt(5)]]
    lines = dict(slope=[[-2, 1], [1, -3]], end=[[5, -5], [8, -5] if double else [5, -8]])
    return arc, pts, lines


def layout(shift=0, hole_shift=0, missing=False, extra=False):
    rows, points = [], {}

    def add(key, shape, **kw):
        rows.append(dict(role=key, outer='diameter' not in kw, **kw))
        points[key] = shape

    for sign in (-1, 1):
        arc, pts, lines = shoulder()
        def move(shape):
            return [[sign*(x+4)+shift, y] for x, y in shape]
        add('arc'+str(sign), move(pts), arc_mid=pts[-1], **arc)
        for k, shape in lines.items():
            add(k+str(sign), move(shape), segment=True)
        if not (missing and sign == -1):
            add('side'+str(sign), [[sign*12, -8], [sign*12, -14]], segment=True)
        x = sign*7+hole_shift
        add('circle'+str(sign), [[x, -11], [x+1, -11]], diameter=2)
    if extra:
        add('middle', [[0, -11], [1, -11]], diameter=2)
    add('bottom', [[-12, -14], [12, -14]], segment=True)
    return analyze(rows, points, [[-12, 12], [-14, 1]], 'horizontal')


class CornerTests(TestCase):
    def test_arbitrary_edge_order_and_curve_sense(self):
        arc, pts, lines = shoulder(True)
        a = _transition('r', arc, pts, lines, None)
        self.assertEqual(a['kind'], 'virtual_sharp')
        self.assertEqual(a['point_mm'], [2.5, -5])
        pts[1:3] = pts[1:3][::-1]
        rev = {k: v[::-1] for k, v in reversed(list(lines.items()))}
        self.assertEqual(_transition('r', arc, pts, rev, None), a)

    def test_level_has_to_be_supplied_and_can_be_wrong(self):
        arc, pts, lines = shoulder()
        for level, kind in [(None, 'needs_level_direction'), ('vertical', 'incompatible_level')]:
            actual = _transition('r', arc, pts, lines, level)
            self.assertEqual(actual['kind'], kind)
            self.assertNotIn('point_mm', actual)
        actual = _transition('r', arc, pts, lines, 'horizontal')
        self.assertEqual(actual['kind'], 'level_intersection')
        self.assertEqual(actual['level_anchor_mm'], [5, -5])
        self.assertEqual(actual['point_mm'], [2.5, -5])

    def test_no_point_when_the_join_is_ambiguous_or_not_tangent(self):
        arc, pts, lines = shoulder()
        ambiguous = dict(lines, also=[[1, -3], [0, -4]])
        self.assertEqual(_transition('r', arc, pts, ambiguous, 'horizontal')['kind'], 'not_a_line_pair')
        lines['slope'][0][0] += 1
        self.assertEqual(_transition('r', arc, pts, lines, 'horizontal')['kind'], 'not_tangent')

    def test_do_not_extend_back_into_the_segment(self):
        arc, pts, lines = shoulder(True)
        lines['slope'][0] = [4, -7]
        self.assertEqual(_transition('r', arc, pts, lines, None)['kind'], 'outside_extension')

    def test_span_and_midpoint_are_independent(self):
        for i, j in ((0, 0), (-1, 0), (0, 1), (1, -1), (1, 1)):
            data = layout(i, j)
            a, b = data['construction_span'], data['opening_span']
            self.assertEqual([a['length_mm'], b['length_mm']], [13, 14])
            self.assertEqual([a['offset_from_edges_mm'], b['offset_from_edges_mm']], [i, j])
            self.assertEqual(data['construction_minus_opening_center_mm'], i-j)
            for h in data['round_openings']:
                self.assertEqual(h['center_to_edges_mm']['vertical_min'], 3)
                self.assertNotIn('vertical_max', h['center_to_edges_mm'])

    def test_missing_edges_and_larger_patterns(self):
        data = layout(missing=True)
        self.assertNotIn('offset_from_edges_mm', data['construction_span'])
        self.assertNotIn('horizontal_min', data['round_openings'][0]['center_to_edges_mm'])
        self.assertIsNone(layout(extra=True)['opening_span'])
        self.assertIsNone(layout(extra=True)['construction_minus_opening_center_mm'])


class ProfileTests(TestCase):
    def test_real_edges_only_and_rounded_end_not_a_sharp(self):
        data = project(part(2), SETUP)
        self.assertEqual(data['transitions'][0]['kind'], 'not_a_line_pair')
        self.assertNotIn('horizontal_max', data['outer_edges'])
        h, = data['round_openings']
        self.assertEqual(h['center_to_edges_mm'], dict(horizontal_min=14, vertical_min=4, vertical_max=8))
        self.assertEqual(h['diameter_mm'], 4)
        self.assertFalse(data['released'])

    def test_reverse_and_turn_the_model(self):
        report = part(2)
        for front, up, point in [('-Z', '+Y', [-18, 6]), ('+Z', '-X', [6, -18]),
                                 ('-Z', '+X', [6, 18]), ('+Z', '-Y', [-18, -6])]:
            setup = dict(front=front, up=up)
            data = project(report, setup)
            self.assertEqual(data['round_openings'][0]['center_mm'], point)
            self.assertEqual(len(data['walls']), 5)
            for six in (False, True):
                spec = plan(report, setup, data, six=six)
                self.assertEqual(len(spec['contour_views']['views']), 6 if six else 4)
                self.assertEqual(spec['groups'], [])

    def test_separate_source_area_and_proof_checks(self):
        report = part(2)
        for bad in (dict(report, issues=['unsolved']), dict(report, strip_contours={}),
                    dict(report, solid_count=2)):
            with self.assertRaises(ValueError):
                project(bad, SETUP)
        bad = deepcopy(report)
        bad['strip_contours']['-Z'][0]['length'] += .1
        with self.assertRaises(ValueError):
            project(bad, SETUP)
        with self.assertRaises(ValueError):
            project(report, SETUP, 'draft')
        data = project(report, SETUP)
        data['round_openings'][0]['center_mm'][0] += 1
        with self.assertRaises(ValueError):
            plan(report, SETUP, data)

    def test_both_paper_origins_scaling_and_rear_reflection(self):
        matrix = [1, 0, 0, 0, 1, 0, 0, 0, 1, .24, .115, 0, .5]
        for role, x in [('F', 244), ('B', 236)]:
            self.assertEqual(unproject(dict(a=[[x, 119]]), matrix, role), dict(a=[[8, 8]]))
        with self.assertRaises(ValueError):
            unproject({}, matrix, 'U')
