"""Exercise the material side, finite rims, seam samples and projection separately."""
from copy import deepcopy
from itertools import product
from math import cos, pi, sin, sqrt
from types import SimpleNamespace
from unittest import TestCase

from process_compare import geometry_signature
from process_cross import project, scan
from process_cross_trace import sample
from process_cross_view import _branches, _circle, check_projection
from process_edges import _segments
from process_projection import DIRECTIONS
from process_sequence import sequence
from process_stage import stage
from process_views import view_plan


SETUP = dict(front='+Y', up='+Z')


def specimen(radius=6, sides=(1,), shift=0):
    """A centered vertical through bore intersected from one or both ends of Y."""
    R = 10
    faces, rims, seams = [], [], []
    dims = [29, 22, 18]
    box = [-d for d in dims]+dims
    keys = {}
    def face(kind, area, bbox, props):
        rec = dict(j=len(faces), props=props, code=[kind, round(area, 5), bbox], rev=kind == 4002)
        faces.append(rec)
        return geometry_signature([rec])

    for i in range(3):
        for sign in (-1, 1):
            radius_here = R if i == 2 else radius if i == 1 and sign in sides else 0
            section = 4*dims[i-1]*dims[i-2]-pi*radius_here**2
            bounds = box[:]
            bounds[i] = bounds[i+3] = sign*dims[i]
            keys[i, sign] = face(4001, section, bounds, [sign*int(k == i) for k in range(3)])

    def bore(i, r, low, high, sides):
        x = shift if i == 1 else 0
        bounds = [x-r, -r, -r, x+r, r, r]
        bounds[i], bounds[3+i] = low, high
        axis = [int(k == i) for k in range(3)]
        wall = face(4002, (high-low)*r*5, bounds, [x, 0, 0, *axis, r])
        for sign in sides:
            loc = [x, 0, 0]
            loc[i] = sign*dims[i]
            rims.append(dict(plane=keys[i, sign], wall=wall, circle=[*loc, *axis, r], sweep=2*pi))
        return wall

    if radius == R and len(sides) == 2:
        mains = {s: bore(2, R, min(0, 18*s), max(0, 18*s), (s,)) for s in sides}
    else:
        main = bore(2, R, -18, 18, (-1, 1))
        mains = dict.fromkeys((1, -1), main)
    for side in sides:
        cross = bore(1, radius, min(0, 22*side), max(0, 22*side), (side,))
        for branch in ((1, -1) if radius == R else (1,)):
            points = []
            for j in range(33):
                t = j*pi/32 if radius == R else j*pi/16
                x = radius*cos(t)
                points.append([x, side*sqrt(R*R-x*x), branch*radius*sin(t)])
            seams.append(dict(walls=[cross, mains[branch]], curve=3003 if radius == R else 3004,
                              points=points, ends=[points[0], points[-1]]))
    return dict(action='inspect', config='example', model_digest='c'*64, issues=[], holes=[],
                faces=faces, crossed_bores=dict(rims=rims, seams=seams))


def prior():
    before = specimen()
    before['faces'] = before['faces'][:7]
    before['model_digest'] = 'a'*64
    del before['crossed_bores']
    before['faces'][2]['code'][1] = before['faces'][3]['code'][1] = 58*36
    before['faces'][6]['code'][1] = round(2*pi*10*36, 5)
    return before


def operation(r=6, end='into_bore'):
    planes = dict(top='+Z', base='-Z', front='+Y', back='-Y', side='-X', stop='+X')
    stock = {p: dict(kind='plane') for p in planes}
    stock['b0'] = dict(kind='hole', diameter=[20, 20], end='through', entry='top', xy=[0, 0])
    step = dict(feature='b1', entry='front', method='cross_bore', intersects='b0',
                diameter=[r*2, r*2], end=end, xy=[0, 0])
    op = dict(id='OP20', locate=['base', 'back', 'side'], clamp=['stop'],
              inspect_from=['base', 'side'], setup_view=SETUP, highlight='red_thick', steps=[step])
    return dict(units='mm', planes=planes, stock=stock, operations=[op])


def display(radius, sides):
    after = specimen(radius, sides)
    shape = scan(after)
    seams = after['crossed_bores']['seams']
    bearing = _branches(shape, seams)
    spans = []
    for row in seams:
        pts = [dict(Y=p[1], Z=p[2]) for p in row['points'][:17]]
        if radius != 10:
            pts = [dict(Y=sqrt(100-radius**2+y**2)*sides[0], Z=y)
                   for y in (radius*i/256 for i in range(-256, 257))]
        spans.append((tuple(sorted(row['walls'])), pts))
    return shape, bearing, spans


