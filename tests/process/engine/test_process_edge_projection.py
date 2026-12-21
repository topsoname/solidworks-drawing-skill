"""Cross-reference a finite 3D edge, including portions masked by other edges."""
from fractions import Fraction as Q
from unittest import TestCase

from process_edge_projection import _overlap, analyze, trace
from process_visibility import project
from .test_process_visibility import SETUP, example


def line(p, q):
    return tuple(tuple(map(Q, v)) for v in (p, q))


def find(data, a, b):
    edge, = [r for r in data['edges'] if r['edge_mm'] == [list(map(str, p)) for p in (a, b)]]
    return edge


class EdgeTests(TestCase):
    def test_hidden_line_and_coincident_edge_are_distinct(self):
        data = project(example(True), SETUP)['edge_projection']
        self.assertEqual(len(data['edges']), 18)
        row = find(data, (0, 0, 0), (0, 0, 18))
        self.assertEqual(row['true_and_visible'], ['F', 'L'])
        self.assertEqual(row['views']['U']['kind'], 'point')
        self.assertEqual(row['views']['U']['runs'], [])
        right = row['views']['R']['runs']
        self.assertEqual([v['style'] for v in right], ['masked', 'masked'])
        self.assertEqual([v['nearer_style'] for v in right], ['visible', 'visible'])
        self.assertEqual(right[0]['fraction'], ['0', '7/18'])
        self.assertEqual(right[1]['fraction'], ['7/18', '1'])
        self.assertNotEqual(right[0]['nearer_edge_mm'], right[1]['nearer_edge_mm'])
        diagonal = find(data, (19, 42, 18), (31, 0, 7))
        self.assertEqual(diagonal['views']['R']['kind'], 'foreshortened')
        self.assertEqual(diagonal['views']['R']['runs'], [dict(style='hidden', fraction=['0', '1'])])

    def test_order_follows_physical_endpoints_even_when_view_is_reversed(self):
        edge = line((0, 2, 3), (8, 2, 3))
        span = line((-8, 3), (0, 3))
        split = [(Q(x), Q(3)) for x in (-8, -6, -4, -2, 0)]
        strokes = {(s, t): ('visible' if s[0] < -2 else 'hidden', edge)
                   for s, t in zip(split, split[1:])}
        r = trace(edge, ('-X', '+Z', '+Y'), {span: split}, strokes)
        self.assertEqual(r['line_mm'], [['0', '3'], ['-8', '3']])
        self.assertEqual(r['runs'], [dict(fraction=['0', '0.25'], style='hidden'),
                                     dict(fraction=['0.25', '1'], style='visible')])
        self.assertEqual(r['length_mm'], ['8', '8'])

    def test_extent_only_matches_shared_spatial_segments(self):
        r = project(example(width=34), SETUP, example(), same_frame=True)['edge_projection']
        self.assertEqual(r['counts'], dict(same_extent=7, shorter=3, new=6))
        row = find(r, (0, 0, 0), (31, 0, 0))
        self.assertEqual(row['extent'], 'shorter')
        self.assertEqual(row['before']['common_fraction'], '1')
        before = find({'edges': r['changed_before']}, (0, 0, 0), (34, 0, 0))
        self.assertEqual(before['common_fraction'], '31/34')
        self.assertEqual(before['spans'][0]['fraction'], ['0', '31/34'])
        back = project(example(), SETUP, example(width=34), same_frame=True)['edge_projection']
        self.assertEqual(back['counts'], dict(same_extent=7, partial=3, new=6))
        self.assertEqual(find(back, (0, 0, 0), (34, 0, 0))['before'], {
            'common_fraction': '31/34',
            'spans': [dict(fraction=['0', '31/34'], other_edge_mm=row['edge_mm'])]})

    def test_join_disjoint_portions_and_reject_multiply_covered_line(self):
        def segment(x, y):
            return line((3, x, 2*x), (3, y, 2*y))
        edge = segment(0, 12)
        partial = _overlap(edge, [segment(-1, 1), segment(9, 13), segment(12, 15),
                                  line((3, 0, 1), (3, 12, 25)), line((2, 6, 12), (4, 6, 12))])
        self.assertEqual(partial['common_fraction'], '1/3')
        self.assertEqual([x['fraction'] for x in partial['spans']], [['0', '1/12'], ['0.75', '1']])
        with self.assertRaises(ValueError):
            _overlap(edge, [segment(0, 8), segment(6, 12)])
        before = {segment(0, 5): ('a', 'b'), segment(5, 12): ('a', 'c')}
        joined = analyze([(None, before, {}), (None, {edge: ('a', 'd')}, {})], {}, {})
        self.assertEqual(joined['counts'], {'joined': 1})
        self.assertEqual(len(joined['edges'][0]['before']['spans']), 2)
