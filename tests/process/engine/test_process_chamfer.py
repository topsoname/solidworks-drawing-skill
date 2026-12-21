"""External bevels must not make the cylinder appear longer under the jaws."""
from copy import deepcopy
from math import hypot, pi
from unittest import TestCase

from process_compare import geometry_signature
from process_route import review
from process_sequence import sequence
from process_stage import stage
from .test_process_compare import bore, plane, report
from .test_process_turning import bar


def bevel(feature, source, end, size):
    return dict(method='chamfer_od', feature=feature, source=source, end=end, size=size)


def sample():
    stock = dict(a=dict(kind='bar', axis='Z', xy=[0, 0], ends=['L', 'R'],
                        diameter=[27.97, 28], length=[48.48, 48.52]))
    def op(key, steps, origin='L', clamp='a', **extra):
        return dict(id=key, locate=[origin], clamp=[clamp], steps=steps, inspect_from=[origin],
                    shaft_view='R' if origin == 'L' else 'L',
                    setup_view=dict(front='-Y' if origin == 'L' else '+Y', up='-X'), **extra)
    turns = op('turn', [
        dict(method='turn_step', source='a', end='R', feature='b', shoulder='B',
             size=[32.98, 33.02], diameter=[23.97, 24], max_offset=0, **{'from': 'R'}),
        dict(method='turn_step', source='b', end='R', feature='c', shoulder='C',
             size=[19.98, 20.02], diameter=[18.97, 19], max_offset=0, **{'from': 'R'})])
    edges = op('ends', [bevel('e1', 'c', 'R', [1.48, 1.52]),
                        bevel('e2', 'b', 'C', [.98, 1.02]),
                        bevel('e3', 'a', 'B', [.98, 1.02])],
               distances=[{'from': 'B', 'to': 'C'}, {'from': 'C', 'to': 'R'}],
               grip=dict(feature='a', offset=[.25, .3], width=[12.7, 13],
                         keepout=[.2, .6], **{'from': 'L'}))
    face = op('face', [dict(method='face', feature='L', size=[47.9, 48], **{'from': 'R'})],
              'R', 'c', grip=dict(feature='c', offset=[1.8, 1.9], width=[17.3, 17.5],
                                  keepout=[.25, .5], **{'from': 'R'}))
    left = op('left', [bevel('e4', 'a', 'L', [.58, .62])], 'R', 'c',
              distances=[{'from': 'L', 'to': 'B'}])
    return dict(units='mm', stock=stock, operations=[turns, edges, face, left])


def shaft(start=0, left=0., middle=1., end=1.5, big=1.):
    """Build synthetic face and edge evidence independently of the route."""
    steps = [start, 15.5, 28.5, 48.5]
    radii = [14, 12, 9.5]
    legs = [left, big, middle, end]
    planes, walls, cones, evidence = [], [], [], {}

    def rim(at, radius, first, other):
        return dict(center=[0, 0, round(at, 8)], diameter=round(2*radius, 8),
                    sweep=360., normal=[0, 0, 1], faces=geometry_signature([first, other]))

    for i, r in enumerate(radii):
        low = steps[i]+(left if i == 0 else 0.)
        high = steps[i+1]-legs[i+1]
        walls.append(dict(bore(r, start=round(low, 8), end=round(high, 8)), rev=False))
    for i, (end, size) in enumerate(zip(steps, legs)):
        sign = 1 if i else -1
        j = max(0, i-1)
        high = radii[j]
        r = high-size
        hole = radii[i] if i in (1, 2) else 0.
        flat = plane([0, 0, sign], [-r, -r, end, r, r, end], pi*(r**2-hole**2))
        planes.append(flat)
        if not size:
            continue
        z = end-sign*size
        face = dict(code=[4003, pi*(high+r)*hypot(size, size),
                          [-high, -high, min(z, end), high, high, max(z, end)]],
                    props=[0., 0., z, 0., 0., sign*1000., high, round(250*pi, 4)], rev=False)
        evidence[geometry_signature([face])] = dict(od=rim(z, high, face, walls[j]),
                                                   flat=rim(end, r, face, flat))
        cones.append(face)
    data = report(*planes, *walls, *cones)
    data['faces'] = data['faces'][2:][::-1]
    data['od_rims'] = evidence
    return data


