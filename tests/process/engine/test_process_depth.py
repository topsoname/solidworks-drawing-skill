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


def ranked(target, **others):
    data = dict(target=target, **others)
    return _depth_views({k: dict(kind='hole') for k in data}, data, ['target'])['target']


def floor(x, y, d=6, z=18, axis='Z'):
    return dict(axis=axis, diameter=d, center=[x, y],
                flat_bottom=dict(station=z, depth=26-z, entry='+'+axis))


class StopProjectionTests(TestCase):
    def test_floor_prioritized_over_peer_count_and_clearance(self):
        for axis, across in (('Z', 'Y'), ('X', 'Z'), ('Y', 'Z')):
            hint = ranked(floor(0, 0, axis=axis), common=floor(23, 0, 12, axis=axis),
                          deep=floor(0, 24, 14, 12, axis), next=floor(0, -24, 8, 14, axis))
            self.assertEqual(hint['preferred'], '+'+across)
            self.assertTrue(hint['needs_review'])
            good = hint['projections']['+'+across]
            self.assertEqual(good['axial_gap'], 4.)
            self.assertEqual(good['overlap'], ['deep', 'next'])
            bad, = (p for v, p in hint['projections'].items() if v != hint['preferred'])
            self.assertEqual(bad['covered_mm'], 6.)
            self.assertEqual(bad['coincident_stops']['common'],
                             dict(form='flat_bottom', station=18, shared_mm=6.))

    def test_counterbore_outer_edge_not_pilot_and_opposite_entry_same_station(self):
        peer = dict(axis='Z', center=[22, 6], diameter=2,
                    counterbore=dict(diameter=12, entry='-Z', depth=18, station=18))
        hint = ranked(floor(0, 0), c=peer)
        self.assertEqual(hint['preferred'], '+Y')
        self.assertFalse(hint['needs_review'])
        x = hint['projections']['+X']
        self.assertEqual(x['covered_mm'], 3.)
        self.assertEqual(x['coincident_stops']['c']['form'], 'counterbore')
        # Equal local depths at opposite ends need not give coincident edges.
        peer['counterbore'].update(depth=8, station=8)
        side = ranked(floor(0, 0), c=peer)['projections']['+X']
        self.assertEqual(side['coincident_stops'], {})
        self.assertEqual(side['axial_gap'], 10.)

    def test_union_of_overlapping_or_disjoint_hidden_segments(self):
        target = floor(0, 0, 10)
        a = floor(22, 0, 8)
        b = floor(-22, 5, 4)
        hint = ranked(target, near=a, far=b, up=floor(5, 26), down=floor(5, -26, 4))
        self.assertEqual(hint['preferred'], '+Y')
        self.assertEqual(hint['projections']['+X']['covered_mm'], 9.)
        self.assertEqual(hint['projections']['+Y']['covered_mm'], 3.)
        self.assertEqual(ranked(target, a=a, b=b), ranked(target, b=b, a=a))
        hint = ranked(target, left=floor(-31, -4, 2), right=floor(31, 4, 2))
        self.assertEqual(hint['projections']['+X']['covered_mm'], 4.)

    def test_do_not_round_close_stops_to_the_same_plane_or_count_through_exit(self):
        hint = ranked(floor(0, 0), a=floor(23, 0, 12, 17.99),
                      b=floor(0, 24, 14, 12), c=floor(0, -24, 8, 14))
        self.assertEqual(hint['preferred'], '+Y')
        self.assertEqual(hint['projections']['+X']['axial_gap'], .01)
        self.assertEqual(hint['projections']['+X']['coincident_stops'], {})
        thru = dict(axis='Z', center=[0, -24], diameter=8, span=[0., 26.])
        hint = ranked(floor(0, 0), a=floor(23, 0), b=thru)
        self.assertEqual(hint['preferred'], '+Y')
        self.assertNotIn('coincident_stops', hint['projections']['+Y'])
        self.assertTrue(hint['needs_review'])

    def test_drill_apex_not_mistaken_for_full_diameter_edge(self):
        drill = dict(axis='Z', center=[25, 0], diameter=6,
                     drill_point=dict(station=18, depth=8, apex=16.2, entry='+Z'))
        x = ranked(floor(0, 0), p=drill)['projections']['+X']
        self.assertEqual(x['coincident_stops']['p']['form'], 'drill_point')
        self.assertEqual(x['covered_mm'], 6)
        x = ranked(floor(0, 0, z=16.2), p=drill)['projections']['+X']
        self.assertEqual(x['axial_gap'], 1.8)

    def test_tangent_and_uncertain_projection_do_not_disappear(self):
        hint = ranked(floor(0, 0), a=floor(23, 9, 12), b=floor(0, 24, 14))
        x = hint['projections']['+X']
        self.assertEqual(x['coincident_stops']['a']['shared_mm'], 0.)
        self.assertEqual(x['covered_mm'], 0.)
        self.assertEqual(hint['preferred'], '+X')
        self.assertTrue(hint['needs_review'])
        self.assertTrue(ranked(floor(0, 0), p=floor(25, 0, axis='Y'))['needs_review'])

    def test_plan_keeps_stop_conflicts_under_a_reversed_sight_line(self):
        p, _ = trial()
        walls = dict(h=p['outgoing']['h'], a=floor(0, 26, 6, 4), b=floor(24, 0, 14, 4))
        p['outgoing'] = walls
        p['depth_views'] = _depth_views({k: dict(kind='hole') for k in walls}, walls, ['h'])
        t = layout(p)['depth_targets']['h']
        self.assertEqual(t['sight'], '-Y')
        self.assertEqual(t['covered_mm'], 6.)
        self.assertEqual(t['stop_station'], t['stop'][2])
        self.assertEqual(list(t['coincident_stops']), ['a'])
        self.assertTrue(t['needs_review'])

    def test_fully_covered_stop_uses_the_unblocked_side_without_changing_front(self):
        rows = dict(target=floor(0, 0, 8), west=floor(-26, 0, 16), south=floor(0, -21, 10))
        hints = _depth_views({k: dict(kind='hole') for k in rows}, rows, list(rows))
        h = hints['target']
        self.assertEqual(h['read_from'], '+Y')
        self.assertEqual(h['projections']['+Y']['nearer_mm'], {'-': 8., '+': 0.})
        self.assertTrue(h['needs_review'])
        for front in DIRECTIONS:
            for up in DIRECTIONS:
                if front[1] == up[1]:
                    continue
                plan = view_plan([130, 92, 26], dict.fromkeys(rows, '+Z'),
                                 dict(front=front, up=up), rows, hints)
                t = plan['depth_targets']['target']
                self.assertEqual(t['sight'], '+Y')
                self.assertEqual(plan['basis'][t['view']][2], '+Y')
                self.assertEqual(plan['basis']['F'][2], front)
                self.assertIn(t['view'], plan['centers'])
                if front == '-Y':
                    self.assertEqual(t['view'], 'B')
                self.assertEqual(plan['basis'][plan['feature_views']['target']][2], '+Z')

    def test_both_sides_blocked_choose_the_other_axis_or_request_section(self):
        p = dict(target=floor(0, 0), left=floor(-24, 0, 8), right=floor(24, 0, 8),
                 north=floor(0, 24, 12))
        hint = ranked(**p)
        self.assertEqual(hint['read_from'], '-Y')
        self.assertEqual(hint['preferred'], '+Y')
        self.assertEqual(set(hint['projections']['+X']['hidden_from']), {'+', '-'})
        self.assertNotIn('section_review', hint)
        p['south'] = floor(0, -24, 12)
        hint = ranked(**p)
        self.assertTrue(hint['section_review'])
        with self.assertRaisesRegex(ValueError, 'target.*剖切'):
            view_plan([130, 92, 26], {'target': '+Z'}, None, p, {'target': hint})

    def test_hidden_length_is_a_union_for_each_sight_direction(self):
        h = ranked(floor(0, 0, 8), north=floor(0, 24, 12), a=floor(-2, -22, 6),
                   b=floor(2, -44, 6))
        self.assertEqual(h['projections']['+Y']['nearer_mm'], {'+': 8., '-': 8.})
        self.assertFalse(h['needs_review'])
        self.assertNotIn('read_from', h)
