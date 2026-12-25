"""Single-station blanking with an independent semicircular analytic specimen."""
from copy import deepcopy
from itertools import permutations, product
from math import pi
from types import SimpleNamespace
from unittest import TestCase

from process_blank_load import totals
from process_blank_profile import planar
from process_blank_scan import _midpoint
from process_blank_view import check_plan
from process_compare import geometry_signature
from process_route import review
from process_sequence import sequence
from process_stage import stage
from process_views import view_plan


def route(shared=False, prior=False, hole=True):
    width, gap = (12, 0) if shared else (16, 2)
    strip = dict(kind='strip', normal='+Z', feed='+X', width_direction='+Y',
                 ends=['A', 'B'], sides=['C', 'D'], skins=['I', 'O'],
                 length=[34, 34], width=[width, width], thickness=[2, 2])
    base = dict(locate=['O', 'A', 'C'], clamp=['I'], inspect_from=['A', 'C'],
                cutting=dict(basis='coupon', shear_mpa=240, factor=1.1), highlight='red_thick')
    pierce = dict(method='pierce', feature='h', entry='I', diameter=[4, 4],
                  along={'from': 'A', 'size': [18, 18]}, across={'from': 'C', 'size': [4+gap, 4+gap]})
    blank = dict(method='blank', feature='S', entry='I', edges_kept=['C', 'D'] if shared else [],
                 along={'from': 'A', 'offset': [4, 4], 'span': [26, 26]},
                 across={'from': 'C', 'offset': [gap, gap], 'span': [12, 12]})
    steps = [pierce] if hole else []
    ops = [dict(id='P', steps=steps, **deepcopy(base))] if prior else []
    ops.append(dict(id='B', steps=[blank] if prior else steps+[blank], **deepcopy(base)))
    return dict(units='mm', stock=dict(S=strip), operations=ops)


def part(index, shared=False, hole=None, x=18):
    if hole is None:
        hole = index > 0
    cut = index == 2
    left, right, low, high = (4, 30, 2, 14) if cut else (0, 34, 2 if shared else 0, 14 if shared else 16)
    flat = right-6 if cut else right
    gross = (flat-left)*(high-low)+(18*pi if cut else 0)
    net = gross-(4*pi if hole else 0)
    faces, boundaries = [], []

    def wall(normal, a, b):
        bounds = [*a, 0, *b, 2]
        face = dict(code=[4001, 2*sum(q-p for p, q in zip(a, b)), bounds], props=[*normal, 0], rev=False)
        faces.append(face)
        boundaries.append((face, a, b, None))

    wall((-1, 0), (left, low), (left, high))
    wall((0, 1), (left, high), (flat, high))
    wall((0, -1), (left, low), (flat, low))
    if cut:
        arc = dict(code=[4002, 12*pi, [24, 2, 0, 30, 14, 2]], props=[24, 8, 0, 0, 0, 1, 6], rev=False)
        faces.append(arc)
        boundaries.append((arc, (24, 2), (24, 14), (30, 8)))
    else:
        wall((1, 0), (flat, low), (flat, high))
    if hole:
        bore = dict(code=[4002, 8*pi, [x-2, 4, 0, x+2, 8, 2]], props=[x, 6, 0, 0, 0, 1, 2], rev=True)
        faces.append(bore)
        boundaries.append((bore, (x+2, 6), (x+2, 6), (x-2, 6)))
    profiles = {}
    for z in (0, 2):
        cap = dict(code=[4001, net, [left, low, z, right, high, z]], props=[0, 0, z-1], rev=False)
        faces.append(cap)
        rows = []
        for side, p, q, mid in boundaries:
            ends = [[*p, z], [*q, z]]
            edge = dict(length=side['code'][1]/2, ends=ends if z else ends[::-1],
                        faces=geometry_signature([side, cap]), outer=not side['rev'])
            if mid:
                edge['mid'] = [*mid, z]
            rows.append(edge)
        profiles['+Z' if z else '-Z'] = rows if z else rows[::-1]
    return dict(model_digest=str(index)*64, config='A', action='inspect', faces=faces,
                holes=[], issues=[], wizards=[], strip_contours=profiles)


