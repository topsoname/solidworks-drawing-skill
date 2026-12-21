"""Choose the side showing an unambiguous depth, then verify that projected edge."""
from copy import deepcopy
from unittest import TestCase

from process_depth import matches, record
from process_projection import DIRECTIONS
from process_stage import _depth_views, stage
from process_views import view_plan
from turret_scan import _projector
from .test_process_layers import blind, blank_with_hole, counter_plan
from .test_process_point import check, pointed


def layout(proof, front='-Y', up='+Z', use_setup=True):
    setup = dict(front=front, up=up) if use_setup else None
    return view_plan([64, 48, 10], proof['view_from'], setup, proof['outgoing'], proof['depth_views'])


def trial():
    d, part = pointed()
    proof = check(d, part)
    # Parallel predecessor bore shares the second coordinate but not the first.
    proof['outgoing']['peer'] = dict(entry_evidence='route_only', axis='Z', center=[14, 0], diameter=5)
    state = {n: dict(kind='hole') for n in ('h', 'peer')}
    proof['depth_views'] = _depth_views(state, proof['outgoing'], ['h'])
    return proof, part


def circle(at=4, dia=9.74):
    return [0, 'c', 100., 10*at+20, dia, 360., 0., [], [], [0., 0., at]]


class DepthProjectionTests(TestCase):
    def test_target_follows_all_mounts_and_does_not_flip_a_claimed_entrance(self):
        proof, _ = trial()
        n = 0
        for front in DIRECTIONS:
            for up in DIRECTIONS:
                if front[1] == up[1]:
                    continue
                plan = layout(proof, front, up)
                target = plan['depth_targets']['h']
                entrance = plan['feature_views']['h']
                self.assertEqual(plan['basis'][entrance][2], '+Z')
                self.assertEqual(plan['basis'][target['view']][2], target['sight'])
                self.assertEqual(target['sight'][1], 'Y')
                self.assertIn('F', plan['centers'])
                self.assertIn(target['view'], plan['centers'])
                self.assertIn(entrance, plan['centers'])
                self.assertFalse(target['needs_review'])
                self.assertEqual(target['start'], [0, 0, 10])
                self.assertEqual(target['stop'], [0, 0, 4])
                n += 1
        self.assertEqual(n, 24)

    def test_crowded_projection_removed_only_with_a_clear_opposite_axis_and_setup(self):
        p, _ = trial()
        a = layout(p)
        self.assertEqual(set(a['centers']), {'F', 'U'})
        self.assertEqual(a['centers']['F'][0], a['centers']['U'][0])
        self.assertEqual(a['depth_targets']['h']['view'], 'F')
        self.assertEqual(a['depth_targets']['h']['sight'], '-Y')
        self.assertEqual(a['depth_targets']['h']['min_gap'], 6.63)
        self.assertEqual(len(layout(p, use_setup=False)['centers']), 3)
        self.assertEqual(len(layout(p, '+X', '+Z')['centers']), 3)
        p['depth_views']['h']['needs_review'] = True
        self.assertEqual(len(layout(p)['centers']), 3)

    def test_cone_shoulder_and_floor_all_require_correct_adjacent_faces(self):
        route, flat = blind()
        flat_proof = check(route, flat)
        plate = blank_with_hole(True)
        counter = stage(counter_plan(), 'B', blank_with_hole(), plate, same_frame=True)
        tip, cone = trial()
        for proof, part, edge in ((tip, cone, circle()), (flat_proof, flat, circle()),
                                  (counter, plate, circle(7, 14))):
            target = layout(proof)['depth_targets']['h']
            pair = part['faces'][-2:]
            self.assertTrue(matches(target, edge, pair[::-1]))
            self.assertFalse(matches(target, edge, pair[:1]))
            self.assertFalse(matches(target, circle(4.3, 14), pair))
            self.assertFalse(matches(target, circle(4, 9.75), pair))
            self.assertFalse(matches(target, edge, [pair[0], pair[0]]))
            bad = deepcopy(pair)
            bad[-2]['rev'] = False
            self.assertFalse(matches(target, edge, bad))
            bad = deepcopy(pair)
            bad[-1]['props'][5 if proof is tip else 2] *= -1
            self.assertFalse(matches(target, edge, bad))
        self.assertFalse(matches(layout(tip)['depth_targets']['h'], circle(), flat['faces'][-2:]))
        self.assertFalse(matches(layout(counter)['depth_targets']['h'], circle(7), plate['faces'][-2:]))

    def test_native_split_segments_count_once_and_wrong_projection_fails(self):
        p, part = trial()
        targets = layout(p)['depth_targets']
        pair = part['faces'][-2:]
        xf = [1, 0, 0, 0, 0, -1, 0, 1, 0, .1, .02, 0, 10., 0., 0., 0.]
        project = _projector(xf)
        found = {}
        record('R', targets, circle(), pair, xf, project, found)
        self.assertFalse(found)
        for _ in range(2):
            record('F', targets, circle(), pair, xf, project, found)
        self.assertEqual(list(found), ['h'])
        self.assertEqual(found['h']['paper_span_mm'], 60)
        self.assertEqual(found['h']['depth_mm'], 6)
        bad = circle()
        bad[3] += .01
        with self.assertRaisesRegex(ValueError, '投影到实测位置'):
            record('F', targets, bad, pair, xf, project, {})
        with self.assertRaisesRegex(ValueError, '有效孔壁'):
            record('F', targets, circle(), pair, [*xf[:12], 9.9], project, {})
        with self.assertRaisesRegex(ValueError, '多个工序要素'):
            record('F', dict(targets, copy=targets['h']), circle(), pair, xf, project, {})
