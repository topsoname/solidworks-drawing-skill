"""Check axial web at a step separately from full cleanup of an earlier drill."""
from copy import deepcopy
from math import radians, tan
from unittest import TestCase

from process_access import access


def case():
    return dict(method='drill_web', center=[0, 0], stations=[[-12, -12], [-3, -3], [12, 12]],
                zones=[dict(name='low', thickness=[9, 10]), dict(name='high', thickness=[15, 16])],
                tool=dict(bottom='flat', diameter=[10, 10], depth=[6, 7]), min_web=2)


def pointed(spec, degrees=90):
    spec['tool'].update(bottom='cone', point_angle=[degrees, degrees])
    return spec


def pilot():
    spec = case()
    spec['pre_drill'] = dict(max_offset=1, tool=dict(bottom='cone', diameter=[7, 8],
                             depth=[1, 2], point_angle=[90, 95]))
    return spec


class DrillWebTests(TestCase):
    def test_flat_bottom_can_be_limited_by_adjacent_floor(self):
        data = case()
        saved = deepcopy(data)
        result = access(data)
        self.assertEqual(data, saved)
        self.assertEqual(result['status'], 'review_only')
        self.assertFalse(result['released'])
        final = result['final']
        self.assertEqual(final['web_lower'], '2')
        self.assertEqual(final['limiting_zones'], ['low'])
        self.assertEqual(final['web_depth_limit'], '7')
        self.assertTrue(final['inclusive'])
        self.assertEqual([z['web_lower'] for z in final['zones']], ['2', '8'])
        data['min_web'] = '2.000000000000001'
        self.assertFalse(access(data)['feasible'])

    def test_local_penetration_at_step_excludes_apex(self):
        result = access(pointed(case()))
        final = result['final']
        self.assertEqual(result['status'], 'hold')
        self.assertEqual(final['apex_depth_upper'], '12')
        self.assertEqual(final['web_lower'], '0')
        self.assertEqual(final['web_depth_limit'], '5')
        self.assertEqual([z['local_tip_upper'] for z in final['zones']], ['2', '5'])
        self.assertEqual([z['web_lower'] for z in final['zones']], ['0', '3'])

    def test_zero_requested_still_disallows_breakthrough(self):
        data = pointed(case())
        data['min_web'] = 0
        result = access(data)
        self.assertFalse(result['final']['inclusive'])
        self.assertFalse(result['feasible'])
        data['tool']['depth'][1] = '6.9999999999999'
        self.assertTrue(access(data)['feasible'])

    def test_independent_center_diameter_station_angle_and_depth_limits(self):
        data = pointed(case())
        data.update(center=[-0.1, 0.2], stations=[[-12, -10], [-3.15, -2.95], [10, 12]])
        data['tool'].update(diameter=[9.8, 10.2], point_angle=[118, 120])
        final = access(data)['final']
        row = final['zones'][0]
        self.assertEqual(row['distance_lower'], '2.85')
        actual = (5.1-2.85)/tan(radians(59))
        self.assertGreaterEqual(float(row['local_tip_upper']), actual)
        self.assertLess(float(row['local_tip_upper'])-actual, 1e-9)
        self.assertAlmostEqual(float(row['web_lower']), 2-actual, places=8)
        data['center'] = [-4, 0]
        self.assertEqual(access(data)['final']['zones'][0]['distance_lower'], '0')

    def test_step_tangency_is_retained_then_truly_distant_zone_skipped(self):
        data = pointed(case())
        data['stations'][1] = [-6, -5]
        final = access(data)['final']
        self.assertEqual(final['zones'][0]['local_tip_upper'], '0')
        self.assertEqual(final['limiting_zones'], ['low'])
        data['stations'][1] = [-6, '-5.00000000001']
        final = access(data)['final']
        self.assertEqual(final['outside'], ['low'])
        self.assertEqual(final['limiting_zones'], ['high'])
        self.assertEqual(final['web_lower'], '3')

    def test_equal_controlling_steps_and_reflection(self):
        data = pointed(case())
        data['zones'][0]['thickness'] = [12, 13]
        self.assertEqual(access(data)['final']['limiting_zones'], ['low', 'high'])
        data['zones'].reverse()
        data['stations'][1] = [3, 3]
        final = access(data)['final']
        self.assertEqual(final['limiting_zones'], ['high', 'low'])
        self.assertEqual(final['web_lower'], '3')

    def test_exact_containment_includes_contact_at_finished_surface(self):
        result = access(pilot())
        self.assertTrue(result['feasible'])
        self.assertTrue(result['pre_cut_contained'])
        self.assertEqual(result['floor_stock_lower'], '0')
        self.assertEqual(result['radial_stock_lower'], '0')
        self.assertEqual(result['flat_floor_depth_limit'], '2')
        self.assertEqual(result['pre_drill']['footprint'], ['-5', '5'])
        self.assertEqual(result['pre_drill']['zones'][0]['distance_lower'], '2')

    def test_pre_drill_pit_is_not_the_same_as_a_thin_wall(self):
        data = pilot()
        data['pre_drill']['tool']['depth'][1] = 2.01
        result = access(data)
        self.assertFalse(result['feasible'])
        self.assertTrue(result['pre_drill']['sufficient'])
        self.assertTrue(result['final']['sufficient'])
        self.assertEqual(result['floor_stock_lower'], '-0.01')
        self.assertIn('锥坑', result['reason'])
        self.assertNotIn('余厚', result['reason'])

    def test_pre_drill_side_escape_can_also_damage_thin_step(self):
        data = pilot()
        data['center'] = [2.1, 2.1]
        data['zones'][0]['thickness'] = [2, 2]
        data['pre_drill']['max_offset'] = 1.2
        result = access(data)
        self.assertFalse(result['feasible'])
        self.assertEqual(result['final']['outside'], ['low'])
        self.assertEqual(result['radial_stock_lower'], '-0.2')
        self.assertEqual(result['pre_drill']['zones'][0]['web_lower'], '-0.1')
        self.assertIn('侧壁', result['reason'])
        self.assertIn('余厚', result['reason'])

    def test_envelope_reaching_unmapped_backing_is_refused(self):
        for center, error in ((-7, 1), (6.9, 1.1), (7.1, 1)):
            data = pilot()
            data['center'] = [center, center]
            data['pre_drill']['max_offset'] = error
            with self.assertRaisesRegex(ValueError, '范围'):
                access(data)

    def test_invalid_inputs_are_never_assumed_flat_or_concentric(self):
        for key, value in (('min_web', -1), ('min_web', True), ('center', [0, 'nan']),
                           ('zones', []), ('zones', case()['zones'][:1]),
                           ('stations', [[-10, -2], [-2, 4], [8, 9]]),
                           ('stations', [[-10, -2], [-3, 4], [8, 9]]),
                           ('pre_drill', {'tool': pointed(case())['tool']}),
                           ('pre_drill', {'tool': case()['tool'], 'max_offset': 0}),
                           ('pre_drill', {'tool': pointed(case())['tool'], 'max_offset': -1})):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                access(dict(case(), **{key: value}))
        for extra in ({'point_angle': [118, 118]}, {'bottom': 'cone'}, {'bottom': 'unknown'},
                      {'diameter': [0, 1]}, {'depth': [2, 1]}, {'total': 9},
                      {'bottom': 'cone', 'point_angle': [90, 180]}):
            data = case()
            data['tool'].update(extra)
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                access(data)
        with self.assertRaises(ValueError):
            access(pointed(pilot()))
        for extra in ({'name': 'low'}, {'thickness': [0, 0]}, {'foo': 1}):
            data = case()
            data['zones'][1].update(extra)
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                access(data)

    def test_contact_with_floor_is_not_positive_finishing_stock(self):
        data = pilot()
        original = access(data)
        self.assertTrue(original['feasible'])
        self.assertNotIn('pre_drill_window', original)
        data['pre_drill']['requirements'] = dict(min_floor_stock=.1)
        r = access(data)
        self.assertFalse(r['feasible'])
        self.assertTrue(r['pre_cut_contained'])
        self.assertIn('平底留量不足', r['reason'])
        self.assertNotIn('锥坑', r['reason'])
        self.assertEqual(r['pre_drill_window']['upper'], '1.9')
        self.assertFalse(r['pre_drill_window']['floor_stock_ok'])

    def test_radial_and_floor_stock_independent_of_full_depth(self):
        data = pilot()
        data['pre_drill']['requirements'] = dict(min_full_depth=1, min_radial_stock=.2)
        row = access(data)
        self.assertIn('侧壁留量不足', row['reason'])
        self.assertTrue(row['pre_drill_window']['depth_possible'])
        self.assertFalse(row['pre_drill_window']['radial_stock_ok'])
        data['pre_drill']['max_offset'] = .8
        self.assertTrue(access(data)['feasible'])

    def test_positive_singleton_in_both_depth_conventions(self):
        for basis, depth in (('tip', 5.5), ('shoulder', 1.5)):
            data = pilot()
            raw = data['pre_drill']
            raw['tool'].update(depth=[depth]*2, depth_to=basis)
            raw['requirements'] = dict(min_full_depth=1.5, min_floor_stock=.5)
            r = access(data)
            w = r['pre_drill_window']
            self.assertTrue(w['depth_possible'] and w['lower_inclusive'] and w['upper_inclusive'])
            self.assertTrue(r['feasible'])
            self.assertEqual(w['depth_to'], basis)
            self.assertEqual(w['lower'], str(depth))
            self.assertEqual(w['upper'], str(depth))

    def test_tip_cannot_buy_full_wall_by_consuming_floor_stock(self):
        data = pilot()
        raw = data['pre_drill']
        raw['tool'].update(diameter=[7.5, 8], point_angle=[90, 120],
                           depth=[5.2, 5.5], depth_to='tip')
        raw['requirements'] = dict(min_full_depth=1.6, min_floor_stock=.5)
        r = access(data)
        w = r['pre_drill_window']
        self.assertFalse(w['depth_possible'] or w['full_depth_ok'])
        self.assertTrue(w['floor_stock_ok'])
        self.assertEqual((w['lower'], w['upper']), ('5.6', '5.5'))
        self.assertIn('没有共同深度', r['reason'])
        self.assertFalse(r['feasible'])

    def test_no_minimum_does_not_admit_zero_length_or_breakthrough(self):
        data = pilot()
        data['min_web'] = 0
        data['zones'][0]['thickness'] = [6, 8]
        data['stations'][1] = [0, 0]
        data['pre_drill']['requirements'] = dict(min_radial_stock=0)
        w = access(data)['pre_drill_window']
        self.assertEqual((w['lower'], w['upper']), ('0', '2'))
        self.assertFalse(w['lower_inclusive'] or w['upper_inclusive'])
        self.assertTrue(w['depth_possible'])
        data['pre_drill']['requirements']['min_full_depth'] = 2
        self.assertFalse(access(data)['pre_drill_window']['depth_possible'])

    def test_blind_pilot_limited_by_underside_recess(self):
        data = pilot()
        data.update(transverse=[0, 0],
                    pockets=[dict(name='back', diameter=[2, 2], center=[2, 2],
                                  transverse=[0, 0], thickness=[7.6, 7.6])])
        data['pre_drill']['requirements'] = dict(min_full_depth=1)
        row = access(data)
        w = row['pre_drill_window']
        self.assertFalse(row['final']['sufficient'])
        self.assertEqual(w['upper'], '1.6')
        self.assertEqual(w['web_limit'], '1.6')
        self.assertTrue(w['upper_inclusive'])
        self.assertFalse(row['pre_drill']['sufficient'])

    def test_large_pilot_with_depth_to_tip(self):
        data = dict(method='drill_web', center=[0, 0], stations=[[-20]*2, [20]*2],
                    zones=[dict(name='back', thickness=[20, 20])], min_web=2,
                    tool=dict(bottom='flat', diameter=[26, 26.021], depth=[12]*2),
                    pre_drill=dict(max_offset=.1, requirements=dict(
                        min_radial_stock=.4, min_floor_stock=.2, min_full_depth=4),
                        tool=dict(bottom='cone', depth_to='tip', diameter=[24.9, 25],
                                  point_angle=[118, 120], depth=[11.6, 11.8])))
        row = access(data)
        self.assertTrue(row['feasible'])
        w = row['pre_drill_window']
        self.assertEqual(w['upper'], '11.8')
        self.assertAlmostEqual(float(w['lower']), 4+12.5/tan(radians(59)), places=8)
        data['pre_drill']['tool']['depth'][0] = 11.5
        r = access(data)
        self.assertIn('全径深度不足', r['reason'])
        self.assertTrue(r['pre_drill_window']['depth_possible'])

    def test_invalid_pre_drilling_limits(self):
        for patch in (None, [], {}, dict(min_full_depth=-1), dict(min_floor_stock=True),
                      dict(min_radial_stock=-1), dict(min_web=0)):
            data = pilot()
            data['pre_drill']['requirements'] = patch
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                access(data)
