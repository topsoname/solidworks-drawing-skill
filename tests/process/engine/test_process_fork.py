"""Synthetic fork, with a deliberately off-centre slot and unequal lug thicknesses."""
from copy import deepcopy
from hashlib import sha256
from itertools import permutations, product
from math import pi
from unittest import TestCase

from process_compare import AXES, compare
from process_edges import matches
from process_fork_view import measure
from process_route import review
from process_sequence import sequence
from process_stage import stage
from process_views import view_plan
from .test_process_angle import oriented
from .test_process_compare import plane


def part(n, *, shift=0, z=40, early=False, bottom=5, pad=9):
    lo = bottom if n >= 7 else 0
    faces = []

    def wall(bounds, origin, axis, radius, length, arc=False):
        area = pi*radius*length*(1 if arc else 2)
        faces.append(dict(code=[4002, area, bounds], props=origin+axis+[radius], rev=not arc))

    if n == 0:
        for i, width in enumerate([112, 44, 64]):
            for sign in (1, -1):
                b = [0, -22, 0, 112, 22, 64]
                b[i] = b[i+3] = b[i if sign < 0 else i+3]
                normal = [0]*3
                normal[i] = sign
                faces.append(plane(normal, b, 112*44*64/width))
    else:
        low = 90*44+242*pi
        if n >= 2:
            low -= pi*pad**2
            wall([22-pad, -pad, lo, 22+pad, pad, 16], [22, 0, 16], [0, 0, 1], pad, 16-lo)
        wall([0, -22, lo, 22, 22, 16], [22, 0, lo], [0, 0, 1], 22, 16-lo, True)
        faces.extend([plane([0, 0, -1], [0, -22, lo, 112, 22, lo], low),
                      plane([0, 0, 1], [0, -22, 16, 112, 22, 16], low-22*48)])
        area = 44*(16-lo)
        for i, (a, b, sign) in enumerate([(-22, -12, -1), (10, 22, 1)]):
            cap = n >= 3+2*i
            height = 40 if cap else 64
            inner, outer = (b, a) if not i else (a, b)
            area += (height-16)*(b-a)
            side = 48*(height-16)
            if cap:
                wall([64, a, 40, 112, b, 64], [88, a, 40], [0, -1, 0], 24, b-a, True)
                side += pi*288
            else:
                faces.append(plane([0, 0, 1], [64, a, 64, 112, b, 64], 48*(b-a)))
            if n >= 4+2*i or (i and early):
                x = 88+shift*i
                side -= 64*pi
                wall([x-8, a, z-8, x+8, b, z+8], [x, a, z], [0, 1, 0], 8, b-a)
            faces.extend([plane([-1, 0, 0], [64, a, 16, 64, b, height], (b-a)*(height-16)),
                          plane([0, sign, 0], [22, outer, lo, 112, outer, 64], side+90*(16-lo)),
                          plane([0, -sign, 0], [64, inner, 16, 112, inner, 64], side)])
        faces.append(plane([1, 0, 0], [112, -22, lo, 112, 22, (40 if n >= 5 else 64)], area))
    return dict(action='inspect', config='A', model_digest=sha256(repr(faces).encode()).hexdigest(),
                faces=faces, holes=[], issues=[])


def route():
    body = dict(kind='fork_stock', length_axis='+X', height_axis='+Z', length=[112, 112],
                width=[44, 44], height=[64, 64])
    d = dict(units='mm', stock={'body': body}, operations=[])

    def add(ref, clamp, refs, **step):
        name = 'OP'+str(len(d['operations'])+1)
        d['operations'].append(dict(id=name, steps=[dict({'feature': 'body'}, **step)], locate=[ref],
                                    clamp=[clamp], inspect_from=refs, highlight='red_thick'))
    add('bottom', '-Y', ['bottom', 'end'], method='fork_profile', deck=[16, 16],
        lug_length=[48, 48], walls={'-Y': [10, 10], '+Y': [12, 12]})
    add('bottom', '-Y', ['end', '-Y'], feature='pad_hole', method='drill', port='pad',
        from_end=[90, 90], from_low_side=[22, 22], diameter=[18, 18])
    for i, port in enumerate(('-Y', '+Y')):
        add('bottom', 'end', ['bottom', 'end'], method='round_lug', port=port)
        add('bottom', 'end', ['bottom', 'end'], feature='lug'+str(i), method='drill', port=port,
            from_end=[23.95, 24.05], from_bottom=[39.95, 40.05], diameter=[16, 16],
            **({'max_axis_offset': .15} if i else {}))
    add('deck', '+Y', ['bottom', 'deck'], method='face_bottom', remove=[4.99, 5.01],
        deck=[10.99, 11.01], hole_heights={'lug0': [34.94, 35.06], 'lug1': [34.94, 35.06]})
    return d


