"""Independent radial intersections and indexed setups on an off-origin 48/26 ring."""
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
from itertools import permutations, product
from math import cos, pi, sin, sqrt
from unittest import TestCase

from process_chain import bounds
from process_compare import AXES, compare, geometry_signature
from process_ring_travel import travel
from process_ring_view import measure
from process_route import review
from process_sequence import sequence
from process_stage import stage
from process_views import view_plan
from .test_process_angle import oriented
from .test_process_compare import plane

SIDES = ['+Y', '-X', '-Y', '+X']


def model(n, *, z0=3, sides=SIDES):
    """The end coordinates are -6 and 12. The bore axis is at (7, 2)."""
    area = pi*(24**2-13**2)
    faces = [plane([0, 0, d], [-17, -22, z, 31, 26, z], area) for d, z in [(-1, -6), (1, 12)]]
    ends, curves = [], []
    for pos, (r, removed) in enumerate([(24, 78.9730185), (13, 80.07950166)]):
        limits = [7-r, 2-r, -6, 7+r, 2+r, 12]
        row = dict(code=[4002, 2*pi*r*18-n*removed, limits], props=[7, 2, 12, 0, 0, 1, r], rev=bool(pos))
        for j, z in enumerate((-6, 12)):
            ends.append(dict(faces=geometry_signature([faces[j], row]), sweep=2*pi,
                             circle=[7, 2, z, 0, 0, -1000, r]))
        faces.append(row)
    for direction in sides[:n]:
        x = AXES.index(direction[1])
        sign = 1 if direction[0] == '+' else -1
        u, v = [7, 2, z0], [0, 0, 0]
        v[x] = sign
        first, last = [2, -3, z0-5], [12, 7, z0+5]
        first[x], last[x] = sorted([u[x]+11.67*sign, u[x]+24*sign])
        cut = dict(code=[4002, 352.87701649, first+last], props=[*u, *v, 5], rev=True)
        faces.append(cut)
        for stock in faces[2:4]:
            r = stock['props'][6]
            points = []
            for i in range(33):
                t = i*pi/16
                pt = u.copy()
                pt[x] += sign*sqrt(r*r-25*cos(t)**2)
                pt[1-x] += 5*cos(t)
                pt[2] += 5*sin(t)
                points.append(pt)
            curves.append(dict(faces=geometry_signature([cut, stock]), points=points))
    return dict(action='inspect', config='Ring', model_digest=sha256(repr(faces).encode()).hexdigest(),
                faces=faces, holes=[], issues=[], ring_rims=ends, ring_traces=curves)


def route():
    blank = dict(kind='ring', axis='Z', ends=['base', 'top'], outer='od', inner='id',
                 outside_diameter=[47.98, 48.02], inside_diameter=[25.98, 26.02], length=[17.98, 18.02])
    index = dict(count=4, first_side='+Y', view='+Z', sense='ccw', machine=dict(direct=24, zeroed_at='first'))
    ops = []
    for i, side in enumerate(SIDES):
        run = dict(tool_diameter=[10, 10], point_angle=[90, 90], approach=[1, 1], full_exit=[.5, .5],
                   rpm=[600, 600], feed_per_rev=[.1, .1], minimum_opposite_gap=2)
        step = dict(feature='p'+str(i), method='radial_drill', diameter=[9.98, 10.02], entry=side,
                    end='to_bore', along={'from': 'base', 'size': [8.97, 9.03]}, breakthrough=run)
        ops.append(dict(id=str(i+1), steps=[step], locate=['base', 'id'], clamp=['top'],
                        inspect_from=['base', 'id'], setup_view=dict(front=side, up='+Z'), highlight='red_thick'))
    return dict(stock=dict(ring=blank), units='mm', ring_indexing=index, operations=ops)


def rotate(record, axes, signs):
    faces = record['faces']
    pairs = {geometry_signature([a, b]): [a, b] for i, a in enumerate(faces) for b in faces[:i]}

    def xyz(values, step=72):
        return [signs[i]*values[axes[i]]+step*(i+1) for i in range(3)]

    for end in record['ring_rims']:
        a = end['circle']
        end['circle'] = xyz(a)+xyz(a[3:], 0)+a[6:]
    for rim in record['ring_traces']:
        rim['points'] = [xyz(p) for p in rim['points'][::-1]]
    oriented(record, axes, signs)
    for row in record['ring_rims']+record['ring_traces']:
        row['faces'] = geometry_signature(pairs[row['faces']])
    return record


