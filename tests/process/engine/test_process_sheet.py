"""Pierced flat stock and one right-angle sheet bend, including paired CAD evidence."""
from copy import deepcopy
from itertools import permutations, product
from math import pi
from unittest import TestCase

from process_projection import frames
from process_route import review
from process_sequence import sequence
from process_sheet_view import measure
from process_stage import stage
from process_views import view_plan


def route():
    plate = dict(kind='sheet', fixed_normal='+Y', return_normal='+X', width_direction='+Z',
                 ends=['A', 'B'], sides=['C', 'D'], skins=['I', 'O'],
                 length=[96, 96], width=[20, 20], thickness=[2, 2])
    refs = dict(locate=['O', 'A', 'C'], clamp=['I'], inspect_from=['A', 'B', 'C', 'D', 'O'])
    steps = [
        dict(method='pierce', feature='a', diameter=[4, 4], entry='I',
             along={'from': 'A', 'size': [12, 12]}, across={'from': 'C', 'size': [7, 7]}),
        dict(method='pierce', feature='b', diameter=[6, 6], entry='I',
             along={'from': 'B', 'size': [10, 10]}, across={'from': 'D', 'size': [9, 9]}),
    ]
    fold = dict(feature='S', method='fold90', fixed_length=[60, 60], return_length=[40, 40],
                inner_radius=[4, 4], min_bend_gap=20,
                development=dict(basis='coupon', bend_allowance=[8, 8]))
    return dict(units='mm', stock={'S': plate}, operations=[
        dict(id='P', steps=steps, **deepcopy(refs)), dict(id='B', steps=[fold], **deepcopy(refs))])

def part(kind, shifted=0, extra=False):
    """Closed-form surfaces in XYZ, with a single area per narrow end here."""
    faces = []

    def face(axis, sign, value, size, area=None):
        dimensions = list(size)
        dimensions.insert(axis, [value, value])
        if area is None:
            area = (size[0][1]-size[0][0])*(size[1][1]-size[1][0])
        vector = [0, 0, 0]
        vector[axis] = sign
        faces.append(dict(code=[4001, area, list(sum(zip(*dimensions), ()))], props=vector, rev=False))

    def cylinder(axis, x, y, r, inside=True):
        normal = [0, 0, 0]
        normal[axis] = 1
        arc = axis == 2
        center = [x, y]
        center.insert(axis, 0)
        size = [[v-r, v if arc else v+r] for v in (x, y)]
        size.insert(axis, [0, 20 if arc else 2])
        volume_side = pi*r*(10 if arc else 4)
        faces.append(dict(code=[4002, volume_side, list(sum(zip(*size), ()))],
                          props=[*center, *normal, r], rev=inside))

    width, t = [0, 20], [0, 2]
    if kind != 'formed':
        span = [-36, 60]
        area = 20*96
        if kind == 'flat':
            cylinder(1, 48+shifted, 7, 2)
            cylinder(1, -26, 11, 3)
            area -= 13*pi
            if extra:
                cylinder(1, 4, 12, 1)
                area -= pi
        for i, sign in enumerate((-1, 1)):
            face(0, sign, span[i], [t, width])
            face(1, sign, t[i], [span, width], area)
            face(2, sign, width[i], [span, t])
    else:
        cylinder(2, 6, 6, 4)
        cylinder(2, 6, 6, 6, False)
        cylinder(1, 48+shifted, 7, 2)
        cylinder(0, 30, 11, 3)
        face(0, 1, 60, [t, width])
        face(1, 1, 40, [t, width])
        for i, sign in enumerate((-1, 1)):
            face(0, sign, t[i], [[6, 40], width], 34*20-9*pi)
            face(1, sign, t[i], [[6, 60], width], 54*20-4*pi)
            face(2, sign, width[i], [[0, 60], [0, 40]], 88*2+5*pi)
    return dict(action='inspect', model_digest={'blank': 'a', 'flat': 'b', 'formed': 'c'}[kind]*64,
                config='nominal', faces=faces[::-1], holes=[], wizards=[], issues=[])


