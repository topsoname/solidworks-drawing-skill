"""Distinguish the opposite generator, actual chord and the leg at the end."""
from copy import deepcopy
from math import sqrt
from unittest import TestCase

from process_route import review
from .test_process_chamfer import bevel


def recipe(c=1, *, at='E', radial='+Y'):
    op = 'A' if at == 'E' else 'E'
    stock = dict(j=dict(kind='bar', axis='Z', xy=[0, 0], ends=['A', 'E'],
                        diameter=[8, 8], length=[27, 27]))
    operations = []
    if c:
        operations.append(dict(id='bevel', locate=[op], clamp=['j'], inspect_from=[op],
                               steps=[bevel('edge', 'j', at, [c, c])]))
    steps = [dict(method='mill_flat', source='j', end=at, normal=radial,
                  feature='F', across=[7, 7], length=[5, 5])]
    operations.append(dict(id='flat', locate=[op], clamp=['j'], inspect_from=['j', at],
                           shaft_view=at, steps=steps,
                           grip=dict(feature='j', offset=[1, 1], width=[18, 19],
                                     keepout=[1, 2], **{'from': op})))
    return dict(units='mm', stock=stock, operations=operations)


class EndFlat(TestCase):
    def row(self, case):
        result = review(case)
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        self.assertFalse(result['released'])
        return result['operations'][-1]

    def test_limits_at_end(self):
        for c, kind, width, extent, straight in [
                (0, 'chord', sqrt(28), '5', '5'), (.5, 'chord', sqrt(13), '5', '4.5'),
                (1, 'tangent', 0., '5', '4'), (1.5, 'short', 0., '4.5', '3.5')]:
            with self.subTest(c=c):
                row = self.row(recipe(c))
                self.assertEqual(row['profile'], 'end_flat')
                self.assertEqual(row['control'], {'F': ['mill_flat']})
                self.assertNotIn('end_flat', row['incoming']['j'])
                self.assertNotIn('F', row['incoming'])
                f = row['outgoing']['F']
                self.assertEqual(f['controlled'], 'across')
                self.assertEqual(f['depth'], ['1']*2)
                self.assertEqual(f['axis_distance'], ['3']*2)
                self.assertEqual(f['flat_length'], [extent]*2)
                self.assertEqual(f['full_width_length'], [straight]*2)
                self.assertEqual(f['end_contact'], [kind])
                for key, w in [('end_width', width), ('full_width', sqrt(28))]:
                    a, b = map(float, f[key])
                    self.assertLessEqual(a, w)
                    self.assertLessEqual(w, b)
                    self.assertLess(b-a, 2e-12)

    def test_keep_common_diameter(self):
        case = recipe()
        case['stock']['j']['diameter'] = [7.9, 8.1]
        step = case['operations'][-1]['steps'][0]
        f = self.row(case)['outgoing']['F']
        self.assertEqual(f['depth'], ['0.9', '1.1'])
        self.assertEqual(f['axis_distance'], ['2.95', '3.05'])
        self.assertEqual(f['end_contact'], ['short', 'tangent', 'chord'])
        self.assertEqual(f['flat_length'], ['4.9', '5'])
        self.assertAlmostEqual(float(f['full_width'][0]), 2*sqrt(.9*7))
        self.assertAlmostEqual(float(f['end_width'][1]), 2*sqrt(.1*6))
        step.pop('across')
        step['depth'] = [1, 1]
        g = self.row(case)['outgoing']['F']
        self.assertEqual(g['across'], ['6.9', '7.1'])
        self.assertEqual(g['end_contact'], ['tangent'])
        self.assertAlmostEqual(float(g['full_width'][0]), 2*sqrt(6.9))

    def test_same_journal_must_still_have_grip(self):
        case = recipe(at='A')
        op = case['operations'][-1]
        gr = op['grip']
        result = self.row(case)['fixture']['grip']
        self.assertEqual(result['offset_window'], ['1', '1'])
        self.assertEqual(result['checks'][1]['usable'], ['19', '19'])
        gr['offset'] = [1, 1.01]
        self.assertEqual(review(case)['status'], 'hold')
        gr.update({'from': 'A', 'offset': [6, 6]})
        self.assertEqual(self.row(case)['fixture']['grip']['offset_window'], ['6', '6'])
        gr['offset'] = [5.99, 6]
        self.assertEqual(review(case)['status'], 'hold')
        op.pop('grip')
        self.assertIn('外夹', review(case)['reason'])

    def test_no_duplicate_or_incomplete_control(self):
        for patch in [dict(across=[8, 8]), dict(depth=[1, 1]), dict(across=[4, 4.1]),
                      dict(width=[5.29, 5.3]), dict(length=[1, 2]), dict(normal='-Z'),
                      dict(normal='Y'), dict(feature='j'), dict(feature='edge'),
                      dict(end='X'), dict(source='A'), dict(length=[26, 27])]:
            with self.subTest(change=patch):
                case = recipe()
                case['operations'][-1]['steps'][0].update(patch)
                self.assertEqual(review(case)['status'], 'hold')

    def test_residual_wall_and_separation(self):
        case = recipe(.5)
        case['stock']['j']['bore'] = dict(feature='hole', diameter=[4, 4], min_wall=1)
        self.assertEqual(self.row(case)['outgoing']['F']['bore_wall']['minimum'], '1')
        case['stock']['j']['bore']['min_wall'] = 1.01
        self.assertIn('铣扁后通孔', review(case)['reason'])
        for patch in [dict(locate=['E']), dict(shaft_view='A'), dict(highlight='red_thick')]:
            case = recipe()
            case['operations'][-1].update(patch)
            self.assertEqual(review(case)['status'], 'hold')
        case = recipe()
        case['operations'].append(dict(deepcopy(case['operations'][0]), id='next'))
        self.assertIn('后续', review(case)['reason'])
        case = recipe()
        case['operations'][-1]['steps'].extend(case['operations'][0]['steps'])
        self.assertIn('分序', review(case)['reason'])

