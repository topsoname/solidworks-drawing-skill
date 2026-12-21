"""Stepped bars keep their physical stations across re-datuming and partial cuts."""
from copy import deepcopy
from itertools import product
from math import pi
from unittest import TestCase

from process_chain import bounds, number
from process_compare import compare
from process_route import review
from process_stage import stage
from process_turning_view import join_rims, lengths, profile_view
from process_views import view_plan
from .test_process_compare import bore, plane, report


def profile():
    stock = dict(s=dict(kind='bar', axis='Z', xy=[0, 0], ends=['A', 'E'],
                        length=[69.88, 70.12], diameter=[21.98, 22.02]))

    def op(k, steps, distances):
        return dict(id=k, locate=['A'], clamp=['s'], inspect_from=['E'], steps=steps,
                    distances=distances, setup_view=dict(front='-Y', up='-X'),
                    shaft_view='E', highlight='red_thick')

    first = op('T', [
        dict(method='turn_step', feature='j2', source='s', shoulder='D', end='E',
             size=[13.97, 14.03], diameter=[11.98, 12.02], max_offset=.01, **{'from': 'E'}),
        dict(method='turn_step', feature='j1', source='s', shoulder='C', end='D',
             size=[32.95, 33.05], diameter=[15.97, 16.03], max_offset=0, **{'from': 'E'})],
        [{'from': 'C', 'to': 'D', 'target': [18.92, 19.08]}, {'from': 'A', 'to': 'C'}])
    second = op('G', [
        dict(method='grind_od', feature='j1', diameter=[15.79, 15.81],
             max_offset=0, allowance=[.08, .12]),
        dict(method='grind_face', feature='C', size=[36.73, 36.77], **{'from': 'A'})],
        [{'from': 'D', 'to': 'C'}])
    last = op('L', [dict(method='grind_face', feature='E', size=[69.49, 69.51],
                         **{'from': 'A'})],
              [{'from': 'C', 'to': 'E'}, {'from': 'D', 'to': 'E'}])
    return dict(units='mm', stock=stock, operations=[first, second, last])


def bar(pos=(0, 37, 56, 70), diam=(22, 16, 12)):
    radii = [d/2 for d in diam]
    walls = [dict(bore(r, start=a, end=b), rev=False)
             for r, a, b in zip(radii, pos, pos[1:])]
    faces = []
    for left, right, z in zip([0]+radii, radii+[0], pos):
        r = max(left, right)
        faces.append(plane([0, 0, 1 if left > right else -1], [-r, -r, z, r, r, z],
                           pi*abs(right**2-left**2)))
    result = report(*walls, *faces)
    result['faces'] = result['faces'][2:][::-1]
    return result


def blank():
    return bar((0, 70), (22,))


def finish():
    return bar((0, 36.75, 56, 70), (22, 15.8, 12))


