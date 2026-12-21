"""Check tool evidence, material side and re-read panel projection measurements."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_edges import matches
from process_panel_view import _measure, _projected
from process_projection import DIRECTIONS
from process_sequence import sequence
from process_stage import stage
from process_views import view_plan
from .test_process_panel import work


def route(form='land'):
    stock = {a: dict(kind='plane') for a in ('base', 'left', 'back')}
    for first, last, length in [('left', 'right', 60), ('back', 'front', 44), ('base', 'top', 12)]:
        stock[last] = dict(kind='plane', size=[length, length], **{'from': first})
    planes = dict(base='-Z', top='+Z', left='-X', right='+X', back='-Y', front='+Y')
    cut = dict(method='mill_'+form, feature='slot', entry='top', depth=[3, 3], min_web=9,
               spans=[{'from': 'right', 'width': [30, 30], 'center_shift': [0, 0]}])
    if form == 'pocket':
        cut['radius'] = [3, 3]
        cut['spans'].append({'from': 'front', 'width': [24, 24], 'margin': [10, 10]})
    op = dict(id='P1', locate=['base', 'left'], clamp=['right'], inspect_from=['top'],
              setup_view=dict(front='-Y', up='+Z'), highlight='red_thick', steps=[cut])
    return dict(units='mm', planes=planes, stock=stock, operations=[op])


def validate(plan, form, **params):
    return stage(plan, 'P1', work(), work(form, **params), same_frame=True)


class Operations(TestCase):
    def test_tool_center_sign_and_kept_material(self):
        for form, spacing in (('land', 36), ('channel', 24), ('pocket', 24)):
            plan = route(form)
            paths = dict(X=[spacing]*2)
            if form == 'pocket':
                paths['Y'] = [18, 18]
            cut = plan['operations'][0]['steps'][0]
            cut['tool'] = dict(diameter=[6, 6], center_spacing=paths)
            ok = validate(plan, form)
            self.assertEqual(ok['status'], 'review_only', ok.get('reason'))
            self.assertEqual(ok['geometry']['actual'][0]['compatible_diameter'], ['6', '6'])
            self.assertEqual(ok['outgoing']['slot']['web'], '9')
            for other in ('land', 'channel', 'pocket'):
                if form != other:
                    self.assertIn('reason', validate(plan, other))
            paths['X'] = [30, 30]
            self.assertIn('刀心间距', validate(plan, form)['reason'])

    def test_one_tool_for_two_directions(self):
        plan = route('pocket')
        cut = plan['operations'][0]['steps'][0]
        cut['spans'] = [{'from': start, 'width': width, 'center_shift': [0, 0]}
                        for start, width in [('right', [29, 30]), ('front', [24, 25])]]
        tool = dict(diameter=[5, 6], center_spacing=dict(X=[24, 24], Y=[19, 19]))
        cut['tool'] = tool
        self.assertIn('同一把刀', validate(plan, 'pocket')['reason'])
        ok = validate(plan, 'pocket', across=25)
        self.assertEqual(ok['geometry']['actual'][0]['compatible_diameter'], ['6', '6'])
        tool['diameter'] = [5, 6.01]
        self.assertIn('内圆角', validate(plan, 'pocket')['reason'])

    def test_actual_stock_limits_and_immutable_references(self):
        plan = route('land')
        op = plan['operations'][0]
        step = op['steps'][0]
        self.assertIn('中心偏移', validate(plan, 'land', offset=-2)['reason'])
        step['spans'][0]['center_shift'] = [2, 2]
        self.assertEqual(validate(plan, 'land', offset=-2)['status'], 'review_only')
        step['min_web'] = 9.001
        self.assertIn('剩余厚度', validate(plan, 'land', offset=-2)['reason'])
        step['min_web'] = 9
        op['locate'].append('top')
        self.assertIn('装夹接触', validate(plan, 'land', offset=-2)['reason'])
        op['locate'].pop()
        step['spans'][0].update(margin=[13, 13])
        self.assertIn('单边定位', validate(plan, 'land', offset=-2)['reason'])

    def test_intermediate_containment_or_repeated_depth(self):
        plan = route('pocket')
        op = plan['operations'][0]
        cut = deepcopy(op['steps'][0])
        cut['depth'] = [2, 2]
        op['steps'].insert(0, cut)
        a, b, c = work(), work('pocket', depth=2), work('pocket')
        self.assertIn('reason', stage(plan, 'P1', a, c, same_frame=True))
        data = sequence(plan, [a, c], same_frame=True, intermediate={'P1': [b]})
        self.assertEqual(data['status'], 'review_only', data.get('reason'))
        self.assertEqual([step['removed']['depth'] for step in data['operations'][0]['actual']],
                         ['2', '1'])
        op['steps'].pop(0)
        second = deepcopy(op)
        plan['operations'].append(second)
        op['steps'] = [cut]
        second['id'] = 'P2'
        self.assertIn('无可见', stage(plan, 'P2', b, c, same_frame=True)['reason'])
        del second['highlight']
        data = stage(plan, 'P2', b, c, same_frame=True)
        self.assertNotIn('edge_plan', data)
        self.assertEqual(len(data['panel_views']['plan']), 12)
        self.assertTrue(all(not x['mark'] for x in data['panel_views']['plan']))
        self.assertIn('reason', stage(plan, 'P2', b, c, same_frame=False))
        self.assertIn('reason', stage(plan, 'P2', b, b, same_frame=True))

    def test_only_new_rim_segments_are_marked(self):
        plan = route('pocket')
        next_op = deepcopy(plan['operations'][0])
        next_op['id'] = 'P2'
        span = next_op['steps'][0]['spans'][0]
        span.update(width=[32, 32], center_shift=[-1, -1])
        plan['operations'].append(next_op)
        ok = stage(plan, 'P2', work('pocket'), work('pocket', width=32, offset=1), same_frame=True)
        self.assertEqual(sorted(t['role'] for t in ok['edge_plan']), ['corner10', 'corner11', 'wallX1'])
        self.assertFalse(ok['end_edges'])


class Projections(TestCase):
    def test_orthogonal_and_reversed_axes(self):
        for form in ('land', 'channel', 'pocket'):
            plan = route(form)
            for front, up in product(DIRECTIONS, repeat=2):
                if front[1] == up[1]:
                    continue
                setup = dict(front=front, up=up)
                plan['operations'][0]['setup_view'] = setup
                proof = validate(plan, form)
                checks = proof['panel_views']
                views = view_plan([60, 44, 12], proof['view_from'], setup, proof['outgoing'])
                self.assertEqual(set(views['basis']), {'F', checks['entry'], checks['profile']})
                self.assertEqual(views['basis'][checks['entry']][2], '+Z')
                self.assertNotEqual(views['basis'][checks['profile']][2][1], 'Z')

    def test_projection_of_bottom_and_top(self):
        for form in ('land', 'channel', 'pocket'):
            proof = validate(route(form), form)
            shape = proof['outgoing']['slot']
            plan = proof['panel_views']
            targets = plan['side']
            xy = {t['role']: [[p[0]*2, p[2]*2] for p in t['segment']] for t in targets}
            if form == 'pocket':
                del xy['floor0']
            measures = _measure(shape, targets, xy, True, 2)
            self.assertEqual(measures['depth'], 3)
            self.assertEqual(measures['web'], 9)
            floor = next(k for k in xy if k.startswith('floor'))
            xy[floor][1][1] += .01
            with self.assertRaises(ValueError):
                _measure(shape, targets, xy, True, 2)
            del xy[floor]
            with self.assertRaises(ValueError):
                _measure(shape, targets, xy, True, 2)

    def test_distinguish_actual_face_pair_and_arc_projection(self):
        proof = validate(route('pocket'), 'pocket')
        targets = proof['panel_views']['plan']
        corner = next(t for t in targets if t['role'] == 'corner00')
        geom = [0, 'c', *corner['center'][:2], 6, 90, 0, *corner['endpoints'], corner['center']]
        faces = work('pocket')['faces']
        # Neither the opposite side nor the bottom can replace a rim face.
        self.assertTrue(matches(corner, geom, [faces[-4], faces[6]]))
        self.assertFalse(matches(corner, geom, [faces[-4], faces[5]]))
        self.assertFalse(matches(corner, geom, [faces[-3], faces[6]]))

        def project(point):
            return [v*1000 for v in point]

        expected = [p[:2] for p in corner['endpoints']]
        self.assertEqual(_projected(corner, geom, project, 1), expected)
        geom[7], geom[8] = geom[8], geom[7]
        self.assertEqual(_projected(corner, geom, project, 1), expected)
        geom[7] = [0, 0, 0]
        with self.assertRaises(ValueError):
            _projected(corner, geom, project, 1)
        coords = {t['role']: [p[:2] for p in (t.get('segment') or t['endpoints'])] for t in targets}
        shape = proof['outgoing']['slot']
        self.assertEqual(_measure(shape, targets, coords, False, 1)['widths'], dict(X=30, Y=24))
        coords['wallY0'][1][1] += .01
        with self.assertRaises(ValueError):
            _measure(shape, targets, coords, False, 1)