def scans():
    return [bar((0, 48.5), (28,)), bar((0, 15.5, 28.5, 48.5), (28, 24, 19)),
            shaft(), shaft(.5), shaft(.5, .6)]


class Chamfers(TestCase):
    def test_controlled_plane_length_and_straight_length_are_different(self):
        doc = sample()
        saved = deepcopy(doc)
        review_result = review(doc)
        self.assertEqual(saved, doc)
        turn, edges, face, left = review_result['operations']
        self.assertEqual(edges['outgoing']['b']['length'], ['12.96', '13.04'])
        self.assertEqual(edges['outgoing']['b']['straight_length'], ['11.94', '12.06'])
        self.assertEqual(left['outgoing']['a']['straight_length'], ['13.24', '13.46'])
        self.assertEqual(face['fixture']['grip']['offset_window'], ['1.77', '1.98'])
        data = sequence(doc, scans(), same_frame=True)
        self.assertEqual(data['status'], 'review_only', data.get('reason'))
        self.assertFalse(data['released'])
        self.assertEqual(data['operations'][1]['grip']['limiting_step'], 3)
        self.assertEqual(data['operations'][1]['grip']['minimum_remaining'], '0.6')
        self.assertEqual(data['operations'][2]['grip']['checks'][-1]['usable'], '17.75')
        self.assertEqual(data['operations'][2]['grip']['minimum_remaining'], '0.1')
        self.assertEqual(data['operations'][3]['axial_history']['distances'][0]['size'], '15')
        self.assertEqual(data['states'][-1]['features']['a']['span'], [.5, 15.5])
        self.assertEqual(data['states'][-1]['features']['a']['straight_span'], [1.1, 14.5])

    def test_bad_leg_or_later_change(self):
        first = scans()[1]
        for wrong in (shaft(end=1.47), shaft(big=1.0201), shaft(middle=0)):
            proof = stage(sample(), 'ends', first, wrong, same_frame=True)
            self.assertEqual(proof['status'], 'hold')
        self.assertEqual(stage(sample(), 'ends', first, shaft(middle=1.02),
                               same_frame=True)['status'], 'review_only')
        later = stage(sample(), 'face', shaft(), shaft(.5, middle=1.02), same_frame=True)
        self.assertEqual(later['status'], 'hold')
        self.assertIn('e2', later['reason'])

    def test_envelope_without_real_rims_is_insufficient(self):
        prior = scans()[1]
        for k in ('sweep', 'normal', 'diameter', 'center', 'faces', 'od', 'reuse', 'missing'):
            data = shaft()
            a, b, c = data['od_rims'].values()
            if k == 'od':
                del a['od']
            elif k == 'reuse':
                c['od'] = b['od']
            elif k == 'missing':
                del data['od_rims']
            else:
                a['flat'][k] = {'sweep': 180., 'normal': [1, 0, 0], 'diameter': 25.98,
                                'center': [.1, 0, 15.5], 'faces': b['flat']['faces']}[k]
            with self.subTest(k=k):
                result = stage(sample(), 'ends', prior, data, same_frame=True)
                self.assertEqual(result['status'], 'hold')

    def test_idle_end_must_still_link_the_shorter_physical_cylinder(self):
        from process_edges import matches
        before, after = scans()[1:3]
        result = stage(sample(), 'ends', before, after, same_frame=True)
        target, = [t for t in result['profile_edges'] if t['face'] == 'L']
        self.assertEqual(target['extent'], [0, 14.5])
        flat, = [f for f in after['faces'] if f['code'][0] == 4001 and f['code'][2][2] == 0]
        cylinder, = [f for f in after['faces'] if f['code'][0] == 4002 and f['code'][2][2] == 0]
        g = [None, 'c', 0, 0, 28, 360, 0, 0, 0, [0, 0, 0]]
        self.assertTrue(matches(target, g, [flat, cylinder]))
        self.assertFalse(matches(dict(target, extent=[0, 15.5]), g, [flat, cylinder]))

    def test_internal_corner_too_close_shoulder_duplicate_and_disappearing_flat(self):
        for patch in [dict(source='b', end='B'), dict(source='a', end='B', size=[1.5, 2]),
                      dict(end='L'), dict(feature='C'), dict(size=[0, 1]), dict(size=[1, 2], angle=30)]:
            data = sample()
            data['operations'][1]['steps'][0].update(patch)
            self.assertEqual(review(data)['failed'], 'ends', patch)
        for step in (bevel('dup', 'a', 'B', [1, 1]), dict(method='face', feature='R', removal=[1, 1]),
                     dict(method='turn', feature='c', diameter=[17, 18], max_offset=0)):
            data = sample()
            data['operations'][1]['steps'].append(step)
            self.assertEqual(review(data)['failed'], 'ends', step)

    def test_clamp_cannot_extend_onto_bevel_at_either_end(self):
        for i, change in [(1, dict(width=[13, 13.55])), (2, dict(offset=[1.769, 1.8]))]:
            data = sample()
            op = data['operations'][i]
            op['grip'].update(change)
            result = review(data)
            self.assertEqual(result['failed'], op['id'])
            self.assertIn('夹持', result['reason'])

    def test_minimum_sleeve_wall_at_small_end_after_chamfer(self):
        data = sample()
        core = dict(feature='hole', diameter=[12, 12], min_wall=1.96)
        data['stock']['a']['bore'] = core
        plan = review(data)
        self.assertEqual(plan['status'], 'review_only', plan.get('reason'))
        self.assertEqual(plan['operations'][1]['outgoing']['hole']['walls']['c']['minimum'], '1.965')
        core['min_wall'] = 1.97
        self.assertIn('壁厚不足', review(data)['reason'])

    def test_sharp_endpoint_cannot_replace_cone_end_in_profile(self):
        from process_chamfer_view import readback
        from process_taper_view import generator
        from turret_scan import _projector
        from .test_process_axial import screen
        inputs = scans()
        proof = stage(sample(), 'left', *inputs[3:5], same_frame=True)
        surfaces = {geometry_signature([f]): f for f in inputs[-1]['faces']}
        for front, up in (('-Y', '-X'), ('-Y', '+X'), ('+X', '+Z'), ('-X', '-Z')):
            matrix, _ = screen(proof, front, up)
            project = _projector(matrix)
            across = 1 if 'X' in front else 0
            rims, outlines = {}, {}
            for name, pair in proof['chamfer_edges'].items():
                outlines[name] = {}
                for sign in (-1, 1):
                    points = []
                    for e in pair:
                        pos = list(e['center'])
                        key = e['entry'], e['feature']
                        rims[key] = dict(faces=e['chamfer_faces'], source='display',
                                         xy_mm=project([v/1000 for v in pos])[:2])
                        pos[across] += sign*e['diameter']/2
                        points.append(pos)
                    face = surfaces[pair[0]['taper_wall']]
                    side, ends = generator(pair, matrix, face, points[::-1])
                    self.assertEqual(side, sign)
                    outlines[name][side] = [project([v/1000 for v in p])[:2] for p in ends]
            for e in proof['profile_edges']:
                key = e['entry'], e['feature']
                rims.setdefault(key, dict(xy_mm=project([v/1000 for v in e['center']])[:2]))
            records = readback(proof, 'F', matrix, rims, outlines)
            sizes = {r['journal']: r['actual_mm'] for r in records['straight_lengths']}
            self.assertEqual(sizes, {'a': '13.4', 'b': '12', 'c': '18.5'})
            wrong = deepcopy(rims)
            wrong['+Z', 'e1'] = rims['+Z', 'c']
            with self.assertRaises(ValueError):
                readback(proof, 'F', matrix, wrong, outlines)
            outlines['e4'].pop(1)
            with self.assertRaises(ValueError):
                readback(proof, 'F', matrix, rims, outlines)

    def test_unordered_display_lines_must_cover_each_bevel_once_in_the_right_view(self):
        from process_chamfer_view import displayed
        from process_edges import _attributes
        from .test_process_axial import screen
        inputs = scans()
        proof = stage(sample(), 'ends', *inputs[1:3], same_frame=True)
        matrix, _ = screen(proof, '-Y', '-X')
        # Model z = 24.25 projects to x = 248.5 on this sheet. An unscaled,
        # view-relative stroke must be located using the view's actual origin.
        center = [.2485, .4]
        raw = []
        for z, r, leg in [(14.5, 14., 1.), (27.5, 12., 1.), (47., 9.5, 1.5)]:
            for sense in (1, -1):
                a, b = (z-24.25)/1000, r*sense/1000
                raw.append([a+leg/1000, b-leg*sense/1000, 0., a, b, 0.])
        raw.append([.01, .02, 0, .01, .03, 0])
        buf = [v for points in raw for v in [0, 0, 0, 0, 0, 0, 0, 0, 2, *points]]
        strokes = []
        list(_attributes([None]*len(raw), buf, strokes=strokes))
        pairs = proof['chamfer_edges']
        actual = displayed(pairs, matrix, center, strokes[::-1])
        self.assertEqual(actual['e3'][1], [[229., 372.], [231., 374.]])
        moved = deepcopy(strokes)
        moved[0][0] += .0001
        for wrong in [strokes[1:], strokes+strokes[:1], moved,
                      strokes+[[.1, .2, 0., .3, .4, 0.]], strokes+[[0]*5]]:
            with self.assertRaises(ValueError):
                displayed(pairs, matrix, center, wrong)
        with self.assertRaises(ValueError):
            displayed(pairs, matrix, [.248, .4], strokes)

    def test_opening_a_groove_moves_only_the_name_of_the_inherited_land(self):
        from .test_process_groove import ring

        def chamfered(split, leg):
            z = 36-leg
            d = 10-leg
            prior = bar((0, 26, 30, z), (20, 16, 20)) if split else bar((0, z), (20,))
            faces = [f for f in prior['faces'] if f['code'][0] != 4001 or f['code'][2][2] != z]
            cylinder, = [f for f in faces if f['code'][0] == 4002 and f['code'][2][5] == z]
            flat = plane([0, 0, 1], [-d, -d, 36, d, d, 36], pi*d*d)
            cone = dict(code=[4003, pi*(10+d)*hypot(leg, leg), [-10, -10, z, 10, 10, 36]],
                        rev=False, props=[0, 0, z, 0, 0, 1000, 10, 250*pi])
            base = report(*faces, cone, flat)
            base['faces'] = base['faces'][2:]
            shape = dict(sweep=360., normal=[0., 0., 1.])
            a = dict(shape, center=[0., 0., z], diameter=20,
                     faces=geometry_signature([cone, cylinder]))
            b = dict(shape, center=[0., 0., 36], diameter=2*d, faces=geometry_signature([cone, flat]))
            base['od_rims'] = {geometry_signature([cone]): dict(od=a, flat=b)}
            return base

        one = dict(id='first', locate=['L'], clamp=['s'], inspect_from=['R'],
                   steps=[bevel('ch', 's', 'R', [.98, 1.02])])
        groove = ring('g', 's', 'L', 'tip', 'A', 'B', 'R', [5.98, 6.02], [3.98, 4.02], [15.99, 16])
        grip = dict(feature='s', offset=[1, 1], width=[20, 20], keepout=[.2, .5], **{'from': 'L'})
        second = dict(one, id='second', steps=[groove], grip=grip)
        stock = dict(s=dict(kind='bar', axis='Z', xy=[0, 0], ends=['L', 'R'],
                            diameter=[20, 20], length=[36, 36]))
        data = dict(units='mm', stock=stock, operations=[one, second])
        reports = [bar((0, 36), [20]), chamfered(False, 1), chamfered(True, 1)]
        proof = sequence(data, reports, same_frame=True)
        self.assertEqual(proof['status'], 'review_only', proof.get('reason'))
        self.assertEqual(proof['states'][1]['features']['ch']['source'], 's')
        self.assertEqual(proof['states'][2]['features']['ch']['source'], 'tip')
        self.assertEqual(proof['operations'][1]['actual'][0]['carried_chamfers'], ['ch'])
        self.assertEqual(proof['operations'][1]['grip']['minimum_remaining'], '4.5')
        reports[-1] = chamfered(True, 1.01)
        bad = sequence(data, reports, same_frame=True)
        self.assertEqual(bad['failed'], 'second')
        self.assertIn('倒角发生变化', bad['reason'])
        one['steps'].append(groove)
        one['grip'] = grip
        data['operations'].pop()
        joined = sequence(data, reports[::2], same_frame=True)
        self.assertEqual(joined['status'], 'review_only', joined.get('reason'))
        self.assertEqual(joined['operations'][0]['grip']['minimum_remaining'], '4.5')
