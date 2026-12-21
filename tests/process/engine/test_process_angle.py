"""Independent angle-section solids including both signs on all three extrusion axes."""
from copy import deepcopy
from hashlib import sha256
from itertools import permutations, product
from math import pi
from unittest import TestCase

from process_compare import AXES, compare
from process_edges import matches
from process_route import review
from process_sequence import sequence
from process_stage import stage
from process_views import view_plan
from .test_process_compare import plane


def sample(n):
    """A sharp 80-wide angle with an 8-deep upright and a 9-thick foot."""
    c = 7 if n >= 2 else 0
    cut = 36*pi if n else 0
    cut += (2-pi/2)*c*c
    notch = 81*pi/2 if n == 3 else 0
    surfaces = [
        plane([0, 0, -1], [-40, 0, 0, 40, 53, 0], 80*53-cut),
        plane([0, 0, 1], [-40, 9, 8, 40, 53, 8], 80*44-cut),
        plane([0, -1, 0], [-40, 0, 0, 40, 0, 48], 80*48-notch),
        plane([0, 1, 0], [-40, 9, 8, 40, 9, 48], 80*40-notch),
        plane([0, 1, 0], [-40+c, 53, 0, 40-c, 53, 8], (80-2*c)*8)]
    for sign in (-1, 1):
        x = 40*sign
        surfaces.append(plane([sign, 0, 0], [x, 0, 0, x, 53-c, 48], 8*(53-c)+9*40))
        if c:
            a, b = sorted([33*sign, x])
            surfaces.append(dict(code=[4002, 28*pi, [a, 46, 0, b, 53, 8]], rev=False,
                                 props=[33*sign, 46, 0, 0, 0, -1, 7]))
    if n:
        surfaces.append(dict(code=[4002, 96*pi, [0, 27, 0, 12, 39, 8]], rev=True,
                             props=[6, 33, 0, 0, 0, 1, 6]))
    if notch:
        surfaces.append(dict(code=[4002, 81*pi, [-14, 0, 39, 4, 9, 48]], rev=True,
                             props=[-5, 0, 48, 0, 1, 0, 9]))
    for a, b in ([(-40, -14), (4, 40)] if notch else [(-40, 40)]):
        surfaces.append(plane([0, 0, 1], [a, 0, 48, b, 9, 48], 9*(b-a)))
    return dict(action='inspect', config='T', model_digest=sha256(repr(surfaces).encode()).hexdigest(),
                faces=surfaces, holes=[], issues=[])


def route():
    up = dict(inner='front', outer='back', tip='top', normal='+Z',
              length=[52.98, 53.02], thickness=[7.98, 8.02])
    base = dict(inner='shelf', outer='floor', tip='toe', normal='+Y',
                length=[47.98, 48.02], thickness=[8.98, 9.02])
    stock = dict(angle=dict(kind='angle', width=[79.99, 80.01], sides=['a', 'b'], legs=[up, base]))
    ops = []
    for i, (cut, origins) in enumerate([
            (dict(feature='pin', method='drill', entry='front', diameter=[11.98, 12.02], end='through',
                  across={'from': 'a', 'size': [45.98, 46.02]}, along={'from': 'floor', 'size': [32.98, 33.02]}),
             ['floor', 'a']),
            (dict(feature='round', method='round_corners', entry='front', radius=[6.99, 7.01]), ['top']),
            (dict(feature='gap', method='mill_notch', entry='shelf', radius=[8.99, 9.01],
                  across={'from': 'b', 'size': [44.99, 45.01]}), ['b', 'toe'])], 1):
        ops.append(dict(id=str(i), steps=[cut], inspect_from=origins, locate=['back', 'floor', 'a'],
                        clamp=['shelf' if i < 3 else 'front'], highlight='red_thick',
                        setup_view=dict(front='+Z' if i < 3 else '+Y', up='+Y' if i < 3 else '+Z')))
    return dict(units='mm', stock=stock, operations=ops)


