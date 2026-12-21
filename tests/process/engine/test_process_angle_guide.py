"""Guide-to-stock clearance is distinct from chip space and from axis error."""
from copy import deepcopy
from fractions import Fraction
from math import hypot
from unittest import TestCase

from process_angle_guide import _nearest
from process_route import review
from process_sequence import sequence
from process_stage import stage
from .test_process_angle import rounded, route, sample, with_root


def data(stand=2, diameter=42, gap=1, radius=True):
    d = with_root() if radius else route()
    body = dict(outside_diameter=[diameter, diameter], max_center_error=.1, min_gap=gap)
    first = d['operations'][0]
    first['steps'][0]['guide'] = dict(bushing_id=[12.01, 12.03], guided_diameter=[11.99, 12],
                                      bearing_length=[24, 26], stand_off=[stand, stand+.2], body=body)
    return d


def planned(d):
    result = review(d)
    if result['status'] != 'review_only':
        raise ValueError(result['reason'])
    return result['operations'][0]['changes'][0]['guide']


class AngleGuideTests(TestCase):
    def test_root_is_closer_than_either_nominal_flat(self):
        d = data()
        original = deepcopy(d)
        guide = planned(d)
        a = guide['body']
        self.assertEqual(guide['axial_span'], ['7.98', '8.02'])
        self.assertEqual(guide['diametral_clearance'], ['0.01', '0.04'])
        self.assertEqual([a['center_to_adjacent'], a['side_margin']], ['23.96', '2.86'])
        self.assertEqual(a['limiting_surface'], 'root_arc')
        self.assertAlmostEqual(float(a['stock_gap_lower']), 3.05-hypot(1.05, .19), places=10)
        self.assertFalse(a['fixture_verified'])
        self.assertEqual(original, d)
        d['operations'][0]['steps'][0]['guide']['body']['min_gap'] = 2
        self.assertIn('内根', review(d)['reason'])

    def test_exact_tangency_and_positive_design_margin(self):
        def check(s, side, gap=0, r=5, h=12):
            return _nearest(*map(Fraction, [s, side, r, h, gap]))
        for s, side in [(1, 2), (2, 1), (0, 6), (5, 0), (12, -1)]:
            with self.assertRaises(ValueError):
                check(s, side)
        # A 3-4-5 triangle about a radius of 6 leaves exactly one millimetre.
        self.assertEqual(check(2, 3, 1, 6), ('root_arc', 1))
        with self.assertRaises(ValueError):
            check(2, 3, '1.000000000001', 6)
        self.assertEqual(check(1, 6, 1), ('entry_flat', 1))
        self.assertEqual(check(6, 1, 1), ('adjacent_flat', 1))
        self.assertEqual(check(15, 4, 5), ('free_end', 5))
        self.assertEqual(check(15, -1, 3), ('free_end', 3))
        self.assertEqual(check(15, 20, 15), ('entry_flat', 15))
        with self.assertRaises(ValueError):
            check(15, 4, '5.00000000001')
        self.assertEqual(check(4, 2, 1, 0), ('adjacent_flat', 2))

    def test_measured_result_uses_the_hole_axis_and_local_wall(self):
        d = data()
        copy = deepcopy(d)
        result = sequence(d, [rounded(i) for i in range(4)], same_frame=True)
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        v = result['operations'][0]['actual'][0]['guide']
        self.assertEqual(v['axial_span'], ['8', '8'])
        self.assertEqual(v['body']['center_to_adjacent'], '24')
        self.assertEqual(v['body']['adjacent_reach'], '40')
        self.assertAlmostEqual(float(v['body']['stock_gap_lower']), 3-hypot(1, .1), places=10)
        self.assertEqual(copy, d)
        proof = stage(d, '1', rounded(0), rounded(1), same_frame=True)
        self.assertEqual(v, proof['geometry']['actual'][0]['guide'])
        self.assertNotIn('guide', proof['outgoing']['pin'])
        self.assertEqual(proof['changes'][0]['guide'], planned(d))
        self.assertFalse(proof['fixture']['contact_verified'])
        self.assertEqual(proof['outgoing']['pin']['entry_evidence'], 'route_only')

    def test_chips_and_drift_are_independent_from_solid_clearance(self):
        d = data(10, 42, 1)
        spec = d['operations'][0]['steps'][0]['guide']
        self.assertEqual(planned(d)['body']['limiting_surface'], 'adjacent_flat')
        spec['min_chip_gap'] = 10.01
        self.assertIn('排屑', review(d)['reason'])
        spec['min_chip_gap'] = 10
        spec['max_end_offset'] = .049
        self.assertIn('导向长度', review(d)['reason'])
        spec['max_end_offset'] = .051
        self.assertEqual(planned(d)['min_chip_gap'], '10')
        spec.pop('body')
        self.assertNotIn('body', planned(d))

    def test_reversal_datum_switch_and_sharp_corner(self):
        for origin, dim in [('shelf', 24), ('floor', 33), ('top', 20)]:
            d = data(2, 42, 1, False)
            first = d['operations'][0]
            first['inspect_from'] = ['a', origin]
            step = first['steps'][0]
            step['along'] = {'from': origin, 'size': [dim]*2}
            proof = stage(d, '1', sample(0), sample(1), same_frame=True)
            self.assertEqual(proof['status'], 'review_only', proof.get('reason'))
            body = proof['geometry']['actual'][0]['guide']['body']
            self.assertEqual(body['stock_gap_lower'], '2')
            self.assertEqual(body['center_to_adjacent'], '24')
        d = data(2, 50, 1)
        self.assertIn('相邻翼', review(d)['reason'])
        first = d['operations'][0]
        first['steps'][0]['entry'] = 'back'
        first['locate'][0] = 'front'
        first['setup_view']['front'] = '-Z'
        proof = stage(d, '1', rounded(0), rounded(1), same_frame=True)
        self.assertEqual(proof['status'], 'review_only', proof.get('reason'))
        body = proof['geometry']['actual'][0]['guide']['body']
        self.assertEqual(body['entry_side'], 'outer')
        self.assertEqual(body['limiting_surface'], 'entry_flat')
        self.assertNotIn('side_margin', body)
        first['steps'][0]['guide']['body']['min_gap'] = 2.001
        self.assertIn('外翼板', review(d)['reason'])

    def test_worst_extremes_and_finite_neighbor(self):
        self.assertIn('相邻翼', review(data(40, 48, .1))['reason'])
        self.assertIn('自由端', review(data(40.1, 48, .1))['reason'])
        b = planned(data(40.14, 48, .1))['body']
        self.assertEqual(b['limiting_surface'], 'free_end')
        self.assertEqual(b['stock_gap_lower'], '0.1')
        self.assertEqual(b['adjacent_reach'], '40.04')
        self.assertEqual(b['side_margin'], '-0.14')
        d = data(5, 47, 0)
        d['operations'][0]['steps'][0]['guide']['body']['outside_diameter'] = [47, 47.72]
        self.assertIn('相邻翼', review(d)['reason'])

    def test_missing_or_incompatible_data_holds(self):
        for key, value in [('max_center_error', None), ('min_gap', -.01), ('outside_diameter', [12.03, 35]),
                           ('outside_diameter', [0, 20]), ('outside_diameter', [39, 30]),
                           ('outside_diameter', None), ('unrecognized', 8), ('max_center_error', True)]:
            d = data()
            body = d['operations'][0]['steps'][0]['guide']['body']
            if value is None:
                del body[key]
            else:
                body[key] = value
            self.assertEqual(review(d)['status'], 'hold', (key, value))
        for key, value in [('guide', None), ('guide', []), ('guide', {'body': {}})]:
            d = data()
            d['operations'][0]['steps'][0][key] = value
            self.assertEqual(review(d)['status'], 'hold')
        for i in (1, 2):
            d = data()
            d['operations'][i]['steps'][0]['guide'] = d['operations'][0]['steps'][0]['guide']
            self.assertEqual(review(d)['failed'], str(i+1))

    def test_tip_to_root_can_be_shorter_than_the_two_flat_face_readings(self):
        # R5 stock. At the nose the centre is 18 above the adjacent inner
        # plane. A 34.02 OD bushing may be 0.04 closer to the root. Verify a
        # pair of actual points, independent of the two nominal flat gaps.
        f = Fraction
        for s, y, z in [('2.5', 12.7453194492798, 12.373653981036913),
                        ('2.3', 12.839748528310782, 12.226499018873856)]:
            region, bound = _nearest(f(s), f('.95'), f(5), f(56), f(0))
            self.assertEqual(region, 'root_arc')
            self.assertAlmostEqual(hypot(y-17, z-15), 5)
            self.assertAlmostEqual(float(bound), hypot(12.95-y, 10+float(s)-z), places=10)
            self.assertLess(bound, f('.95'))
        with self.assertRaises(ValueError):
            _nearest(f(2), f('.95'), f(5), f(56), f(0))

    def test_from_the_other_wing_and_reversed_frame(self):
        from .test_process_angle import oriented
        d = data()
        stock = d['stock']['angle']
        stock['legs'][0]['normal'] = '-Y'
        stock['legs'][1]['normal'] = '+X'
        stock['sides'].reverse()
        parts = [oriented(rounded(i), (1, 2, 0), (1, -1, -1)) for i in (0, 1)]
        result = stage(d, '1', *parts, same_frame=True)
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        actual = result['geometry']['actual'][0]['guide']
        self.assertEqual(actual['body']['center_to_adjacent'], '24')
        self.assertEqual(actual['body']['limiting_surface'], 'root_arc')
        d = data()
        step = d['operations'][0]['steps'][0]
        step['entry'] = 'shelf'
        first = d['operations'][0]
        first['clamp'] = ['front']
        first['inspect_from'] = ['a', 'back']
        step['along']['from'] = 'back'
        result = planned(d)
        self.assertEqual(result['axial_span'], ['8.98', '9.02'])
        self.assertEqual(result['body']['center_to_adjacent'], '24.96')
        self.assertEqual(result['body']['adjacent_reach'], '44.04')
