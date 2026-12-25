"""Minimum webs on trimmed edges and across holes cut at different stations."""
from fractions import Fraction as F
from itertools import product
from math import cos, dist, pi, sin
from unittest import TestCase

from process_ligament import _foot, limits, measure
from process_sheet_route import separation


def point(x, y):
    return F(str(x)), F(str(y))


def arc(angle, rotate=0, radius=5, sense=1):
    def xy(t):
        u = t*sense+rotate
        return point(radius*cos(u), radius*sin(u))
    return (dict(sweep=angle*180/pi, diameter=2*radius),
            [point(0, 0), xy(0), xy(angle), xy(angle/2)], xy)


def spec(x, y, d, ref='A'):
    return {'along': {'from': ref, 'size': x}, 'across': {'from': 'C', 'size': y},
            'from_fixed': x, 'from_side': y, 'diameter': d}


class LigamentTests(TestCase):
    def test_line_foot_clamps_to_actual_segment(self):
        edge = [point(5, 1), point(8, 5)]
        for p, expected, place in [((1, 4), 5, 'endpoint'), ((2.5, 6), 5, 'line'), ((11, 9), 5, 'endpoint')]:
            value, kind, points = _foot(point(*p), {'segment': []}, edge)
            self.assertEqual(value, expected)
            self.assertEqual(kind, place)
            self.assertAlmostEqual(dist(p, points[0]), expected)
            self.assertAlmostEqual(dist(edge[0], points[0])+dist(points[0], edge[1]), 5)

    def test_arcs_against_uniform_samples_in_both_directions(self):
        for degrees, phase, sign in product([28, 90, 180, 228, 270, 350], [0, 1.3], [-1, 1]):
            angle = degrees*pi/180
            data, pts, xy = arc(angle, phase, sense=sign)
            samples = [(float(x), float(y)) for x, y in (xy(angle*i/720) for i in range(721))]
            for i in range(17):
                direction = (i+.41)*pi/8.5
                for r in (2.5, 7):
                    p = point(r*cos(direction), r*sin(direction))
                    raw = list(map(float, p))
                    value, kind, witnesses = _foot(p, data, pts)
                    sampled = min(dist(raw, q) for q in samples)
                    self.assertLessEqual(float(value), sampled+1e-12)
                    self.assertLess(sampled-float(value), .0003)
                    self.assertAlmostEqual(dist(raw, witnesses[0]), float(value))
                    self.assertIn(kind, ('radial', 'endpoint'))

    def test_missing_quadrant_has_two_nearest_endpoints(self):
        data = {'sweep': 270, 'diameter': 10}
        pts = [point(0, 0), point(5, 0), point(0, -5), point(-3, 4)]
        d, kind, witnesses = _foot(point(1, -1), data, pts)
        self.assertEqual(kind, 'endpoint')
        self.assertCountEqual(witnesses, [[5, 0], [0, -5]])
        self.assertAlmostEqual(float(d), 17**.5)
        self.assertEqual(_foot(point(0, 0), data, pts), (5, 'concentric', []))
        self.assertEqual(_foot(point(-6, 0), data, pts), (1, 'radial', [[-5, 0]]))

    def test_pair_limits_include_prior_holes_and_cancel_a_common_datum(self):
        a = spec([5, 5.1], [2, 2], [2, 2.2], 'B')
        b = spec([9.1, 9.2], [5, 5.1], [3, 3.2], 'B')
        # Same far end, uncertainty of strip length affects both equally.
        a['from_fixed'], b['from_fixed'] = [24, 27], [20, 23]
        self.assertEqual(separation(a, b), (25, F('2.7')))
        a['along'] = {'from': 'A', 'size': [24, 27]}
        self.assertEqual(separation(a, b), (10, F('2.7')))

    def test_pairs_and_outline_have_different_limiting_conditions(self):
        def circle(key, source, x, diameter):
            return dict(role=key, feature=key, source=source, outer=source == 'blank',
                        diameter=diameter, center=[x, 0, 1], sweep=360, endpoints=[])
        targets = [circle('a', 'prior', -4, 4), circle('b', 'pierce', 4, 4),
                   circle('S', 'blank', 0, 20)]
        old = spec([5.8, 6.2], [10, 10], [4, 4.2])
        new = spec([13.8, 14.2], [10, 10], [4, 4])
        row = dict(outgoing=dict(a=old, b=new))
        measured = {k: dict(from_tip=x, from_side=10) for k, x in [('a', 6), ('b', 14)]}
        spec0 = dict(basis='sample', edge=3.6, outline_shift=.1, between=3.5)
        def run(**kwargs):
            return measure(row, targets, [0, 1], measured, limits({**spec0, **kwargs}, 2))
        result, issues = run()
        self.assertFalse(issues)
        pair, = result['between_holes']
        self.assertEqual(pair['sources'], ['prior', 'pierce'])
        self.assertEqual(pair['model_gap'], '4')
        self.assertEqual(pair['lower'], '3.5')
        self.assertEqual([e['lower'] for e in result['to_outline']], ['3.6', '3.7'])
        self.assertEqual(len(run(edge=3.61, between=3.51)[1]), 2)
        self.assertEqual(len(run(outline_shift=.21)[1]), 2)

    def test_missing_limit_basis_and_impossible_criteria(self):
        for data, n in [({}, 2), (dict(basis='x', edge=2), 1), (dict(basis='x', between=1), 1),
                        (dict(basis='x', edge=1, outline_shift=0), 0),
                        (dict(basis='x', edge=1, outline_shift=-.1), 2),
                        (dict(basis='x', between=0), 2), (dict(basis='x', pitch=2), 2)]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                limits(data, n)