def verify(job, old, new):
    return stage(job, 'B', old, new, same_frame=True)


class Blanking(TestCase):
    def test_actual_gaps_keep_both_earlier_pierces_and_stock_edges(self):
        for shared, prior in product((False, True), repeat=2):
            job = route(shared, prior)
            op = job['operations'][-1]
            old, new = part(int(prior), shared), part(2, shared)
            proof = verify(job, old, new)
            info = proof['shearing']['ligaments']
            self.assertIsNone(info['limits'])
            gap, = info['to_outline']
            self.assertEqual(gap['model_gap'], '2')
            self.assertEqual(gap['source'], 'prior' if prior else 'pierce')
            point, = gap['witnesses']
            self.assertEqual(point['source'], 'kept' if shared else 'blank')
            self.assertEqual(point['points'], [[18, 2]])
            self.assertNotIn('lower', gap)
            op['steps'][-1]['ligaments'] = dict(basis='fixture', edge=1.5, outline_shift=.1)
            pierce = job['operations'][0]['steps'][0]
            pierce.update(diameter=[4, 4.2])
            pierce['along']['size'] = [17.7, 18.3]
            proof = verify(job, old, new)
            self.assertEqual(proof['status'], 'review_only', proof.get('reason'))
            info = proof['shearing']['ligaments']['to_outline'][0]
            self.assertEqual(info['lower'], '1.5')
            op['steps'][-1]['ligaments']['edge'] = '1.50000000001'
            blocked = verify(job, old, new)
            self.assertEqual(blocked['status'], 'hold')
            self.assertIn('孔边距下界', blocked['reason'])
            self.assertNotIn('edge_plan', blocked)
            if prior:
                run = sequence(job, [part(0, shared), old, new], same_frame=True)
                self.assertEqual(run['status'], 'hold')

    def test_station_changes_force_and_center_but_not_net_area(self):
        for shared, prior, hole in product((False, True), repeat=3):
            if prior and not hole:
                continue
            job = route(shared, prior, hole)
            proof = verify(job, part(int(prior), shared), part(2, shared, hole))
            self.assertEqual(proof['status'], 'review_only', proof.get('reason'))
            data = proof['shearing']
            self.assertEqual(data['axes'], 'XY')
            self.assertEqual(data['lengths']['kept'], 40 if shared else 0)
            self.assertAlmostEqual(data['lengths']['prior'], 4*pi if prior else 0)
            self.assertAlmostEqual(data['gross_area'], 240+18*pi)
            self.assertAlmostEqual(data['net_area'], 240+18*pi-int(hole)*4*pi)
            self.assertEqual(data['strip_area'], 34*(12 if shared else 16))
            new = hole and not prior
            length = 12+6*pi+40*int(not shared)+int(new)*4*pi
            x = (12*4+6*pi*(24+12/pi)+40*14*int(not shared)+18*int(new)*4*pi)/length
            y = 8-2*int(new)*4*pi/length
            self.assertAlmostEqual(data['pressure_center'][0], x)
            self.assertAlmostEqual(data['pressure_center'][1], y)
            self.assertAlmostEqual(data['shear_force_n'], 1.1*240*2*length, places=5)
            self.assertEqual(len(proof['edge_plan']), 4-2*int(shared)+int(new))
            if prior:
                self.assertTrue(all(t['feature'] == 'S' for t in proof['edge_plan']))
            self.assertFalse(proof['released'])

    def test_continuous_sequence_retains_prior_state_and_opposite_origin(self):
        job = route(True, True)
        b = job['operations'][-1]
        b['inspect_from'] = ['B', 'D']
        b['steps'][-1]['along']['from'] = 'B'
        b['steps'][-1]['across']['from'] = 'D'
        parts = [part(i, True) for i in range(3)]
        check = sequence(job, parts, same_frame=True)
        self.assertEqual(check['status'], 'review_only', check.get('reason'))
        first, last = check['operations']
        self.assertEqual(first['shearing']['pressure_center'], [18., 6.])
        self.assertAlmostEqual(first['shearing']['length'], 4*pi)
        self.assertEqual(last['shearing']['lengths']['pierce'], 0)
        self.assertEqual(last['shearing']['lengths']['prior'], 4*pi)
        self.assertFalse(check['released'])

    def test_pierced_position_is_an_invariant_even_if_both_values_are_in_bounds(self):
        job = route(False, True)
        job['operations'][0]['steps'][0]['along']['size'] = [17, 19]
        self.assertIn('移位', verify(job, part(1, x=18.1), part(2))['reason'])
        self.assertIn('计划外孔', verify(route(hole=False), part(0), part(2))['reason'])
        self.assertEqual(verify(route(), part(0), part(2, hole=False))['status'], 'hold')

    def test_side_edges_and_entire_circle_must_be_matched(self):
        for change in (dict(outer=False), dict(length=7.), dict(mid=[18, 8, 2]),
                       dict(mid=[30, 8, 0]), dict(faces='x'), dict(ends=[[30, 8, 2]])):
            after = part(2)
            next(v for v in after['strip_contours']['+Z'] if 'mid' in v and v['outer']).update(change)
            with self.subTest(change=change):
                self.assertEqual(verify(route(), part(0), after)['status'], 'hold')
        for change in (dict(strip_contours={}), dict(holes=[{}]), dict(wizards=[{}]), dict(issues=[1])):
            result = verify(route(), part(0), dict(part(2), **change))
            self.assertEqual(result['status'], 'hold')

    def test_wrong_strip_or_station_cannot_pass(self):
        for edit in (dict(edges_kept=['D']), dict(outer_length=[71, 72]), dict(net_area=[300, 301]),
                     dict(outer_length=[10, 10]), dict(entry='O'), dict(method='pierce')):
            job = route()
            job['operations'][0]['steps'][-1].update(edit)
            self.assertEqual(verify(job, part(0), part(2))['status'], 'hold')
        for bad in ({}, dict(factor=1, shear_mpa=0, basis='A'),
                    dict(factor=1, shear_mpa=320, basis=''), dict(factor=-1, shear_mpa=320, basis='A')):
            job = route()
            job['operations'][0]['cutting'] = bad
            self.assertEqual(review(job)['status'], 'hold')
        job = route()
        del job['operations'][0]['cutting']
        self.assertNotIn('shear_force_n', verify(job, part(0), part(2))['shearing'])
        self.assertEqual(stage(job, 'B', part(0), part(2), same_frame=False)['status'], 'hold')
        job['operations'].append(dict(job['operations'][0], id='again'))
        self.assertEqual(review(job)['failed'], 'again')

    def test_all_setups_entry_and_measured_plan(self):
        for front, up in permutations(('+X', '-X', '+Y', '-Y', '+Z', '-Z'), 2):
            if front[1] == up[1]:
                continue
            job = route(True, True)
            op = job['operations'][-1]
            del op['highlight']
            op['steps'][-1]['entry'] = 'O'
            setup = op['setup_view'] = dict(front=front, up=up)
            proof = verify(job, part(1, True), part(2, True))
            self.assertEqual(proof['status'], 'review_only', proof.get('reason'))
            self.assertNotIn('edge_plan', proof)
            self.assertEqual(proof['view_from'], dict(S='-Z'))
            layout = view_plan([26, 12, 2], proof['view_from'], setup, proof['outgoing'])
            main = layout['feature_views']['S']
            self.assertEqual(layout['basis'][main][2], '-Z')
            self.assertIn(proof['plate_profile'], layout['centers'])
        targets = proof['blank_views']['targets']
        matrix = [0., 1., 0., 1., 0., 0., 0., 0., -1., .42, .13, 0., 4.]
        seen = {t['role']: [[420+4*y, 130+4*x] for x, y in planar(t, [0, 1])] for t in targets}
        data = proof['shearing']
        plan = check_plan(targets, seen, data, matrix)
        self.assertAlmostEqual(plan['area'], data['net_area'], places=4)
        self.assertAlmostEqual(plan['length'], data['length'], places=5)
        with self.assertRaisesRegex(ValueError, '压力中心'):
            check_plan(targets, seen, dict(data, pressure_center=[8, 18]), matrix)
        mid = next(t for t in targets if 'arc_mid' in t)
        seen[mid['role']][-1][1] -= 48
        with self.assertRaisesRegex(ValueError, '走向|面积|压力中心'):
            check_plan(targets, seen, data, matrix)

    def test_analytic_full_circle_and_eccentric_piercing(self):
        outer = dict(sweep=360, role='a', length=24*pi, source='blank')
        inner = dict(sweep=360, role='b', length=6*pi, source='pierce')
        seen = dict(a=[[12, 6], [24, 6]], b=[[15, 2], [18, 2]])
        sums = totals([outer, inner], seen)
        self.assertAlmostEqual(sums['net_area'], 135*pi)
        self.assertAlmostEqual(sums['pressure_center'][0], 12.6)
        self.assertAlmostEqual(sums['pressure_center'][1], 5.2)
        inner['source'] = 'prior'
        self.assertAlmostEqual(totals([outer, inner], seen)['pressure_center'][0], 12)
        with self.assertRaises(ValueError):
            totals([outer, outer], seen)

    def test_closed_loop_uses_connectivity_not_native_enumeration(self):
        proof = verify(route(), part(0), part(2))
        targets = proof['blank_views']['targets']
        for ordering in permutations(targets):
            points = {t['role']: planar(t, [0, 1]) for t in ordering}
            for t in ordering:
                if 'segment' in t:
                    points[t['role']].reverse()
            actual = totals(ordering, points)
            self.assertAlmostEqual(actual['gross_area'], 240+18*pi)
            self.assertAlmostEqual(actual['length'], 52+10*pi)
        edge = next(t for t in targets if 'segment' in t)
        points[edge['role']] = [[x+1, y] for x, y in points[edge['role']]]
        with self.assertRaises(ValueError):
            totals(targets, points)

    def test_edge_midpoint_comes_from_trimmed_arc_not_an_unbounded_curve(self):
        # Only the upper half of this circle belongs to the actual part.
        edge = SimpleNamespace(GetClosestPointOn=lambda x, y, z: (x, abs(y), z))
        mid = _midpoint(edge, [.01, 0, 0], [-.01, 0, 0], [0., 0., 0., 0., 0., -1., .01], pi)
        self.assertAlmostEqual(mid[0], 0)
        self.assertAlmostEqual(mid[1], .01)
        ambiguous = SimpleNamespace(GetClosestPointOn=lambda *args: args)
        with self.assertRaisesRegex(ValueError, '唯一'):
            _midpoint(ambiguous, [.01, 0, 0], [-.01, 0, 0], [0., 0., 0., 0., 0., 1., .01], pi)

    def test_reflex_contour_can_contain_both_candidate_midpoints(self):
        edge = SimpleNamespace(GetClosestPointOn=lambda *args: args)
        for z in (1, -1):
            circle = (0., 0., 0., 0., 0., z, .01)
            for y in (.01, -.01):
                for p, q in [((.01, 0, 0), (0, y, 0)), ((0, y, 0), (.01, 0, 0))]:
                    mid = _midpoint(edge, p, q, circle, 1.5*pi)
                    self.assertAlmostEqual(mid[0], -.01/2**.5)
                    self.assertAlmostEqual(mid[1], -y/2**.5)
            with self.assertRaisesRegex(ValueError, '唯一'):
                _midpoint(edge, (.01, 0, 0), (-.01, 0, 0), circle, 1.5*pi)

    def test_outer_length_uses_both_spans_and_does_not_apply_to_cut_only(self):
        job = route()
        contour = job['operations'][0]['steps'][-1]
        contour['along']['span'] = [9, 10]
        contour['across']['span'] = [12, 12]
        contour['outer_length'] = [29, 30]
        self.assertEqual(review(job)['status'], 'review_only')
        contour['outer_length'][1] = '29.999999999999999999'
        self.assertIn('整圈', review(job)['reason'])
        del contour['outer_length']
        contour['net_area'] = [121, 124]
        self.assertIn('净面积', review(job)['reason'])
        shared = verify(route(True, False, False), part(0, True), part(2, True, False))
        self.assertLess(shared['shearing']['length'], 2*26)
        self.assertGreater(shared['shearing']['outer_length'], 2*26)

    def test_tolerances_can_cover_but_may_not_force_an_impossible_trim(self):
        job = route(True)
        edge = job['operations'][0]['steps'][-1]
        edge['across']['span'] = [11.9, 12.1]
        self.assertEqual(verify(job, part(0, True), part(2, True))['status'], 'review_only')
        edge['across']['span'] = [11.5, 11.8]
        edge['across']['offset'] = [0, .5]
        self.assertIn('无法到达', review(job)['reason'])
        edge['across']['span'] = [12, 12]
        edge['along']['offset'] = [4.1, 4.3]
        self.assertIn('偏距', verify(job, part(0, True), part(2, True))['reason'])

    def test_transformed_strips_pair_in_all_principal_frames(self):
        from itertools import combinations
        ref = verify(route(), part(0), part(2))['shearing']
        for order in permutations(range(3)):
            for signs in product((-1, 1), repeat=3):
                def transform(p, offset=0):
                    out = [0, 0, 0]
                    for i, j in enumerate(order):
                        out[j] = signs[i]*p[i]+offset
                    return out

                directions = [('-+'[int(s == 1)]+'XYZ'[j]) for j, s in zip(order, signs)]
                job = route()
                job['stock']['S'].update(feed=directions[0], width_direction=directions[1], normal=directions[2])
                parts = [part(0), part(2)]
                for data in parts:
                    pairs = {geometry_signature(pair): pair for pair in combinations(data['faces'], 2)}
                    for f in data['faces']:
                        box = f['code'][2]
                        a, b = transform(box[:3], 30), transform(box[3:], 30)
                        f['code'][2] = list(map(min, a, b))+list(map(max, a, b))
                        v = f['props']
                        f['props'] = (transform(v) if len(v) == 3
                                      else transform(v[:3], 30)+transform(v[3:6])+v[6:])
                    profiles = {}
                    for normal, records in data['strip_contours'].items():
                        for rec in records:
                            rec['faces'] = geometry_signature(pairs[rec['faces']])
                            rec['ends'] = [transform(v, 30) for v in rec['ends']]
                            if 'mid' in rec:
                                rec['mid'] = transform(rec['mid'], 30)
                        d = directions[2]
                        profiles[d if normal == '+Z' else ('+' if d[0] == '-' else '-')+d[1]] = records
                    data['strip_contours'] = profiles
                expected = transform([*ref['pressure_center'], 0], 30)
                for entry in ('I', 'O'):
                    for step in job['operations'][0]['steps']:
                        step['entry'] = entry
                    proof = verify(job, *parts)
                    self.assertEqual(proof['status'], 'review_only', (order, signs, entry, proof.get('reason')))
                    result = proof['shearing']
                    self.assertAlmostEqual(result['net_area'], ref['net_area'])
                    self.assertEqual(result['ligaments']['to_outline'][0]['model_gap'], '2')
                    for axis, value in zip(result['axes'], result['pressure_center']):
                        self.assertAlmostEqual(value, expected['XYZ'.index(axis)])
