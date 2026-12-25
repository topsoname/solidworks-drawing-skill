"""Synthetic cap loops in different frames, offsets, through holes and vanishing lands."""
from copy import deepcopy
from fractions import Fraction
from math import dist, pi
from types import SimpleNamespace
from unittest import TestCase

from process_allowance import allowance
from process_compare import AXES, geometry_signature
from process_plate_stock import signature
from process_source import geometry, summarize
from .test_process_allowance import inputs
from .test_process_blank import part


def _source(scan, volume, axis):
    for j, face in enumerate(scan.faces):
        face['j'] = j
    model = geometry(scan, scan.strip_contours, volume, volume*7.8e-6, 'mock')
    model.update(model_digest='1'*64, mass_check='checked')
    report = dict(summarize(model, None), purpose='rough')
    plan = dict(kind='plate', units='mm', axis=axis, rough_thickness_mm=3,
                source={k: model[k] for k in ('model_digest', 'geometry_signature', 'config')},
                outline=dict(normal_stock_mm={}), openings='keep_all')
    return plan, report


def _section(report):
    return report['model']['prismatic_sections'][0]


def rectangular():
    plan, report = _source(SimpleNamespace(**part(1)), 2*(34*16-4*pi), 'Z')
    values = {(-1, 0): .25, (1, 0): 1.75, (0, 1): 2, (0, -1): 1}
    for w in _section(report)['straight_outline']['walls']:
        plan['outline']['normal_stock_mm'][w['key']] = values[tuple(w['normal'])]
    return plan, report


def polygon(points, stocks, axis='Z'):
    """Extrude a CCW polygon, reversing the edge sense and enumeration on one cap."""
    i = AXES.index(axis)

    def xyz(p, z):
        values = list(p)
        values.insert(i, z)
        return values

    walls, contours, keys = [], {}, []
    pairs = list(zip(points, points[1:]+points[:1]))
    area = sum(p[0]*q[1]-p[1]*q[0] for p, q in pairs)/2
    for p, q in pairs:
        length = dist(p, q)
        normal = ((q[1]-p[1])/length, (p[0]-q[0])/length)
        span = xyz(map(min, zip(p, q)), -1)+xyz(map(max, zip(p, q)), 1)
        wall = dict(code=[4001, length*2, span], props=xyz(normal, 0), rev=False)
        walls.append(wall)
        keys.append(geometry_signature([wall]))
    faces = walls[:]
    for sign, z in [('+', 1), ('-', -1)]:
        span = xyz(map(min, zip(*points)), z)+xyz(map(max, zip(*points)), z)
        cap = dict(code=[4001, area, span], props=xyz((0, 0), z), rev=False)
        faces.append(cap)
        edges = []
        for wall, (p, q) in zip(walls, pairs):
            ends = [xyz(p, z), xyz(q, z)]
            edges.append(dict(outer=True, faces=geometry_signature([cap, wall]),
                              ends=ends[::z], length=dist(p, q)))
        contours[sign+axis] = edges[::z]
    scan = SimpleNamespace(faces=faces[::-1], strip_contours=contours, config='mock')
    plan, report = _source(scan, 2*area, axis)
    plan['outline']['normal_stock_mm'] = dict(zip(keys, stocks))
    return plan, report


CHAMFERED = [(0, 0), (20, 0), (20, 6), (17, 10), (0, 10)]


