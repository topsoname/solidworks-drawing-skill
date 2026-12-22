from copy import deepcopy
from fractions import Fraction
from math import hypot
from unittest import TestCase

from process_allowance import allowance


def slot(pos, ref, length, basis, width, depth):
    return dict(start_mm=[pos]*2, start_at=ref, length_mm=[length]*2,
                length_basis=basis, width_mm=[width]*2, depth_mm=[depth]*2,
                axis_y_mm=[0, 0])


def sample(**changes):
    p = dict(kind='round_slot', units='mm',
             rough=slot(15.5, 'tip', 63, 'overall', 14, 5),
             finish=slot(23, 'center', 56, 'center_to_tip', 16, 5.2),
             entry_stock_mm=[0, 0], wall_stock_mm=[0, 2], bottom_stock_mm=[.2]*2)
    p.update(changes)
    return p


class RoundSlotTests(TestCase):
    def test_shorter_slot_but_larger_center_distance(self):
        p = sample(start_stock_mm=[.5]*2, end_stock_mm=[.5]*2, side_stock_mm=[1]*2)
        before = deepcopy(p)
        r = allowance(p)
        self.assertEqual(p, before)
        self.assertEqual(allowance(p), r)
        self.assertTrue(r['feasible'])
        self.assertEqual(r['status'], 'review_only')
        self.assertFalse(r['approved'] or r['applied'] or r['released'])
        self.assertEqual(r['rough']['center_distance_mm'], ['49']*2)
        self.assertEqual(r['finish']['center_distance_mm'], ['48']*2)
        self.assertEqual(r['finish']['overall_mm'], ['64']*2)
        self.assertEqual(r['finish']['end_tip_mm'], ['79']*2)
        self.assertEqual(r['wall_bounds_mm'], ['0.5', '1'])

    def test_reference_and_length_are_independent(self):
        for start, at in [(15, 'tip'), (23, 'center')]:
            for length, kind in [(64, 'overall'), (56, 'center_to_tip'), (48, 'centers')]:
                finish = slot(start, at, length, kind, 16, 5.2)
                self.assertEqual(allowance(sample(finish=finish)), allowance(sample()))

    def test_width_range_cancels_at_both_tips(self):
        p = sample()
        p['rough']['width_mm'] = [13, 15]
        r = allowance(p)
        self.assertEqual(r['rough']['first_center_mm'], ['22', '23'])
        self.assertEqual(r['rough']['last_center_mm'], ['71', '72'])
        self.assertEqual(r['rough']['end_tip_mm'], ['78.5']*2)
        self.assertEqual(r['rough']['overall_mm'], ['63']*2)
        self.assertEqual(r['wall_bounds_mm'], ['0.5', '1.5'])

    def test_combined_shift_gouges_only_at_oblique_normals(self):
        p = sample(start_stock_mm=[.5]*2, end_stock_mm=[.5]*2, side_stock_mm=[.1, 1.9])
        p['rough']['axis_y_mm'] = [.9]*2
        r = allowance(p)
        self.assertEqual(r['issues'], ['wall_min'])
        self.assertFalse(r['feasible'])
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['plus_y_stock_mm'], ['0.1']*2)
        self.assertEqual(r['minus_y_stock_mm'], ['1.9']*2)
        self.assertAlmostEqual(float(r['wall_bounds_mm'][0]), 1-hypot(.5, .9), places=11)

    def test_exact_contact_permitted_only_with_zero_requirement(self):
        p = sample(wall_stock_mm=[0, 2])
        p['rough'].update(start_mm=[15.4]*2, axis_y_mm=[-.8, .8], length_mm=[63]*2)
        r = allowance(p)
        self.assertEqual(r['start_bounds_mm'], ['0', '1.8'])
        self.assertTrue(r['feasible'])
        p['wall_stock_mm'][0] = '0.000000000000000001'
        self.assertEqual(allowance(p)['issues'], ['wall_min'])

    def test_short_rough_end_raises_upper_limit(self):
        p = sample(wall_stock_mm=[0, 2.1])
        p['rough'].update(length_mm=[61.4]*2, axis_y_mm=[0, .4])
        r = allowance(p)
        self.assertEqual(r['end_stock_mm'], ['2.1']*2)
        self.assertEqual(r['end_bounds_mm'][0], '0.6')
        self.assertGreater(Fraction(r['end_bounds_mm'][1]), Fraction(21, 10))
        self.assertEqual(r['issues'], ['wall_max'])

    def test_distinct_face_limits_and_interval_motion(self):
        p = sample(start_stock_mm=[0, .5], end_stock_mm=[.5, 1], side_stock_mm=[.8, 1.2])
        p['rough'].update(start_mm=[15.5, 15.7], axis_y_mm=[-.25, 0])
        r = allowance(p)
        self.assertEqual(r['start_stock_mm'], ['0.5', '0.7'])
        self.assertEqual(r['end_stock_mm'], ['0.3', '0.5'])
        self.assertEqual(r['issues'], ['start', 'end', 'side'])

    def test_facing_loss_and_bottom(self):
        r = allowance(sample(entry_stock_mm=[.1, .2]))
        self.assertEqual(r['depth_after_facing_mm'], ['4.8', '4.9'])
        self.assertEqual(r['bottom_stock_mm'], ['0.3', '0.4'])
        self.assertEqual(r['issues'], ['bottom'])
        p = sample(entry_stock_mm=[.2, 5], bottom_stock_mm=[0, 6])
        self.assertEqual(allowance(p)['issues'], ['slot_lost'])

    def test_invalid_or_unsupported(self):
        for bad in (dict(width_mm=[0, 2]), dict(length_mm=[14, 15]),
                    dict(length_basis='radius'), dict(start_at='end'),
                    dict(start_mm=[74, 74]), dict(axis_y_mm=[0, False]),
                    dict(rotation=2)):
            p = sample()
            p['rough'].update(bad)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                allowance(p)
        for change in (dict(units='cm'), dict(side_stock_mm=[-1, 1]),
                       dict(entry_stock_mm=[-1, 0]), dict(wall_stock_mm=[2, 1])):
            with self.assertRaises(ValueError):
                allowance(sample(**change))
        with self.assertRaises(ValueError):
            allowance(sample(), {})
