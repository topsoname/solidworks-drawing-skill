"""Two signed control links per annular groove, with no material reclaimed from either land."""
from copy import deepcopy
from unittest import TestCase

from process_axial import readback
from process_route import review
from process_sequence import sequence
from process_stage import stage
from .test_process_axial import screen
from .test_process_turning import bar


def ring(feature, source, retain, land, near, far, ref, size, width, diameter):
    return dict(method='turn_groove', feature=feature, source=source, retain=retain,
                land=land, near=near, far=far, size=size, width=width,
                diameter=diameter, max_offset=0, **{'from': ref})


def route():
    stock = dict(body=dict(kind='bar', axis='Z', xy=[0, 0], ends=['L', 'R'],
                           length=[42.48, 42.52], diameter=[26.967, 27]))
    turn = dict(method='turn_step', feature='neck', source='body', shoulder='S', end='R',
                size=[22.98, 23.02], diameter=[19.967, 20], max_offset=0, **{'from': 'R'})
    slot1 = ring('g1', 'neck', 'S', 'tip', 'A', 'B', 'R', [5.98, 6.02],
                 [3.95, 4.05], [15.95, 16.05])
    slot2 = ring('g2', 'neck', 'S', 'mid', 'C', 'D', 'B', [4.98, 5.02],
                 [3.95, 4.05], [15.95, 16.05])
    wide = ring('g3', 'body', 'L', 'rim', 'E', 'F', 'S', [4.98, 5.02],
                [7.95, 8.05], [17.9, 18])
    ops = []
    for key, step in zip(('T', 'G1', 'G2', 'W'), (turn, slot1, slot2, wide)):
        ops.append(dict(id=key, locate=['L'], clamp=['body'], inspect_from=['R'], steps=[step],
                        setup_view=dict(front='-Y', up='-X'), shaft_view='R',
                        grip=dict(feature='body', offset=[.25, .3], width=[5.5, 5.6],
                                  keepout=[.25, .25], **{'from': 'L'})))
    ops[2]['distances'] = [{'from': 'D', 'to': 'S'}, {'from': 'R', 'to': 'D'}]
    ops[3]['distances'] = [{'from': 'L', 'to': 'F'}]
    ops.append(dict(id='P', locate=['R'], clamp=['tip'], inspect_from=['R'],
                    steps=[dict(method='face', feature='L', size=[41.98, 42.02], **{'from': 'R'})],
                    setup_view=dict(front='+Y', up='-X'), shaft_view='L',
                    distances=[{'from': 'L', 'to': 'F'}, {'from': 'F', 'to': 'D'}]))
    return dict(units='mm', stock=stock, operations=ops)


def combined():
    data = route()
    t, g1, g2, w, finish = data['operations']
    g1.update(id='slots', steps=g1['steps']+g2['steps']+w['steps'],
              distances=g2['distances']+w['distances'])
    data['operations'] = [t, g1, finish]
    return data


def models():
    return [bar((0, 42.5), [27]), bar((0, 19.5, 42.5), [27, 20]),
            bar((0, 19.5, 32.5, 36.5, 42.5), [27, 20, 16, 20]),
            bar((0, 19.5, 23.5, 27.5, 32.5, 36.5, 42.5), [27, 20, 16, 20, 16, 20]),
            *[bar((l, 6.5, 14.5, 19.5, 23.5, 27.5, 32.5, 36.5, 42.5),
                  [27, 18, 27, 20, 16, 20, 16, 20]) for l in (0, .5)]]


