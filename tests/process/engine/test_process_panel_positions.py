"""A common reference for two walls must survive a profile change or a flipped view."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_panel_view import _measure
from process_route import review
from .test_process_panel_stage import route, validate


def stations(side='left', form='channel'):
    plan = route(form)
    item = {'from': side, 'wall_positions': [[14.9, 15.1], [44.5, 45.5]],
            'opposite_margin': [14.8, 15.2]}
    plan['operations'][0]['steps'][0]['spans'][0] = item
    return plan, item


def spec(plan):
    return review(plan)['operations'][0]['outgoing']['slot']['dimensions']['X']


class Stations(TestCase):
    def test_two_stations_and_independent_opposite_side(self):
        plan, item = stations()
        dims = spec(plan)
        self.assertEqual(dims['station_difference'], ['29.4', '30.6'])
        self.assertEqual(dims['feasible_far_wall'], ['44.8', '45.2'])
        self.assertEqual(dims['width'], ['29.7', '30.3'])
        self.assertEqual(dims['margins'], [['14.9', '15.1'], ['14.8', '15.2']])
        plan['stock']['right']['size'] = [59.3, 60.7]
        self.assertEqual(spec(plan)['width'], ['29.4', '30.6'])
        plan['stock']['right']['size'] = [59.299, 60.7]
        self.assertIn('部分料宽', review(plan)['reason'])
        del item['opposite_margin']
        self.assertEqual(spec(plan)['width'], ['29.4', '30.6'])

    def test_near_far_and_end_are_not_interchangeable(self):
        plan, item = stations()
        for width, offset, label in [(30, -.15, '近壁'), (30.3, .15, '对侧边距'),
                                      (30.5, .35, '远壁位置')]:
            outcome = validate(plan, 'channel', width=width, offset=offset)
            self.assertIn(label, outcome['reason'])
        old = deepcopy(item)
        for key, value in [('margin', [15, 15]), ('center_shift', [0, 0]), ('width', [30, 30]),
                           ('wall_positions', [[14, 15]]), ('wall_positions', [[16, 21], [21, 23]]),
                           ('wall_positions', [[14, 15], [13, 14]]), ('opposite_margin', [0, 1])]:
            item.update(old)
            item[key] = value
            self.assertEqual(review(plan)['status'], 'hold')
            item.clear()

    def test_reversing_the_reference_reverses_stations(self):
        for side, kind in product(('right', 'left'), ('land', 'channel', 'pocket')):
            plan, _ = stations(side, kind)
            sign = 1 if side == 'left' else -1
            answer = validate(plan, kind, width=30.25, offset=.0625*sign)
            self.assertEqual(answer['status'], 'review_only', answer.get('reason'))
            actual = answer['geometry']['actual'][0]['dimensions']['X']
            self.assertEqual(actual['wall_positions'], ['14.9375', '45.1875'])
            self.assertEqual(actual['opposite_margin'], '14.8125')
            wrong = validate(plan, kind, width=30.25, offset=-.0625*sign)
            self.assertIn('近壁', wrong['reason'])

    def test_reference_is_measured_on_drawing(self):
        for side in ('left', 'right'):
            plan, _ = stations(side)
            offset = .0625 if side == 'left' else -.0625
            proof = validate(plan, 'channel', width=30.25, offset=offset)
            shape = proof['outgoing']['slot']
            targets = proof['panel_views']['plan']
            edges = {t['role']: [[p[1]/2, -p[0]/2] for p in t['segment']] for t in targets}
            rec = _measure(shape, targets, edges, False, .5)
            self.assertEqual(rec['wall_positions']['X'], [14.9375, 45.1875])
            self.assertEqual(rec['widths']['X'], 30.25)
            for key, delta in [('outerX0', .01), ('outerX1', .01), ('wallX0', -.01)]:
                bad = deepcopy(edges)
                for point in bad[key]:
                    point[1] += delta
                with self.assertRaises(ValueError):
                    _measure(shape, targets, bad, False, .5)
            del edges['outerX0']
            with self.assertRaises(ValueError):
                _measure(shape, targets, edges, False, .5)
