"""Changing the measuring surface during a cut changes the dimension to check."""
from copy import deepcopy
from unittest import TestCase

from process_route import review
from process_stage import stage
from .test_process_compare import report, bore, keyway
from .test_process_route import op, route, FACE, drill
from .test_process_stage import sleeve


def ground(target=(19.1, 19.3)):
    data = sleeve()
    step = data['operations'][-1]['steps'][0]
    step.update(method='grind_id', slot_target=dict(feature='K', across_bore=list(target)))
    return data


def faces():
    def turn(name, from_, feature, size, allowance):
        step = {'method': 'face', 'from': from_, 'feature': feature,
                'size': size, 'allowance': allowance}
        item = op(name, step)
        item['locate'] = [from_]
        return item
    return route(turn('B', 'base', 'top', [30.55, 30.65], [.35, .65]),
                 turn('A', 'top', 'base', [30.29, 30.34], [.21, .36]),
                 turn('finish', 'base', 'top', [30, 30.04], [.25, .34]))


class FinishTests(TestCase):
    def test_reverse_tolerance_and_actual_range_agree(self):
        data = ground()
        before = deepcopy(data)
        row = review(data)['operations'][-1]
        check = row['changes'][0]['slot_check']
        self.assertEqual(data, before)
        self.assertEqual(check['permitted_original'], ['18.97', '19.03'])
        self.assertEqual(check['specified_original'], ['18.98', '19.02'])
        self.assertEqual(check['result'], ['19.11', '19.29'])
        self.assertEqual(row['outgoing']['K']['across_bore'], check['result'])
        self.assertIn('K', row['context_only'])
        self.assertEqual(row['control'], {'h': ['grind_id']})

    def test_wrong_slot_and_false_friends(self):
        no_slot = route(op('pilot', drill()), op('finish', dict(
            method='grind_id', feature='h', diameter=[10, 10.2], entry='top',
            max_offset=.01, slot_target=dict(feature='missing', across_bore=[12, 13]))))
        self.assertEqual(review(no_slot)['failed'], 'finish')
        for target in [None, {}, dict(feature='wrong', across_bore=[19.1, 19.3]),
                       dict(feature='K', across_bore=[19.1, 19.3], shift=0)]:
            data = ground()
            data['operations'][1]['steps'][0]['slot_target'] = target
            self.assertEqual(review(data)['failed'], 'finish')

    def test_slot_interval_is_compared_at_both_extremes(self):
        for limits in ([19.12, 19.3], [19.11, 19.289], [19.18, 19.2]):
            r = review(ground(limits))
            self.assertEqual((r['failed'], len(r['operations'])), ('finish', 1))
            self.assertEqual(r['operations'][0]['outgoing']['K']['across_bore'], ['18.98', '19.02'])
        self.assertEqual(review(ground([19.11, 19.29]))['status'], 'review_only')

    def test_second_enlargement_uses_original_diameter_and_accumulates_only_offsets(self):
        data = ground([19.35, 19.5])
        steps = data['operations'][1]['steps']
        steps.insert(0, dict(method='bore', feature='h', entry='top', diameter=[16.33, 16.55],
                             max_offset=.01))
        steps[1]['diameter'] = [16.8, 16.9]
        check = review(data)['operations'][1]['changes'][1]['slot_check']
        self.assertEqual(check['max_radial_shift'], '0.02')
        self.assertEqual(check['at_diameter'], ['15.98', '16.02'])
        self.assertEqual(check['permitted_original'], ['18.98', '19.02'])
        self.assertEqual(check['result'], ['19.35', '19.5'])

    def test_grind_id_retains_real_slot_reference_and_does_not_authorize_recut(self):
        outer = dict(bore(20.), rev=False)
        a = report(outer, *keyway())
        b = report(outer, *keyway(8.2))
        r = stage(ground(), 'finish', a, b, same_frame=True)
        self.assertEqual(r['status'], 'review_only')
        self.assertEqual(r['control'], {'h': ['grind_id']})
        self.assertEqual(r['outgoing']['K']['across_bore'], 19.2)
        bad = report(outer, *keyway(8.2, w=4.04))
        self.assertEqual(stage(ground(), 'finish', a, bad, same_frame=True)['status'], 'hold')
        self.assertEqual(stage(ground([19.1, 19.24]), 'finish', a, b, same_frame=True)['status'], 'hold')

    def test_id_grinding_cannot_arbitrarily_change_an_axis(self):
        data = ground()
        data['operations'][1]['steps'][0].update(xy=[.001, 0])
        self.assertEqual(review(data)['failed'], 'finish')
        data = sleeve()
        data['operations'].pop(0)
        data['operations'][0]['steps'][0].update(method='grind_id', xy=[.001, 0])
        self.assertEqual(review(data)['failed'], 'finish')

    def test_opposite_face_stock_is_checked_after_each_reversal(self):
        actual = review(faces())
        self.assertEqual([op['changes'][0]['stock'] for op in actual['operations']],
                         [['0.35', '0.65'], ['0.21', '0.36'], ['0.25', '0.34']])
        for bad in ([.22, .36], [.21, .35], [-1, 1]):
            data = faces()
            data['operations'][1]['steps'][0]['allowance'] = bad
            self.assertEqual(review(data)['failed'], 'A')

    def test_face_allowance_needs_a_common_reference(self):
        for spec in [dict(FACE, allowance=[.1, 1.4], **{'from': 'side'}),
                     dict(FACE, allowance=None)]:
            self.assertEqual(review(route(op('x', spec)))['status'], 'hold')
        data = faces()
        data['stock']['base'].update({'from': 'top', 'size': [30.8, 31.1]})
        self.assertEqual(review(data)['failed'], 'B')
