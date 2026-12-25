"""Single-pass peripheral milling, fixture clearances and native box edges."""
from copy import deepcopy
from hashlib import sha256
from itertools import permutations, product
from unittest import TestCase

from process_edges import matches
from process_milling import on_paper, projected
from process_projection import DIRECTIONS, frames
from process_route import review
from process_stage import stage
from process_views import view_plan
from .test_process_compare import plane


def case():
    return dict(units='mm', planes=dict(rest='-Z', face='+Z', stop='-X', jaw='+Y'),
                stock=dict(rest=dict(kind='plane'), stop=dict(kind='plane'), jaw=dict(kind='plane'),
                           face={'kind': 'plane', 'from': 'rest', 'size': [39.99, 40.01]}),
                operations=[dict(id='mill', locate=['rest', 'stop'], clamp=['jaw'],
                                 inspect_from=['rest'], highlight='red_thick',
                                 setup_view=dict(front='-Y', up='+Z'),
                                 slab=dict(feed='+X', cutter_diameter=[52, 52],
                                           cutter_width=[84, 84], max_center_offset=1,
                                           min_gap=1.5, obstacles=dict(stop=[12, 13], jaw=[33, 34]),
                                           overtravel='equal_entry', table_feed=[360, 720]),
                                 steps=[{'feature': 'face', 'method': 'face',
                                         'from': 'rest', 'size': [35.98, 36.02]}])])


def block(span=(120, 80, 40), offset=(0, 0, 0)):
    faces = []
    for i, sign in product(range(3), (-1, 1)):
        normal = [0, 0, 0]
        normal[i] = sign
        box = list(offset)+[a+b for a, b in zip(span, offset)]
        box[i+3*int(sign < 0)] = box[i+3*int(sign > 0)]
        faces.append(plane(normal, box, span[(i+1) % 3]*span[(i+2) % 3]))
    return dict(action='inspect', config='test', model_digest=sha256(repr(faces).encode()).hexdigest(),
                faces=faces[::-1], holes=[], issues=[])


def verify(d):
    return stage(d, 'mill', block(), block((120, 80, 36)), same_frame=True)


