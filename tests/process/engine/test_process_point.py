"""Conical blind hole evidence, measured depth and independent worst-case web."""
from copy import deepcopy
from math import hypot, pi, radians, tan
from unittest import TestCase

from process_compare import compare, opening_signature
from process_point import point_limits
from process_route import review
from process_stage import stage
from .test_process_compare import bore
from .test_process_layers import blind, layer
from .test_process_route import op, TAP, REAM
from .test_process_stage import plan, plate


def pointed(angle=118, reverse=False):
    d = plan()
    d['operations'] = d['operations'][:1]
    d['operations'][0].update(highlight='red_thick')
    step = d['operations'][0]['steps'][0]
    step.update(end='blind', point_angle=[angle, angle], depth=[5.9, 6.1], min_web=.8)
    r = 4.87
    h = r/tan(radians(angle/2))
    entry, stop, sign = (0, 6, 1) if reverse else (10, 4, -1)
    if reverse:
        d['planes'].update(top='-Z', base='+Z')
    wall = dict(bore(r, start=min(entry, stop), end=max(entry, stop)), j=41, ft='cut')
    apex = stop+sign*h
    box = [-r, -r, min(stop, apex), r, r, max(stop, apex)]
    tip = dict(code=[4003, pi*r*hypot(r, h), box], j=45, ft='cut', rev=True,
               props=[0, 0, stop, 0, 0, sign*1000, r, round(radians(angle)*500, 4)])
    hole = layer(r, entry, stop)
    hole.update(face=41, mouth_face=41, physical_faces=[45, 41], bore_depth=6,
                nominal_bore_depth=6, issues=[], bore_through=False, axis=[0, 0, sign])
    hole['segments'][0].update(face=41, feature='cut', length=6, role='drill')
    feature = dict(type='HoleWzd', Type=22, feature='cut', codes=[41, 45],
                   Depth=0, Diameter=0, HoleDepth=6, HoleDiameter=2*r, EndCondition=0,
                   point_angle_deg=angle)
    after = dict(plate(wall, tip), holes=[hole], wizards=[feature])
    return d, after


def check(d, after):
    return stage(d, 'A', plate(), after, same_frame=True)