def scans(c=1):
    """Independent geometry for a diameter 8 coupon, with a 7 mm remaining height."""
    from math import acos, acosh, degrees, hypot, pi
    from process_compare import geometry_signature as sig
    from .test_process_compare import bore, plane, report
    z, r, w = 27-c, 4-c, sqrt(7)
    half_angle = acos(3/4)
    section = 16*half_angle-3*w
    q = sqrt(max(0, r*r-9))
    small = acos(3/r) if r > 3 else 0.
    cap = r*r*small-3*q
    old = dict(bore(4, end=z), rev=False)
    rear = plane([0, 0, -1], [-4, -4, 0, 4, 4, 0], pi*16)
    end = plane([0, 0, 1], [-r, -r, 27, r, r, 27], pi*r*r)
    front = plane([0, 0, 1], [-r, -r, 27, r, min(r, 3), 27], pi*r*r-cap)
    wall = dict(bore(4, end=z, clipped=8*half_angle*(5-c)), rev=False)
    ledge = plane([0, 0, 1], [-w, 3, 22, w, 4, 22], section)
    limit = 27-max(0, c-1)
    area = 2*w*(5-c) + 4*w-9*acosh(4/3) - (r*q-9*acosh(r/3) if r > 3 else 0)
    flat = plane([0, 1, 0], [-w, 3, 22, w, 3, limit], area)
    rows = []

    def ring(a, b, p, rad, angle):
        return dict(center=[0, 0, p], normal=[0, 0, 1], diameter=2*rad,
                    sweep=degrees(angle), faces=sig([a, b]))

    def edge(a, b, coords, kind=3001, **more):
        from math import dist
        rows.append(dict(ends=sorted([coords[0], coords[-1]]), kind=kind,
                         faces=sorted([sig([a]), sig([b])]), **more))
        rows[-1].setdefault('length', sum(dist(x, y) for x, y in zip(coords, coords[1:])))

    def chord(p, x):
        return [[-x, 3, p], [x, 3, p]]

    def arc(a, b, p, rad, angle, x):
        coords = chord(p, x) if angle < 2*pi else [[rad, 0, p]]*2
        edge(a, b, coords, 3002, circle=ring(a, b, p, rad, angle), length=angle*rad)

    arc(wall, ledge, 22, 4, 2*half_angle, w)
    edge(ledge, flat, chord(22, w))
    for side in (-w, w):
        edge(wall, flat, [[side, 3, 22], [side, 3, z]])
    if q:
        edge(front, flat, chord(27, q))
    before, after = report(old, rear, end), report(front, wall, flat, ledge, rear)
    before['faces'] = before['faces'][2:]
    after['faces'] = after['faces'][2:]
    if c:
        cone = dict(code=[4003, pi*(4+r)*c*sqrt(2), [-4, -4, z, 4, 4, 27]],
                    props=[0, 0, z, 0, 0, 1000, 4, round(pi*250, 4)], rev=False)
        before['od_rims'] = {sig([cone]): dict(od=ring(old, cone, z, 4, 2*pi),
                                                flat=ring(end, cone, 27, r, 2*pi))}
        before['faces'].append(deepcopy(cone))
        cone['code'][1] -= sqrt(2)*(section-cap)
        cone['code'][2][4] = 3
        after['faces'].append(cone)
        arc(front, cone, 27, r, 2*pi-2*small, q)
        for a, b in ([(-w, w)] if c > 1 else [(-w, -q), (q, w)]):
            xs = [a+i*(b-a)/8 for i in range(9)]
            points = [[x, 3, 27+r-hypot(x, 3)] for x in xs]
            edge(cone, flat, points, 3004, samples=points)
    arc(wall, cone if c else front, z, 4, 2*pi-2*half_angle, w)
    after['end_flat_edges'] = rows
    return before, after


