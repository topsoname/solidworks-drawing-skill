"""Synthetic shop stages with a measured blind floor and a single through-pilot shoulder."""
from copy import deepcopy
from math import pi
from unittest import TestCase

from process_compare import compare, opening_signature
from process_stage import stage, _depth_views
from .test_process_compare import bore, plane
from .test_process_stage import plate, plan
from .test_process_route import op


def layer(r, start, end, *, passed=False, feature='cut'):
    record = dict(kind='plain', feature=feature, axis=[0, 0, -1], entry=[0, 0, start],
                  diameter=2*r, bore_end=int(passed), bore_through=True if passed else None,
                  segments=[dict(diameter=2*r, full=True, length=start-end,
                                 endpoints=[[0, 0, start], [0, 0, end]])])
    if passed:
        record['wall'] = start-end
    else:
        record.update(nominal_bore_depth=start-end, candidate_depth=2*(start-end),
                      issues=['实际钻深未独立证实，保留原向导参数及换算候选'])
    return record


def blank_with_hole(step=False):
    if not step:
        return dict(plate(bore(4.87)), holes=[layer(4.87, 10, 0, passed=True)])
    shoulder = plane([0, 0, 1], [-7, -7, 7, 7, 7, 7], pi*(49-4.87**2))
    return dict(plate(bore(4.87, end=7), bore(7, start=7), shoulder),
                holes=[layer(4.87, 7, 0, passed=True), layer(7, 10, 7, feature='step')],
                wizards=[dict(feature='step', Depth=3, Diameter=14, EndCondition=0)])


def counter_plan():
    data = plan()
    data['operations'][1] = op('B', dict(feature='h', method='counterbore', entry='top',
                                         diameter=[14, 14.02], depth=[2.98, 3.02]))
    return data


def blind():
    d = plan()
    d['operations'][0]['steps'][0].update(end='blind', depth=[5.9, 6.1])
    r = 4.87
    floor = plane([0, 0, 1], [-r, -r, 4, r, r, 4], pi*r*r)
    part = dict(plate(bore(r, start=4), floor), holes=[layer(r, 10, 4)],
                wizards=[dict(feature='cut', Depth=6, Diameter=2*r, EndCondition=0)])
    return d, part


