"""Independent two-ball readings, contact geometry, datum binding and native evidence."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
from math import sqrt
from unittest import TestCase

from process_ball_gauge import infer, on_paper, predict
from process_chain import bounds
from process_route import review
from process_stage import stage
from .test_process_compare import bore
from .test_process_stage import plan, plate
from .test_process_through import route


def ball(d, h):
    return dict(diameter=[d, d], top_depth=[h, h])


def sample(**changes):
    options = dict(feature='h', contact='opposed_in_diameter', near=ball(5.31, .5),
                   far=ball(6, 4.055), zero_correction=[-.2, .2])
    options['from'] = 'base'
    options.update(changes)
    data = plan()
    data['operations'][0]['ball_gauge'] = options
    return data


def bind(data):
    return stage(data, 'A', plate(), plate(bore(4.875)), same_frame=True)


class TwoBalls(TestCase):
    def test_inverse_and_forward_use_the_actual_poles(self):
        # 9.75 - 5.655 = 4.095 radially, 3.9 axially. Sphere-centre distance 5.655.
        record = review(sample())['operations'][0]['fixture']['ball_gauge']
        r = record['inferred']
        self.assertEqual(r['diameter'], ['9.75']*2)
        self.assertEqual(r['center_difference'], ['3.9']*2)
        self.assertEqual(r['top_difference'], ['3.555']*2)
        self.assertEqual(r['center_depths'], [['2.955', '3.355'], ['6.855', '7.255']])
        self.assertFalse(record['contact_verified'])
        self.assertFalse(record['released'])
        pred = predict(9.75, r['balls'], Fraction(10))
        self.assertEqual(pred['over_balls'], ['9.555']*2)
        self.assertEqual(pred['center_difference'], r['center_difference'])

    def test_same_zero_does_not_widen_diameter_but_can_lose_contact(self):
        for v in (0, 1, 2.5):
            d = sample(zero_correction=[-v, v])
            self.assertEqual(bind(d)['ball_gauge']['inferred']['diameter'], ['9.75']*2)
        for v in ([-3.155, 0], [0, 2.925], [-5, 5]):
            self.assertIn('接点', review(sample(zero_correction=v))['reason'])
        self.assertEqual(bind(sample(near=ball(5.31, -.5), far=ball(6, 3.055)))['status'],
                         'review_only')

    def test_interval_limits_match_independent_corner_enumeration(self):
        a, b = [5.308, 5.312], [5.998, 6.002]
        x, y = [.498, .502], [4.053, 4.057]
        r = infer(dict(diameter=a, top_depth=x), dict(diameter=b, top_depth=y),
                  bounds([-.1, .1]), bounds([10, 10]))
        values = []
        for p, q, i, j in product(a, b, x, y):
            radius_sum = (p+q)/2
            delta = j+q/2-i-p/2
            values.append(radius_sum+sqrt(radius_sum**2-delta**2))
        lo, hi = map(float, r['diameter'])
        self.assertLessEqual(lo, min(values))
        self.assertGreaterEqual(hi, max(values))
        self.assertLess(min(values)-lo, 1.1e-12)
        self.assertLess(hi-max(values), 1.1e-12)

    def test_boundaries_too_close_for_contact_or_entry(self):
        for args in (dict(near=ball(5.31, .5), far=ball(6, 5.81)),
                     dict(far=ball(6, .5)), dict(far=ball(4, 1)),
                     dict(far=ball(6, 5.809)), dict(near=ball(0, -2)),
                     dict(near=ball(True, .5)), dict(contact='assumed'),
                     dict(near=dict(diameter=[5, 5], center_depth=[3, 3])),
                     dict(zero_correction=[.2, -.2])):
            with self.subTest(args=args):
                self.assertEqual(review(sample(**args))['status'], 'hold')
        for d, t in ((5, 10), (6, 10), (11.31, 10), (9.75, 3.9), (11.309, 10)):
            with self.assertRaises(ValueError):
                predict(d, [[5.31]*2, [6]*2], Fraction(str(t)))

    def test_one_bad_extreme_blocks_the_route_even_if_nominal_is_inside(self):
        d = sample(far=dict(diameter=[6, 6], top_depth=[4.055, 4.12]))
        check = review(d)
        self.assertEqual(check['status'], 'hold')
        self.assertIn('反算孔径', check['reason'])
        self.assertEqual(check['pending'], ['B'])
        self.assertNotIn('ball_gauge', review(plan())['operations'][0]['fixture'])

    def test_only_a_current_plain_through_hole_between_known_planes(self):
        for change in ('unlisted', 'wrong_axis', 'no_wall', 'old', 'blind', 'step', 'thread'):
            d = sample()
            op = d['operations'][0]
            if change == 'unlisted':
                op['ball_gauge']['from'] = 'top'
            if change == 'wrong_axis':
                op['inspect_from'] = ['side']
                op['ball_gauge']['from'] = 'side'
            if change == 'no_wall':
                d['planes'].pop('base')
            if change == 'old':
                d['operations'][1]['ball_gauge'] = op.pop('ball_gauge')
            if change == 'blind':
                op['steps'][0].update(end='blind', depth=[9, 9])
            if change == 'step':
                op['steps'].append(dict(method='counterbore', feature='h', entry='top',
                                        diameter=[12, 12], depth=[2, 3]))
            if change == 'thread':
                op['steps'].append(dict(method='tap', feature='h', entry='top',
                                        size='M11', end='through'))
            with self.subTest(change=change):
                self.assertIn('双球', review(d)['reason'])

    def test_same_pair_of_rims_is_reused_for_drill_travel_and_measurement(self):
        d = route()
        d['operations'][0]['ball_gauge'] = sample()['operations'][0]['ball_gauge']
        before = deepcopy(d)
        r = bind(d)
        self.assertEqual(r['status'], 'review_only')
        self.assertEqual(len(r['through_edges']), 2)
        self.assertIn('h', r['breakthrough'])
        self.assertEqual(r['ball_gauge']['end'], '-Z')
        self.assertEqual(d, before)
        self.assertNotIn('ball_gauge', r['outgoing']['h'])

    def test_model_does_not_overwrite_the_gauge_interval(self):
        data = sample()
        r = stage(data, 'A', plate(), plate(bore(4.87)), same_frame=True)
        g = r['ball_gauge']
        self.assertEqual(g['model']['diameter'], '9.74')
        self.assertEqual(g['inferred']['diameter'], ['9.75']*2)
        self.assertNotIn('breakthrough', r)
        self.assertEqual(len(r['through_edges']), 2)

    def test_native_depth_reference_changes_sign_and_does_not_change_entry(self):
        opening = dict(feature='h', view='F', entry='+Z', shared_cylinder=True,
                       mouth_center=[0, 0, 11], exit_center=[0, 0, 1],
                       diameter_mm=9.75, wall_mm=10)
        data = sample()
        g = bind(data)['ball_gauge']
        a = on_paper(g, [opening])
        self.assertEqual(a['reference_rim'], 'exit')
        self.assertEqual(a['center_stations'][0], ['3.955', '4.355'])
        op = data['operations'][0]
        op['inspect_from'] = ['top']
        op['ball_gauge']['from'] = 'top'
        b = on_paper(bind(data)['ball_gauge'], [opening])
        self.assertEqual(b['reference_rim'], 'mouth')
        self.assertEqual(b['center_stations'][0], ['7.645', '8.045'])
        self.assertFalse(b['contact_verified'])
        for bad in ([], [opening]*2, [dict(opening, shared_cylinder=False)],
                    [dict(opening, diameter_mm=9.749)], [dict(opening, wall_mm=9.9)],
                    [dict(opening, entry='+X')]):
            with self.assertRaises(ValueError):
                on_paper(g, bad)
