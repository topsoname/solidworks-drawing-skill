"""Read a setup as seen on the machine, with the actual entry end facing the reader."""
import math
from itertools import product
from types import SimpleNamespace
from unittest import TestCase

from process_projection import DIRECTIONS, correction, frames, vector
from process_route import review
from process_views import view_plan, _model_range, _orientation
from .test_process_stage import sleeve


def matrix(frame):
    return [vector(v)[i] for i in range(3) for v in frame] + [.15, .15, .03, 1.2, 0, 0, 0]


class SetupViewTests(TestCase):
    def test_magnification_respects_complete_view_set(self):
        for length, d in [(5.4, .02), (8, .05), (13.5, .05), (14, .1), (26, .1), (27, .1), (27.1, .2)]:
            plan = view_plan([length]*3)
            self.assertEqual(plan['denominator'], d)
            positions = plan['centers']
            self.assertAlmostEqual(positions['F'][0]-positions['R'][0], length/d+80)
            self.assertAlmostEqual(positions['F'][1]-positions['U'][1], length/d+80)
        self.assertEqual(view_plan([26]*3, dict(k='-Y'))['denominator'], .2)

    def test_extrema_use_real_solid_and_support_multiple_bodies(self):
        def body(a, b):
            def extreme(x, y, z):
                direction = (x, y, z)
                point = b if 1 in direction else a
                return (True, *point)
            return SimpleNamespace(GetExtremePoint=extreme)
        first = body([-.01, 0, .02], [.07, .08, .04])
        second = body([.02, .01, -.04], [.05, .1, -.02])
        span, center = _model_range([first, second])
        self.assertEqual(span, [80., 100., 80.])
        for actual, expected in zip(center, [.03, .05, 0]):
            self.assertAlmostEqual(actual, expected)
        for bad in [[], [body([.02]*3, [.01]*3)], [body([0]*3, [float('nan')]*3)],
                    [SimpleNamespace(GetExtremePoint=lambda *args: False)]]:
            with self.assertRaises(ValueError):
                _model_range(bad)

    def test_all_24_mounts_preserve_handedness_and_actual_end(self):
        seen = set()
        for front, up in product(DIRECTIONS, repeat=2):
            if front[-1] == up[-1]:
                continue
            setup = dict(front=front, up=up)
            entries = {str(i): v for i, v in enumerate(DIRECTIONS)}
            plan = view_plan([89, 151, 37], entries, setup)
            f = plan['basis']
            seen.add(f['F'])
            self.assertEqual(set(f), set('FRUBLD'))
            self.assertEqual(f['F'][1:], (up, front))
            for role, basis in f.items():
                x, y, n = map(vector, basis)
                self.assertEqual(tuple(x[(i+1)%3]*y[(i+2)%3]-x[(i+2)%3]*y[(i+1)%3]
                                       for i in range(3)), n)
                self.assertEqual(plan['model_views'][role], DIRECTIONS[basis[2]])
                _orientation(role, matrix(basis), basis)
                self.assertEqual(correction(matrix(basis), basis), 0)
            for k, name in plan['feature_views'].items():
                self.assertEqual(entries[k], f[name][2])
            self.assertEqual(f['R'][1], f['F'][1])
            self.assertEqual(f['U'][0], f['F'][0])
            self.assertEqual(f['B'][1], f['F'][1])
            self.assertEqual(f['D'][0], f['F'][0])
            self.assertEqual(f['L'][1], f['F'][1])
        self.assertEqual(len(seen), 24)

    def test_vertical_drill_and_horizontal_sleeve_use_different_facing_views(self):
        drill = view_plan([130, 80, 22], {'blind': '+Z'}, dict(front='-Y', up='+Z'))
        self.assertEqual(drill['basis']['F'], ('+X', '+Z', '-Y'))
        self.assertEqual(drill['feature_views']['blind'], 'U')
        self.assertEqual(drill['model_views'], dict(F='D', R='R', U='F'))
        bore = view_plan([50, 50, 110], {'bore': '+Z'}, dict(front='-X', up='+Y'))
        self.assertEqual(bore['basis']['F'], ('+Z', '+Y', '-X'))
        self.assertEqual(bore['feature_views']['bore'], 'R')
        self.assertEqual(bore['centers'], view_plan([110, 50, 50])['centers'])

    def test_roll_cannot_be_accepted_from_view_normal_alone(self):
        default = matrix(frames()['F'])
        basis = frames(dict(front='+Z', up='-X'))['F']
        with self.assertRaises(ValueError):
            _orientation('F', default, basis)
        self.assertAlmostEqual(abs(correction(default, basis)), math.pi/2)
        with self.assertRaises(ValueError):
            correction(default, frames()['L'])
        # A reflected image is not a valid rotation, even with the correct normal.
        default[0] = -1
        with self.assertRaises(ValueError):
            _orientation('F', default)

    def test_reverse_mount_changes_projection_order_without_changing_route(self):
        plan = view_plan([210, 60, 29], {'hole': '-Z', 'opposite': '+Z'},
                         dict(front='-Z', up='-X'))
        self.assertEqual(plan['feature_views'], dict(hole='F', opposite='B'))
        self.assertEqual(set(plan['centers']), set('FRUB'))
        self.assertLess(plan['centers']['B'][0], plan['centers']['R'][0])
        self.assertLess(plan['centers']['R'][0], plan['centers']['F'][0])
        self.assertEqual(plan['centers']['U'][0], plan['centers']['F'][0])

    def test_invalid_setup_fails_before_native_work(self):
        for spec in (None, 'top', {}, dict(front='upper', up='+Z'), dict(front='+Y', up='-Y'),
                     dict(front='+Y', up='+Y'), dict(front=['+Z'], up='+X'), dict(up='-X')):
            data = sleeve()
            data['operations'][1]['setup_view'] = spec
            r = review(data)
            self.assertEqual(r['failed'], 'finish')
            self.assertNotIn('setup_view', r['operations'][0]['fixture'])

    def test_setup_is_local_to_one_operation(self):
        data = sleeve()
        data['operations'][0]['setup_view'] = dict(front='-Z', up='+Y')
        a, b = review(data)['operations']
        self.assertEqual(a['fixture']['setup_view'], dict(front='-Z', up='+Y'))
        self.assertNotIn('setup_view', b['fixture'])

    def test_facing_left_and_bottom_do_not_insert_an_unneeded_opposite_view(self):
        mount = dict(front='+X', up='+Y')
        plan = view_plan([184, 148, 48], dict(p='+Z', q='-Y'), mount)
        self.assertEqual(plan['feature_views'], {'p': 'L', 'q': 'D'})
        self.assertEqual(set(plan['centers']), set('FLD'))
        self.assertLess(plan['centers']['F'][0], plan['centers']['L'][0])
        self.assertLess(plan['centers']['F'][1], plan['centers']['D'][1])
        both = view_plan([184, 148, 48], dict(p='+Z', q='-Z'), mount)
        self.assertEqual(set(both['centers']), set('FRUL'))

    def test_only_verified_straight_sleeve_drops_redundant_projection(self):
        setup = dict(front='-X', up='+Y')
        rows = dict(a=dict(end='-Z'), b=dict(end='+Z'),
                    h=dict(diameter=60, center=[0, 0], axis='Z', entry_evidence='record'),
                    body=dict(diameter=108, center=[0, 0], axis='Z'),
                    slot=dict(axis_to_floor=34))
        def select(front=setup):
            return view_plan([108, 108, 24], {'hole': '+Z'}, front, rows)
        self.assertEqual(set(select()['centers']), set('FR'))
        self.assertEqual(set(select(dict(front='-Y', up='+Z'))['centers']), set('UF'))
        self.assertEqual(set(select(None)['centers']), set('FRU'))
        self.assertEqual(set(select(dict(front='+Z', up='+Y'))['centers']), set('FRU'))
        rows['h']['center'] = [1, 0]
        self.assertEqual(set(select()['centers']), set('FRU'))
        rows['h'].update(center=[0, 0], counterbore={})
        self.assertEqual(set(select()['centers']), set('FRU'))