class OutlineTests(TestCase):
    def test_asymmetric_stock_and_thickness_are_independent(self):
        plan, report = rectangular()
        old = deepcopy((plan, report))
        out = allowance(plan, report)
        self.assertEqual((plan, report), old)
        self.assertFalse(out['approved'] or out['released'])
        self.assertEqual(out['status'], 'review_only')
        self.assertFalse(out['end_stock_mm']['fixed'])
        profile = out['outline']
        self.assertEqual(profile['gross_area_mm2'], ['684', '684'])
        self.assertEqual(profile['added_area_mm2'], ['140', '140'])
        self.assertEqual(profile['walls'][0]['rough_start_mm'], [['-0.25']*2, ['-1']*2])
        self.assertEqual([row['normal_coverage'] for row in profile['walls']], ['full']*4)
        pairs = profile['plane_widths']
        self.assertEqual([p['rough_mm'] for p in pairs], [['19']*2, ['36']*2])
        self.assertEqual([p['shift_toward_first_mm'] for p in pairs], ['-0.5', '0.75'])
        self.assertAlmostEqual(out['net_area_mm2'], 684-4*pi, places=5)
        self.assertAlmostEqual(out['estimated_mass_kg'], 3*(684-4*pi)*7.8e-6, places=8)

    def test_pilot_and_omission_do_not_change_outer_area(self):
        plan, report = rectangular()
        key = _section(report)['round_openings'][0]['key']
        plan['openings'] = {key: dict(rough_diameter_mm=2, max_offset_mm=.2)}
        out = allowance(plan, report)
        self.assertAlmostEqual(out['net_area_mm2'], 684-pi, places=5)
        self.assertEqual(out['openings'][0]['radial_mm'], ['0.8', '1.2'])
        plan['openings'] = 'defer_all'
        self.assertAlmostEqual(allowance(plan, report)['volume_mm3'], 3*684, places=5)

    def test_oblique_side_and_finite_foot_not_extended_to_the_old_corner(self):
        for axis in AXES:
            plan, source = polygon(CHAMFERED, [0, 0, 1, 0, 0], axis)
            profile = allowance(plan, source)['outline']
            self.assertEqual(profile['axes'], [k for k in AXES if k != axis])
            wall = profile['walls'][2]
            self.assertEqual(wall['finish_start_mm'], ['20', '6'])
            self.assertEqual(wall['normal_coverage'], 'partial')
            a, b = map(Fraction, wall['normal_foot_finish_mm'])
            self.assertTrue(Fraction(4, 3) <= a < b == Fraction(17, 4))
            for bounds, target in [(profile['added_area_mm2'], Fraction(95, 24)),
                                   (wall['rough_length_mm'], Fraction(35, 12)),
                                   (wall['rough_start_mm'][1], Fraction(23, 3))]:
                lo, hi = map(Fraction, bounds)
                self.assertLessEqual(lo, target)
                self.assertGreaterEqual(hi, target)
                self.assertLess(hi-lo, Fraction(1, 10**10))

    def test_small_land_can_disappear_even_with_nonnegative_stock(self):
        for s in ['2.4', '2.4000000000001', 4]:
            with self.subTest(stock=s), self.assertRaisesRegex(ValueError, '侧壁消失'):
                allowance(*polygon(CHAMFERED, [0, 0, s, 0, 0]))
        profile = allowance(*polygon(CHAMFERED, [0, 0, '2.399', 0, 0]))['outline']
        self.assertEqual(profile['walls'][2]['normal_coverage'], 'partial')

    def test_skew_hexagon_and_permuted_walls(self):
        pts = [(1, 1), (9, 1), (12, 5), (9, 9), (1, 9), (-2, 5)]
        plan, source = polygon(pts, [1, 0, 0, 1, 0, 0])
        result = allowance(plan, source)
        profile = result['outline']
        self.assertEqual(len(profile['plane_widths']), 3)
        self.assertEqual(profile['gross_area_mm2'], ['102.5']*2)
        table = _section(source)['straight_outline']['walls']
        table.reverse()
        for edge in table:
            edge['ends_mm'].reverse()
        self.assertEqual(allowance(plan, source), result)
        self.assertEqual(len([r for r in profile['walls'] if r['normal_coverage'] == 'partial']), 2)

    def test_keep_matches_zero_with_irrational_lengths_and_shifted_origin(self):
        pts = [(x+1003, y-532) for x, y in [(0, 0), (9, 0), (0, 9)]]
        p, r = polygon(pts, [0, 0, 0])
        self.assertEqual(allowance(p, r)['volume_mm3'], allowance(dict(p, outline='keep'), r)['volume_mm3'])
        p['outline']['normal_stock_mm'] = dict.fromkeys(p['outline']['normal_stock_mm'], '0.5')
        out = allowance(p, r)['outline']
        self.assertFalse(out['plane_widths'])
        lo, hi = map(float, out['gross_area_mm2'])
        self.assertTrue(lo <= (10+2**-.5)**2/2 <= hi)
        self.assertLess(hi-lo, 1e-9)

    def test_incomplete_and_wrong_sources_do_not_fall_back_to_keep(self):
        p, r = rectangular()
        stocks = p['outline']['normal_stock_mm']
        k = next(iter(stocks))
        for change in [{}, dict(stocks, x=1), *[dict(stocks, **{k: v}) for v in [-1, True, None, 'NaN']]]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                allowance(dict(p, outline=dict(normal_stock_mm=change)), r)
        for name in ['straight_outline', 'outline_signature']:
            damaged = deepcopy(r)
            _section(damaged).pop(name)
            with self.assertRaises(ValueError):
                allowance(p, damaged)
            self.assertEqual(allowance(dict(p, outline='keep'), damaged)['outline'], 'keep')
        rounded, src = inputs()
        with self.assertRaisesRegex(ValueError, '直边外环'):
            allowance(dict(rounded, outline=p['outline']), src)

    def test_edge_key_change_or_hole_position_change_in_the_source(self):
        p, r = rectangular()
        walls = _section(r)['straight_outline']['walls']
        walls[0]['key'], walls[1]['key'] = walls[1]['key'], walls[0]['key']
        with self.assertRaisesRegex(ValueError, '采集来源'):
            allowance(p, r)
        p, r = rectangular()
        _section(r)['round_openings'][0]['center']['Y'] += 1
        with self.assertRaisesRegex(ValueError, '采集来源'):
            allowance(p, r)

    def test_actual_opening_has_to_fit_even_when_deferred(self):
        p, r = rectangular()
        p['openings'] = 'defer_all'
        model, s = r['model'], _section(r)
        for x in [2, 1, -3, 32]:
            s['round_openings'][0]['center']['X'] = x
            s['outline_signature'] = signature(model, s)
            with self.assertRaisesRegex(ValueError, '成品圆孔'):
                allowance(p, r)
        second = deepcopy(s['round_openings'][0])
        second.update(key='b', center=dict(X=10, Y=6))
        s['round_openings'].append(second)
        s['round_openings'][0]['center']['X'] = 14
        s['net_area_mm2'] -= 4*pi
        model['volume_mm3'] -= 8*pi
        s['outline_signature'] = signature(model, s)
        with self.assertRaisesRegex(ValueError, '相交或相切'):
            allowance(p, r)

    def test_concave_and_collinear_walls_are_not_silently_merged(self):
        for pts in [[(0, 0), (5, 0), (4, 2), (5, 4), (0, 4)],
                    [(0, 0), (2, 0), (5, 0), (5, 4), (0, 4)]]:
            p, r = polygon(pts, [1]*5)
            with self.assertRaisesRegex(ValueError, '严格凸'):
                allowance(p, r)
            self.assertEqual(allowance(dict(p, outline='keep'), r)['status'], 'review_only')

    def test_reversed_normal_and_wrong_cap_area_do_not_pass(self):
        p, r = rectangular()
        model, s = r['model'], _section(r)
        w = s['straight_outline']['walls'][0]
        w['normal'] = [-x for x in w['normal']]
        s['outline_signature'] = signature(model, s)
        with self.assertRaisesRegex(ValueError, '外法向'):
            allowance(p, r)
        p, r = rectangular()
        model, s = r['model'], _section(r)
        s['gross_area_mm2'] += 5
        s['net_area_mm2'] += 5
        model['volume_mm3'] += 10
        with self.assertRaisesRegex(ValueError, '直边面积'):
            allowance(p, r)

    def test_no_common_normal_span_for_an_existing_rough_edge(self):
        for stock in ('3.75', 4):
            p, r = polygon(CHAMFERED, [0, 0, stock, 4, 0])
            profile = allowance(p, r)['outline']
            side = profile['walls'][2]
            self.assertEqual(side['normal_coverage'], 'no_span')
            self.assertNotIn('normal_foot_finish_mm', side)
            self.assertIn(side['key'], profile['limited_normal_coverage'])
            self.assertGreater(Fraction(side['rough_length_mm'][0]), 0)