def change_axes(spec, reports, axes, signs):
    def direction(v):
        j = 'XYZ'.index(v[1])
        return ('+' if signs[j]*(1 if v[0] == '+' else -1) == 1 else '-')+'XYZ'[axes[j]]

    sheet = spec['stock']['S']
    for key in ('fixed_normal', 'return_normal', 'width_direction'):
        sheet[key] = direction(sheet[key])
    for scan in reports:
        for f in scan['faces']:
            v, b = f['props'][:], f['code'][2][:]
            for i, (k, sign) in enumerate(zip(axes, signs)):
                a, z = sorted([sign*b[i]+13, sign*b[i+3]+13])
                f['code'][2][k], f['code'][2][k+3] = a, z
                f['props'][k] = sign*v[i]
                if len(v) == 7:
                    f['props'][k] += 13
                    f['props'][k+3] = sign*v[i+3]


class SheetTests(TestCase):
    def test_stage_and_sequence_carry_the_pierced_plate_into_the_bend(self):
        job = route()
        copy = deepcopy(job)
        reports = [part(k) for k in ('blank', 'flat', 'formed')]
        outcome = sequence(job, reports, same_frame=True)
        self.assertEqual(outcome['status'], 'review_only', outcome.get('reason'))
        self.assertEqual(job, copy)
        proof = stage(job, 'B', *reports[1:], same_frame=True)
        actual, = proof['geometry']['actual']
        self.assertEqual(actual['observed_deduction'], '4')
        self.assertEqual(actual['observed_allowance'], '8')
        self.assertEqual(actual['holes']['b']['formed_from_tip'], '10')
        self.assertEqual(actual['holes']['b']['flat_from_fixed'], '86')
        self.assertEqual(proof['outgoing']['b']['bend_gap'], '21')
        self.assertFalse(proof['released'])

    def test_all_axis_permutations_reflections_and_offsets(self):
        for axes in permutations(range(3)):
            for signs in product((-1, 1), repeat=3):
                job = route()
                reports = [part(k) for k in ('blank', 'flat', 'formed')]
                change_axes(job, reports, axes, signs)
                result = sequence(job, reports, same_frame=True)
                self.assertEqual(result['status'], 'review_only', (axes, signs, result.get('reason')))

    def test_all_setup_axes_keep_both_sheet_views_and_entry_direction(self):
        parts = [part(k) for k in ('blank', 'flat', 'formed')]
        for front, up in permutations(['+X', '-X', '+Y', '-Y', '+Z', '-Z'], 2):
            if front[1] == up[1]:
                continue
            job = route()
            for i, op in enumerate(job['operations']):
                setup = op['setup_view'] = dict(front=front, up=up)
                op['highlight'] = 'red_thick'
                if not i and front.startswith('-'):
                    for p in op['steps']:
                        p['entry'] = 'O'
                proof = stage(job, op['id'], *parts[i:i+2], same_frame=True)
                self.assertEqual(proof['status'], 'review_only', proof.get('reason'))
                span = [96, 2, 20] if not i else [60, 40, 20]
                plan = view_plan(span, proof['view_from'], setup, proof['outgoing'])
                self.assertEqual(len(proof['edge_plan']), 2)
                for role, item in proof['sheet_views']['views'].items():
                    self.assertEqual(plan['basis'][role][2], item['normal'])
                    self.assertIn(role, plan['centers'])
                for name, role in plan['feature_views'].items():
                    self.assertEqual(frames(setup)[role][2], proof['view_from'][name])

    def test_allowance_deduction_and_k_are_distinct_inputs(self):
        job = route()
        step = job['operations'][1]['steps'][0]
        for method, value in [('bend_allowance', 8), ('bend_deduction', 4)]:
            step['development'] = {'basis': 'A', method: [value, value]}
            plan = review(job)['operations'][1]['outgoing']['S']['bend']
            self.assertEqual(plan['bend_allowance'], ['8', '8'])
            self.assertEqual(plan['bend_deduction'], ['4', '4'])
            self.assertEqual(plan['first_tangent'], ['54', '54'])
            self.assertEqual(plan['second_tangent'], ['62', '62'])
            self.assertEqual(plan['bend_center'], ['58', '58'])
            self.assertEqual(plan['blank_length_for_return'], ['96', '96'])
        step['development'] = dict(basis='B', k_factor=[.5, .5])
        step['return_length'] = [40, 40.5]
        plan = review(job)['operations'][1]['outgoing']['S']['bend']
        self.assertAlmostEqual(float(plan['bend_allowance'][0]), 5*pi/2)
        self.assertAlmostEqual(float(plan['return_length'][0]), 48-5*pi/2)

    def test_bend_intervals_keep_the_same_thickness_and_radius(self):
        job = route()
        job['stock']['S'].update(length=[95, 97], thickness=[1.5, 2.5])
        step = job['operations'][1]['steps'][0]
        step.update(inner_radius=[3, 5], return_length=[36, 46], min_bend_gap=0,
                    development=dict(basis='B', k_factor=[.2, .8]))
        plan = review(job)['operations'][1]['outgoing']['S']['bend']
        corners = [(r, t, pi/2*(r+k*t)) for r, t, k in product((3, 5), (1.5, 2.5), (.2, .8))]
        for key, values in [('bend_allowance', [v for r, t, v in corners]),
                            ('bend_deduction', [2*(r+t)-v for r, t, v in corners]),
                            ('second_tangent', [60+v-r-t for r, t, v in corners])]:
            self.assertAlmostEqual(float(plan[key][0]), min(values))
            self.assertAlmostEqual(float(plan[key][1]), max(values))
        self.assertEqual(plan['holes']['b']['from_tip'], ['10', '10'])
        self.assertEqual(plan['holes']['a']['from_outer_plane'], ['48', '48'])

    def test_different_reference_ends_and_common_stock_dimension(self):
        job = route()
        hole = job['operations'][0]['steps'][1]
        hole['along'] = {'from': 'A', 'size': [86, 86]}
        hole['across'] = {'from': 'C', 'size': [11, 11]}
        output = sequence(job, [part(k) for k in ('blank', 'flat', 'formed')], same_frame=True)
        self.assertEqual(output['status'], 'review_only')
        left, right = job['operations'][0]['steps']
        job['stock']['S']['length'] = [92, 100]
        for x, item in [(12, left), (18, right)]:
            item['along'] = {'from': 'B', 'size': [x, x]}
        job['operations'].pop()
        self.assertEqual(review(job)['status'], 'review_only')
        right['across'] = left['across']
        right['along']['size'] = [17, 17]
        self.assertIn('相切', review(job)['reason'])

    def test_wrong_controls_and_clearances_stop_at_the_responsible_operation(self):
        for edits in [dict(min_bend_gap=21.001), dict(return_length=[41, 42]),
                      dict(inner_radius=[9, 9]), dict(fixed_length=[6, 6]),
                      dict(method='fold'), dict(feature='bad'),
                      dict(development=dict(k_factor=[1, 1])),
                      dict(development=dict(basis='A', k_factor=[0, 1.1])),
                      dict(development=dict(basis='A', k_factor=[.4, .4], bend_allowance=[8, 8]))]:
            job = route()
            job['operations'][1]['steps'][0].update(edits)
            result = review(job)
            self.assertEqual(result['failed'], 'B', edits)
            self.assertEqual(result['operations'][0]['outgoing']['S']['state'], 'flat')
        for x in (52, 53, 55, 60, 62, 64):
            job = route()
            job['operations'][0]['steps'][0]['along']['size'] = [x, x]
            self.assertIn('折弯区', review(job)['reason'])
        for edits in [dict(feature='a'), dict(entry='O'), dict(method='blank'),
                      dict(across={'from': 'A', 'size': [4, 6]}), dict(diameter=[18, 20])]:
            job = route()
            job['operations'][0]['steps'][1].update(edits)
            self.assertEqual(review(job)['failed'], 'P')

    def test_line_shift_invisible_in_the_solid_is_still_detected(self):
        flat, folded = part('flat'), part('formed')
        fold = dict(state='formed', radius_mm=4, thickness_mm=2, angle_deg=90,
                    inherited=True, method='bend_allowance', value=8, lines=[])
        line = [[2, 0, 0], [2, 0, 20]]
        folded['sheet_native'] = fold
        flat['sheet_native'] = dict(fold, state='flat', lines=[line], inherited=False,
                                     method='bend_deduction', value=4)
        ok = stage(route(), 'B', flat, folded, same_frame=True)
        self.assertEqual(ok['status'], 'review_only')
        self.assertTrue(ok['geometry']['actual'][0]['native_line_checked'])
        for bad in (dict(lines=[[[3, 0, 0], [3, 0, 20]]]), dict(lines=[line, line]),
                    dict(lines=[[[2, 0, 0], [1, 0, 20]]]), dict(lines=[[[2, 0, 0], [2, 0, 19]]]),
                    dict(lines=[[[2, 1, 0], [2, 1, 20]]]), dict(angle_deg=89),
                    dict(method='k_factor', value=.5), dict(radius_mm=3.99),
                    dict(state='unverified'), dict(method='table'), dict(state='formed')):
            changed = dict(flat, sheet_native=dict(flat['sheet_native'], **bad))
            with self.subTest(bad=bad):
                self.assertEqual(stage(route(), 'B', changed, folded, same_frame=True)['status'], 'hold')
        del flat['sheet_native']
        fallback = stage(route(), 'B', flat, folded, same_frame=True)
        self.assertFalse(fallback['geometry']['actual'][0]['native_line_checked'])

    def test_shift_is_refused_even_inside_a_wide_position_tolerance(self):
        job = route()
        job['operations'][0]['steps'][0]['along']['size'] = [11, 13]
        check = stage(job, 'B', part('flat'), part('formed', .2), same_frame=True)
        self.assertIn('相对自由端', check['reason'])
        self.assertIn('额外', stage(job, 'P', part('blank'), part('flat', extra=True),
                                 same_frame=True)['reason'])
        self.assertIn('孔数少', stage(job, 'P', part('blank'), part('blank'), same_frame=True)['reason'])

    def test_corrupt_arc_plate_hole_or_unmatched_process_fails(self):
        bad = part('formed')
        arc = next(f for f in bad['faces'] if f['code'][0] == 4002 and f['props'][-1] == 6)
        for field, value in [('rev', True), ('code', [4002, 1, arc['code'][2]]),
                             ('props', [6.4, 6, 0, 0, 0, 1, 6])]:
            old, arc[field] = arc[field], value
            self.assertEqual(stage(route(), 'B', part('flat'), bad, same_frame=True)['status'], 'hold')
            arc[field] = old
        for key, value in [('issues', ['unresolved']), ('wizards', [{}]), ('holes', [{}])]:
            self.assertEqual(stage(route(), 'B', part('flat'), dict(bad, **{key: value}),
                                   same_frame=True)['status'], 'hold')
        check = stage(route(), 'B', part('flat'), bad, same_frame=False)
        self.assertEqual(check['status'], 'hold')

    def test_projected_edges_hold_both_legs_at_scale(self):
        reports = [part(k) for k in ('blank', 'flat', 'formed')]
        for i, name in enumerate(('P', 'B')):
            proof = stage(route(), name, *reports[i:i+2], same_frame=True)
            plan = proof['sheet_views']
            measured = proof['outgoing']
            for item in plan['views'].values():
                scale, axis = 2.5, 'XYZ'.index(item['axis'])
                u, v = (j for j in range(3) if j != axis)

                def project(pt):
                    return [55+scale*pt[v], 39-scale*pt[u]]

                seen = {}
                for t in item['targets']:
                    if 'segment' in t:
                        points = t['segment']
                    else:
                        center = t['center']
                        rim = center[:]
                        rim[u] += t['diameter']/2
                        points = [center]+(t['endpoints'] or [rim])
                    seen[t['role']] = list(map(project, points))
                checked = measure(plan, item, measured, seen, scale)
                if item['kind'] == 'face':
                    self.assertTrue(checked['holes'])
                    for key, value in checked['holes'].items():
                        self.assertEqual(value['from_tip'], float(measured[key]['from_tip']))
                        self.assertEqual(value['from_side'], float(measured[key]['from_side']))
                    tamper = 'rim.'+next(iter(checked['holes']))
                else:
                    self.assertEqual(checked['thickness'], 2)
                    tamper = 'outer' if i else plan['fixed']+'.inner'
                seen[tamper][0][0] += .3
                seen[tamper][0][1] -= .4
                with self.assertRaises(ValueError):
                    measure(plan, item, measured, seen, scale)
                del seen[tamper]
                with self.assertRaisesRegex(ValueError, '实边'):
                    measure(plan, item, measured, seen, scale)

    def test_active_definition_wins_over_residual_values(self):
        from types import SimpleNamespace as Stub
        from process_sheet_native import _read_native
        unused = Stub(KFactor=.5, Type=2)
        local = Stub(KFactor=.5, BendAllowance=.008, BendDeduction=.004, Type=4)
        default = Stub(GetCustomBendAllowance=unused, BendRadius=.004, Thickness=.002)
        bend = Stub(GetCustomBendAllowance=local, BendRadius=.0035, UseDefaultBendAllowance=False,
                    BendAngle=-pi/2, UseDefaultBendRadius=False)
        child = Stub(GetTypeName2='SketchBend', GetDefinition=bend, GetNextSubFeature=None)
        features = [Stub(GetTypeName2='SheetMetal', GetDefinition=default),
                    Stub(GetTypeName2='SMBaseFlange', GetFirstSubFeature=child),
                    Stub(GetTypeName2='FlatPattern', IsSuppressed=True)]

        def inspect():
            return _read_native(features, lambda data: data)

        self.assertEqual(inspect(), dict(state='formed', lines=[], inherited=False, angle_deg=90,
                                         radius_mm=3.5, thickness_mm=2, method='bend_deduction', value=4))
        local.Type = 3
        self.assertEqual((inspect()['method'], inspect()['value']), ('bend_allowance', 8))
        local.Type = 1
        with self.assertRaises(ValueError):
            inspect()
        bend.UseDefaultBendAllowance = True
        self.assertEqual((inspect()['method'], inspect()['value']), ('k_factor', .5))
        self.assertEqual(inspect()['radius_mm'], 3.5)
        bend.UseDefaultBendRadius = True
        self.assertEqual(inspect()['radius_mm'], 4)

    def test_reverse_sketch_transform_has_translation_rotation_and_scale(self):
        from types import SimpleNamespace as Stub
        from process_sheet_native import line_in_model
        mat = [0, 1, 0, -1, 0, 0, 0, 0, 1, .01, .02, .03, 2]
        sketch = Stub(ModelToSketchTransform=Stub(ArrayData=mat))
        segment = Stub(IsBendLine=True, GetType=0, GetSketch=sketch,
                       GetStartPoint2=Stub(X=.01, Y=.024, Z=.07),
                       GetEndPoint2=Stub(X=.01, Y=.024, Z=.03))
        self.assertEqual(line_in_model(segment, lambda x: x), [[2, 0, 0], [2, 0, 20]])
        for changes in [dict(IsBendLine=False), dict(GetType=1), dict(GetEndPoint2=segment.GetStartPoint2)]:
            bad = Stub(**dict(vars(segment), **changes))
            with self.assertRaises(ValueError):
                line_in_model(bad, lambda x: x)
        mat[-1] = 0
        with self.assertRaises(ValueError):
            line_in_model(segment, lambda x: x)