class LayerTests(TestCase):
    def test_blind_depth_independently_confirmed_despite_converted_candidate(self):
        d, part = blind()
        before = deepcopy(part)
        result = stage(d, 'A', plate(), part, same_frame=True)
        self.assertEqual(result['status'], 'review_only')
        self.assertEqual(result['outgoing']['h']['flat_bottom'],
                         dict(entry='+Z', depth=6, station=4))
        self.assertEqual(part, before)

    def test_flat_bottom_rejects_missing_or_conflicting_evidence(self):
        for kind in ('normal', 'area', 'origin', 'missing', 'through', 'depth', 'axis', 'segment',
                     'diameter', 'record', 'unrelated', 'thread'):
            d, part = blind()
            h = part['holes'][0]
            floor = part['faces'][-1]
            if kind == 'normal':
                floor['props'][2] = -1
            if kind == 'area':
                floor['code'][1] -= .5
            if kind == 'origin':
                floor['code'][2][0] -= 1
            if kind == 'missing':
                part['faces'].pop()
            if kind == 'through':
                h['bore_through'] = True
            if kind == 'depth':
                part['wizards'][0]['Depth'] = 12
            if kind == 'axis':
                h['axis'][2] = 1
            if kind == 'segment':
                h['segments'][0]['endpoints'][1][2] = 3
            if kind == 'diameter':
                h['diameter'] += .01
            if kind == 'record':
                part['holes'].clear()
            if kind == 'unrelated':
                h['issues'].append('other')
            if kind == 'thread':
                h['kind'] = 'tap'
            with self.subTest(kind=kind):
                self.assertEqual(stage(d, 'A', plate(), part, same_frame=True)['status'], 'hold')

    def test_one_counterbore_is_one_controlled_hole_with_two_segments(self):
        original = blank_with_hole()
        part = blank_with_hole(True)
        delta = compare(original, part, same_frame=True)
        self.assertEqual(delta['after']['inner_cylindrical_faces'], 2)
        self.assertEqual(len(delta['cylinders']['changed']), 1)
        self.assertFalse(delta['cylinders']['added'])
        result = stage(counter_plan(), 'B', original, part, same_frame=True)
        self.assertEqual(result['status'], 'review_only')
        self.assertEqual(result['control'], {'h':['counterbore']})
        self.assertEqual(result['outgoing']['h']['counterbore']['depth'], 3)
        self.assertEqual(result['outgoing']['h']['counterbore']['pilot_span'], [0, 7])
        self.assertEqual(result['outgoing']['h']['counterbore']['diameter'], 14)
        part['faces'].reverse()
        part['holes'].reverse()
        self.assertEqual(stage(counter_plan(), 'B', original, part, same_frame=True)['outgoing'],
                         result['outgoing'])

    def test_reversed_blind_entry_uses_the_other_end_and_face_normal(self):
        d, part = blind()
        for f in part['faces']:
            box = f['code'][2]
            box[2], box[5] = 10-box[5], 10-box[2]
            if f['code'][0] == 4001:
                f['props'][2] *= -1
            else:
                f['props'][2] = 10-f['props'][2]
                f['props'][5] *= -1
        record = part['holes'][0]
        record.update(entry=[0, 0, 0], axis=[0, 0, 1])
        record['segments'][0]['endpoints'] = [[0, 0, 0], [0, 0, 6]]
        self.assertEqual(stage(d, 'A', plate(), part, same_frame=True)['status'], 'hold')
        d['operations'][0]['steps'][0]['entry'] = 'base'
        d['operations'][0]['locate'] = ['top', 'side']
        result = stage(d, 'A', plate(), part, same_frame=True)
        self.assertEqual(result['outgoing']['h']['flat_bottom'],
                         dict(entry='-Z', depth=6, station=6))
        self.assertEqual(result['view_from'], {'h':'-Z'})

    def test_no_grouping_without_real_annular_face_and_both_records(self):
        original = blank_with_hole()
        for change in ('area', 'face', 'missing', 'gap', 'duplicate', 'depth', 'pilot', 'not_planned'):
            part = blank_with_hole(True)
            if change == 'area':
                part['faces'][-1]['code'][1] = pi*49
            if change == 'face':
                part['faces'].pop()
            if change == 'missing':
                part['holes'].pop()
            if change == 'gap':
                part['faces'][-3] = bore(4.87, end=6)
            if change == 'duplicate':
                part['holes'].append(deepcopy(part['holes'][1]))
            if change == 'depth':
                part['holes'][1]['nominal_bore_depth'] = 6
            if change == 'pilot':
                part['holes'][0]['wall'] = 10
            if change == 'not_planned':
                part = blank_with_hole()
            with self.subTest(change=change):
                self.assertEqual(stage(counter_plan(), 'B', original, part, same_frame=True)['status'],
                                 'hold')

    def test_depth_projection_uses_outermost_width_and_the_visible_coordinate(self):
        state = {k:dict(kind='hole') for k in ('stepped', 'next')}
        data = dict(stepped=dict(axis='Z', diameter=4, center=[1, 1], counterbore=dict(diameter=12)),
                    next=dict(axis='Z', diameter=4, center=[10, 2]))
        hint = _depth_views(state, data, ['stepped'])['stepped']
        self.assertEqual(hint['preferred'], '+Y')
        self.assertEqual(hint['projections']['+Y']['min_gap'], 1.)
        self.assertFalse(hint['needs_review'])
        data['next']['center'] = [8, 8]
        hint = _depth_views(state, data, ['stepped'])['stepped']
        self.assertTrue(hint['needs_review'])
        self.assertEqual(hint['projections']['+Y']['overlap'], ['next'])
        self.assertEqual(hint['projections']['+X']['min_gap'], -1.)

    def test_native_evidence_signature_ignores_order_but_follows_depth(self):
        part = blank_with_hole(True)
        facts = opening_signature(part['wizards'], part['holes'])
        part['holes'].reverse()
        self.assertEqual(facts, opening_signature(part['wizards'], part['holes']))
        part['wizards'][0]['Depth'] = 6
        self.assertNotEqual(facts, opening_signature(part['wizards'], part['holes']))