class PointTests(TestCase):
    def test_extremes_and_residual_on_both_feed_sides(self):
        for angle in (118, 135):
            for reverse in (True, False):
                d, part = pointed(angle, reverse)
                snapshot = deepcopy(part)
                result = check(d, part)
                self.assertEqual(result['status'], 'review_only', result.get('reason'))
                p = result['outgoing']['h']['drill_point']
                self.assertEqual(p['depth'], 6)
                self.assertEqual(p['entry'], '-Z' if reverse else '+Z')
                self.assertAlmostEqual(p['point_height'], 4.87/tan(radians(angle/2)), places=6)
                self.assertAlmostEqual(p['web'], 10-p['apex_depth'], places=6)
                self.assertIn('h', result['depth_views'])
                self.assertEqual(result['edge_plan'][0]['extent'], [0, 6] if reverse else [4, 10])
                self.assertEqual(part, snapshot)
                part['faces'].reverse()
                self.assertEqual(check(d, part), result)

    def test_min_web_is_based_on_max_diameter_min_angle_and_max_depth(self):
        d, _ = pointed()
        step = d['operations'][0]['steps'][0]
        step.update(diameter=[7.98, 8.02], depth=[16.97, 17.03], point_angle=[117, 119],
                    min_web=29)
        d['stock']['top']['size'] = [47.98, 48.02]
        self.assertIn('剩余壁厚', review(d)['reason'])
        step.update(point_angle=[134, 136])
        data = review(d)['operations'][0]['depths']['h']['pilot']
        self.assertEqual(data['min_clearance'], '29.247855986')
        self.assertEqual(data['point_height'], ['1.612064641', '1.702144014'])
        self.assertEqual(data['apex_depth'], ['18.582064641', '18.732144014'])

    def test_outward_limits_cover_across_right_angle(self):
        for a in (10, 45, 89, 90, 91, 118, 120, 135, 160, 179):
            data = point_limits(dict(diameter=[20, 20], depth=[30, 30], point_angle=[a, a]))
            lo, hi = map(float, data['point_height'])
            ref = 10/tan(radians(a/2))
            self.assertLessEqual(lo-1e-12, ref)
            self.assertGreaterEqual(hi+1e-12, ref)
            self.assertLess(hi-lo, 1.01e-9)
        self.assertEqual(point_limits(dict(diameter=[10, 10], depth=[4, 4], point_angle=[90, 90])),
                         dict(point_height=['5', '5'], apex_depth=['9', '9']))

    def test_through_breakout_zero_web_and_invalid_angles_fail(self):
        for fields in (dict(end='through', depth=None), dict(min_web=-1), dict(min_web=False),
                       dict(point_angle=[0, 90]), dict(point_angle=[120, 180]),
                       dict(point_angle=[135, 118]), dict(point_angle=118), dict(depth=[7, 7.5]),
                       dict(point_angle=[90, 90], diameter=[8, 8], depth=[5.98, 5.98])):
            d, _ = pointed()
            step = d['operations'][0]['steps'][0]
            step.update(fields)
            if step.get('depth') is None:
                del step['depth']
            self.assertEqual(review(d)['status'], 'hold', fields)

    def test_thread_depth_never_uses_the_tip_as_extra_thread_room(self):
        d, _ = pointed()
        d['operations'].append(op('tap', dict(TAP, depth=[5, 6])))
        self.assertIn('攻丝余量', review(d)['reason'])
        d['operations'][-1]['steps'][0]['depth'] = [5, 5.5]
        row = review(d)['operations'][-1]
        self.assertEqual(row['id'], 'tap')
        self.assertNotIn('apex_depth', row['depths']['h']['thread'])
        d['operations'][-1] = op('ream', REAM)
        self.assertIn('精加工区间', review(d)['reason'])

    def test_point_required_for_actual_conical_bottom_and_only_there(self):
        angular, cone = pointed()
        straight, flat = blind()
        for d, part in ((angular, flat), (straight, cone), (angular, plate())):
            self.assertEqual(check(d, part)['status'], 'hold')

    def test_unknown_wall_keeps_geometric_depth_but_no_margin(self):
        d, _ = pointed()
        del d['planes']
        self.assertIn('未知壁厚', review(d)['reason'])
        del d['operations'][0]['steps'][0]['min_web']
        check_row = review(d)['operations'][0]['depths']['h']['pilot']
        self.assertEqual(check_row['status'], 'wall_unknown')
        self.assertIn('apex_depth', check_row)
        self.assertNotIn('min_clearance', check_row)

    def test_no_cone_reuse_partial_cones_or_wrong_station(self):
        for key in ('reversed', 'diameter', 'direction', 'axis', 'angle', 'truncated', 'floor',
                    'box', 'area', 'two', 'outside', 'feature', 'missing', 'orphan', 'duplicate'):
            d, after = pointed()
            tip = after['faces'][-1]
            if key == 'reversed':
                tip['rev'] = False
            if key == 'diameter':
                tip['props'][6] += .01
            if key == 'direction':
                tip['props'][5] *= -1
            if key == 'axis':
                tip['props'][0] += .1
            if key == 'angle':
                tip['props'][7] += 1
            if key == 'truncated':
                tip['code'][2][2] += .01
            if key == 'floor':
                tip['props'][2] -= .01
            if key == 'box':
                tip['code'][2][0] += .01
            if key == 'area':
                tip['code'][1] -= .5
            if key == 'two':
                after['faces'].append(deepcopy(tip))
            if key == 'outside':
                tip['code'][2][2] = 0
            if key == 'feature':
                tip['ft'] = 'another cut'
            if key == 'missing':
                after['faces'].pop()
            if key == 'orphan':
                tip['j'] = 18
            if key == 'duplicate':
                tip['j'] = 41
            self.assertEqual(check(d, after)['status'], 'hold', key)

    def test_wizard_hole_fields_and_segment_are_verified_separately(self):
        for change in [dict(HoleDepth=6.1), dict(HoleDiameter=10), dict(point_angle_deg=120),
                       dict(Type=21), dict(type='SketchHole'), dict(EndCondition=1),
                       dict(point_angle_deg=None), dict(codes=[41]), dict(codes=[41, 45, 45])]:
            d, after = pointed()
            w = after['wizards'][0]
            w.update(change)
            self.assertEqual(check(d, after)['status'], 'hold', change)
        for change in [dict(physical_faces=None), dict(physical_faces=[41, 23]),
                       dict(mouth_face=45), dict(issues=['unknown']), dict(bore_through=None),
                       dict(bore_depth=5.5), dict(bore_depth=None), dict(face=45), dict(segments=[])]:
            d, after = pointed()
            after['holes'][0].update(change)
            self.assertEqual(check(d, after)['status'], 'hold', change)

    def test_point_angle_is_part_of_native_recheck_and_tolerances_are_not_loosened(self):
        d, part = pointed()
        d['operations'][0]['steps'][0]['point_angle'] = [118.00001, 119]
        self.assertIn('顶角超限', check(d, part)['reason'])
        _, other = pointed(135)
        self.assertEqual(compare(part, other, same_frame=True)['status'], 'hold')
        def signature():
            return opening_signature(part['wizards'], part['holes'])
        for attr in ('point_angle_deg', 'HoleDepth', 'HoleDiameter', 'Type'):
            before = signature()
            part['wizards'][0][attr] += 1
            self.assertNotEqual(signature(), before)
            part['wizards'][0][attr] -= 1