class TurningTests(TestCase):
    def test_cancel_common_end_and_preserve_independent_references(self):
        d = profile()
        frozen = deepcopy(d)
        a, b, c = review(d)['operations']
        self.assertEqual(d, frozen)
        self.assertEqual(a['distances'][0]['terms'], {'1.1': -1, '1.2': 1})
        self.assertEqual(a['distances'][0]['size'], ['18.92', '19.08'])
        self.assertEqual(a['distances'][1]['size'], ['36.83', '37.17'])
        self.assertEqual(b['changes'][1]['stock'], ['0.06', '0.44'])
        self.assertEqual(b['changes'][0]['radial_stock'], ['0.08', '0.12'])
        self.assertEqual(c['distances'][0]['size'], ['32.72', '32.78'])
        self.assertEqual(c['distances'][1]['size'], ['13.34', '13.66'])
        self.assertEqual(c['distances'][0]['terms'], {'3.1': 1, '2.2': -1})
        self.assertEqual(c['distances'][1]['terms'], {'3.1': 1, 'stock': -1, '1.1': 1})
        self.assertEqual(a['outgoing']['j1']['diameter'], ['15.97', '16.03'])

    def test_limits_against_every_corner_without_symbolic_cancellation(self):
        p = review(profile())
        a, b, c = p['operations']
        samples = []
        for total, ed, ec, ac, ae in product(
                bounds([69.88, 70.12]), bounds([13.97, 14.03]), bounds([32.95, 33.05]),
                bounds([36.73, 36.77]), bounds([69.49, 69.51])):
            d0, c0 = total-ed, total-ec
            samples.append((d0-c0, c0-ac, d0-ac, ae-ac, ae-d0, total-ae))
        result = [a['distances'][0]['size'], b['changes'][1]['stock'],
                  b['distances'][0]['size'], c['distances'][0]['size'],
                  c['distances'][1]['size'], c['changes'][0]['stock']]
        for values, target in zip(zip(*samples), result):
            self.assertEqual((min(values), max(values)), bounds(target))

    def test_no_implicit_growth_or_disappearing_shoulder(self):
        for k, i, override in [
                (0, 0, dict(end='D')), (0, 1, dict(end='E')),
                (0, 0, dict(size=[69.9, 70.0])), (0, 1, dict(size=[10, 11])),
                (0, 1, dict(diameter=[11, 11.99])), (0, 1, dict(shoulder='A')),
                (1, 1, dict(size=[36.7, 36.85])), (1, 1, dict(allowance=[.061, .44])),
                (1, 0, dict(diameter=[11, 11.01], allowance=[0, 4])),
                (1, 0, dict(max_offset=.01)), (2, 0, dict(size=[55, 55.1]))]:
            d = profile()
            d['operations'][k]['steps'][i].update(override)
            p = review(d)
            self.assertEqual(p['status'], 'hold', override)
            self.assertEqual(len(p['operations']), k)
        d = profile()
        d['operations'][0]['distances'][0]['target'][0] = 18.921
        self.assertIn('超限', review(d)['reason'])

    def test_low_end_turn_and_reverse_face_normal(self):
        d = profile()
        d['operations'] = d['operations'][:1]
        op = d['operations'][0]
        op.update(locate=['E'], inspect_from=['A'], shaft_view='A', distances=[])
        op['steps'] = [op['steps'][0]]
        step = op['steps'][0]
        step.update(end='A')
        step['from'] = 'A'
        r = stage(d, 'T', blank(), bar((0, 14, 70), (12, 22)), same_frame=True)
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        self.assertEqual(r['outgoing']['D']['normal'], '-Z')
        self.assertEqual(r['view_from'], {'D': '-Z', 'j2': '-Z'})
        op['shaft_view'] = 'E'
        self.assertEqual(stage(d, 'T', blank(), bar((0, 14, 70), (12, 22)),
                               same_frame=True)['status'], 'hold')

    def test_stage_measurements_and_contours(self):
        d = profile()
        for key, prev, current, count in (
                ('T', blank(), bar(), 3), ('G', bar(), finish(), 2),
                ('L', finish(), bar((0, 36.75, 56, 69.5), (22, 15.8, 12)), 1)):
            r = stage(d, key, prev, current, same_frame=True)
            self.assertEqual(r['status'], 'review_only', r.get('reason'))
            self.assertEqual(len(r['edge_plan']), count)
            self.assertEqual(len(r['profile_edges']), 6)
            self.assertEqual(len(r['outline_plan']), count-1)
            self.assertEqual({n for item in r['edge_plan'] for n in item['controls']},
                             set(r['control']))
            self.assertFalse(r['released'])
            self.assertEqual(compare(prev, current, same_frame=True)['status'], 'hold')
            plan = view_plan([22, 22, 70], r['view_from'], r['fixture']['setup_view'], r['outgoing'])
            self.assertEqual(set(plan['centers']), {'F', 'R'})
            self.assertEqual(profile_view(r, plan['basis']), 'F')
            self.assertEqual(set(plan['feature_views'].values()), {'R'})
        self.assertEqual(r['geometry']['actual'][0]['stock'], '0.5')

    def test_step_change_at_wrong_station_even_if_total_lengths_pass(self):
        d = profile()
        # The left and middle lengths can each pass while the E-to-C distance fails.
        out = bar((0, 37.06, 56.01, 70))
        r = stage(d, 'T', blank(), out, same_frame=True)
        self.assertEqual(r['status'], 'hold')
        self.assertIn('本序轴向尺寸', r['reason'])

    def test_unknown_or_incomplete_boundaries(self):
        variants = []
        for index, key, value in ((1, 'props', [0, 0, -1]), (-1, 'rev', True)):
            row = bar()
            row['faces'][index][key] = value
            variants.append(row)
        row = bar()
        row['faces'][1]['code'][1] -= .5
        variants.append(row)
        row = bar()
        row['faces'][-2]['code'][2][2] += .02
        variants.append(row)
        variants.extend([bar((0, 56, 70), (22, 12)), dict(bar(), holes=[{}]),
                         dict(bar(), issues=['missing']), dict(bar(), faces=bar()['faces']*2)])
        for item in variants:
            with self.subTest(item=item):
                self.assertEqual(stage(profile(), 'T', blank(), item,
                                       same_frame=True)['status'], 'hold')

    def test_no_extra_cuts_even_if_within_each_drawing_tolerance(self):
        for pos, diam in (((0, 36.75, 56, 70), (22, 15.8, 11.999)),
                          ((0, 36.75, 56.01, 70), (22, 15.8, 12))):
            r = stage(profile(), 'G', bar(), bar(pos, diam), same_frame=True)
            self.assertEqual(r['status'], 'hold')
            self.assertIn('非本序', r['reason'])

    def test_cut_at_reference_requires_a_separate_state(self):
        d = profile()
        d['operations'][0]['steps'].append(
            dict(method='face', feature='E', size=[69.5, 69.6], **{'from': 'A'}))
        self.assertIn('本序轴向起点', review(d)['reason'])
        d = profile()
        d['operations'][1]['steps'][1]['from'] = 'C'
        self.assertIn('起算面', review(d)['reason'])

    def test_invalid_end_fixture_or_ambiguous_emphasis(self):
        for update in (dict(shaft_view='D'), dict(shaft_view='s'), dict(highlight='green'),
                       dict(inspect_from=['none']), dict(setup_view=dict(front='+Z', up='-Z')),
                       dict(clamp=['j1']), dict(locate=[])):
            d = profile()
            d['operations'][0].update(update)
            self.assertEqual(review(d)['status'], 'hold')
        d = profile()
        d['operations'][1]['clamp'] = ['j1']
        self.assertIn('夹', review(d)['reason'])
        d = profile()
        del d['operations'][0]['highlight']
        r = stage(d, 'T', blank(), bar(), same_frame=True)
        self.assertNotIn('edge_plan', r)
        self.assertNotIn('outline_plan', r)
        self.assertEqual(len(r['profile_edges']), 6)

    def test_paper_lengths_and_occluded_rims(self):
        proof = stage(profile(), 'T', blank(), bar(), same_frame=True)
        edges = proof['profile_edges']
        matrix = [0.]*12+[2]
        model = {(r['entry'], r['journal']): dict(xy_mm=[2*r['center'][2]+200, 138])
                 for r in edges}
        shown = {key: item for key, item in model.items() if key[0] == '+Z' or key[1] == 's'}
        joined = join_rims(edges, model, shown, 2)
        data = lengths(proof, 'F', matrix, joined)
        self.assertEqual(sorted(r['paper_mm'] for r in data), [28, 38, 74])
        self.assertEqual(joined['-Z', 'j1']['covered_by'], 's')
        for key in (('+Z', 's'), ('-Z', 's'), ('+Z', 'j2')):
            with self.assertRaises(ValueError):
                join_rims(edges, model, {k: v for k, v in shown.items() if k != key}, 2)
        with self.assertRaises(ValueError):
            join_rims(edges, {k: v for k, v in model.items() if k != ('-Z', 'j1')}, shown, 2)
        changed = deepcopy(joined)
        changed['-Z', 'j1']['xy_mm'][0] += .05
        with self.assertRaises(ValueError):
            lengths(proof, 'F', matrix, changed)
        changed = deepcopy(proof)
        changed['geometry']['actual'][1]['size'] = '33.5'
        with self.assertRaises(ValueError):
            lengths(changed, 'F', matrix, joined)

    def test_terminal_faces_only_in_profile(self):
        d = profile()
        ground = stage(d, 'G', bar(), finish(), same_frame=True)
        self.assertFalse(ground['end_edges'])
        end = stage(d, 'L', finish(), bar((0, 36.75, 56, 69.5), (22, 15.8, 12)), same_frame=True)
        item, = end['end_edges']
        self.assertEqual((item['feature'], item['journal'], item['entry']), ('E', 'j2', '+Z'))
        self.assertTrue(item['in_profile'])
        self.assertEqual(item['center'], [0., 0., 69.5])
        self.assertEqual(item['diameter'], 12)