def proof(n):
    return stage(route(), 'OP'+str(n), part(n-1), part(n), same_frame=True)


class ForkTests(TestCase):
    def test_from_rectangular_stock_to_bottom_finish(self):
        parts = [part(i) for i in range(8)]
        d = route()
        saved = deepcopy([d, parts])
        result = sequence(d, parts, same_frame=True)
        self.assertEqual([d, parts], saved)
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        self.assertFalse(result['released'])
        last = result['operations'][-1]['actual'][0]
        self.assertEqual(last['shifted_heights']['lug0'], dict(before='40', after='35'))
        self.assertEqual(last['pad_wall_mm'], dict(before='16', after='11'))
        self.assertEqual(last['axis_offset_mm'], ['0', '0'])
        self.assertEqual(result['states'][4]['features']['lug0']['wall_mm'], '10')
        self.assertEqual(result['states'][6]['features']['lug1']['span'], [10, 22])
        self.assertEqual(result['states'][4]['features']['lug0']['entry_evidence'], 'route_only')

    def test_changes_are_local_to_the_new_lug_and_bottom(self):
        for i, cut in enumerate(['fork_profile', 'open_bore', 'round_lug', 'open_bore',
                                 'round_lug', 'open_bore', 'face_bottom']):
            r = compare(part(i), part(i+1), same_frame=True)
            self.assertEqual(r['status'], 'review_only', r.get('issues'))
            self.assertEqual([s['cut'] for s in r['fork']['actions']], [cut])
        self.assertFalse(r['cylinders']['added'])
        self.assertEqual([p['port'] for p in r['cylinders']['changed']], ['pad'])
        self.assertEqual(compare(part(4), part(3), same_frame=True)['status'], 'hold')
        self.assertEqual(compare(part(7), part(6), same_frame=True)['status'], 'hold')
        self.assertEqual(compare(part(6), part(7, shift=1), same_frame=True)['status'], 'hold')

    def test_hole_height_is_from_the_current_support(self):
        scenarios = [(4, part(4, z=35), '孔高'), (4, part(4, early=True), '提前'),
                     (6, part(6, shift=.2), '距端面'), (7, part(7, bottom=4), '外形')]
        for index, bad, text in scenarios:
            reports = [part(i) if i != index else bad for i in range(8)]
            r = sequence(route(), reports, same_frame=True)
            self.assertEqual(r['status'], 'hold')
            self.assertIn(text, r['reason'])
            self.assertEqual(len(r['operations']), index-1)

    def test_independent_position_and_common_base_removal(self):
        d = route()
        self.assertEqual(review(d)['status'], 'review_only')
        d['operations'][5]['steps'][0]['max_axis_offset'] = .14
        self.assertIn('偏移', review(d)['reason'])
        d = route()
        d['operations'][-1]['steps'][0]['hole_heights']['lug0'] = [34.95, 35.05]
        self.assertIn('换基准', review(d)['reason'])

    def test_steps_and_references(self):
        for index, changes in [(0, {'walls': {'-Y': [21, 21], '+Y': [23, 23]}}),
                               (1, {'from_end': [102, 102], 'from_low_side': [2, 2]}),
                               (2, {'port': 'pad'}), (3, {'from_bottom': [55, 56]}),
                               (4, {'port': '-Y'}), (5, {'port': '-Y'}),
                               (6, {'remove': [10, 16]}), (6, {'hole_heights': {'fake': [0, 1]}})]:
            d = route()
            d['operations'][index]['steps'][0].update(changes)
            self.assertEqual(review(d)['status'], 'hold', changes)
        for label, change in [('clamp', ['-Y']), ('locate', ['top.-Y']),
                              ('inspect_from', ['end']), ('setup_view', dict(front='+Y', up='+Z'))]:
            d = route()
            d['operations'][3][label] = change
            self.assertEqual(review(d)['status'], 'hold')

    def test_reuse_each_hole_for_enlargement(self):
        for method in ('bore', 'ream'):
            d = route()
            op = deepcopy(d['operations'][1])
            op.update(id='size', steps=[dict(method=method, feature='pad_hole', diameter=[19, 19])])
            d['operations'].insert(2, op)
            r = stage(d, 'size', part(2), part(2, pad=9.5), same_frame=True)
            self.assertEqual(r['status'], 'review_only', r.get('reason'))
            self.assertEqual(r['geometry']['actual'][0]['diameter'], '19')
            op['steps'][0]['diameter'] = [18, 18.5]
            self.assertEqual(review(d)['status'], 'hold')

    def test_reordered_axes_reflection_translation_and_reversed_faces(self):
        for axes in permutations(range(3)):
            for signs in product((-1, 1), repeat=3):
                def direction(i, sign=1):
                    k = axes.index(i)
                    return ('+' if signs[k]*sign > 0 else '-')+AXES[k]

                d = route()
                d['stock']['body'].update(length_axis=direction(0), height_axis=direction(2))
                low = '-'+direction(1)[1]
                for j, op in enumerate(d['operations']):
                    step, = op['steps']
                    if 'walls' in step:
                        step['walls'] = {direction(1, -1): [10, 10], direction(1): [12, 12]}
                    if step.get('port') in ('-Y', '+Y'):
                        step['port'] = direction(1, -1 if step['port'] == '-Y' else 1)
                    if op['clamp'][0] in ('-Y', '+Y'):
                        op['clamp'] = [direction(1)]
                    if j == 1:
                        op['inspect_from'] = ['end', low]
                parts = [oriented(part(i), axes, signs) for i in range(8)]
                r = sequence(d, parts, same_frame=True)
                self.assertEqual(r['status'], 'review_only', (axes, signs, r.get('reason')))
                self.assertEqual(r['states'][-1]['features']['lug0']['from_bottom'], '35')

    def test_profile_depends_on_the_open_side_not_the_screen_top(self):
        for up in ('+Z', '-Z', '+X', '-X'):
            d = route()
            d['operations'][3]['setup_view'] = dict(front='-Y', up=up)
            r = stage(d, 'OP4', part(3), part(4), same_frame=True)
            plan = view_plan([112, 44, 64], r['view_from'], r['fixture']['setup_view'], r['outgoing'])
            self.assertEqual(plan['basis'][r['plate_profile']][2], '+Z')
            self.assertEqual(plan['feature_views'], {'lug0': 'F'})
            slot = next(e for e in r['fork_views']['side'] if e['role'] == 'slot0')
            self.assertEqual(slot['sweep'], 180)
            self.assertEqual(slot['center'], [88, -12, 40])
        rough = proof(1)
        slot = next(e for e in rough['edge_plan'] if e['role'] == 'slot0')
        self.assertEqual(slot['segment'], [[64, -12, 64], [112, -12, 64]])

    def test_opposite_hole_is_not_the_current_entry_circle(self):
        p = proof(6)
        edge, = p['edge_plan']
        self.assertEqual(edge['center'], [88, 22, 40])
        before, after = part(5), part(6)
        faces = after['faces']
        rim = [next(f for f in faces if f['props'] == [0, 1, 0] and f['code'][2][1] == 22),
               next(f for f in faces if f['props'] == [88, 10, 40, 0, 1, 0, 8])]
        geom = [0, 'c', 0, 0, 16, 360, 0, None, None, [88, 22, 40]]
        self.assertTrue(matches(edge, geom, rim))
        geom[9] = [88, -22, 40]
        self.assertFalse(matches(edge, geom, rim))
        geom[9] = edge['center']
        self.assertFalse(matches(edge, geom, [rim[0], faces[0]]))
        rim[1]['code'][2][1] = -12
        self.assertEqual(stage(route(), 'OP6', before, after, same_frame=True)['status'], 'hold')

    def test_model_records_and_shifted_projection_are_checked_separately(self):
        r = proof(4)
        plan = r['fork_views']
        seen = dict(base=[[22, 0], [112, 0]], deck=[[22, 16], [64, 16]],
                    end=[[112, 0], [112, 40]], hole=[[88, 40], [96, 40]])
        self.assertEqual(measure(plan['item'], plan['plan'], seen, False, 1)['from_bottom'], 40)
        seen['hole'] = [[88, 35], [96, 35]]
        with self.assertRaises(ValueError):
            measure(plan['item'], plan['plan'], seen, False, 1)
        spec = dict(kind='plain', entry=[88, -22, 40], axis=[0, 1, 0], bore_through=True,
                    diameter=16, wall=10, issues=[])
        part4 = part(4)
        part4['holes'] = [spec]
        outcome = stage(route(), 'OP4', part(3), part4, same_frame=True)
        self.assertEqual(outcome['outgoing']['lug0']['entry_evidence'], 'record')
        for bad in (dict(wall=44), dict(entry=[88, -12, 40], axis=[0, -1, 0]), dict(face=53)):
            part4['holes'] = [dict(spec, **bad)]
            self.assertEqual(stage(route(), 'OP4', part(3), part4, same_frame=True)['status'], 'hold')

    def test_cannot_remove_a_current_support(self):
        for index, face in ((0, 'front'), (2, 'top.-Y'), (4, 'top.+Y')):
            d = route()
            d['operations'][index]['locate'] = [face]
            result = review(d)
            self.assertEqual(result['status'], 'hold')
            self.assertIn('去掉', result['reason'])