class MillingTests(TestCase):
    def test_clearances_from_lowest_finished_plane_and_highest_obstruction(self):
        data = case()
        frozen = deepcopy(data)
        out = verify(data)
        self.assertEqual(out['status'], 'review_only', out.get('reason'))
        self.assertEqual(data, frozen)
        check = out['slab']
        self.assertEqual(check['obstacles']['jaw']['gap'], ['1.98', '3.02'])
        self.assertEqual(check['actual']['gaps'], dict(stop='23', jaw='2'))
        self.assertEqual(check['actual']['side_margin'], '1')
        self.assertEqual(check['actual']['depth'], '4')
        self.assertEqual(check['actual']['length'], '120')
        self.assertEqual(check['actual']['width'], '80')
        self.assertFalse(check['released'])
        self.assertEqual(len(out['edge_plan']), 4)
        self.assertEqual(out['end_edges'][0]['neighbor'], '-Y')
        self.assertEqual(out['plate_profile'], 'F')
        self.assertEqual(out['plate_references']['base']['feature'], 'rest')

    def test_geometric_entry_and_explicit_runout(self):
        data = case()
        spec = data['operations'][0]['slab']
        spec['cutter_diameter'] = [40, 40]
        a = verify(data)['slab']['actual']
        self.assertEqual(a['entry_distance'], ['12', '12'])
        self.assertEqual(a['to_far_tangent'], ['132', '132'])
        self.assertEqual(a['total_travel'], ['144', '144'])
        self.assertEqual(a['feed_seconds'], ['12', '24'])
        spec['overtravel'] = [1, 3]
        self.assertEqual(verify(data)['slab']['actual']['total_travel'], ['133', '135'])
        del spec['overtravel']
        self.assertEqual(review(data)['status'], 'hold')
        del spec['table_feed']
        a = verify(data)['slab']['actual']
        self.assertNotIn('total_travel', a)
        self.assertNotIn('feed_seconds', a)

    def test_bad_setup_or_insufficient_obstruction_data(self):
        for update in (dict(min_gap=1.981), dict(min_gap=-1), dict(feed='+Z'), dict(feed='X'),
                       dict(obstacles=dict(stop=[0, 1])), dict(obstacles=dict(jaw=[1, 3])),
                       dict(obstacles=dict(stop=[12, 13], jaw=[35, 35.98]), min_gap=0),
                       dict(max_center_offset=-1), dict(cutter_diameter=[8, 80]),
                       dict(cutter_width=[2, 3]), dict(table_feed=[0, 20]),
                       dict(overtravel=[-1, 1]), dict(overtravel='estimate')):
            d = case()
            d['operations'][0]['slab'].update(update)
            with self.subTest(update=update):
                self.assertEqual(review(d)['status'], 'hold')
        d = case()
        d['operations'][0]['locate'].remove('rest')
        self.assertEqual(review(d)['status'], 'hold')

    def test_real_width_charge_includes_centering_error_and_direction(self):
        d = case()
        spec = d['operations'][0]['slab']
        spec.update(cutter_width=[81.999, 83])
        self.assertEqual(verify(d)['status'], 'hold')
        spec.update(cutter_width=[82, 83])
        self.assertEqual(verify(d)['slab']['actual']['side_margin'], '0')
        spec.update(feed='-Y')
        self.assertEqual(verify(d)['status'], 'hold')
        spec.update(cutter_width=[125, 125])
        result = verify(d)['slab']['actual']
        self.assertEqual((result['entry_station'], result['exit_station']), (80, 0))
        self.assertEqual((result['length'], result['width']), ('80', '120'))

    def test_area_normals_and_interior_missing_material(self):
        after = block((120, 80, 36))
        for kind in ('area', 'span', 'normal', 'feature'):
            variant = deepcopy(after)
            face = variant['faces'][0]
            if kind == 'area':
                face['code'][1] -= 4
            if kind == 'span':
                face['code'][2][0] += .01
            if kind == 'normal':
                face['props'][2] *= -1
            if kind == 'feature':
                variant['wizards'] = [dict(name='drill')]
            with self.subTest(kind=kind):
                self.assertEqual(stage(case(), 'mill', block(), variant,
                                       same_frame=True)['status'], 'hold')

    def test_every_setup_keeps_the_feed_and_depth_section(self):
        for front, up in permutations(DIRECTIONS, 2):
            if front[1] == up[1]:
                continue
            d = case()
            setup = dict(front=front, up=up)
            d['operations'][0]['setup_view'] = setup
            result = verify(d)
            v = view_plan([120, 80, 36], result['view_from'], setup, result['outgoing'],
                          slab=result['slab'])
            key = result['plate_profile']
            self.assertIn(key, v['centers'])
            self.assertEqual(frames(setup)[key][2][1], 'Y')
            self.assertEqual(v['basis'][key][2], result['end_edges'][0]['neighbor'])
            self.assertNotEqual(key, v['feature_views']['face'])

    def test_reversal_and_all_three_stock_axes(self):
        for i, sign in product(range(3), (1, -1)):
            d = case()
            incoming, outgoing, origin = [40]*3, [40]*3, [0]*3
            outgoing[i] -= 4
            origin[i] = 0 if sign > 0 else 4
            axis, feed, across = ['XYZ'[(i+k) % 3] for k in range(3)]
            d['planes'] = dict(rest=('-' if sign > 0 else '+')+axis,
                               face=('+' if sign > 0 else '-')+axis, stop='-'+feed, jaw='+'+across)
            d['operations'][0]['slab']['feed'] = '+'+feed
            v = stage(d, 'mill', block(incoming), block(outgoing, origin), same_frame=True)
            self.assertEqual(v['status'], 'review_only', v.get('reason'))
            self.assertEqual(v['slab']['actual']['depth'], '4')
            self.assertEqual(v['slab']['actual']['height'], '36')
            self.assertEqual({e['neighbor'] for e in v['edge_plan']}, {'+'+feed, '-'+feed,
                                                                       '+'+across, '-'+across})

    def test_profile_reads_the_correct_model_side_and_support(self):
        d = case()
        del d['operations'][0]['highlight']
        proof = verify(d)
        self.assertNotIn('edge_plan', proof)
        face = proof['plate_references']['work']
        a, b = face['segment']
        shape = [0, 'l', 240, 72, 0, 72, 0, 0, b, a]
        surfaces = block((120, 80, 36))['faces']
        top, bottom, back, front = surfaces[:4]
        self.assertTrue(matches(face, shape, [front, top]))
        self.assertFalse(matches(face, shape, [top, back]))
        self.assertFalse(matches(face, shape, [bottom, front]))
        self.assertFalse(matches(face, shape, [front, dict(top, props=[0, 0, -1])]))

        def project(p):
            return [round(p[0]*2000, 6), round(p[2]*2000, 6)]

        work = projected(face, shape, project, 2)
        self.assertEqual(work, [[0, 72], [240, 72]])
        shape[3] += .002
        with self.assertRaises(ValueError):
            projected(face, shape, project, 2)
        reference = dict(xy_mm=[[0, 0], [240, 0]])
        section = dict(work=dict(xy_mm=work), base=reference)
        seen = on_paper(proof['slab'], 2, section)
        self.assertEqual(seen['height_mm'], 72)
        self.assertEqual(seen['entry_xy_mm'], [0, 72])
        for changed in (dict(work=section['work']),
                        dict(section, base=dict(xy_mm=[[240, 0], [0, 0]])),
                        dict(section, base=dict(xy_mm=[[0, .1], [240, .1]]))):
            with self.assertRaises(ValueError):
                on_paper(proof['slab'], 2, changed)
