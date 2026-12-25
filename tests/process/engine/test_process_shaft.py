"""External through keyseats, real measuring endpoints and retained shaft arcs."""
from copy import deepcopy
from itertools import product
from math import asin, degrees, pi, sqrt
from unittest import TestCase

from process_chain import bounds, number, pair
from process_edges import matches
from process_route import review
from process_stage import stage
from .test_process_compare import bore, plane, report
from .test_process_stage import sleeve


def shaft(d=28.45, floor=None, width=8):
    r, half = d/2, width/2
    y = sqrt(r*r-half*half) if floor is not None else r
    angle = asin(half/r) if floor is not None else 0
    wall = dict(bore(r, clipped=2*r*angle*10), rev=False)
    wall['code'][2][4] = y
    faces = [wall, bore(6.)]
    area = pi*(r*r-36)
    if floor is not None:
        height = y-floor
        area -= angle*r*r - half*y + height*width
        faces.append(plane([0, 1, 0], [-half, floor, 0, half, floor, 10], width*10))
        for sign in [-1, 1]:
            x = sign*half
            faces.append(plane([-sign, 0, 0], [x, floor, 0, x, y, 10], height*10))
    s = report(*faces)
    for i, z in enumerate((0, 10)):
        s['faces'][i] = plane([0, 0, 2*i-1], [-r, -r, z, r, y, z], area)
    return s


def plan():
    d = sleeve()
    d['stock']['shaft']['diameter'] = [28.4, 28.5]
    d['stock']['h']['diameter'] = [12, 12]
    first = dict(method='keyseat', feature='K', shaft='shaft', direction='+Y',
                 width=[7.98, 8.02], depth=[4.246, 4.348])
    finish = dict(method='grind_od', feature='shaft', max_offset=0, diameter=[28.008, 28.024],
                  slot_target=dict(feature='K', depth=[4, 4.16]))
    for op, step in zip(d['operations'], [first, finish]):
        op.update(steps=[step], locate=['base', 'h'], shaft_view='top', highlight='red_thick',
                  inspect_from=['shaft', 'K'])
    return d