def oriented(report, axes, signs):
    def xyz(values, shift=0):
        return [signs[i]*values[axes[i]]+shift*(i+1) for i in range(3)]
    for face in report['faces']:
        values = face['props']
        if len(values) == 7:
            face['props'] = xyz(values, 72)+xyz(values[3:])+values[6:]
        else:
            face['props'] = xyz(values)
        b = face['code'][2]
        pairs = list(zip(xyz(b, 72), xyz(b[3:], 72)))
        face['code'][2] = [min(p) for p in pairs]+[max(p) for p in pairs]
    report['faces'].reverse()
    return report


def rounded(n, radius=3):
    part = sample(n)
    faces = part['faces']
    for f in faces:
        if f['props'] == [0, 0, 1] and f['code'][2][2] == 8:
            f['code'][2][1] += radius
            f['code'][1] -= radius*80
        if f['props'] == [0, 1, 0] and f['code'][2][1] == 9:
            f['code'][2][2] += radius
            f['code'][1] -= radius*80
        if f['code'][0] == 4001 and abs(f['props'][0]) == 1:
            f['code'][1] += (1-pi/4)*radius**2
    y, z = 9+radius, 8+radius
    faces.append(dict(code=[4002, 40*pi*radius, [-40, 9, 8, 40, y, z]],
                      props=[-40, y, z, -1, 0, 0, radius], rev=True))
    part['model_digest'] = sha256(repr(faces).encode()).hexdigest()
    return part


def with_root():
    d = route()
    d['stock']['angle']['root_radius'] = [2.95, 3.05]
    return d