class Scans(TestCase):
    def test_readback_all_three_intersections(self):
        from process_stage import stage
        from .test_process_texture import requirement
        for c, contact in ((0, 'chord'), (.5, 'chord'), (1, 'tangent'), (1.5, 'short')):
            case = recipe(c)
            case['operations'][-1]['surface_texture'] = {'F': requirement()}
            a, b = scans(c)
            result = stage(case, 'flat', a, b, same_frame=True)
            self.assertEqual(result['status'], 'review_only', result.get('reason'))
            self.assertFalse(result['released'])
            self.assertEqual(result['surface_texture']['F']['model_geometry']['end_contact'], contact)
            self.assertEqual(result['outgoing']['F']['across'], '7')
            self.assertEqual(result['grip']['checks'][-1]['end_flat'], dict(end='E', length='5'))
            self.assertEqual(result['grip']['minimum_remaining'], '0')
            b['faces'].reverse()
            b['end_flat_edges'].reverse()
            self.assertEqual(result, stage(case, 'flat', a, b, same_frame=True))

    def test_wrong_area_wrong_source_and_short_arc(self):
        from process_stage import stage
        for i in range(6):
            a, b = scans()
            edges = b['end_flat_edges']
            if i == 0:
                edges[0]['circle']['sweep'] += 1
            if i == 1:
                edges[1]['faces'] = edges[0]['faces']
            if i == 2:
                next(e for e in edges if 'samples' in e)['samples'][3][2] += .05
            if i == 3:
                b['faces'][1]['code'][1] += .2
            if i == 4:
                del b['end_flat_edges']
            if i == 5:
                edges[2]['length'] -= .01
            with self.subTest(change=i):
                self.assertEqual(stage(recipe(), 'flat', a, b, same_frame=True)['status'], 'hold')
        self.assertEqual(stage(recipe(), 'flat', *scans(), same_frame=False)['status'], 'hold')

    def test_paper_limit_is_local_to_the_tip(self):
        from process_flat_view import _check
        from process_stage import stage
        flat = stage(recipe(1.5), 'flat', *scans(1.5), same_frame=True)['outgoing']['F']

        def check(xs):
            rows = [('side', [(1.5, 3), (5, 3)]), ('return', [(5, 3), (5, 4)]),
                    ('generator', [(1.5, -4), (27, -4)]),
                    ('curve', [(x, 3) for x in xs])]
            return _check('profile', flat, 4, rows, 20.)

        self.assertEqual(check([.503, .502, .61, 1.5])['profile_gap_sample'], .502)
        self.assertEqual(check([1.5, .6, .502, .503])['profile_gap_sample'], .502)
        for values in [[.51, .502, .61, 1.5], [.502, .73, .72, 1.5], [.51, .62, 1.5],
                       [.503, .59, 1.43]]:
            with self.assertRaises(ValueError):
                check(values)

    def test_suppressed_chord_needs_projected_return_arc(self):
        from process_flat_view import _check
        from process_stage import stage
        flat = stage(recipe(), 'flat', *scans(), same_frame=True)['outgoing']['F']
        w = sqrt(7)
        rows = [('left', [(5, -w), (1, -w)]), ('right', [(1, w), (5, w)]),
                ('curve', [(1, -w), (0, 0)]), ('curve', [(0, 0), (1, w)])]
        with self.assertRaises(ValueError):
            _check('face', flat, 4, rows, 10)
        rows.append(('return', [(5, -w), (5, w)]))
        self.assertEqual(_check('face', flat, 4, rows, 10)['contact'], 'tangent')
        rows[-1] = ('return', [(5, -w), (5, w-.01)])
        with self.assertRaises(ValueError):
            _check('face', flat, 4, rows, 10)