class ShaftTests(TestCase):
    def test_depth_keeps_the_original_tangent_reference(self):
        d = plan()
        frozen = deepcopy(d)
        a, b = review(d)['operations']
        self.assertEqual(d, frozen)
        k = a['outgoing']['K']
        self.assertEqual(k['depth'], ['4.246', '4.348'])
        self.assertEqual(k['across_shaft'], ['24.052', '24.254'])
        self.assertEqual(k['axis_to_floor'], ['9.852', '10.004'])
        c = b['changes'][0]
        self.assertEqual(c['slot_check']['permitted_original'], k['depth'])
        self.assertEqual(c['dependent_keyseat']['depth'], ['4', '4.16'])
        self.assertEqual(b['control'], {'shaft': ['grind_od']})
        self.assertIn('K', b['context_only'])
        self.assertNotIn('K', b['depths'])

    def test_shaft_measured_from_opposite_tangent(self):
        d = plan()
        d['stock']['shaft']['diameter'] = [26.317, 26.4]
        a, b = [op['steps'][0] for op in d['operations']]
        del a['depth']
        a.update(across_shaft=[21.0505, 21.1585], direction='-X')
        b.update(diameter=[25.979, 26], slot_target=dict(feature='K', across_shaft=[20.84, 21]))
        result = review(d)['operations'][1]['changes'][0]
        self.assertEqual(result['slot_check']['permitted_original'], ['21.0505', '21.1585'])
        self.assertEqual(result['slot_check']['result'], ['20.84', '21'])

    def test_opposite_measure_changes_the_sign_of_the_cut_dimension(self):
        d = plan()
        d['stock']['shaft']['diameter'] = [25.216, 25.3]
        a, b = [op['steps'][0] for op in d['operations']]
        a.update(depth=[3.95, 4.041])
        b.update(diameter=[24.986, 25], case_depth='solve', case_target=[.9, 1.1],
                 slot_target=dict(feature='K', across_shaft=[21.06, 21.2]))
        c = review(d)['operations'][1]['changes'][0]
        self.assertEqual(c['slot_check']['permitted_original'], ['3.95', '4.041'])
        self.assertEqual(c['slot_check']['result'], ['21.06', '21.2'])
        self.assertEqual(c['case_check']['permitted_initial'], ['1.057', '1.208'])
        a['depth'][1] += .001
        self.assertIn('键槽尺寸超限', review(d)['reason'])

    def test_independent_corner_enumeration_all_four_references(self):
        for original, measure in product(['depth', 'across_shaft'], repeat=2):
            d = plan()
            a, b = [op['steps'][0] for op in d['operations']]
            a.pop('depth')
            a[original] = [4.26, 4.32] if original == 'depth' else [24.11, 24.19]
            rough = deepcopy(d['operations'][1])
            rough['id'] = 'intermediate'
            rough['steps'] = [dict(method='turn', feature='shaft', diameter=[28.1, 28.25],
                                   max_offset=.01)]
            d['operations'].insert(1, rough)
            values = []
            for old, mid, end, cut, u, v in product(
                    bounds(d['stock']['shaft']['diameter']), bounds([28.1, 28.25]),
                    bounds(b['diameter']), bounds(a[original]), [-1, 1], [-1, 1]):
                floor = old/2-cut if original == 'depth' else cut-old/2
                intermediate = mid/2-floor+u*number(.01)
                result = intermediate+(end-mid)/2+v*number(.005)
                values.append(result if measure == 'depth' else end-result)
            limits = pair((min(values), max(values)))
            b.update(max_offset=.005, slot_target={'feature': 'K', measure: limits})
            check = review(d)['operations'][-1]['changes'][0]['slot_check']
            self.assertEqual(check['result'], limits)
            self.assertEqual(check['permitted_original'], pair(bounds(a[original])))
            self.assertEqual(check['max_radial_shift'], '0.015')

    def test_wrong_datum_wrong_direction_and_duplicate_controls_hold(self):
        for override in [dict(direction='-Z'), dict(shaft='h'), dict(direction='X'),
                         dict(depth=[0, 1]), dict(across_shaft=[23, 24]), dict(bore='h'),
                         dict(depth=[14, 15]), dict(width=[24, 25])]:
            d = plan()
            d['operations'][0]['steps'][0].update(override)
            self.assertEqual(review(d)['status'], 'hold', override)
        d = plan()
        d['operations'][0]['locate'] = ['shaft']
        self.assertIn('装夹', review(d)['reason'])
        d = plan()
        del d['operations'][0]['shaft_view']
        self.assertIn('端视图', review(d)['reason'])
        d = plan()
        d['operations'][1]['steps'][0]['slot_target']['feature'] = 'unrelated'
        self.assertIn('不对应', review(d)['reason'])

    def test_a_wide_slot_can_lose_both_sides_without_losing_the_floor(self):
        d = plan()
        first, final = d['operations']
        first['steps'][0].update(width=[6, 6.1], depth=[.38, .4])
        self.assertEqual(review(dict(d, operations=[first]))['status'], 'review_only')
        self.assertIn('侧壁', review(d)['reason'])
        final['steps'] = [dict(method='coat', feature='shaft', thickness=[.01, .02])]
        self.assertIn('涂覆', review(d)['reason'])

    def test_only_three_slot_edges_then_one_partial_outside_arc(self):
        d = plan()
        a, b, c = shaft(), shaft(floor=9.93), shaft(28.016, 9.93)
        b['faces'].reverse()
        first = stage(d, 'slot', a, b, same_frame=True)
        self.assertEqual(first['status'], 'review_only', first.get('reason'))
        self.assertEqual(first['view_from'], {'K': '+Z'})
        self.assertEqual(first['outgoing']['K']['depth'], 4.295)
        self.assertEqual([e['role'] for e in first['edge_plan']], ['floor', 'side_minus', 'side_plus'])
        last = stage(d, 'finish', b, c, same_frame=True)
        self.assertEqual(last['status'], 'review_only', last.get('reason'))
        self.assertEqual(last['outgoing']['K']['depth'], 4.078)
        edge, = last['edge_plan']
        self.assertEqual(edge['role'], 'outside')
        self.assertAlmostEqual(edge['sweep'], 360-2*degrees(asin(8/28.016)), places=3)
        shape = [None, 'c', None, None, 28.016, edge['sweep'], None, None, None, [0., 0., 10.]]
        adjacent = c['faces'][1:3]
        self.assertTrue(matches(edge, shape, adjacent))
        shape[5] = 360
        self.assertFalse(matches(edge, shape, adjacent))

    def test_hold_on_widening_deepening_or_missing_sides(self):
        old = shaft(floor=9.93)
        for bad in [shaft(28.016, 9.929), shaft(28.016, 9.93, 8.01)]:
            r = stage(plan(), 'finish', old, bad, same_frame=True)
            self.assertEqual(r['status'], 'hold')
            self.assertIn('槽底', r['reason'])
        for idx in (2, 4, 5, 6):
            bad = deepcopy(old)
            bad['faces'][idx]['code'][1] *= .99
            self.assertEqual(stage(plan(), 'slot', shaft(), bad, same_frame=True)['status'], 'hold')
        for idx in (4, 5, 6):
            bad = deepcopy(old)
            bad['faces'][idx]['props'] = [-n for n in bad['faces'][idx]['props']]
            self.assertEqual(stage(plan(), 'slot', shaft(), bad, same_frame=True)['status'], 'hold')

    def test_shaft_control_does_not_explain_a_changed_bore_or_bad_envelope(self):
        old = shaft(floor=9.93)
        for i in [0, 1]:
            bad = shaft(28.016, 9.93)
            bad['faces'][i]['code'][2][4] = 13.5
            self.assertIn('外形范围', stage(plan(), 'finish', old, bad, same_frame=True)['reason'])
        bad = shaft(28.016, 9.93)
        bad['faces'][3] = bore(6.01)
        self.assertEqual(stage(plan(), 'finish', old, bad, same_frame=True)['status'], 'hold')
