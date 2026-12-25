"""A counterbore depth and its distance to the opposite face share actual stock."""
from copy import deepcopy
from unittest import TestCase

from process_depth import attach_back_heights, matches, record
from process_projection import DIRECTIONS
from process_route import review
from process_stage import stage
from turret_scan import _projector
from .test_process_depth import circle, layout
from .test_process_layers import blank_with_hole, counter_plan
from .test_process_route import drill, op


def controlled(setting=None):
    route = counter_plan()
    cut = route['operations'][1]['steps'][0]
    cut.update({'from': 'base', 'back_height': [6.96, 7.04]})
    if setting is not None:
        del cut['depth']
        cut['compensation'] = dict(setting=setting, reading_error=[-.01, .01],
                                   depth_error=[-.01, .01])
    return route


def check_sum():
    return dict(terms=[['T', 1], ['H', -1], ['C', -1]], target=[0, 0],
                bind=dict(T=['incoming', 'top', 'size'],
                          H=['outgoing', 'h', 'counterbore_depth'],
                          C=['outgoing', 'h', 'counterbore_back_height']))


class ShoulderTests(TestCase):
    def test_unchanged_legacy_depth(self):
        report = review(counter_plan())
        layer = report['operations'][1]['outgoing']['h']['counterbore']
        self.assertEqual(layer, dict(diameter=['14', '14.02'], depth=['2.98', '3.02']))

    def test_independent_depth_limits_and_one_sided_errors(self):
        data = controlled()
        untouched = deepcopy(data)
        report = review(data)
        self.assertEqual(data, untouched)
        row = report['operations'][1]
        detail = row['depths']['h']['counterbore']
        self.assertEqual(detail['height_control']['fixed_depth_window'], ['2.98', '3.02'])
        self.assertEqual(detail['min_clearance'], '6.96')
        cut = data['operations'][1]['steps'][0]
        for depth in (['2.979999999999999999', 3], [3, '3.020000000000000001']):
            cut['depth'] = depth
            result = review(data)
            self.assertEqual(result['status'], 'hold')
            self.assertEqual(result['failed'], 'B')
            self.assertEqual(result['pending'], [])
            self.assertEqual(result['operations'], report['operations'][:1])

    def test_no_single_depth_when_thickness_consumes_the_budget(self):
        data = controlled()
        data['stock']['top']['size'] = [9.7, 10.3]
        self.assertIn('统一入口深度', review(data)['reason'])
        data = controlled(7)
        data['stock']['top']['size'] = [9.7, 10.3]
        row = review(data)['operations'][1]
        body = row['outgoing']['h']['counterbore']
        self.assertIsNone(body['height_control']['fixed_depth_window'])
        self.assertEqual(body['back_height'], ['6.98', '7.02'])
        self.assertEqual(body['depth'], ['2.68', '3.32'])
        self.assertEqual(row['depths']['h']['counterbore']['min_clearance'], '6.98')

    def test_large_thickness_variation_does_not_create_false_breakthrough(self):
        data = controlled(7)
        data['stock']['top']['size'] = [8, 17]
        row = review(data)['operations'][1]
        self.assertEqual(row['outgoing']['h']['counterbore']['depth'], ['0.98', '10.02'])
        self.assertEqual(row['depths']['h']['counterbore']['min_clearance'], '6.98')
        data['stock']['top']['size'] = [7.02, 17]
        self.assertIn('正', review(data)['reason'])

    def test_reading_error_is_added_to_cut_error_before_subtraction(self):
        data = controlled(7)
        step = data['operations'][1]['steps'][0]
        step['compensation'].update(reading_error=[.011, .014], depth_error=[-.002, .005])
        body = review(data)['operations'][1]['outgoing']['h']['counterbore']
        self.assertEqual(body['back_height'], ['6.981', '6.991'])
        self.assertEqual(body['depth'], ['2.989', '3.039'])
        step['compensation']['depth_error'] = [0, .027]
        self.assertIn('偏差合成', review(data)['reason'])

    def test_reference_and_bound_measurements_reach_the_actual_shoulder(self):
        for setting in (7, None):
            data = controlled(setting)
            data['operations'][1].update(chains={'joint': check_sum()}, reference_stages=[
                dict(role='from', step=1, feature='base', origin='stock')])
            row = review(data)['operations'][1]
            self.assertEqual(row['chains']['joint']['closed'], ['0', '0'])
            self.assertEqual(row['chains']['joint']['shared_shoulders'][0]['wall_factor'], '0')
            self.assertTrue(any(c['specified'] and c['role'] == 'from'
                                for c in row['reference_trace']['uses']))
            r = stage(data, 'B', blank_with_hole(), blank_with_hole(True), same_frame=True)
            self.assertEqual(r['status'], 'review_only')
            self.assertEqual(r['outgoing']['h']['counterbore']['back_height'], '7')
            self.assertEqual(r['measured_chains']['joint']['readings'], dict(T='10', H='3', C='7'))
            data['operations'][1]['reference_stages'][0]['origin'] = dict(operation='A', step=1)
            self.assertEqual(review(data)['status'], 'hold')

    def test_same_axis_two_entries_share_the_thickness_once(self):
        data = controlled(7)
        data['stock']['top']['size'] = [9, 11]
        extra = drill('q', [18, 0])
        extra['entry'] = 'base'
        data['operations'][0]['steps'].append(extra)
        operation = data['operations'][1]
        second = deepcopy(operation['steps'][0])
        second.update({'feature': 'q', 'entry': 'base', 'from': 'top'})
        operation['steps'].append(second)
        operation['chains'] = dict(diff=dict(terms=[['a', 1], ['b', -1]], target=[-.04, .04],
            bind=dict(a=['outgoing', 'h', 'counterbore_depth'],
                      b=['outgoing', 'q', 'counterbore_depth'])))
        results = review(data)
        self.assertEqual(results['status'], 'review_only')
        diff = results['operations'][1]['chains']['diff']
        self.assertEqual(diff['closed'], ['-0.04', '0.04'])
        self.assertEqual(diff['shared_shoulders'][0]['wall_factor'], '0')

    def test_individually_permitted_readings_can_fail_as_a_pair(self):
        data = controlled(7.03)
        cut = data['operations'][1]['steps'][0]
        cut['back_height'] = [7.02, 7.04]
        cut['compensation'].update(reading_error=[-.005, .005], depth_error=[-.005, .005])
        row = review(data)['operations'][1]
        self.assertEqual(row['outgoing']['h']['counterbore']['depth'], ['2.94', '3'])
        result = stage(data, 'B', blank_with_hole(), blank_with_hole(True), same_frame=True)
        self.assertEqual(result['status'], 'hold')
        self.assertIn('背面至台肩高度 7 mm 超限', result['reason'])

    def test_later_recut_of_either_end_invalidates_original_setting(self):
        for face, ref in [('base', 'top'), ('top', 'base')]:
            data = controlled(7)
            cut = dict(method='face', feature=face, size=[9.7, 9.8])
            cut['from'] = ref
            extra = op('C', cut)
            extra.update(locate=[ref], inspect_from=[ref])
            data['operations'].append(extra)
            report = review(data)
            self.assertEqual(report['failed'], 'C')
            self.assertEqual([x['id'] for x in report['operations']], ['A', 'B'])
            self.assertIn('改变', report['reason'])

    def test_no_inferred_reference_or_zero_error(self):
        for change in ({'from': 'side'}, {'from': 'top'}, {'from': 'missing'},
                       {'depth': [3, 3]}, {'back_height': [0, 7]},
                       {'compensation': dict(setting=7, reading_error=[0, 0])},
                       {'compensation': dict(setting=7, reading_error=[0, 0],
                                             depth_error=[0, 0], extra=0)}):
            data = controlled(7)
            data['operations'][1]['steps'][0].update(change)
            with self.subTest(change=change):
                self.assertEqual(review(data)['failed'], 'B')
        data = controlled(7)
        del data['stock']['top']['size'], data['stock']['top']['from']
        self.assertEqual(review(data)['failed'], 'B')
        data = controlled(7)
        data['operations'][0]['steps'][0].update(end='blind', depth=[8, 8.1])
        self.assertEqual(review(data)['failed'], 'B')

    def test_setup_after_new_face_uses_new_thickness(self):
        data = controlled()
        data['stock']['top']['size'] = [11, 11.1]
        face = {'method': 'face', 'feature': 'top', 'from': 'base', 'size': [9.98, 10.02]}
        data['operations'][1]['steps'].insert(0, face)
        data['operations'][1]['reference_stages'] = [
            dict(role='entry', feature='top', step=2, origin=dict(operation='B', step=1))]
        chain = check_sum()
        chain['bind']['T'][0] = 'outgoing'
        data['operations'][1]['chains'] = dict(current=chain)
        self.assertEqual(review(data)['status'], 'review_only')
        chain['bind']['T'][0] = 'incoming'
        self.assertEqual(review(data)['failed'], 'B')