class CrossTests(TestCase):
    def test_equal_diameters_do_not_make_four_bores(self):
        d = project(specimen(10, (-1, 1)), SETUP)
        self.assertEqual(set(d['bores']), {'Y', 'Z'})
        self.assertEqual(d['projection']['seam_edges'], 4)
        self.assertEqual(d['views']['R']['intersection'], 'diagonals')
        self.assertTrue(d['views']['F']['opening'] and d['views']['B']['opening'])
        self.assertFalse(d['released'])

    def test_single_side_does_not_imply_a_second_mouth(self):
        d = project(specimen(10), SETUP)
        self.assertTrue(d['views']['F']['opening'])
        self.assertFalse(d['views']['B']['opening'])
        self.assertEqual(d['projection']['seam_edges'], 2)

    def test_projection_follows_the_setup(self):
        part = specimen(6, (-1,))
        for front, up in product(DIRECTIONS, repeat=2):
            if front[1] == up[1]:
                continue
            result = project(part, dict(front=front, up=up))
            self.assertEqual(result['projection']['vertex_offset_mm'], ['8', '8'])
            for view in result['views'].values():
                side = view['basis'][2]
                if side[1] == 'X':
                    self.assertEqual(view['intersection'], 'curves')
                else:
                    self.assertEqual(view['opening'], side != '+Y')

    def test_nearly_equal_radii_remain_curved(self):
        d = scan(specimen(9.995, (-1, 1)))
        self.assertEqual(d['projection']['kind'], 'curves')
        lo, hi = map(float, d['projection']['vertex_offset_mm'])
        self.assertAlmostEqual(lo, .316188235, places=8)
        self.assertLess(hi-lo, 2e-12)
        with self.assertRaisesRegex(ValueError, '偏置'):
            scan(specimen(10, shift=.1))

    def test_reordering_does_not_change_the_analysis(self):
        a = specimen(10, (-1, 1))
        b = deepcopy(a)
        b['faces'].reverse()
        b['crossed_bores']['rims'].reverse()
        b['crossed_bores']['seams'].reverse()
        for row in b['crossed_bores']['seams']:
            for key in ('points', 'ends', 'walls'):
                row[key].reverse()
        self.assertEqual(scan(a), scan(b))

    def test_missing_duplicate_truncated_and_misattached_edges(self):
        bad = [lambda d: d['rims'].pop(),
               lambda d: d['rims'][0].update(sweep=pi),
               lambda d: d['seams'].pop(),
               lambda d: d['seams'].__setitem__(1, d['seams'][0]),
               lambda d: d['seams'][0]['points'].__setitem__(4, [0, 0, 0]),
               lambda d: d['seams'][0]['ends'].reverse(),
               lambda d: d['seams'][0]['walls'].pop(),
               lambda d: d['seams'][0].update(curve=3004),
               lambda d: d['seams'][0]['points'].__setitem__(5, d['seams'][0]['points'][3])]
        for change in bad:
            report = specimen(10, (-1, 1))
            change(report['crossed_bores'])
            with self.assertRaises(ValueError):
                scan(report)

    def test_bounded_edge_is_sampled_and_vertex_is_refined(self):
        def at(t, order):
            x = 6*cos(t)
            return [x, sqrt(100-x*x), 6*sin(t)]
        start = .07
        cp = SimpleNamespace(UMinValue=start, UMaxValue=start+2*pi,
                             StartPoint=at(start, 0), EndPoint=at(start, 0))
        api = SimpleNamespace(call=lambda v: v, vector=lambda p, n: p)
        walls = [[0, 0, 0, 0, 0, 1, 10], [0, 0, 0, 0, 1, 0, 6]]
        result = sample(SimpleNamespace(Evaluate2=at), cp, api, walls)
        self.assertEqual(len(result['points']), 35)
        self.assertEqual(sum(abs(p[2]) < 1e-6 for p in result['points']), 2)
        cp.StartPoint = [0, 3, 4]
        with self.assertRaisesRegex(ValueError, '实体两端'):
            sample(SimpleNamespace(Evaluate2=at), cp, api, walls)


    def test_process_preserves_old_hole_and_leaves_depth_open(self):
        for radius, sides in product((6, 9.995, 10), ((1,), (-1, 1))):
            route = operation(radius, 'through' if len(sides) == 2 else 'into_bore')
            after = specimen(radius, sides)
            p = stage(route, 'OP20', prior(), after, same_frame=True)
            self.assertEqual(p['status'], 'review_only', p.get('reason'))
            self.assertFalse(p['geometry']['actual'][0]['tool_travel_verified'])
            self.assertEqual(p['geometry']['actual'][0]['opening_count'], len(sides))
            self.assertEqual(p['control'], {'b1': ['cross_bore']})
            self.assertEqual(p['view_from'], {'b1': '+Y'})
            self.assertEqual(p['depths'], {})
            self.assertIn('b0', p['context_only'])
            self.assertEqual(sequence(route, [prior(), after], same_frame=True)['status'], 'review_only')

    def test_wrong_side_extra_opening_end_and_origin(self):
        for part in (specimen(6, (-1,)), specimen(6, (-1, 1)), specimen(8), specimen(6, shift=.2)):
            self.assertEqual(stage(operation(), 'OP20', prior(), part, same_frame=True)['status'], 'hold')
        self.assertEqual(stage(operation(), 'OP20', prior(), specimen(), same_frame=False)['status'], 'hold')
        for change in [dict(end='through'), dict(diameter=[11, 11]), dict(xy=[0, 1])]:
            route = operation()
            route['operations'][0]['steps'][0].update(change)
            self.assertEqual(stage(route, 'OP20', prior(), specimen(), same_frame=True)['status'], 'hold')

    def test_projection_verifies_each_side_and_direction(self):
        for radius, sides in ((6, (1,)), (9.995, (1,)), (10, (1,)), (10, (-1, 1))):
            shape, expected, spans = display(radius, sides)
            result = check_projection(shape, expected, spans, 5)
            self.assertEqual(len(result['branches']), len(spans))
            with self.assertRaises(ValueError):
                check_projection(shape, expected, spans[1:], 5)
            wrong = [(('wrong', 'wall'), spans[0][1])]+spans[1:]
            with self.assertRaises(ValueError):
                check_projection(shape, expected, wrong, 5)
            ids, line = spans[0]
            with self.assertRaises(ValueError):
                check_projection(shape, expected, [(ids, line[12:])]+spans[1:], 5)

    def test_straight_chords_cannot_replace_a_curve(self):
        shape, expected, spans = display(9.995, (1,))
        ids, points = spans[0]
        for line in ([points[0], points[-1]], [points[0], points[256], points[-1]]):
            with self.assertRaises(ValueError):
                check_projection(shape, expected, [(ids, line)], 5)

    def test_circle_not_just_an_arc(self):
        pts = [dict(X=10*cos(t*pi/20), Y=10*sin(t*pi/20)) for t in range(41)]
        _circle(pts, 10, 5)
        for bad in (pts[3:], pts[:10]+pts[20:], pts+pts[1:]):
            with self.assertRaises(ValueError):
                _circle(bad, 10, 5)

    def test_edge_on_ellipse_only_accepts_verified_padding(self):
        record = [0, 17, 2, 1, 1, 0, 0, 0, 2, 0, 0, 0, .01, .01, 0]
        line = record[:]
        line[1] = 0
        data = record+line+[0]*17
        def read(d, e):
            return list(_segments([e, 3001], d, ellipse=lambda k: k == 3003))

        self.assertEqual([r[0] for r in read(data, 3003)], [3003, 3001])
        for bad, edge in ((data, 3001), (data[:-1], 3003), (data+[0], 3003), (data[:-1]+[1], 3003)):
            with self.assertRaises(ValueError):
                read(bad, edge)

    def test_clamping_in_original_bore_is_not_inferred_clear(self):
        route = operation()
        route['operations'][0]['clamp'] = ['b0']
        out = stage(route, 'OP20', prior(), specimen(), same_frame=True)
        self.assertEqual(out['status'], 'hold')
        self.assertIn('干涉', out['reason'])

    def test_face_limits_must_reach_the_real_opening(self):
        for index, value in ((5, 5), (4, 21), (0, -6.2)):
            part = specimen()
            wall = part['faces'][-1]
            old = geometry_signature([wall])
            wall['code'][2][index] = value
            new = geometry_signature([wall])
            data = part['crossed_bores']
            data['rims'][-1]['wall'] = new
            self.assertEqual(data['seams'][0]['walls'][0], old)
            data['seams'][0]['walls'][0] = new
            with self.assertRaisesRegex(ValueError, '孔壁范围'):
                scan(part)

    def test_swapped_entry_uses_the_selected_face_not_the_first_rim(self):
        for front, up in product(DIRECTIONS, repeat=2):
            if front[1] == up[1]:
                continue
            route = operation(6, 'through')
            op = route['operations'][0]
            op['setup_view'] = dict(front=front, up=up)
            op['steps'][0]['entry'] = 'back'
            op['locate'] = ['base', 'side', 'front']
            del op['highlight']
            result = stage(route, 'OP20', prior(), specimen(6, (-1, 1)), same_frame=True)
            plan = view_plan([58, 44, 36], result['view_from'], op['setup_view'], result['outgoing'])
            self.assertEqual(plan['basis'][plan['feature_views']['b1']][2], '-Y')
            self.assertEqual({v[2][1] for v in plan['basis'].values()}, set('XYZ'))
            self.assertFalse(result['cross_views']['highlight'])
