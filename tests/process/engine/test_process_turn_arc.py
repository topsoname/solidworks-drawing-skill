from copy import deepcopy
from math import sqrt
from unittest import TestCase

from process_allowance import allowance


def sample(**changes):
    plan = dict(kind='turn_arc', units='mm', surface='outer', bulge='outward',
                span_mm=[12, 12], radius_mm=[10, 10], end_diameter_mm=[30, 30],
                source_diameter_mm=[36, 36], max_axis_shift_mm=0, radial_stock_mm=[1, 3])
    plan.update(changes)
    return plan


def uneven(left, right, **changes):
    p = sample(left_diameter_mm=left, right_diameter_mm=right, **changes)
    del p['end_diameter_mm']
    return p


class TurnArcTests(TestCase):
    def test_crown_takes_stock_between_equal_ends(self):
        p = sample()
        old = deepcopy(p)
        r = allowance(p)
        self.assertEqual(old, p)
        self.assertEqual(r, allowance(p))
        self.assertEqual(r['profile_diameter_mm'], ['30', '34'])
        self.assertEqual(r['limiting_arc']['from_left_mm'], ['6', '6'])
        self.assertEqual(r['radial_stock_mm'], ['1', '3'])
        self.assertTrue(r['feasible'])
        self.assertEqual(r['status'], 'review_only')
        self.assertFalse(r['applied'] or r['approved'] or r['released'])

    def test_straight_chord_would_pass_undersize_stock(self):
        p = sample(span_mm=[16]*2, radius_mm=[11.5]*2, end_diameter_mm=[20]*2,
                   source_diameter_mm=[25]*2, radial_stock_mm=[0, 3])
        r = allowance(p)
        self.assertEqual(r['issues'], ['stock_min'])
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['limiting_arc']['from_left_mm'], ['8', '8'])
        d = 43-2*sqrt(11.5**2-8**2)
        self.assertAlmostEqual(float(r['profile_diameter_mm'][1]), d, places=10)
        self.assertAlmostEqual(float(r['radial_stock_mm'][0]), (25-d)/2, places=10)

    def test_valley_checks_maximum_cut_and_bore_checks_minimum(self):
        r = allowance(sample(bulge='inward'))
        self.assertEqual(r['radial_stock_mm'], ['3', '5'])
        self.assertEqual(r['issues'], ['stock_max'])
        v = allowance(sample(surface='inner', bulge='inward', source_diameter_mm=[24]*2))
        self.assertEqual(v['radial_stock_mm'], ['1', '3'])
        self.assertTrue(v['feasible'])
        p = sample(surface='inner', bulge='inward', source_diameter_mm=[26.2]*2)
        self.assertEqual(allowance(p)['issues'], ['stock_min'])

    def test_unequal_ends_shift_the_extreme(self):
        for left, right, x in [(26, 28, '4'), (28, 26, '3')]:
            p = uneven([left]*2, [right]*2, radius_mm=[5]*2, span_mm=[7]*2,
                       source_diameter_mm=[32]*2)
            r = allowance(p)
            self.assertEqual(r['limiting_arc']['from_left_mm'], [x, x])
            self.assertEqual(r['profile_diameter_mm'], ['26', '30'])
            self.assertTrue(r['feasible'])
        v = allowance(uneven([34]*2, [32]*2, radius_mm=[5]*2, span_mm=[7]*2,
                             source_diameter_mm=[28]*2, surface='inner', bulge='inward'))
        self.assertEqual(v['limiting_arc']['from_left_mm'], ['4', '4'])
        self.assertEqual(v['profile_diameter_mm'], ['30', '34'])
        self.assertTrue(v['feasible'])

    def test_vertex_beyond_arc_does_not_consume_stock(self):
        for left, right, x in [(20, 26, '1'), (26, 20, '0')]:
            p = uneven([left]*2, [right]*2, radius_mm=[5]*2, span_mm=[1]*2,
                       source_diameter_mm=[28]*2, radial_stock_mm=[1, 4])
            r = allowance(p)
            self.assertEqual(r['limiting_arc']['from_left_mm'], [x, x])
            self.assertEqual(r['radial_stock_mm'], ['1', '4'])
            self.assertTrue(r['feasible'])

    def test_exact_half_circle_and_single_shared_dimension(self):
        p = sample(radius_mm=[6]*2, end_diameter_mm=[25, 30],
                   source_diameter_mm=[44, 45], radial_stock_mm=[1, 10])
        r = allowance(p)
        self.assertTrue(r['feasible'])
        self.assertEqual(r['profile_diameter_mm'], ['25', '42'])
        p['left_diameter_mm'] = p['right_diameter_mm'] = p.pop('end_diameter_mm')
        with self.assertRaises(ValueError):
            allowance(p)

    def test_worst_extent_and_axis_offset_at_two_opposite_sides(self):
        p = uneven([25.8, 26], [27.9, 28], span_mm=[6.7, 7], radius_mm=[5, 6],
                   source_diameter_mm=[32, 32.2], max_axis_shift_mm=.1)
        r = allowance(p)
        self.assertEqual(r['source_radius_mm'], ['15.9', '16.2'])
        self.assertEqual(r['profile_diameter_mm'], ['25.8', '30'])
        self.assertEqual(r['radial_stock_mm'], ['0.9', '3.3'])
        self.assertEqual(r['issues'], ['stock_min', 'stock_max'])

    def test_non_graph_or_negative_radius(self):
        # The small span can fold too, even when the large span is valid.
        for p in (uneven([20]*2, [26]*2, span_mm=[.9, 1], radius_mm=[5]*2),
                  sample(span_mm=[12, 20.1]), sample(bulge='inward', end_diameter_mm=[4, 5])):
            with self.assertRaises(ValueError):
                allowance(p)

    def test_unknown_and_ambiguous_inputs(self):
        for change in (dict(units='inch'), dict(max_axis_shift_mm=-1),
                       dict(surface='bore'), dict(bulge='unknown'), dict(end_diameter_mm=[0, 1]),
                       dict(radius_mm=[False, 3]), dict(left_diameter_mm=[13, 13]),
                       dict(radial_stock_mm=[-.1, 3]), dict(axial_allowance=2)):
            with self.assertRaises(ValueError):
                allowance(sample(**change))
        with self.assertRaises(ValueError):
            allowance(sample(), {})