class BackProjectionTests(TestCase):
    def setUp(self):
        self.part = blank_with_hole(True)
        self.part['faces'][0]['props'] = [0, 0, -1]
        self.proof = stage(controlled(7), 'B', blank_with_hole(), self.part, same_frame=True)

    def test_reference_follows_the_depth_projection_in_every_orientation(self):
        count = 0
        for front in DIRECTIONS:
            for up in DIRECTIONS:
                if front[1] == up[1]:
                    continue
                h = layout(self.proof, front, up)['depth_targets']['h']
                back = h['back_reference']
                self.assertEqual(back['view'], h['view'])
                self.assertEqual(back['start'], h['stop'])
                self.assertEqual(back['stop'], [0, 0, 0])
                self.assertEqual(back['diameter'], 9.74)
                self.assertEqual(back['depth'], 7)
                count += 1
        self.assertEqual(count, 24)
        plain = stage(counter_plan(), 'B', blank_with_hole(), self.part, same_frame=True)
        self.assertNotIn('back_reference', layout(plain)['depth_targets']['h'])

    def test_back_rim_must_be_the_correct_circle_face_side_and_span(self):
        ref = layout(self.proof)['depth_targets']['h']['back_reference']
        faces = self.part['faces']
        pair = [faces[0], faces[-3]]
        self.assertTrue(matches(ref, circle(0), pair))
        self.assertFalse(matches(ref, circle(7, 14), faces[-2:]))
        self.assertFalse(matches(ref, circle(0, 14), pair))
        self.assertFalse(matches(ref, circle(0), [faces[0], faces[-2]]))
        wrong = deepcopy(pair)
        wrong[0]['props'][2] *= -1
        self.assertFalse(matches(ref, circle(0), wrong))
        # Reverse the pilot, plate, and sight of entry together.
        flipped = dict(ref, entry='-Z', start=[0, 0, 3], stop=[0, 0, 10])
        wrong[0] = faces[1]
        wrong[1]['code'][2][2] = 3
        wrong[1]['code'][2][5] = 10
        self.assertTrue(matches(flipped, circle(10), wrong))

    def test_measured_spans_must_share_one_shoulder_and_view(self):
        targets = layout(self.proof, '+X', '+Z')['depth_targets']
        refs = {'h': targets['h']['back_reference']}
        matrix = [0, 0, 1, 1, 0, 0, 0, 1, 0, .1, .02, 0, 10., 0., 0., 0.]
        project = _projector(matrix)
        faces = self.part['faces']
        pair = [faces[0], faces[-3]]
        depths, exits = {}, {}
        record('F', targets, circle(7, 14), faces[-2:], matrix, project, depths)
        record('R', refs, circle(0), pair, matrix, project, exits)
        with self.assertRaisesRegex(ValueError, '出口'):
            attach_back_heights(refs, exits, depths)
        record('F', refs, circle(0), pair, matrix, project, exits)
        attach_back_heights(refs, exits, depths)
        item = depths['h']['back_reference']
        self.assertEqual(item['shoulder_mm'], [100, 90])
        self.assertEqual(item['paper_height_mm'], 70)
        self.assertEqual(item['paper_thickness_mm'], 100)
        for field, value in [('view', 'R'), ('start_mm', [100, 90.2]), ('stop_mm', [100, 91])]:
            broken = dict(h={**exits['h'], field: value})
            with self.subTest(field=field), self.assertRaises(ValueError):
                attach_back_heights(refs, broken, depths)