class OutlineTests(TestCase):
    def setUp(self):
        self.matrix = [0, -1, 0, 0, 0, -1, 1, 0, 0, .5, .38, 0, 2]
        self.wall = dict(bore(6, start=56, end=70), rev=False)
        self.plan = [dict(feature='j2', center=[0., 0.], axis='Z', diameter=12., span=[56., 70.])]

    def test_geometry_and_direction_not_entity_order(self):
        from process_outline import expected, match
        t, = self.plan
        for sign in (-1, 1):
            points = [[sign*6, 0, z] for z in (56, 70)]
            self.assertEqual(expected(t, self.matrix, sign), points)
            self.assertEqual(match(self.plan, self.matrix, self.wall, points[::-1]), [('j2', sign)])
            self.assertFalse(match(self.plan, self.matrix, dict(self.wall, rev=True), points))
            self.assertFalse(match(self.plan, self.matrix, dict(bore(6, start=55, end=70),
                                                               rev=False), points))
            points[0][2] -= .001
            self.assertFalse(match(self.plan, self.matrix, self.wall, points))
        with self.assertRaises(ValueError):
            expected(t, [1, 0, 0, 0, 1, 0, 0, 0, 1], 1)
        for axis, center, coords in (('X', [2, 7], [[56, 2, 13], [70, 2, 13]]),
                                     ('Z', [2, 7], [[8, 7, 56], [8, 7, 70]])):
            self.assertEqual(expected(dict(t, axis=axis, center=center), self.matrix, 1), coords)

    def test_paper_spacing_center_and_view(self):
        from process_outline import verify
        centers = [dict(journal='j2', view='F', start=dict(xy_mm=[100, 20]), stop=dict(xy_mm=[128, 20]))]
        lines = {('j2', s): dict(view='F', face='a', xy_mm=[[x, 20+s*12] for x in (100, 128)])
                 for s in (-1, 1)}
        self.assertEqual(len(verify(self.plan, lines, centers, 2)), 2)
        for update in (dict(view='L'), dict(face='b'), dict(xy_mm=[[100, 32], [128, 33]])):
            wrong = deepcopy(lines)
            wrong['j2', 1].update(update)
            with self.assertRaises(ValueError):
                verify(self.plan, wrong, centers, 2)
        with self.assertRaises(ValueError):
            verify(self.plan, lines, centers, 1)
        with self.assertRaises(ValueError):
            verify(self.plan, {}, centers, 2)
        centers[0]['stop']['xy_mm'][0] -= .1
        with self.assertRaises(ValueError):
            verify(self.plan, lines, centers, 2)

    def test_rewrapped_selection_must_still_refer_to_intended_face_endpoints_and_view(self):
        from types import SimpleNamespace as NS
        from process_outline import apply, resolve
        surface = self.wall
        api = NS(call=lambda f: f())
        part = NS(faces=[surface, deepcopy(surface)], matchf=lambda f: f)
        view = NS(GetName2='side', GetVisibleComponents=lambda: [object()],
                  ModelToViewTransform=NS(ArrayData=self.matrix))
        dirty = []
        changes = []

        def edge(sign, index=0, z=70, owner=view):
            return NS(GetView=lambda: owner, GetFace=lambda: index,
                      GetStartPoint=lambda: NS(ArrayData=[sign*.006, 0, .056]),
                      GetEndPoint=lambda: NS(ArrayData=[sign*.006, 0, z/1000]),
                      Select2=lambda append, data: dirty.append(sign) is None and data.View is view)

        view.GetVisibleEntities2 = lambda obj, kind: [edge(-1), edge(1)] if kind == 4 else []
        found = resolve(api, view, part, self.plan)
        # The sleeve path must never switch to a visible-only enumeration.
        view.GetVisibleComponents = lambda: self.fail('would suppress the bore generators')
        displayed = [edge(-1), None, NS(), edge(1)]
        self.assertEqual(set(resolve(api, view, part, self.plan, displayed)), set(found))
        with self.assertRaises(ValueError):
            resolve(api, view, part, self.plan, displayed[:-1])
        view.GetVisibleComponents = lambda: [object()]
        manager = NS(CreateSelectData=NS(), GetSelectedObjectCount2=lambda _: 1,
                     GetSelectedObjectType3=lambda i, mark: 46,
                     GetSelectedObjectsDrawingView2=lambda i, mark: view,
                     GetSelectedObject6=lambda i, mark: edge(dirty[-1]))
        doc = NS(SelectionManager=manager, ClearSelection2=lambda _: dirty.clear(),
                 SetLineWidth=changes.append, SetLineColor=changes.append)
        apply(api, doc, view, part, self.plan, found)
        self.assertEqual(changes, [255, 3, 255, 3])
        self.assertFalse(dirty)
        for unexpected in (edge(1), edge(-1, z=69), edge(-1, index=1), edge(-1, index=-1),
                           edge(-1, owner=NS(GetName2='other'))):
            changes.clear()
            manager.GetSelectedObject6 = lambda i, mark: unexpected
            with self.assertRaises(ValueError):
                apply(api, doc, view, part, self.plan, found)
            self.assertFalse(changes)
            self.assertFalse(dirty)
        for items in ([edge(1)], [edge(1), edge(1), edge(-1)]):
            view.GetVisibleEntities2 = lambda obj, kind: items
            with self.assertRaises(ValueError):
                resolve(api, view, part, self.plan)