class Grooves(TestCase):
    def test_separate_operations_and_combined_setup_produce_the_same_shape(self):
        data = route()
        original = deepcopy(data)
        scans = models()
        separate = sequence(data, scans, same_frame=True)
        self.assertEqual(data, original)
        one = sequence(combined(), [scans[k] for k in (0, 1, 4, 5)], same_frame=True)
        for result in (separate, one):
            self.assertEqual(result['status'], 'review_only', result.get('reason'))
            self.assertFalse(result['released'])
            close = result['operations'][-1]['axial_history']
            self.assertEqual([d['size'] for d in close['distances']], ['6', '17'])
        self.assertEqual(separate['states'][-1]['features'], one['states'][-1]['features'])
        slot = one['operations'][1]
        self.assertEqual(set(slot['control']), {'g1', 'g2', 'g3', *'ABCDEF'})
        self.assertEqual([v['width'] for v in slot['actual']], ['4', '4', '8'])
        self.assertEqual([v['radial_stock'] for v in slot['actual']], ['2', '2', '4.5'])
        self.assertEqual(slot['grip']['minimum_remaining'], '0.35')
        self.assertEqual(slot['grip']['guaranteed'], '0.24')
        links = slot['axial_history']['links']
        self.assertEqual(len(links), 6)
        self.assertEqual(links['2.2']['origin'], 'B')
        self.assertEqual(links['2.2']['origin_state'], 2)
        self.assertEqual(links['2.1.width']['basis'], 'groove_width')

    def test_group_shift_diagnosed_even_when_both_widths_and_gap_are_exact(self):
        old = models()[1]
        data = combined()
        for shift in [-.03, .03]:
            zs = [x+shift for x in (23.5, 27.5, 32.5, 36.5)]
            after = bar((0, 6.5, 14.5, 19.5, *zs, 42.5), [27, 18, 27, 20, 16, 20, 16, 20])
            proof = stage(data, 'slots', old, after, same_frame=True)
            self.assertEqual(proof['status'], 'hold')
            self.assertIn('R 到 A', proof['reason'])

    def test_isolated_width_gap_and_retained_diameter_errors(self):
        before = models()[2]
        for pos, diam, detail in [
                ((23.44, 27.5), [20, 16, 20], '槽宽 C 到 D'),
                ((23.47, 27.47), [20, 16, 20], '槽定位 B 到 C'),
                ((23.5, 27.5), [20, 16, 19.99], 'mid'),
                ((23.5, 27.5), [19.99, 16, 20], 'neck'),
                ((23.5, 27.5), [20, 16.051, 20], 'g2')]:
            after = bar((0, 19.5, *pos, 32.5, 36.5, 42.5), [27, *diam, 16, 20])
            result = stage(route(), 'G2', before, after, same_frame=True)
            self.assertEqual(result['status'], 'hold')
            self.assertIn(detail, result['reason'])

    def test_anchored_prior_groove_cannot_move_between_operations(self):
        after = bar((0, 19.5, 23.51, 27.51, 32.51, 36.51, 42.5), [27, 20, 16, 20, 16, 20])
        result = stage(route(), 'G2', models()[2], after, same_frame=True)
        self.assertEqual(result['status'], 'hold')
        self.assertIn('非本序加工', result['reason'])

    def test_two_ends_two_directions_and_external_datum(self):
        before, after = models()[1:3]
        for retain, start, ref, other, distance in (
                ('R', 'A', 'R', 'B', 6), ('S', 'B', 'S', 'A', 13), ('R', 'B', 'L', 'A', 32.5)):
            data = route()
            data['operations'][1]['steps'][0].update(
                retain=retain, near=start, far=other, size=[distance, distance], **{'from': ref})
            proof = stage(data, 'G1', before, after, same_frame=True)
            self.assertEqual(proof['status'], 'review_only', proof.get('reason'))
            self.assertEqual(proof['outgoing']['neck']['span'],
                             [36.5, 42.5] if retain == 'R' else [19.5, 32.5])
            for front in ('+Y', '-Y'):
                for up in ('+X', '-X', '+Z', '-Z'):
                    matrix, journals = screen(proof, front, up)
                    paths = readback(proof, 'F', matrix, journals)['axial_paths']
                    self.assertEqual([(p['origin'], p['to']) for p in paths], [(ref, start), (start, other)])
                    self.assertEqual(abs(paths[1]['paper_delta_mm']), 8.)
                    self.assertGreater(paths[1]['paper_delta_mm']*paths[0]['paper_delta_mm'], 0.)
                    journals[-1]['start']['xy_mm'][0] += .1
                    with self.assertRaises(ValueError):
                        readback(proof, 'F', matrix, journals)

    def test_missing_datum_does_not_imply_centered_or_repeat(self):
        for field in ('from', 'near', 'far', 'width', 'size', 'land', 'source', 'retain'):
            data = route()
            del data['operations'][1]['steps'][0][field]
            check = review(data)
            self.assertEqual(check['failed'], 'G1')
            self.assertIn(field, check['reason'])

    def test_impossible_profiles_and_aliases_rejected(self):
        for patch in ({'size': [19, 19]}, {'size': [0, 1]}, {'width': [0, 4]}, {'diameter': [19, 20]},
                      {'land': 'g1'}, {'near': 'S'}, {'far': 'tip'}, {'retain': 'L'}, {'from': 'B'},
                      {'source': 'unknown'}, {'max_offset': 1.96}, {'allowance': [1.96, 2.1]}):
            data = route()
            data['operations'][1]['steps'][0].update(patch)
            with self.subTest(patch=patch):
                self.assertEqual(review(data)['failed'], 'G1')

    def test_grip_is_measured_to_the_retained_flank_and_includes_width_error(self):
        data = route()
        wide = data['operations'][3]
        wide['grip']['width'] = [5.5, 5.84]
        self.assertEqual(review(data)['operations'][3]['fixture']['grip']['checks'][1]['remaining'][0], '0')
        wide['grip']['width'][1] = 5.84001
        self.assertIn('夹持长度不足', review(data)['reason'])
        wide['grip']['width'][1] = 5.8
        wide['steps'][0]['retain'] = 'S'
        self.assertIn('夹持起点', review(data)['reason'])

    def test_sleeve_wall_and_inherited_eccentricity(self):
        data = route()
        data['operations'] = data['operations'][:2]
        data['stock']['body']['bore'] = dict(feature='hole', diameter=[12, 12], min_wall=1.95)
        self.assertEqual(review(data)['status'], 'review_only')
        data['operations'][0]['steps'][0]['max_offset'] = .012
        data['operations'][1]['steps'][0]['max_offset'] = .014
        self.assertIn('壁厚不足', review(data)['reason'])

    def test_later_recut_needs_a_separate_reading_in_the_same_setup(self):
        data = route()
        op = data['operations'][1]
        op['steps'].append(dict(method='turn', feature='tip', diameter=[18.97, 19], max_offset=0))
        before, intermediate = models()[1:3]
        after = bar((0, 19.5, 32.5, 36.5, 42.5), [27, 20, 16, 19])
        result = stage(data, 'G1', before, after, same_frame=True)
        self.assertEqual(result['status'], 'hold')
        self.assertIn('中间工步', result['reason'])
        proof = stage(data, 'G1', before, after, same_frame=True, intermediate=[intermediate])
        self.assertEqual(proof['status'], 'review_only', proof.get('reason'))
        self.assertEqual(proof['geometry']['actual'][1]['radial_stock'], '0.5')
        wrong = bar((0, 19.5, 32.5, 36.5, 42.5), [27, 20, 16, 19.99])
        result = stage(data, 'G1', before, after, same_frame=True, intermediate=[wrong])
        self.assertEqual(result['status'], 'hold')
        self.assertIn('保留外圆', result['reason'])

    def test_repeat_from_the_new_land_and_an_outside_face(self):
        data = combined()
        first, second, wide = data['operations'][1]['steps']
        first['retain'] = 'R'
        first['land'] = 'tail'
        second.update(source='tail', size=[14.99, 15.01], **{'from': 'R'})
        data['operations'].pop()
        scans = models()
        proof = sequence(data, [scans[0], scans[1], scans[4]], same_frame=True)
        self.assertEqual(proof['status'], 'review_only', proof.get('reason'))
        self.assertEqual(proof['operations'][1]['actual'][1]['lands'], ['tail', 'mid'])

    def test_first_groove_limits_depend_on_whether_it_has_already_been_cut(self):
        scans = models()
        after = bar((0, 19.5, 23.5, 27.5, 32.5, 36.5, 42.5), [27, 20, 16, 20, 16.01, 20])
        result = stage(route(), 'G2', scans[2], after, same_frame=True)
        self.assertEqual(result['status'], 'hold')
        self.assertIn('g1', result['reason'])
        data = combined()
        op = data['operations'][1]
        op['steps'].pop()
        op['distances'].pop()
        proof = stage(data, 'slots', scans[1], after, same_frame=True)
        self.assertEqual(proof['status'], 'review_only', proof.get('reason'))
        self.assertEqual(proof['geometry']['actual'][0]['radial_stock'], '1.995')

    def test_end_view_cannot_prove_hidden_groove_circles(self):
        data = combined()
        op = data['operations'][1]
        op['highlight'] = 'red_thick'
        scans = models()
        for op['shaft_view'] in ('R', 'L'):
            result = stage(data, 'slots', scans[1], scans[4], same_frame=True)
            self.assertEqual(result['status'], 'hold')
            self.assertIn('轮廓', result['reason'])
