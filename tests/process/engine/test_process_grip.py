"""The OD under external jaws must survive every step, including stock before the first cut."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_axial import readback
from process_projection import DIRECTIONS
from process_route import review
from process_sequence import sequence
from process_stage import stage
from .test_process_axial import screen
from .test_process_axial_history import example, reports
from .test_process_sleeve import sleeve, hollow
from .test_process_turning import blank, bar, profile


def gripped(doc=None):
    plan = doc or example()
    for op, key, start, width in zip(plan['operations'], 'jpmj', 'DABD', [9, 9, 18, 6]):
        op['grip'] = dict(feature=key, offset=[.2, .3], width=[width-.5, width],
                          keepout=[.2, .4], **{'from': start})
    return plan


class Contact(TestCase):
    def test_free_end_changes_when_turning_a_step(self):
        plan = review(gripped())
        self.assertEqual(plan['status'], 'review_only', plan.get('reason'))
        a, b, c, d = [o['fixture']['grip'] for o in plan['operations']]
        self.assertEqual(a['direction'], '-Z')
        self.assertEqual(a['offset_window'], ['0.2', '0.3'])
        self.assertEqual([v['stop'] for v in a['checks']], ['A', 'A', 'C'])
        self.assertEqual([v['span'] for v in a['checks']],
                         [['39.9', '40.1'], ['38.8', '39.2'], ['9.7', '10.3']])
        self.assertEqual(a['checks'][-1]['usable'], ['9.1', '9.7'])
        self.assertEqual(a['checks'][-1]['remaining'], ['0', '1.2'])
        self.assertEqual([v['stop'] for v in b['checks']], ['C', 'B', 'B'])
        self.assertEqual([v['limiting_step'] for v in (a, b, c, d)], [2, 1, 0, 0])

    def test_exceeding_the_worst_case_on_either_side(self):
        for change in [dict(offset=[.19999, .3]), dict(offset=[.2, .30001]),
                       dict(width=[8.5, '9.0000000001']), dict(keepout=[.2, .401])]:
            route = gripped()
            route['operations'][0]['grip'].update(change)
            with self.subTest(change=change):
                self.assertEqual(review(route)['status'], 'hold')

    def test_longer_finished_journal_cannot_hide_insufficient_incoming_length(self):
        route = gripped()
        route['operations'][2]['grip']['width'] = [18.5, 19]
        plan = review(route)
        self.assertEqual(plan['status'], 'hold')
        self.assertEqual(len(plan['operations']), 2)
        self.assertIn('0.9 mm', plan['reason'])
        run = sequence(route, reports(), same_frame=True)
        self.assertEqual(run['failed'], 'F')
        self.assertEqual(len(run['states']), 3)
        self.assertEqual(len(run['operations']), 2)

    def test_recut_gripping_origin_and_removing_the_anchored_side_are_rejected(self):
        for n, face in [(0, 'A'), (1, 'C'), (2, 'C')]:
            route = gripped()
            route['operations'][n]['grip']['from'] = face
            result = review(route)
            self.assertEqual(result['status'], 'hold')
            self.assertIn('夹持起点', result['reason'])

    def test_no_implicit_surface_or_clearance(self):
        for wrong in [None, [], {}, {'feature': 'new'}, {'feature': 'i'}, {'from': 'C'},
                      {'offset': [0, 0]}, {'width': [0, 0]}, {'width': [.2, .1]},
                      {'keepout': [.1]}, {'keepout': [-.1, .4]}, {'keepout': [.1, -.4]},
                      {'offset': [-1, 1]}, {'min': 3}]:
            route = gripped(sleeve())
            op = route['operations'][0]
            if wrong and isinstance(wrong, dict):
                op['grip'].update(wrong)
                if wrong.get('feature') == 'i':
                    op['clamp'].append('i')
            else:
                op['grip'] = wrong
            with self.subTest(wrong=wrong):
                self.assertEqual(review(route)['status'], 'hold')

    def test_measured_envelope_includes_input_before_cut_and_follows_each_flipped_part(self):
        for doc, models in [(example(), reports()), (sleeve(), hollow())]:
            run = sequence(gripped(doc), models, same_frame=True)
            self.assertEqual(run['status'], 'review_only', run.get('reason'))
            a, b, c, d = [op['grip'] for op in run['operations']]
            self.assertEqual(a['contact_envelope'], ['39.8', '30.7'])
            self.assertEqual(a['guaranteed'], '0')
            self.assertEqual(a['minimum_remaining'], '0.3')
            self.assertEqual(b['contact_envelope'], ['1.2', '10.3'])
            self.assertEqual(c['checks'][0]['span'], '19')
            self.assertEqual(c['checks'][-1]['span'], '20.1')
            self.assertEqual(c['minimum_remaining'], '0.3')
            self.assertEqual(d['contact_envelope'], ['38.8', '32.7'])

    def test_trace_to_both_projected_end_rims_at_each_side_orientation(self):
        proof = stage(gripped(), 'R', *reports()[:2], same_frame=True)
        count = 0
        for front, up in product(DIRECTIONS, repeat=2):
            if front[1] in ('Z', up[1]):
                continue
            matrix, journals = screen(proof, front, up)
            item = readback(proof, 'F', matrix, journals)['grip']
            points = item['contact_axis_xy']
            self.assertEqual((item['origin'], item['stop']), ('D', 'C'))
            self.assertTrue(item['geometry_only'])
            self.assertEqual(item['minimum_mm'], '0.3')
            self.assertEqual(item['guaranteed_mm'], '0')
            for xy, station in zip(points, (39.8, 30.7)):
                self.assertAlmostEqual(xy[0], 200+matrix[6]*2*station)
                self.assertAlmostEqual(xy[1], 400+matrix[7]*2*station)
            count += 1
        self.assertEqual(count, 16)

    def test_two_successive_steps_replace_the_free_end_twice(self):
        doc = profile()
        doc['operations'] = doc['operations'][:1]
        doc['operations'][0]['grip'] = dict(feature='s', offset=[1, 1.2], width=[10, 10.2],
                                            keepout=[.8, 1.5], **{'from': 'A'})
        op = stage(doc, 'T', blank(), bar(), same_frame=True)
        self.assertEqual(op['status'], 'review_only', op.get('reason'))
        self.assertEqual([q['stop'] for q in op['grip']['checks']], ['E', 'D', 'C'])
        self.assertEqual([q['span'] for q in op['grip']['checks']], ['70', '56', '37'])
        self.assertEqual(op['grip']['minimum_remaining'], '24.1')
        self.assertEqual(op['grip']['guaranteed'], '23.93')
        self.assertEqual(op['fixture']['grip']['offset_window'], ['0.8', '25.13'])

    def test_reject_altered_contact_limits_geometry_and_history_on_readback(self):
        proof = stage(gripped(), 'R', *reports()[:2], same_frame=True)
        matrix, journals = screen(proof)
        for n in range(9):
            payload = deepcopy(proof)
            plan = payload['fixture']['grip']
            if n == 0:
                plan['checks'][0]['stop'] = 'C'
            elif n == 1:
                plan['checks'][0]['step'] = 1
            elif n == 2:
                plan['checks'].pop()
            elif n == 3:
                plan['width'][1] = '8.99'
            elif n == 4:
                payload['grip']['contact_envelope'][0] = '40'
            elif n == 5:
                payload['clamp'] = []
            elif n == 6:
                plan['offset_window'][1] = '6'
            elif n == 7:
                plan['checks'][2]['remaining'][0] = '1'
            else:
                plan['direction'] = '-X'
            with self.subTest(n=n), self.assertRaises(ValueError):
                readback(payload, 'F', matrix, journals)
