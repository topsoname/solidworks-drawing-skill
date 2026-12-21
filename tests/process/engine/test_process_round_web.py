"""Blind drilling above intersecting straight steps and circular recesses."""
from copy import deepcopy
from math import hypot, radians, tan
from unittest import TestCase

from process_access import access


def example():
    return dict(method='drill_web', center=[0, 0], transverse=[0, 0],
                stations=[[-14, -14], [14, 14]], zones=[dict(name='base', thickness=[22, 22])],
                pockets=[dict(name='recess', center=[3, 3], transverse=[4, 4],
                              diameter=[4, 4], thickness=[11, 11])],
                tool=dict(bottom='cone', diameter=[8, 8], depth=[8, 8], point_angle=[90, 90]),
                min_web=2)


class RoundBacking(TestCase):
    def test_off_axis_pocket_limits_only_part_of_the_cone(self):
        spec = example()
        before = deepcopy(spec)
        result = access(spec)
        self.assertEqual(spec, before)
        self.assertEqual(result['status'], 'review_only')
        self.assertFalse(result['released'])
        final = result['final']
        self.assertEqual(final['limiting_zones'], ['recess'])
        self.assertEqual(final['web_depth_limit'], '8')
        self.assertEqual(final['apex_depth_upper'], '12')
        self.assertEqual(final['depth_to'], 'shoulder')
        row = final['zones'][-1]
        self.assertEqual([row[k] for k in ('distance_lower', 'local_tip_upper', 'web_lower')], ['3', '1', '2'])
        self.assertFalse(access(dict(spec, min_web='2.000000001'))['feasible'])

    def test_shifted_pocket_under_axis_does_not_double_subtract_the_slot(self):
        spec = example()
        spec.update(stations=[[-20]*2, [-2]*2, [2]*2, [20]*2],
                    zones=[dict(name=s, thickness=[t]*2) for s, t in zip('abc', (20, 14, 20))])
        spec['pockets'][0].update(center=[0, 1], transverse=[-1, 0], thickness=[12, 16])
        result = access(dict(spec, min_web=0))
        self.assertFalse(result['feasible'])
        self.assertEqual(result['final']['web_lower'], '0')
        spec['pockets'][0]['thickness'] = [15, 16]
        final = access(spec)['final']
        self.assertEqual([z['web_lower'] for z in final['zones']], ['10', '2', '10', '3'])
        self.assertEqual(final['limiting_zones'], ['b'])

    def test_exact_radial_touch_and_just_separate(self):
        spec = example()
        pocket, = spec['pockets']
        pocket.update(center=[3.6]*2, transverse=[4.8]*2)
        r = access(spec)['final']['zones'][-1]
        self.assertEqual(r['local_tip_upper'], '0')
        self.assertEqual(r['distance_lower'], '4')
        pocket.update(center=['3.6000000000000001']*2)
        self.assertEqual(access(spec)['final']['outside'], ['recess'])

    def test_pointed_hole_to_tip_uses_local_setback(self):
        spec = example()
        spec['tool']['depth_to'] = 'tip'
        final = access(spec)['final']
        self.assertEqual(final['full_diameter_depth'], ['4', '4'])
        self.assertEqual(final['apex_depth_upper'], '8')
        self.assertEqual(final['web_depth_limit'], '12')
        row = final['zones'][-1]
        self.assertEqual(row['setback_lower'], '3')
        self.assertEqual(row['penetration_upper'], '5')
        self.assertEqual(row['web_lower'], '6')
        self.assertNotIn('local_tip_upper', row)

    def test_correlated_shoulder_and_apex_produce_the_same_local_depth(self):
        spec = example()
        a = access(spec)['final']
        spec['tool'].update(depth_to='tip', depth=[12, 12])
        b = access(spec)['final']
        for k in ('web_lower', 'full_diameter_depth', 'apex_depth_upper', 'limiting_zones'):
            self.assertEqual(a[k], b[k])
        self.assertEqual([z['penetration_upper'] for z in a['zones']],
                         [z['penetration_upper'] for z in b['zones']])

    def test_extrema_use_opposite_ends_of_the_angle_range(self):
        spec = example()
        spec['tool'].update(diameter=[7.9, 8.1], depth=[9, 10], point_angle=[95, 130])
        spec.update(center=[-1, 0.2], transverse=[-2, 0.4])
        spec['pockets'][0].update(center=[2.8, 3.2], transverse=[3.9, 4.2], diameter=[3.9, 4.1])
        gap = hypot(2.8-.2, 3.9-.4)-2.05
        for mode, expected in [('tip', 10-gap/tan(radians(65))),
                               ('shoulder', 10+(4.05-gap)/tan(radians(47.5)))]:
            spec['tool']['depth_to'] = mode
            row = access(spec)['final']['zones'][-1]
            self.assertAlmostEqual(float(row['distance_lower']), gap, places=11)
            self.assertGreaterEqual(float(row['penetration_upper']), expected)
            self.assertAlmostEqual(float(row['penetration_upper']), expected, places=8)

    def test_pre_drill_shift_is_one_radial_offset_and_total_depth_is_preserved(self):
        spec = example()
        spec['pre_drill'] = dict(max_offset=1, tool=dict(spec['tool'], depth_to='tip'))
        spec['tool'] = dict(bottom='flat', diameter=[10]*2, depth=[8]*2)
        result = access(spec)
        self.assertTrue(result['feasible'])
        self.assertEqual(result['pre_drill']['zones'][-1]['distance_lower'], '2')
        self.assertEqual(result['pre_drill']['zones'][-1]['penetration_upper'], '6')
        self.assertEqual(result['flat_floor_depth_limit'], '8')
        self.assertEqual(result['floor_stock_lower'], '0')
        spec['pre_drill']['tool']['depth'][1] = 8.001
        self.assertIn('锥坑', access(spec)['reason'])

    def test_multiple_pocket_names_and_mirror_invariance(self):
        spec = example()
        spec['pockets'].append(dict(spec['pockets'][0], name='mirror', center=[-3]*2, transverse=[-4]*2))
        self.assertEqual(access(spec)['final']['limiting_zones'], ['recess', 'mirror'])
        for bad in ('base', 'recess'):
            spec['pockets'][1]['name'] = bad
            with self.assertRaises(ValueError):
                access(spec)

    def test_invalid_shapes_depth_modes_and_missing_evidence(self):
        for edit in ('transverse', 'pockets'):
            spec = example()
            del spec[edit]
            with self.assertRaises(ValueError):
                access(spec)
        for invalid in ([], [None], [dict(name='p')], [dict(example()['pockets'][0], diameter=[0, 1])]):
            with self.assertRaises(ValueError):
                access(dict(example(), pockets=invalid))
        for changes in (dict(depth_to='auto'), dict(depth_to='tip', depth=[4, 5]),
                        dict(depth_to='tip', point_angle=[30, 110])):
            spec = example()
            spec['tool'].update(changes)
            with self.assertRaises(ValueError):
                access(spec)
        with self.assertRaises(ValueError):
            access(dict(example(), tool=dict(bottom='flat', diameter=[8]*2, depth=[8]*2, depth_to='tip')))
