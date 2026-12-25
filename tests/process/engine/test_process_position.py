"""Exact left-end placement against finite stock profiles."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
from unittest import TestCase

from process_allowance import allowance
from process_position import _remaining


def profile(rough, finish, radial=0, **extra):
    return dict(kind='position', units='mm', max_offset_mm=0,
                rough=dict(outer=rough), finish=dict(outer=finish),
                end_min_mm=dict(left=0, right=0), radial_min_mm=dict(outer=radial), **extra)


def stepped():
    p = profile([[14, 38, 38], [37, 26, 26], [56, 18, 18]],
                [[10, 34, 34], [30, 22, 22], [48, 14, 14]], 1.5,
                minimum_shoulder_mm=1, setting=dict(increment_mm=.1, error_mm=[-.1, .2]))
    p.update(max_offset_mm=.2, end_min_mm=dict(left=1, right=1))
    return p


class PositionTests(TestCase):
    def test_balance_includes_the_first_shoulder(self):
        p = stepped()
        old = deepcopy(p)
        r = allowance(p)
        self.assertEqual(old, p)
        self.assertEqual(allowance(p), r)
        self.assertFalse(r['applied'] or r['approved'] or r['released'])
        self.assertEqual(r['status'], 'review_only')
        self.assertEqual(r['left_windows_mm'], [['1', '3']])
        self.assertEqual([v['left_mm'] for v in r['shoulder_limits']], ['3', '6'])
        s = r['setting']
        self.assertEqual(s['choices'][0]['commands_mm'], ['1.1', '2.8'])
        self.assertEqual(s['suggested_left_mm'], '1.9')
        self.assertEqual(s['remaining_shift_mm'], '0.8')
        check = r['verification']
        self.assertEqual(check['end_stock_mm'], dict(left=['1.8', '2.1'], right=['5.9', '6.2']))
        self.assertEqual([u['axial_mm'] for u in check['shoulders']], [['1.9', '2.2'], ['4.9', '5.2']])

    def test_bore_shoulder_faces_left(self):
        p = profile([[10, 24, 24]], [[6, 20, 20]], minimum_shoulder_mm=1)
        p['rough']['inner'] = [[4, 12, 12], [10, 8, 8]]
        p['finish']['inner'] = [[2, 14, 14], [6, 10, 10]]
        p['radial_min_mm']['inner'] = 1
        out = allowance(p)
        self.assertEqual(out['left_windows_mm'], [['3', '4']])
        limit, = out['shoulder_limits']
        self.assertEqual(limit['relation'], 'at_least')
        p['end_min_mm']['right'] = 1.1
        self.assertEqual(allowance(p)['issues'][0]['kind'], 'axial_conflict')

    def test_cone_restricts_shift_at_the_far_end_of_the_finished_span(self):
        p = profile([[8, 34, 22]], [[2, 24, 24]], 2,
                    setting=dict(increment_mm=.1, error_mm=[0, 0]))
        p['max_offset_mm'] = .5
        r = allowance(p)
        self.assertEqual(r['left_windows_mm'], [['0', '4/3']])
        self.assertEqual(r['setting']['suggested_left_mm'], '0.7')
        self.assertEqual(r['setting']['remaining_shift_mm'], '19/30')
        self.assertEqual(r['verification']['sections'][0]['radial_mm'][0], '2.475')

    def test_opposed_tapers_constrain_both_sides(self):
        p = profile([[6, 20, 26]], [[2, 20, 20]], .5)
        p['rough']['inner'] = [[6, 4, 10]]
        p['finish']['inner'] = [[2, 10, 10]]
        p['radial_min_mm']['inner'] = 1
        out = allowance(p)
        self.assertEqual(out['left_windows_mm'], [['1', '2']])
        p['max_offset_mm'] = .25
        self.assertEqual(allowance(p)['left_windows_mm'], [['1.5', '1.5']])
        p['max_offset_mm'] = '0.250000000000000001'
        self.assertEqual(allowance(p)['issues'], [dict(kind='radial_conflict')])

    def test_separate_positions_exclude_middle_of_blank(self):
        p = profile([[4, 22, 22], [8, 10, 10], [12, 22, 22]], [[2, 18, 18]], 1,
                    setting=dict(increment_mm=.25, error_mm=[-.25, .25]))
        out = allowance(p)
        self.assertEqual(out['left_windows_mm'], [['0', '2'], ['8', '10']])
        self.assertEqual(out['excluded_open'], [dict(rough='outer2', finish='outer1', left_mm=['2', '8'])])
        self.assertEqual(out['setting']['suggested_left_mm'], '1')
        self.assertEqual(len(out['unmatched_shoulders']), 2)
        p['minimum_shoulder_mm'] = 0
        incomplete = allowance(p)
        self.assertEqual(incomplete['issues'][0]['kind'], 'shoulder_mapping')
        self.assertEqual(incomplete['status'], 'hold')
        self.assertNotIn('verification', incomplete)

    def test_open_intervals_leave_a_single_exact_position(self):
        p = profile([[3, 16, 16], [5, 20, 20], [8, 16, 16]], [[2, 18, 18]],
                    setting=dict(increment_mm=1, error_mm=[0, 0]))
        r = allowance(p)
        self.assertEqual(r['left_windows_mm'], [['3', '3']])
        self.assertEqual(r['setting']['remaining_shift_mm'], '0')
        for step, error in [(2, [0, 0]), (1, [-.001, .001])]:
            p['setting'].update(increment_mm=step, error_mm=error)
            r = allowance(p)
            self.assertEqual(r['issues'], [dict(kind='no_setting')])
            self.assertEqual(r['left_windows_mm'], [['3', '3']])
            self.assertNotIn('suggested_left_mm', r['setting'])

    def test_unions_keep_equality_only_outside_every_open_interval(self):
        sections = [(5, 9), (1, 4), (2, 3), (4, 5), (-1, 1), (9, 11), (5, 9)]
        self.assertEqual(list(_remaining(0, 10, sections)), [(1, 1), (4, 4), (5, 5), (9, 9)])
        self.assertEqual(list(_remaining(1, 1, sections)), [(1, 1)])
        self.assertEqual(list(_remaining(5, 6, sections+[(3, 7)])), [])

    def test_no_virtual_hole_in_solid(self):
        p = profile([[8, 24, 24]], [[6, 20, 20]])
        p['rough']['inner'] = [[8, 8, 8]]
        self.assertEqual(allowance(p)['issues'][0]['kind'], 'bore_in_solid')
        del p['rough']['inner']
        p['finish']['inner'] = [[6, 8, 8]]
        p['setting'] = dict(increment_mm=1, error_mm=[0, 0])
        self.assertTrue(allowance(p)['verification']['bore_deferred'])
        p['radial_min_mm']['inner'] = 0
        with self.assertRaises(ValueError):
            allowance(p)

    def test_cross_check_every_shift_against_direct_profile_review(self):
        for a, b, gap in product([16, 22], [20, 25], [0, 1]):
            p = profile([[3, 20, a], [8, b, 24], [12, 16, 24]],
                        [[2, 14, 18], [5, 16, 16]], gap)
            windows = [list(map(Fraction, x)) for x in allowance(p)['left_windows_mm']]
            for k in range(29):
                x = k/4
                direct = allowance(dict(kind='turning', units='mm', rough=p['rough'], finish=p['finish'],
                                        max_offset_mm=0, left_mm=[x, x]))
                admissible = not direct['issues'] and all(Fraction(s['radial_mm'][0]) >= gap
                                                         for s in direct['sections'])
                self.assertEqual(admissible, any(lo <= x <= hi for lo, hi in windows))

    def test_invalid_or_unbound_inputs(self):
        for patch in [dict(end_min_mm=[0, 2]), dict(end_min_mm=dict(left=1, right=-1)),
                      dict(radial_min_mm={}), dict(radial_min_mm=dict(outer=-.1)),
                      dict(units='inch'), dict(max_offset_mm=-1), dict(minimum_shoulder_mm=-1),
                      dict(setting={}), dict(setting=dict(increment_mm=0, error_mm=[0, 0])),
                      dict(setting=dict(increment_mm=.5, error_mm=[.1, .2])),
                      dict(left_mm=[5, 7])]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                allowance(dict(stepped(), **patch))
        with self.assertRaises(ValueError):
            allowance(stepped(), {})
