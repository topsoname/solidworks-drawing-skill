"""A hub slot has one physical floor, even when its opposite measuring wall moves."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_chain import bounds, number, pair
from process_route import review
from process_stage import stage
from .test_process_compare import bore, keyway, report
from .test_process_stage import sleeve


def links(*rows):
    return dict(terms=[[name, k] for name, k, *_ in rows],
                bind={name: [phase, obj, value] for name, _, phase, obj, value in rows})


def closure():
    return dict(links(('t', 1, 'outgoing', 'K', 'depth'),
                      ('D', 1, 'outgoing', 'h', 'diameter'),
                      ('span', -1, 'outgoing', 'K', 'across_bore')), target=[0, 0])


def third():
    plan = sleeve()
    items = plan['operations']
    items.append(dict(deepcopy(items[-1]), id='late'))
    items[-1]['steps'][0].update(diameter=[16.8, 16.9], max_offset=0.003)
    return plan


def check(plan, op, before, after):
    outer = dict(bore(20.), rev=False)
    return stage(plan, op, report(outer, *before), report(outer, *after), same_frame=True)


class HubKeyseatTests(TestCase):
    def test_same_cut_depth_and_span_share_the_diameter(self):
        plan = sleeve()
        for item in plan['operations']:
            item['chains'] = dict(check=closure())
        old = deepcopy(plan)
        a, b = review(plan)['operations']
        self.assertEqual(plan, old)
        for row in (a, b):
            self.assertEqual(row['chains']['check']['closed'], ['0', '0'])
        for row, span, depth, floor in (
            (a, ['18.98', '19.02'], ['2.96', '3.04'], ['10.97', '11.03']),
            (b, ['19.11', '19.29'], ['2.71', '2.89'], ['10.96', '11.04']),
        ):
            slot = row['outgoing']['K']
            self.assertEqual(slot['original_floor'], ['10.97', '11.03'])
            self.assertEqual(slot['axis_to_floor'], floor)
            self.assertEqual(slot['across_bore'], span)
            self.assertEqual(slot['depth'], depth)
        self.assertEqual(b['control'], {'h': ['bore']})
        self.assertIn('K', b['context_only'])

    def test_readback_uses_real_cylinder_and_floor(self):
        p = sleeve()
        for item in p['operations']:
            item['chains'] = dict(check=closure(), height=links(
                ('t', 1, 'outgoing', 'K', 'depth'),
                ('R', '.5', 'outgoing', 'h', 'diameter'),
                ('F', -1, 'outgoing', 'K', 'axis_to_floor')))
        for op, before, after, depth in [('slot', [bore()], keyway(), 3),
                                         ('finish', keyway(), keyway(8.2), 2.8)]:
            r = check(p, op, before, after)
            self.assertEqual(r['status'], 'review_only', r.get('reason'))
            self.assertEqual(r['outgoing']['K']['depth'], depth)
            for item in ('check', 'height'):
                self.assertEqual(r['chains'][item]['closed'], ['0', '0'])
                self.assertEqual(r['measured_chains'][item]['closed'], ['0', '0'])

    def test_offsets_cancel_except_for_this_cut(self):
        p = third()
        item = p['operations'][-1]
        item['chains'] = dict(
            change=links(('t0', 1, 'incoming', 'K', 'depth'),
                         ('d0', '.5', 'incoming', 'h', 'diameter'),
                         ('t1', -1, 'outgoing', 'K', 'depth'),
                         ('d1', '-.5', 'outgoing', 'h', 'diameter')),
            floor=links(('a', 1, 'incoming', 'K', 'axis_to_floor'),
                        ('b', -1, 'outgoing', 'K', 'axis_to_floor')))
        r = check(p, 'late', keyway(8.2), keyway(8.43))
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        for name in ['change', 'floor']:
            self.assertEqual(r['chains'][name]['closed'], ['-0.003', '0.003'])
            self.assertEqual(r['measured_chains'][name]['closed'], ['0', '0'])
        k = review(p)['operations'][-1]['outgoing']['K']
        self.assertEqual(k['axis_to_floor'], ['10.957', '11.043'])
        self.assertEqual(k['depth'], ['2.507', '2.643'])

    def test_individually_valid_spans_do_not_justify_impossible_floor(self):
        p = third()
        for floor in (10.94, 11.06):
            r = check(p, 'late', keyway(8.2, base=floor), keyway(8.425, base=floor))
            self.assertEqual(r['status'], 'hold')
            self.assertIn('轴心至槽底', r['reason'])
            self.assertNotIn('跨孔尺寸', r['reason'])
            self.assertNotIn('槽深', r['reason'])
            self.assertNotIn('control', r)

    def test_explicit_target_reverses_to_original_span_only(self):
        p = sleeve()
        step = p['operations'][-1]['steps'][0]
        for metric, target in (('depth', [2.7, 2.9]), ('across_bore', [19.1, 19.3])):
            step['slot_target'] = dict(feature='K', **{metric: target})
            row = review(p)['operations'][-1]
            data = row['changes'][0]['slot_check']
            self.assertEqual(data['original_measure'], 'across_bore')
            self.assertEqual(data['target_measure'], metric)
            self.assertEqual(data['result'], row['outgoing']['K'][metric])
            self.assertEqual(data['permitted_original'], ['18.97', '19.03'])
        for target in (dict(depth=[2.71, 2.89], across_bore=[19.1, 19.3]),
                       dict(depth=[2.71, '2.889999999999999999']),
                       dict(depth=['2.710000000000000001', 2.89]),
                       dict(axis_to_floor=[11, 11.1])):
            step['slot_target'] = dict(feature='K', **target)
            self.assertEqual(review(p)['failed'], 'finish')
        step['slot_target'] = dict(feature='K', depth=[2.71, 2.89])
        self.assertEqual(review(p)['status'], 'review_only')

    def test_independent_endpoint_replay(self):
        plan = third()
        for row in review(plan)['operations']:
            k = row['outgoing']['K']
            d = bounds(row['outgoing']['h']['diameter'])
            offset = number(k['offset_sum'])
            sample = []
            for x, y, m, e in product(bounds(k['at_diameter']), d, bounds(k['original']),
                                      [-offset, offset]):
                if k['at_diameter'] == row['outgoing']['h']['diameter'] and x != y:
                    continue
                span = m+(y-x)/2+e
                sample.append((span, span-y, span-y/2))
            for field, readings in zip(('across_bore', 'depth', 'axis_to_floor'), zip(*sample)):
                self.assertEqual(k[field], pair((min(readings), max(readings))))

    def test_does_not_create_a_second_independent_cut_dimension(self):
        for drop in [True, False]:
            p = sleeve()
            first = p['operations'][0]['steps'][0]
            if drop:
                del first['across_bore']
            first['depth'] = [2.96, 3.04]
            self.assertEqual(review(p)['failed'], 'slot')