class RadialTests(TestCase):
    def test_ordered_ring_through_one_wall_per_operation(self):
        d = route()
        parts = [model(n) for n in range(5)]
        original = deepcopy([d, parts])
        for i, side in enumerate(SIDES):
            r = compare(parts[i], parts[i+1], same_frame=True)
            self.assertEqual(r['status'], 'review_only', r['issues'])
            self.assertEqual(list(r['ring']['added']), [side])
            self.assertEqual(r['cylinders']['added'], [])
        result = sequence(d, parts, same_frame=True)
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        for i, row in enumerate(result['operations']):
            v, = row['actual']
            self.assertEqual(v['side'], SIDES[i])
            self.assertEqual(v['index_station']['station'], i+1)
            self.assertEqual(v['index_station']['machine']['step_spaces'], 6)
            self.assertEqual(v['index_station']['work_turn'], 'cw')
            self.assertEqual(v['entry_evidence'], 'route_only')
            self.assertEqual(v['center_wall'], '11')
            self.assertEqual(v['full_exit_from_tangent'], ['12', '12'])
            a = v['radial_travel']
            self.assertEqual(a['tip_from_entry'], ['17.5', '17.5'])
            self.assertEqual(a['feed_seconds'], ['18.5', '18.5'])
            self.assertEqual(a['mandrel'], {'status': 'unknown'})
            self.assertEqual(a['opposite_gap_lower'], '19.5')
        self.assertEqual(original, [d, parts])

    def test_reoriented_stock_and_reversed_curve_parameter(self):
        for axes, signs in product(permutations(range(3)), product((-1, 1), repeat=3)):
            def transform(side):
                i = axes.index(AXES.index(side[1]))
                return ('+' if (side[0] == '+') == (signs[i] > 0) else '-')+AXES[i]
            d = route()
            data = d['stock']['ring']
            index = d['ring_indexing']
            i = axes.index(2)
            data['axis'] = AXES[i]
            if signs[i] < 0:
                data['ends'].reverse()
            index.update(first_side=transform('+Y'), view=transform('+Z'))
            parity = sum(a > b for k, a in enumerate(axes) for b in axes[k+1:])+signs.count(-1)
            if parity % 2:
                index['sense'] = 'cw'
            for op in d['operations']:
                step = op['steps'][0]
                step['entry'] = transform(step['entry'])
                op['setup_view'].update(front=step['entry'], up=transform('+Z'))
            parts = [rotate(model(n), axes, signs) for n in range(5)]
            r = sequence(d, parts, same_frame=True)
            self.assertEqual(r['status'], 'review_only', (axes, signs, r.get('reason')))
            row = r['operations'][3]['actual'][0]
            self.assertEqual(row['along']['size'], '9')
            self.assertEqual(row['side'], transform('+X'))

    def test_moved_prior_hole_radial_offset_and_wrong_side_are_blocked(self):
        first, second = model(1), model(2)
        for a, b in [(model(0), model(2)), (first, model(2, z0=3.01)), (second, first),
                     (first, model(2, sides=['+Y', '-Y'])), (model(0), model(1, sides=['-Y']))]:
            result = stage(route(), '2' if a != model(0) else '1', a, b, same_frame=True)
            self.assertEqual(result['status'], 'hold')
        self.assertIn('前序', compare(first, model(2, z0=3.01), same_frame=True)['issues'][0])
        for key in ('offset', 'shift', 'area', 'outer', 'inner', 'annulus', 'convex',
                    'end', 'missing', 'duplicate', 'cut', 'wrong_side', 'reverse', 'swap', 'wizard'):
            b = model(1)
            faces = b['faces']
            traces = b['ring_traces']
            if key == 'offset':
                faces[-1]['props'][0] += .01
            elif key == 'shift':
                faces[2]['props'][1] += .01
            elif key == 'area':
                faces[-1]['code'][1] += 3
            elif key == 'outer':
                faces[2]['code'][1] -= .5
            elif key == 'inner':
                del b['ring_rims'][0]
            elif key == 'annulus':
                b['ring_rims'][2]['circle'][2] -= .02
            elif key == 'convex':
                faces[-1]['rev'] = False
            elif key == 'end':
                b['ring_rims'][0]['sweep'] = pi
            elif key == 'missing':
                del b['ring_traces']
            elif key == 'duplicate':
                traces[1] = traces[0]
            elif key == 'cut':
                traces[0]['points'].pop()
            elif key == 'wrong_side':
                for p in traces[1]['points']:
                    p[1] = 4-p[1]
            elif key == 'reverse':
                pts = traces[0]['points']
                pts[7], pts[8] = pts[8], pts[7]
            elif key == 'swap':
                traces[0]['faces'], traces[1]['faces'] = traces[1]['faces'], traces[0]['faces']
            else:
                b['wizards'] = [dict(feature='unresolved')]
            self.assertEqual(compare(model(0), b, same_frame=True)['status'], 'hold', key)
            self.assertEqual(stage(route(), '1', model(0), b, same_frame=True)['status'], 'hold', key)

    def test_indexing_takes_a_real_view_and_counts_spaces(self):
        for key, value in [('view', '-Z'), ('view', 'Z'), ('sense', 'cw'), ('first_side', '-Y'),
                           ('first_side', '+Z'), ('count', 2), ('count', True),
                           ('machine', dict(direct=25, zeroed_at='first')),
                           ('machine', dict(direct=24, zeroed_at='zero'))]:
            d = route()
            d['ring_indexing'][key] = value
            self.assertEqual(review(d)['status'], 'hold', key)
        d = route()
        d['ring_indexing'].update(count=2, machine=dict(ratio=40, circles=[17], zeroed_at='first'))
        d['operations'] = d['operations'][::2]
        outcome = sequence(d, [model(0), model(1), model(2, sides=['+Y', '-Y'])], same_frame=True)
        self.assertEqual(outcome['status'], 'review_only', outcome.get('reason'))
        v = outcome['operations'][1]['actual'][0]['index_station']
        self.assertEqual([v['step_deg'], v['machine']['step_turns']], [180, 20])

    def test_axial_limits_follow_the_requested_end(self):
        d = route()
        del d['ring_indexing']
        op = d['operations'][0]
        op['steps'][0]['along'] = {'from': 'top', 'size': [7.9, 8.1]}
        op['inspect_from'] = ['top', 'id']
        d['operations'] = [op]
        result = stage(d, '1', model(0), model(1, z0=4), same_frame=True)
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        self.assertEqual(result['outgoing']['p0']['along'], {'from': 'top', 'size': '8'})
        self.assertEqual(result['ring_views']['end'], 1)
        self.assertEqual(stage(d, '1', model(0), model(1), same_frame=True)['status'], 'hold')
        self.assertEqual(stage(d, '1', model(0), model(1, z0=4), same_frame=False)['status'], 'hold')
        self.assertNotIn('index_station', result['geometry']['actual'][0])
        del op['steps'][0]['breakthrough']
        op.pop('highlight')
        result = stage(d, '1', model(0), model(1, z0=4), same_frame=True)
        self.assertFalse(result['ring_views']['highlight'])
        self.assertNotIn('radial_travel', result['geometry']['actual'][0])

    def test_no_implied_entry_or_unsupported_extensions(self):
        for key, value in [('method', 'drill'), ('end', 'through'), ('entry', '+Z'), ('entry', None),
                           ('feature', 'top'), ('diameter', [12, 26]), ('diameter', [16, 18]),
                           ('along', {'from': 'top', 'size': [8, 9]}), ('depth', [11, 12])]:
            d = route()
            d['operations'][0]['steps'][0][key] = value
            self.assertEqual(review(d)['status'], 'hold', (key, value))
        for key, value in [('axis', 'XY'), ('ends', ['A', 'A']), ('outer', 'id'), ('length', [0, 5]),
                           ('outside_diameter', [24, 48])]:
            d = route()
            d['stock']['ring'][key] = value
            with self.assertRaises(ValueError):
                review(d)
        d = route()
        d['operations'][2]['steps'][0]['diameter'] = [9.9, 10]
        self.assertEqual(review(d)['failed'], '3')
        d = route()
        d['operations'][2]['setup_view']['up'] = '+X'
        self.assertEqual(review(d)['failed'], '3')

    def test_measure_visible_curve_and_named_end_in_the_same_projection(self):
        d = route()
        proof = stage(d, '1', model(0), model(1), same_frame=True)
        plan = proof['ring_views']
        projected = [[51+10*cos(i*pi/16), 72+10*sin(i*pi/16)] for i in range(33)]
        ends = {0: [51, 54], 1: [51, 90]}
        for outline in (projected, projected[::-1]):
            result = measure(plan, outline, ends, 2)
            self.assertEqual(result['diameter'], 10)
            self.assertEqual(result['along'], 9)
        for j in (0, 1, 16):
            points = deepcopy(projected)
            points[j][0] += .01
            with self.assertRaises(ValueError):
                measure(plan, points, ends, 2)
        for altered in [{0: [51, 54]}, {0: [51, 54], 1: [51, 54]}, {0: [51, 54], 1: [51.01, 90]}]:
            with self.assertRaises(ValueError):
                measure(plan, projected, altered, 2)
        with self.assertRaises(ValueError):
            measure(plan, projected, ends, 1)
        layout = view_plan([48, 48, 18], proof['view_from'], d['operations'][0]['setup_view'],
                           proof['outgoing'])
        self.assertEqual(set(layout['basis']), {'F', 'U'})
        self.assertEqual(layout['basis']['F'][2], '+Y')
        self.assertEqual(layout['basis']['U'][2], '+Z')

    def test_shoulder_or_tip_may_limit_opposite_clearance(self):
        def run(angle=90, **opts):
            d = dict(tool_diameter=[10, 10], point_angle=[angle, angle], approach=[1, 1], full_exit=[1, 1])
            return travel(dict(d, **opts), bounds([10, 10]), bounds([48, 48]), bounds([26, 26]))
        a, b = run(), run(179)
        self.assertEqual(a['opposite_gap_lower'], '19')
        self.assertEqual(a['opposite_rim_gap_lower'], '23')
        self.assertEqual(b['opposite_gap_lower'], '23')
        self.assertGreater(Fraction(b['opposite_tip_gap_lower']), 23)
        for opts in [dict(minimum_opposite_gap=19.01), dict(full_exit=[20, 20]),
                     dict(tip_from_entry=[17.99, 18]), dict(tip_from_entry=[18, 18.01])]:
            with self.assertRaises(ValueError):
                run(**opts)
        with self.assertRaises(ValueError):
            run(179, full_exit=[24, 24])
        exact = run(tip_from_entry=[18, 18])
        self.assertEqual(exact['mode'], 'entry_referenced')
        self.assertEqual(exact['opposite_gap_lower'], '19')

    def test_mandrel_in_bore_is_an_independent_obstacle(self):
        spec = dict(tool_diameter=[10, 10], point_angle=[90, 90], approach=[1, 1],
                    full_exit=[0, 1], mandrel=dict(diameter=[11, 11], max_center_error=.2, min_gap=.3))
        def run():
            return travel(spec, bounds([10, 10]), bounds([46, 60]), bounds([26, 27]))
        v = run()
        self.assertEqual(v['mandrel']['axial_gap_lower'], '0.3')
        self.assertEqual(v['opposite_gap_lower'], '19')
        pin = spec['mandrel']
        for tweak in [dict(min_gap=.300001), dict(diameter=[12, 12]), dict(max_center_error=.21),
                      dict(max_center_error=-1), dict(diameter=[27, 27]), dict(min_gap=-1)]:
            spec['mandrel'] = dict(pin, **tweak)
            with self.assertRaises(ValueError):
                run()

    def test_missing_real_end_rims_or_unusual_readback_never_supply_a_depth(self):
        for key in ['ring_rims', 'ring_traces']:
            for value in [None, [], [{}], [dict(faces=1)]*4]:
                bad = model(1)
                bad[key] = value
                self.assertEqual(stage(route(), '1', model(0), bad, same_frame=True)['status'], 'hold')
        for bad in [None, [1, 2], ['0', '1', '2'], [float('nan'), 0, 0]]:
            part = model(1)
            part['ring_traces'][0]['points'][0] = bad
            self.assertEqual(stage(route(), '1', model(0), part, same_frame=True)['status'], 'hold')

    def test_replacing_an_operation_does_not_retain_unverified_steps(self):
        d = route()
        parts = [model(i) for i in range(5)]
        parts[2] = model(2, sides=['+Y', '-Y'])
        outcome = sequence(d, parts, same_frame=True)
        self.assertEqual(outcome['status'], 'hold')
        self.assertEqual(outcome['failed'], '2')
        self.assertEqual(len(outcome['operations']), 1)
        self.assertEqual(outcome['pending'], ['3', '4'])
