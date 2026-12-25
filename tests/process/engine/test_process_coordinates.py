"""Verify model-frame, entry-side and paper coordinates independently."""
from copy import deepcopy
from fractions import Fraction
from itertools import permutations
from math import dist
from unittest import TestCase

from process_coordinates import _position, check, on_paper
from process_projection import vector
from process_route import review
from process_stage import stage
from .test_process_compare import bore
from .test_process_stage import plan, plate


def hole(xy, entry='top', end='through'):
    return dict(kind='hole', end=end, entry=entry, xy=list(xy))


def spec(*items, positive='+X', mode='absolute', limit=0):
    return dict(origin='o', positive_x=positive, max_radial_error=limit, mode=mode,
                points=[dict(feature=name, xy=list(point)) for name, point in items])


def scene():
    return dict(o=hole([1, 3]), pin=hole([5, 6]), h=hole([4, 5]))


def frame(data, state=None, normal='+Z'):
    return check(data, state or scene(), {'h': ['drill']}, dict(top=normal, base='-Z'))


class CoordinatesTests(TestCase):
    def test_offset_origin_oblique_clocking_and_mirrored_side(self):
        d = spec(('h', [3.6, -.2]), positive={'toward': 'pin'})
        saved = deepcopy(d)
        r = frame(d)
        self.assertEqual(d, saved)
        self.assertEqual(r['points'][0]['coordinate_mm'], [3.6, -.2])
        self.assertFalse(r['released'])
        with self.assertRaisesRegex(ValueError, '径向差超限'):
            frame(d, normal='-Z')
        d['points'][0]['xy'][1] = .2
        self.assertEqual(frame(d, normal='-Z')['points'][0]['deviation_mm'], 0)

    def test_signed_axes_from_all_twenty_four_frames(self):
        for n, x, y in permutations('XYZ'):
            for sign in '+-':
                for side in '+-':
                    normal, along = sign+n, side+x
                    f, a = vector(normal), vector(along)
                    b = [f[1]*a[2]-f[2]*a[1], f[2]*a[0]-f[0]*a[2], f[0]*a[1]-f[1]*a[0]]
                    delta = [3*u-7*v for u, v, k in zip(a, b, 'XYZ') if k != n]
                    state = dict(o=hole([1, 3]), h=hole([1+delta[0], 3+delta[1]]))
                    out = frame(spec(('h', [3, -7]), positive=along), state, normal)
                    self.assertEqual(out['points'][0]['coordinate_mm'], [3, -7])

    def test_incremental_check_and_direction_reversals_across_stationary_move(self):
        state = dict(o=hole([10, -5]), h1=hole([13, -4]), h2=hole([13, -2]), h3=hole([2, -3]))
        controls = {name: ['drill'] for name in ('h1', 'h2', 'h3')}
        pts = [('h1', [3, 1]), ('h2', [0, 2]), ('h3', [-11, -1])]
        data = spec(*pts, mode='incremental')
        r = check(data, state, controls, {'top': '+Z'})
        self.assertEqual([p['reversed_axes'] for p in r['points']], [[], [], ['X', 'Y']])
        self.assertEqual(r['points'][2]['target'], ['-8', '2'])
        with self.assertRaisesRegex(ValueError, 'h2'):
            check(spec(*pts), state, controls, {'top': '+Z'})
        data['points'][1]['xy'][0] = .01
        data['points'][2]['xy'][0] = -11.01
        with self.assertRaisesRegex(ValueError, 'h2'):
            check(data, state, controls, {'top': '+Z'})

    def test_exact_radial_limit_all_sign_branches(self):
        for pos, nominal, radius, ok in [
                ([3, 4], [0, 0], 5, True), ([3, 4], [0, 0], 4, False),
                ([3, 4], [-3, -4], 10, True), ([3, 4], [-3, -4], 9, False),
                ([3, 4], [-3, -4], 2, False), ([3, 4], [6, 8], 5, True)]:
            self.assertEqual(_position(pos, nominal, 1, 0, 1, radius)[0], ok)
        delta, target = [1, 0], [1, 0]
        for limit, expected in [(Fraction('0.765366864730179543'), False),
                                (Fraction('0.765366864730179544'), True)]:
            self.assertEqual(_position(delta, target, 1, 1, 1, limit)[0], expected)

    def test_no_implicit_direction_or_new_datum(self):
        d = spec(('h', [3, 2]))
        for change in [dict(positive_x='+Z'), dict(mode='auto'), dict(origin='h'),
                       dict(points=[]), dict(points=d['points']*2), dict(positive_x={'toward': 'o'}),
                       dict(positive_x={'toward': 'missing'}), dict(max_radial_error=-.1)]:
            with self.assertRaises(ValueError):
                frame(dict(d, **change))
        for change in [dict(end='blind'), dict(counterbore={}), dict(entry='side')]:
            s = scene()
            s['o'].update(change)
            with self.assertRaises(ValueError):
                frame(d, s)

    def test_detect_mixed_entry_even_when_same_xy(self):
        state = scene()
        state['other'] = hole([4, 5], entry='base')
        with self.assertRaisesRegex(ValueError, '同一侧'):
            check(spec(('h', [3, 2]), ('other', [3, 2])), state, dict(h=[], other=[]),
                  dict(top='+Z', base='-Z'))

    def test_stage_rechecks_actual_centers_and_outputs_only_requested_holes(self):
        d = plan()
        d['operations'][1]['hole_coordinates'] = dict(spec(('p', [14, 0])), origin='h')
        r = review(d)
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        self.assertNotIn('hole_coordinates', r['operations'][0]['fixture'])
        incoming = plate(bore(4.87))
        after = plate(bore(4.87), bore(4.87, x=14))
        matched = stage(d, 'B', incoming, after, same_frame=True)
        self.assertEqual(matched['status'], 'review_only', matched.get('reason'))
        self.assertEqual([e['feature'] for e in matched['coordinate_edges']], ['h', 'p'])
        self.assertNotIn('edge_plan', matched)
        moved = plate(bore(4.87), bore(4.87, x=14.0001))
        held = stage(d, 'B', incoming, moved, same_frame=True)
        self.assertEqual(held['status'], 'hold')
        self.assertIn('径向差超限', held['reason'])

    def test_datum_axis_can_face_opposite_original_drill_entry(self):
        d = plan()
        d['operations'][1]['steps'][0]['entry'] = 'base'
        d['operations'][1]['hole_coordinates'] = dict(spec(('p', [14, 0])), origin='h')
        result = stage(d, 'B', plate(bore(4.87)), plate(bore(4.87), bore(4.87, x=14)),
                       same_frame=True)
        self.assertEqual(result['status'], 'review_only')
        self.assertTrue(all(e['entry'] == '-Z' and e['center'][2] == 0
                            for e in result['coordinate_edges']))

    def test_rotated_native_view_matches_visible_entrance_not_a_mirrored_neighbor(self):
        data = frame(spec(('h', [3.6, -.2]), positive={'toward': 'pin'}))
        matrix = [0, 1, 0, -1, 0, 0, 0, 0, 1, 0, 0, 0, .5, 0, 0, 0]
        found = {('+Z', k): dict(feature=k, xy_mm=[50-y/2, 20+x/2], model_center=[x, y, 1])
                 for k, (x, y) in ((k, s['xy']) for k, s in scene().items())}
        r = on_paper(data, found, matrix, 'F')
        self.assertLess(dist(r['points'][0]['coordinate_mm'], [3.6, -.2]), 1e-9)
        self.assertEqual(r['x_unit'], [-.6, .8])
        self.assertEqual(on_paper(frame(spec(('h', [3, 2]))), found, matrix, 'F')['x_unit'], [0, 1])
        shifted = deepcopy(found)
        shifted['+Z', 'h']['model_center'][0] += .00001
        with self.assertRaisesRegex(ValueError, '原生孔口'):
            on_paper(data, shifted, matrix, 'F')
        found['+Z', 'h']['xy_mm'][0] += .1
        with self.assertRaisesRegex(ValueError, '纸面'):
            on_paper(data, found, matrix, 'F')
        del found['+Z', 'pin']
        with self.assertRaisesRegex(ValueError, '缺少'):
            on_paper(data, found, matrix, 'F')