class AngleTests(TestCase):
    def test_stock_is_not_an_open_channel_and_notch_is_not_a_second_bore(self):
        d, parts = route(), [sample(i) for i in range(4)]
        saved = deepcopy([d, parts])
        for i, key in enumerate(('Z.bore', 'Z.corners', 'Y.notch')):
            diff = compare(parts[i], parts[i+1], same_frame=True)
            self.assertEqual(diff['status'], 'review_only', diff['issues'])
            self.assertEqual(list(diff['angle']['added']), [key])
            self.assertEqual(len(diff['cylinders']['added']), int(i == 0))
        r = sequence(d, parts, same_frame=True)
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        a, b, c = [op['actual'][0] for op in r['operations']]
        self.assertEqual(a['entry_evidence'], 'route_only')
        self.assertEqual([a['across']['size'], a['along']['size'], a['thickness']], ['46', '33', '8'])
        self.assertEqual(b['side_area_mm2'], 8*46+9*40)
        self.assertEqual(c['remaining_mm'], ['26', '36'])
        self.assertEqual(c['thickness'], '9')
        self.assertEqual(saved, [d, parts])

    def test_orientations_reversed_width_and_face_order(self):
        for axes, signs in product(permutations(range(3)), product((-1, 1), repeat=3)):
            d = route()
            stock = d['stock']['angle']
            if signs[axes.index(0)] < 0:
                stock['sides'].reverse()
            for leg in stock['legs']:
                i = axes.index(AXES.index(leg['normal'][1]))
                leg['normal'] = ('+' if signs[i] > 0 else '-')+AXES[i]
            stages = [oriented(sample(i), axes, signs) for i in range(4)]
            seq = sequence(d, stages, same_frame=True)
            self.assertEqual(seq['status'], 'review_only', (axes, signs, seq.get('reason')))
            row = seq['operations'][-1]['actual'][0]
            self.assertEqual(row['across']['size'], '45')
            self.assertEqual(sorted(row['remaining_mm']), ['26', '36'])

    def test_datum_switch_and_tip_distance(self):
        d = route()
        first = d['operations'][0]
        for origin, expected in [('shelf', 24), ('floor', 33), ('top', 20)]:
            first['inspect_from'] = ['a', origin]
            first['steps'][0]['along'] = {'from': origin, 'size': [expected]*2}
            result = stage(d, '1', sample(0), sample(1), same_frame=True)
            self.assertEqual(result['status'], 'review_only', result.get('reason'))
            self.assertEqual(result['outgoing']['pin']['along']['size'], str(expected))
            self.assertEqual(result['angle_views']['item']['reference_end'],
                             'tip0' if origin == 'top' else 'base')
            self.assertNotIn('reference_end', result['outgoing']['pin'])
        first['steps'][0]['along']['size'] = [19, 19.99]
        self.assertEqual(stage(d, '1', sample(0), sample(1), same_frame=True)['status'], 'hold')
        first['inspect_from'] = ['floor', 'a']
        self.assertIn('检验起点', review(d)['reason'])

    def test_early_late_or_moved_features_are_rejected_at_handoff(self):
        d = route()
        for bad, at in [(sample(2), 1), (sample(1), 2), (sample(2), 3)]:
            cases = [sample(i) for i in range(4)]
            cases[at] = bad
            result = sequence(d, cases, same_frame=True)
            self.assertEqual(result['status'], 'hold')
            self.assertEqual(result['failed'], str(at))
            self.assertEqual(len(result['operations']), at-1)
        prior, shifted = sample(1), sample(2)
        hole = next(f for f in shifted['faces'] if f.get('rev'))
        hole['props'][0] += .01
        for index in (0, 3):
            hole['code'][2][index] += .01
        delta = compare(prior, shifted, same_frame=True)
        self.assertEqual(delta['status'], 'hold')
        self.assertIn('前序', delta['issues'][0])
        self.assertIn('前序', stage(d, '2', prior, shifted, same_frame=True)['reason'])

    def test_partial_curves_never_supply_a_through_hole(self):
        for change in ('center', 'box', 'side', 'half', 'tip', 'extra', 'missing'):
            s = sample(3)
            f = next(f for f in s['faces'] if len(f['props']) == 7 and f['props'][6] == 9)
            if change == 'center':
                f['props'][2] -= 1
            elif change == 'box':
                f['code'][2][2] += .1
            elif change == 'side':
                f['rev'] = False
            elif change == 'half':
                f['code'][1] += .1
            elif change == 'tip':
                s['faces'][-1]['code'][1] += 1
            elif change == 'extra':
                s['faces'].append(deepcopy(f))
            else:
                s['faces'].remove(next(x for x in s['faces'] if x.get('rev') is False))
            self.assertEqual(compare(sample(2), s, same_frame=True)['status'], 'hold', change)
            self.assertEqual(stage(route(), '3', sample(2), s, same_frame=True)['status'], 'hold', change)

    def test_real_bore_must_reference_two_local_planes_and_a_unique_wall(self):
        part = sample(1)
        for index, face in enumerate(part['faces'], 60):
            face['j'] = index
        wall = next(f['j'] for f in part['faces'] if f.get('rev'))
        hole = dict(kind='plain', entry=[6, 33, 8], axis=[0, 0, -1], diameter=12, wall=8,
                    face=wall, entry_face=61, exit_face=60, bore_through=True, feature='H')
        part.update(holes=[hole], wizards=[dict(feature='H', type='SketchHole', EndCondition=1,
                                                Diameter=12, codes=[wall])])
        part['faces'].reverse()
        trial = lambda: stage(route(), '1', sample(0), part, same_frame=True)
        self.assertEqual(trial()['outgoing']['pin']['entry_evidence'], 'record')
        for k, value in [('wall', 48), ('entry_face', 60), ('exit_face', 61), ('face', 60),
                         ('entry', [6, 33, 48]), ('axis', [0, 0, 1]), ('diameter', 12.01)]:
            part['holes'] = [dict(hole, **{k: value})]
            self.assertEqual(trial()['status'], 'hold', k)
        part['holes'] = [hole]
        part['wizards'][0]['codes'] = [60]
        self.assertEqual(trial()['status'], 'hold')

    def test_corners_and_notches_must_retain_material_at_the_free_end(self):
        for changed, at in [('corner', '2'), ('notch', '3'), ('outside', '1'), ('root', '1')]:
            d = route()
            a, b, c = [op['steps'][0] for op in d['operations']]
            if changed == 'corner':
                a['across']['size'] = [6.1, 6.2]
                a['along']['size'] = [46.8, 46.9]
            if changed == 'notch':
                c['entry'] = 'front'
                c['across']['size'] = [12, 12]
            if changed == 'outside':
                a['across']['size'] = [6, 7]
            if changed == 'root':
                a['along']['size'] = [15, 16]
            self.assertEqual(review(d)['failed'], at, changed)

    def test_mirror_and_thickness_changes_are_not_interchangeable(self):
        for change in ('start', 'thickness', 'reverse', 'missing', 'width', 'duplicate', 'depth'):
            d = route()
            stock = d['stock']['angle']
            step = d['operations'][0]['steps'][0]
            if change == 'start':
                step['across']['from'] = 'b'
                d['operations'][0]['inspect_from'][1] = 'b'
            elif change == 'thickness':
                stock['legs'][0]['thickness'] = [8.001, 8.02]
            elif change == 'reverse':
                stock['legs'][0]['normal'] = '-Z'
            elif change == 'missing':
                del step['end']
            elif change == 'width':
                stock['width'] = [80.001, 81]
            elif change == 'duplicate':
                step['feature'] = 'shelf'
            else:
                step['depth'] = 8
            self.assertEqual(stage(d, '1', sample(0), sample(1), same_frame=True)['status'], 'hold', change)

    def test_setup_keeps_actual_entry_and_end_profile_for_every_orientation(self):
        options = [s+k for k in AXES for s in '+-']
        for a, b in permutations(options, 2):
            if a[1] == b[1]:
                continue
            d = route()
            setup = d['operations'][2]['setup_view'] = dict(front=a, up=b)
            proof = stage(d, '3', sample(2), sample(3), same_frame=True)
            plan = view_plan([80, 53, 48], proof['view_from'], setup, proof['outgoing'])
            targets = proof['angle_views']
            self.assertEqual(plan['basis'][targets['entry']][2], '+Y')
            self.assertEqual(plan['basis'][targets['profile']][2][1], 'X')
            self.assertEqual(set(plan['basis']), {'F', targets['entry'], targets['profile']})
            self.assertEqual(len(proof['edge_plan']), 1)
            self.assertEqual(proof['edge_plan'][0]['sweep'], 180)

    def test_arc_evidence_depends_on_faces_sweep_center_and_depth(self):
        model = sample(3)
        proof = stage(route(), '3', sample(2), model, same_frame=True)
        target, = proof['edge_plan']
        geometry = [0, 'c', 1, 2, 18, 180, 0, [], [], [-5, 9, 48]]
        pair = [model['faces'][3], model['faces'][-3]]
        self.assertTrue(matches(target, geometry, pair))
        self.assertTrue(matches(target, geometry, pair[::-1]))
        self.assertFalse(matches(target, geometry, [model['faces'][2], pair[1]]))
        for column, bad in [(4, 18.01), (5, 360), (9, [-5, 0, 48]), (9, [5, 9, 48])]:
            different = deepcopy(geometry)
            different[column] = bad
            self.assertFalse(matches(target, different, pair))

    def test_graphic_readback_uses_paper_positions_and_real_scale(self):
        from process_angle_view import measure
        result = stage(route(), '1', sample(0), sample(1), same_frame=True)
        d = result['angle_views']
        seen = dict(side0=[[0, 18], [0, 106]], side1=[[160, 18], [160, 106]],
                    tip0=[[0, 106], [160, 106]], base=[[0, 0], [160, 0]], cut0=[[92, 66], [104, 66]])
        def check():
            return measure(d['item'], d['plan'], seen, False, 2)
        q = check()
        self.assertEqual([q[k] for k in ('across', 'along', 'width', 'diameter')], [46, 33, 80, 12])
        for key, p in [('base', [[0, 18], [160, 18]]), ('cut0', [[92, 66], [105, 66]])]:
            old, seen[key] = seen[key], p
            with self.assertRaises(ValueError):
                check()
            seen[key] = old
        del seen['tip0']
        with self.assertRaises(ValueError):
            check()

    def test_unconfirmed_frame_and_setup_overlap_stay_on_hold(self):
        self.assertEqual(stage(route(), '1', sample(0), sample(1), same_frame=False)['status'], 'hold')
        d = route()
        d['operations'][1]['clamp'] = ['front']
        r = review(d)
        self.assertEqual(r['failed'], '2')
        self.assertEqual(len(r['operations']), 1)
        self.assertFalse(r['operations'][0]['fixture']['contact_verified'])

    def test_same_edge_corner_tangencies_shorten_both_sides_of_a_notch(self):
        d, part = route(), sample(2)
        third = d['operations'][2]
        third['steps'][0]['entry'] = 'front'
        third.update(clamp=['shelf'], inspect_from=['b', 'top'], setup_view=dict(front='+Z', up='+Y'))
        for face in part['faces'][:2]:
            face['code'][1] -= 81*pi/2
        part['faces'].pop(4)
        part['faces'].append(dict(code=[4002, 72*pi, [-14, 44, 0, 4, 53, 8]], rev=True,
                                  props=[-5, 53, 0, 0, 0, 1, 9]))
        for a, b in [(-33, -14), (4, 33)]:
            part['faces'].append(plane([0, 1, 0], [a, 53, 0, b, 53, 8], 8*(b-a)))
        part['model_digest'] = sha256(repr(part['faces']).encode()).hexdigest()
        proof = stage(d, '3', sample(2), part, same_frame=True)
        self.assertEqual(proof['status'], 'review_only', proof.get('reason'))
        self.assertEqual(proof['outgoing']['gap']['remaining_mm'], ['19', '29'])
        tip = [t['segment'] for t in proof['angle_views']['plan'] if t['role'].startswith('tip')]
        self.assertEqual([b[0]-a[0] for a, b in tip], [19, 29])
        third['steps'][0]['across']['size'] = [34, 34.1]
        third['steps'][0]['radius'] = [14.1, 14.2]
        self.assertIn('与半圆缺口相交', review(d)['reason'])

    def test_root_verified_on_all_axes_from_faces_not_the_box(self):
        for axes, signs in product(permutations(range(3)), product((-1, 1), repeat=3)):
            d = with_root()
            stock = d['stock']['angle']
            if signs[axes.index(0)] < 0:
                stock['sides'].reverse()
            for leg in stock['legs']:
                i = axes.index(AXES.index(leg['normal'][1]))
                leg['normal'] = ('+' if signs[i] > 0 else '-')+AXES[i]
            stages = [oriented(rounded(i), axes, signs) for i in range(4)]
            seq = sequence(d, stages, same_frame=True)
            self.assertEqual(seq['status'], 'review_only', (axes, signs, seq.get('reason')))
            cuts = [row['actual'][0] for row in seq['operations']]
            self.assertEqual([cut['root_clearance_mm'] for cut in cuts], ['15', '34', '28'])
            self.assertAlmostEqual(cuts[1]['side_area_mm2'], 8*46+9*40+9*(1-pi/4), places=5)
            self.assertEqual(cuts[0]['thickness'], '8')

    def test_root_tangent_must_be_clear_even_at_worst_material_limits(self):
        d = with_root()
        first = d['operations'][0]
        self.assertEqual(review(d)['operations'][0]['changes'][0]['result']['min_root_clearance_mm'], '14.9')
        for start, distance, direction in [('floor', 18.08, 1), ('shelf', 9.06, 1), ('top', 34.9, -1)]:
            first['inspect_from'] = ['a', start]
            along = first['steps'][0]['along'] = {'from': start, 'size': [distance]*2}
            self.assertIn('切入内根', review(d)['reason'])
            along['size'] = [round(distance+.001*direction, 3)]*2
            result = review(d)
            self.assertEqual(result['status'], 'review_only', (start, result.get('reason')))
            self.assertEqual(result['operations'][0]['changes'][0]['result']['min_root_clearance_mm'], '0.001')
        for value in (0, [0, 0], [-1, 1], [2, 1], [1, 42], [True, 3]):
            trial = with_root()
            trial['stock']['angle']['root_radius'] = value
            with self.assertRaises(ValueError, msg=value):
                review(trial)

    def test_no_unverified_or_recut_root_even_inside_the_specification(self):
        for d, a, b in [(route(), rounded(0), rounded(1)), (with_root(), sample(0), sample(1)),
                        (with_root(), rounded(0, 3.1), rounded(1, 3.1)),
                        (with_root(), rounded(0), rounded(1, 3.01))]:
            answer = stage(d, '1', a, b, same_frame=True)
            self.assertEqual(answer['status'], 'hold')
            self.assertIn('内根', answer['reason'])
        for prev, new in [(sample(0), rounded(1)), (rounded(0), sample(1)), (rounded(0), rounded(1, 3.01))]:
            result = compare(prev, new, same_frame=True)
            self.assertEqual(result['status'], 'hold')
            self.assertIn('内根', result['issues'][0])

    def test_broken_arc_flat_or_unexpected_reverse_face_is_never_a_plain_hole(self):
        for error in ('area', 'center', 'box', 'convex', 'duplicate', 'flat', 'end', 'inverted'):
            current = rounded(1)
            faces = current['faces']
            arc = faces[-1]
            if error == 'area':
                arc['code'][1] -= 1
            elif error == 'center':
                arc['props'][1] -= .1
            elif error == 'box':
                arc['code'][2][3] -= .01
            elif error == 'convex':
                arc['rev'] = False
            elif error == 'duplicate':
                faces.append(deepcopy(arc))
            elif error == 'flat':
                faces[1]['code'][2][1] = 9
            elif error == 'end':
                faces[5]['code'][1] -= 1
            else:
                faces.append(plane([0, 0, -1], [0, 9, 8, 2, 10, 8], 2))
            result = compare(rounded(0), current, same_frame=True)
            self.assertEqual(result['status'], 'hold', error)
            self.assertFalse(result['cylinders']['added'])
            if error == 'inverted':
                self.assertIn('反向面', result['issues'][0])
            self.assertEqual(stage(with_root(), '1', rounded(0), current, same_frame=True)['status'], 'hold')

    def test_projection_reads_both_tangencies_and_the_clear_flat(self):
        from process_angle_view import measure
        proof = stage(with_root(), '1', rounded(0), rounded(1), same_frame=True)
        d = proof['angle_views']
        front = dict(side0=[[0, 24], [0, 106]], side1=[[160, 24], [160, 106]],
                     tip0=[[0, 106], [160, 106]], base=[[0, 0], [160, 0]], cut0=[[92, 66], [104, 66]])
        side = dict(outer=[[16, 0], [16, 106]], inner=[[0, 6], [0, 106]],
                    other_inner=[[-80, 0], [-6, 0]], root=[[-6, 6], [0, 6], [-6, 0]])
        self.assertEqual(measure(d['item'], d['side'], side, True, 2)['root_radius'], 3)
        self.assertEqual(measure(d['item'], d['plan'], front, False, 2)['root_clearance_mm'], 15)
        for label, i, j in [('outer', 0, 0), ('inner', 0, 1), ('other_inner', 1, 0),
                            ('root', 0, 0), ('root', 1, 1), ('root', 2, 0), ('side0', 0, 1)]:
            profile = label != 'side0'
            seen = deepcopy(side if profile else front)
            seen[label][i][j] += .1
            with self.assertRaises(ValueError):
                measure(d['item'], d['side' if profile else 'plan'], seen, profile, 2)
        del side['root']
        with self.assertRaises(ValueError):
            measure(d['item'], d['side'], side, True, 2)
