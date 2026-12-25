from copy import deepcopy
from math import cos, radians, sin, sqrt
from unittest import TestCase

from process_allowance import allowance


def sample(**changes):
    rough = dict(radius_mm=[34]*2, width_mm=[10]*2, start_deg=[30]*2, end_deg=[60]*2,
                 depth_mm=[4.5]*2)
    finish = dict(rough, width_mm=[12]*2, depth_mm=[5]*2)
    spec = dict(kind='arc_slot', units='mm', rough=rough, finish=finish,
                entry_stock_mm=[0, 0], max_center_shift_mm=0,
                wall_stock_mm=[.5, 1.5], bottom_stock_mm=[.5]*2)
    spec.update(changes)
    return spec


class ArcSlotTests(TestCase):
    def test_concentric_equal_sweeps(self):
        spec = sample(wall_stock_mm=[1, 1])
        before = deepcopy(spec)
        r = allowance(spec)
        self.assertEqual(spec, before)
        self.assertTrue(r['feasible'])
        self.assertEqual(r['status'], 'review_only')
        self.assertFalse(r['applied'] or r['approved'] or r['released'])
        self.assertEqual(r['coaxial_inner_mm'], ['1', '1'])
        self.assertEqual(r['coaxial_outer_mm'], ['1', '1'])
        self.assertEqual(r['wall_bounds_mm'], ['1', '1'])
        self.assertEqual(r['bottom_stock_mm'], ['0.5', '0.5'])

    def test_rotation_alone_can_lose_an_end(self):
        spec = sample()
        spec['rough'].update(start_deg=[32]*2, end_deg=[62]*2)
        r = allowance(spec)
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['issues'], ['wall_min', 'wall_max'])
        self.assertEqual(r['ends']['start']['shortfall_deg'], '2')
        self.assertEqual(r['ends']['end']['overrun_deg'], '2')
        self.assertEqual(r['ends']['start']['lower_mm'], '1')
        self.assertEqual(r['ends']['end']['upper_mm'], '1')
        d = 68*sin(radians(1))
        self.assertAlmostEqual(float(r['wall_bounds_mm'][0]), 1-d)
        self.assertAlmostEqual(float(r['wall_bounds_mm'][1]), 1+d)
        self.assertLess(float(r['wall_bounds_mm'][0]), 0)

    def test_shorter_arc_leaves_stock_without_cutting_past_finish(self):
        spec = sample()
        spec['rough'].update(start_deg=[30, 31])
        r = allowance(spec)
        self.assertEqual(r['issues'], ['wall_max'])
        self.assertEqual(r['wall_bounds_mm'][0], '1')
        self.assertAlmostEqual(float(r['wall_bounds_mm'][1]), 1+68*sin(radians(.5)))

    def test_overrun_only(self):
        spec = sample()
        spec['finish'].update(end_deg=[59, 60])
        r = allowance(spec)
        self.assertEqual(r['issues'], ['wall_min'])
        self.assertGreater(float(r['wall_bounds_mm'][0]), 0)
        self.assertEqual(r['wall_bounds_mm'][1], '1')

    def test_radius_and_width_are_independent(self):
        spec = sample()
        spec['rough'].update(radius_mm=[34.1, 34.3], width_mm=[9.9, 10.1])
        spec['finish'].update(radius_mm=[33.9, 34], width_mm=[11.9, 12.1])
        r = allowance(spec)
        self.assertEqual(r['coaxial_inner_mm'], ['1', '1.5'])
        self.assertEqual(r['coaxial_outer_mm'], ['0.5', '1'])
        self.assertEqual(r['wall_bounds_mm'], ['0.5', '1.5'])
        self.assertTrue(r['feasible'])
        spec['max_center_shift_mm'] = .01
        r = allowance(spec)
        self.assertEqual(r['wall_bounds_mm'], ['0.49', '1.51'])
        self.assertFalse(r['feasible'])

    def test_largest_chord_can_use_two_large_radii(self):
        spec = sample(wall_stock_mm=[0, 40])
        spec['rough'].update(radius_mm=[33, 34], end_deg=[119]*2)
        spec['finish'].update(radius_mm=[33, 34])
        bounds = allowance(spec)['wall_bounds_mm']
        self.assertAlmostEqual(float(bounds[0]), 1-68*sin(radians(29.5)))
        self.assertEqual(bounds[1], '2')
        spec['rough']['end_deg'] = [120]*2
        self.assertEqual(allowance(spec)['wall_bounds_mm'], ['-33', '2'])

    def test_combine_radius_and_end_angle_before_center_shift(self):
        spec = sample(max_center_shift_mm=.1)
        spec['rough'].update(radius_mm=[33.8, 34.1], start_deg=[29.5, 30])
        r = allowance(spec)
        d = sqrt(33.8**2+34**2-2*33.8*34*cos(radians(.5)))
        self.assertAlmostEqual(float(r['wall_bounds_mm'][0]), .9-d)
        self.assertEqual(r['wall_bounds_mm'][1], '1.3')
        self.assertTrue(r['feasible'])

    def test_unwrapped_seam_and_unaffected_common_rotation(self):
        a = sample()
        b = deepcopy(a)
        for k in ('rough', 'finish'):
            b[k].update(start_deg=[350, 350], end_deg=[380, 380])
        self.assertEqual(allowance(a), allowance(b))
        b['finish']['end_deg'] = [20, 20]
        with self.assertRaises(ValueError):
            allowance(b)

    def test_facing_moves_zero_toward_floor(self):
        spec = sample(entry_stock_mm=[.2, .3], bottom_stock_mm=[.6, .9])
        spec['rough']['depth_mm'] = [4.4, 4.6]
        r = allowance(spec)
        self.assertTrue(r['feasible'])
        self.assertEqual(r['depth_after_facing_mm'], ['4.1', '4.4'])
        self.assertEqual(r['bottom_stock_mm'], ['0.6', '0.9'])
        spec['entry_stock_mm'] = [0, .3]
        self.assertEqual(allowance(spec)['issues'], ['bottom'])

    def test_lost_slot_and_overcut_floor(self):
        spec = sample(entry_stock_mm=[4.5]*2, bottom_stock_mm=[5]*2)
        self.assertEqual(allowance(spec)['issues'], ['slot_lost'])
        spec = sample()
        spec['rough']['depth_mm'] = [4.5, 5.1]
        r = allowance(spec)
        self.assertEqual(r['bottom_stock_mm'], ['-0.1', '0.5'])
        self.assertEqual(r['issues'], ['bottom'])

    def test_exact_zero_stock_allowed_only_if_requested(self):
        spec = sample(wall_stock_mm=[0, 0], bottom_stock_mm=[0, 0])
        spec['rough'] = deepcopy(spec['finish'])
        self.assertTrue(allowance(spec)['feasible'])
        spec['max_center_shift_mm'] = '0.000000000000000001'
        self.assertFalse(allowance(spec)['feasible'])

    def test_scope_restrictions(self):
        for patch in (dict(start_deg=[60]*2), dict(start_deg=[65]*2, end_deg=[80]*2),
                      dict(end_deg=[201, 211]), dict(radius_mm=[5]*2), dict(width_mm=[0, 1]),
                      dict(depth_mm=[-1, 2]), dict(phase=30), dict(end_deg=[40, 30])):
            spec = sample()
            spec['rough'].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                allowance(spec)
        for patch in (dict(units='in'), dict(entry_stock_mm=[-.1, 0]),
                      dict(max_center_shift_mm=True), dict(max_center_shift_mm=-1),
                      dict(wall_stock_mm=[.5, .4]), dict(bottom_stock_mm=[-1, 0]),
                      dict(slot_count=4), dict(rough=[])):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                allowance(sample(**patch))
        for key in ('entry_stock_mm', 'max_center_shift_mm', 'bottom_stock_mm', 'wall_stock_mm'):
            spec = sample()
            del spec[key]
            with self.assertRaises(ValueError):
                allowance(spec)
        with self.assertRaises(ValueError):
            allowance(sample(), source={})
