"""Independent geometric checks for rectangular stock tilted in a relieved seat."""
from itertools import product
from math import cos, radians, sin, sqrt
from unittest import TestCase

from process_allowance import allowance


def plan():
    return dict(kind='corner', units='mm', right_slope_deg=45, coordinate_error_mm=0,
                base_z_mm=[0, 0],
                left=dict(land_mm=[[-4, 14], [-15, 25]], length_mm=[60, 60]),
                right=dict(land_mm=[[5, 15], [20, 30]], length_mm=[40, 40]),
                cut_mm=dict(top=[8, 8.2], opposite=[7.5, 7.6]),
                finish=dict(across_mm=[52, 52.1], center_offset_mm=[.1, .2],
                            minimum_stock_mm=dict(top=.85, opposite=1.7)),
                mark_window_mm=[72.5, 72.8])


class CornerTests(TestCase):
    def assert_contains(self, result, value, places=8):
        lo, hi = map(float, result)
        self.assertLessEqual(lo, value+1.e-10)
        self.assertGreaterEqual(hi, value-1.e-10)
        self.assertAlmostEqual(lo, hi, places)

    def test_measured_support_is_not_the_virtual_vertex(self):
        inp = plan()
        row = allowance(inp)
        self.assertEqual(inp, plan())
        self.assertEqual(row['status'], 'review_only')
        self.assertFalse(row['approved'] or row['released'])
        self.assertEqual(row['corner_xz_mm'], [['0', '0'], ['10', '10']])
        self.assert_contains(row['projected_mm'], 50*sqrt(2))
        self.assertEqual(row['flats_mm']['top'], ['16', '16.4'])
        for side, free, length in [('left', 4, 11), ('right', 5, 15)]:
            support = row['support'][side]
            self.assert_contains(support['near_mm'], free*sqrt(2))
            self.assertLessEqual(float(support['guaranteed_overlap_mm']), length*sqrt(2))
            self.assertAlmostEqual(float(support['guaranteed_overlap_mm']), length*sqrt(2), 8)
        inp['right']['land_mm'].reverse()
        inp['left']['land_mm'].reverse()
        self.assertEqual(allowance(inp), row)

    def test_rebasing_is_invariant(self):
        inp = plan()
        for k in ('left', 'right'):
            for p in inp[k]['land_mm']:
                p[0] += 10**12
                p[1] -= 10**12
        inp['base_z_mm'] = [-10**12]*2
        shift = allowance(inp)
        orig = allowance(plan())
        for key in ('height_above_base_mm', 'top_mark_mm', 'support', 'remaining_mm'):
            self.assertEqual(shift[key], orig[key])

    def test_misreading_relief_axis_changes_mark_not_stock(self):
        inp = plan()
        for side in ('left', 'right'):
            for p in inp[side]['land_mm']:
                p[1] += 1
        bad = allowance(inp)
        self.assertEqual(bad['status'], 'hold')
        self.assertEqual(bad['issues'], [dict(reason='mark_outside_window')])
        for key in ('remaining_mm', 'rough_across_mm', 'support'):
            self.assertEqual(bad[key], allowance(plan())[key])

    def test_total_can_hide_one_short_side(self):
        inp = plan()
        inp['finish']['center_offset_mm'] = [2, 2]
        bad = allowance(inp)
        self.assertEqual(bad['total_remaining_mm'], allowance(plan())['total_remaining_mm'])
        self.assertGreater(float(bad['total_remaining_mm'][0]), 2.8)
        self.assertLess(float(bad['remaining_mm']['top'][1]), 0)
        self.assertEqual(bad['status'], 'hold')
        self.assertEqual([z['side'] for z in bad['issues']], ['top'])
        inp['finish']['center_offset_mm'] = [-2.5, -2.5]
        self.assertEqual([z['side'] for z in allowance(inp)['issues']], ['opposite'])

    def test_unequal_lengths_and_rounded_coordinates(self):
        for deg in (13, 30, 46, 75):
            angle = radians(deg)
            s, c = sin(angle), cos(angle)
            def line(u, v):
                return [[round(3.+a*u, 4), round(11.+a*v, 4)] for a in (6, 145)]
            inp = plan()
            inp.pop('mark_window_mm')
            inp.update(right_slope_deg=deg, coordinate_error_mm=.00005)
            inp['left'].update(land_mm=line(-s, c), length_mm=[100, 102])
            inp['right'].update(land_mm=line(c, s), length_mm=[80, 81])
            result = allowance(inp)
            self.assertEqual(result['status'], 'review_only')
            for i, x in enumerate((3., 11.)):
                lo, hi = map(float, result['corner_xz_mm'][i])
                self.assertTrue(lo <= x <= hi)
            for key, upper in [('left', 100.), ('right', 80.)]:
                land = result['support'][key]
                self.assertEqual(float(land['overlap_from_corner_mm'][1]), upper)
                self.assertLessEqual(float(land['guaranteed_overlap_mm']), upper-6.)
            for left, right, depth, width, shift in product(
                    [100, 102], [80, 81], [8, 8.2], [52, 52.1], [.1, .2]):
                value = (left*c + right*s - width)/2 - depth - shift
                lo, hi = map(float, result['remaining_mm']['top'])
                self.assertTrue(lo-1.e-10 <= value <= hi+1.e-10)

    def test_invalid_or_underdefined_sections(self):
        for delta in [
            dict(left=dict(land_mm=[[-1, 12], [-8, 18]], length_mm=[50]*2)),
            dict(left=dict(land_mm=[[1, 9], [-8, 18]], length_mm=[50]*2)),
            dict(right=dict(land_mm=[[4, 14], [5, 15]], length_mm=[3]*2)),
            dict(right=dict(land_mm=[[4, 14], [4, 14]], length_mm=[8]*2)),
            dict(cut_mm=dict(top=[30, 30], opposite=[4, 5])),
            dict(base_z_mm=[12, 12]), dict(coordinate_error_mm=-.1),
            dict(right_slope_deg=0), dict(right_slope_deg=90), dict(right_slope_deg=True),
            dict(relief_center=[0, 10]), dict(mark_window_mm=[73, 72]), dict(units='cm')
        ]:
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                allowance(dict(plan(), **delta))
        with self.assertRaises(ValueError):
            allowance(plan(), {})
        for key in ('across_mm', 'center_offset_mm', 'minimum_stock_mm'):
            data = plan()
            del data['finish'][key]
            with self.assertRaises(ValueError):
                allowance(data)
