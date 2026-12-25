"""Apex-referenced keyseat setting. Compare with independently constructed circles."""
from copy import deepcopy
from itertools import product
from math import radians, sin
from unittest import TestCase

from process_chain import bounds
from process_route import review
from process_stage import stage
from .test_process_shaft import plan, shaft


def route():
    d = plan()
    first, last = d['operations']
    first['locate'] = ['base', 'shaft']
    step = first['steps'][0]
    step.update(depth=[4.2, 4.4], vee_setting=dict(opening='+Y', included_deg=90, height=[30.04, 30.05]))
    return d


class VeeSettingTests(TestCase):
    def test_same_diameter_enters_both_terms_of_each_tangent(self):
        d = route()
        original = deepcopy(d)
        a, b = review(d)['operations']
        self.assertEqual(d, original)
        slot = a['outgoing']['K']
        v = slot['vee_setting']
        self.assertEqual(v['target'], ['4.2', '4.4'])
        self.assertEqual(v['target_measure'], 'depth')
        self.assertEqual(v['opening'], '+Y')
        for key, width in [('depth', .130710678119), ('across_shaft', .030710678119),
                           ('axis_to_floor', .080710678119)]:
            x, y = bounds(slot[key])
            self.assertAlmostEqual(float(y-x), width, places=11)
        self.assertEqual(slot['original'], slot['depth'])
        check = b['changes'][0]['slot_check']
        self.assertEqual(check['specified_height'], v['height'])
        self.assertNotIn('permitted_original', check)
        self.assertAlmostEqual(float(check['result'][0]), 4.035832585698)
        self.assertAlmostEqual(float(check['result'][1]), 4.124543263817)

    def test_exact_sixty_degree_boundary_both_references(self):
        d = route()
        step, last = [op['steps'][0] for op in d['operations']]
        step['vee_setting'].update(included_deg=60, height=[38.375, 38.385])
        step['depth'] = [4.215, 4.375]
        last.update(slot_target=dict(feature='K', across_shaft=[23.879, 23.997]))
        a, b = review(d)['operations']
        self.assertEqual(a['outgoing']['K']['across_shaft'], ['24.125', '24.185'])
        self.assertEqual(a['outgoing']['K']['vee_setting']['permitted_height'], ['38.375', '38.385'])
        self.assertEqual(b['changes'][0]['slot_check']['permitted_height'], ['38.375', '38.385'])
        del step['depth']
        step['across_shaft'] = [24.125, 24.185]
        self.assertEqual(review(d)['status'], 'review_only')
        step['vee_setting']['height'][0] = '38.374999999999999999'
        self.assertIn('对刀高度', review(d)['reason'])

    def test_worst_case_after_two_diameter_changes_matches_all_corners(self):
        for flip, measure in product([False, True], ['depth', 'across_shaft']):
            d = route()
            first, finish = d['operations']
            step, last = first['steps'][0], finish['steps'][0]
            angles = [89.98, 90.06]
            height = [30.04, 30.05]
            step['vee_setting'].update(included_deg=angles)
            if flip:
                del step['depth']
                step['across_shaft'] = [24.1, 24.2]
            mid = dict(deepcopy(finish), id='rough', steps=[
                dict(method='turn', feature='shaft', diameter=[28.13, 28.21], max_offset=.01)])
            d['operations'].insert(1, mid)
            last.update(max_offset=.002, slot_target={'feature': 'K', measure:
                        [4, 4.16] if measure == 'depth' else [23.8, 24.1]})
            values = []
            for od, deg, h, r, t, x, y in product([28.4, 28.5], angles, height, [28.13, 28.21],
                                                  [28.008, 28.024], [-.01, .01], [-.002, .002]):
                center = od/2/sin(radians(deg/2))
                cut = center + od/2 - h
                ground = cut-(od-r)/2+x-(r-t)/2+y
                values.append(ground if measure == 'depth' else t-ground)
            report = review(d)
            self.assertEqual(report['status'], 'review_only', report.get('reason'))
            check = report['operations'][-1]['changes'][0]['slot_check']
            self.assertEqual(check['max_radial_shift'], '0.012')
            for expected, got in zip((min(values), max(values)), check['result']):
                self.assertAlmostEqual(expected, float(got), places=12)

    def test_individually_possible_but_impossible_on_the_same_blank(self):
        d = route()
        for floor in (9.93, 9.92):
            formed = shaft(floor=floor)
            r = stage(d, 'slot', shaft(), formed, same_frame=True)
            f = stage(d, 'finish', formed, shaft(28.016, floor), same_frame=True)
            for result in [r, f]:
                if floor == 9.93:
                    self.assertEqual(result['status'], 'review_only', result.get('reason'))
                else:
                    self.assertIn('不能同时', result['reason'])

    def test_too_tight_at_cut_or_final_diameter(self):
        d = route()
        step, last = [op['steps'][0] for op in d['operations']]
        step['depth'] = [4.246, 4.348]
        self.assertIn('不能保证', review(d)['reason'])
        step['depth'] = [4.2, 4.4]
        last['slot_target']['depth'] = [4.04, 4.16]
        r = review(d)
        self.assertEqual(r['failed'], 'finish')
        self.assertIn('对刀高度', r['reason'])
        self.assertEqual(r['operations'][0]['outgoing']['K']['offset_sum'], '0')

    def test_setup_is_not_a_general_waiver_for_clashes(self):
        for change in [dict(locate=['h']), dict(clamp=['shaft']), dict(locate=['shaft', 'h'])]:
            d = route()
            d['operations'][0].update(change)
            self.assertEqual(review(d)['status'], 'hold', change)
        for change in [dict(opening='-Y'), dict(included_deg=180), dict(included_deg=0),
                       dict(included_deg=[91, 89]), dict(height=30.04), dict(height=[-1, 1]),
                       dict(point='axis')]:
            d = route()
            d['operations'][0]['steps'][0]['vee_setting'].update(change)
            self.assertEqual(review(d)['status'], 'hold', change)
        d = route()
        del d['operations'][0]['steps'][0]['vee_setting']
        self.assertIn('装夹', review(d)['reason'])

    def test_sliding_vee_cannot_use_fixed_height_formula(self):
        d = route()
        first = d['operations'][0]
        first['restraint'] = dict(required=['Tx', 'Tz'], floating={'V': dict(slide=[0, 1, 0])},
                                  contacts=[dict(on='base', at=[0, 0, 0], normal=[0, 0, 1])] + [
                                      dict(on='shaft', at=[x, -10.05, 0], normal=[-x, 10.05, 0],
                                           support='V') for x in (-10.05, 10.05)])
        r = review(d)
        self.assertEqual(r['status'], 'hold')
        self.assertIn('浮动支承', r['reason'])

    def test_restraint_and_location_errors_refer_to_same_fixture(self):
        d = route()
        op = d['operations'][0]
        op['location_errors'] = dict(tangent=dict(work='K', on='shaft', locator='vee', datum='shaft',
                                                   point='minus', included_deg=[90, 90], direction_deg=0))
        op['restraint'] = dict(required=['Tx', 'Ty', 'Tz'], contacts=[
            dict(on='base', at=[0, 0, 0], normal=[0, 0, 1]),
            dict(on='shaft', at=[10.05, -10.05, 0], normal=[-1, 1, 0]),
            dict(on='shaft', at=[-10.05, -10.05, 0], normal=[1, 1, 0])])
        r = review(d)
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        op['location_errors']['tangent']['included_deg'] = 120
        self.assertIn('不一致', review(d)['reason'])
        op['restraint']['contacts'][1]['at'] = [-10.05, 10.05, 0]
        self.assertIn('背侧', review(d)['reason'])

    def test_ideal_support_contacts_accept_irrational_coordinates_but_not_a_wrong_angle(self):
        d = route()
        op = d['operations'][0]
        step = op['steps'][0]
        step['vee_setting'].update(included_deg=60, height=[38.375, 38.385])
        y = -28.45/4
        op.update(locate=['shaft'], restraint=dict(required=['Tx', 'Ty'], contacts=[
            dict(on='shaft', at=[x, y, 0], normal=[-x, -y, 0])
            for x in [y*3**.5, -y*3**.5]]))
        r = review(d)
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        step['vee_setting'].update(included_deg=90, height=[30.04, 30.05])
        self.assertIn('方位', review(d)['reason'])

    def test_enclosure_is_not_an_extra_allowance_on_readback(self):
        from process_vee import verify_floor
        spec = dict(included_deg=[90, 90], height=[34.6, 34.6])
        with self.assertRaisesRegex(ValueError, '不能同时'):
            verify_floor('key', spec, 32, '11.972583002030479')
        spec.update(included_deg=[60, 60], height=[44, 44])
        verify_floor('key', spec, 32, 12)
