"""Coverage of a bounded round section at the endpoints of regular flats."""
from copy import deepcopy
from fractions import Fraction as F
from itertools import product
from unittest import TestCase

from process_allowance import allowance


def sample(**patch):
    cfg = dict(kind='flats', units='mm', sides=6, ideal_diameter_mm=[23.5, 24],
               across_mm=[19.9, 20], coverage='sharp', max_offset_mm=.08,
               radial_reserve_mm=.02, diameter_step_mm=.05)
    cfg.update(patch)
    return cfg


def limited(n, **patch):
    return sample(coverage=dict(centered_length_mm=n), **patch)


def rectangle(**patch):
    spec = sample(sides=4, ideal_diameter_mm=[25, 25.5], max_offset_mm=.25,
                  radial_reserve_mm=.15, diameter_step_mm=.5,
                  across_mm={'X': [15.9, 16], 'Y': [19.9, 20]},
                  coverage=dict(corner_radius_mm=[2, 2.1],
                                center_mm={'X': [0, 0], 'Y': [0, 0]}))
    spec.update(patch)
    return spec


def two_stages(**patch):
    data = sample(sides=4, across_mm=[15.8, 16], ideal_diameter_mm=[20.3, 21],
                  max_offset_mm=.1, radial_reserve_mm=.05, diameter_step_mm=.1,
                  coverage=dict(finish_across_mm=[11.6, 11.8], max_shift_mm=.1,
                                side_stock_mm=[1.9, 2.3]))
    data.update(patch)
    return data


class FinishProjectionTests(TestCase):
    def test_full_next_face_without_full_rough_corners(self):
        d = two_stages()
        original = deepcopy(d)
        result = allowance(d)
        self.assertEqual(d, original)
        self.assertEqual(result, allowance(d))
        self.assertEqual(result['status'], 'review_only')
        self.assertFalse(result['sharp_covered'])
        self.assertFalse(result['approved'] or result['released'] or result['applied'])
        self.assertEqual(result['required_lower_mm'], ['20.3']*2)
        self.assertEqual(result['on_grid_mm'], '20.3')
        cov = result['coverage']
        self.assertTrue(cov['finish_corners_covered'])
        self.assertEqual(cov['required_centered_length_mm'], ['12']*2)
        self.assertEqual(cov['plane_gap_mm'], ['1.9', '2.3'])

    def test_round_stock_can_cover_final_corners_but_clip_the_rough_face(self):
        d = two_stages(ideal_diameter_mm=['20.299999999999999999', 21])
        result = allowance(d)
        self.assertEqual(result['status'], 'hold')
        self.assertTrue(result['coverage']['finish_corners_covered'])
        self.assertEqual(result['issues'], [dict(kind='insufficient_coverage')])
        d['ideal_diameter_mm'][0] = 17
        self.assertFalse(allowance(d)['coverage']['finish_corners_covered'])

    def test_moving_only_stock_axis_does_not_change_plane_stock(self):
        d = two_stages(max_offset_mm=.2)
        result = allowance(d)
        self.assertEqual(result['coverage']['plane_gap_mm'], ['1.9', '2.3'])
        self.assertEqual(result['on_grid_mm'], '20.5')
        self.assertEqual(result['issues'], [dict(kind='insufficient_coverage')])

    def test_diameter_cannot_correct_side_stock(self):
        d = two_stages(ideal_diameter_mm=[30, 30])
        d['coverage']['max_shift_mm'] = .11
        out = allowance(d)
        self.assertEqual(out['coverage']['plane_gap_mm'], ['1.89', '2.31'])
        self.assertEqual(out['issues'], [dict(kind='short_side_stock'),
                                        dict(kind='excess_side_stock')])
        self.assertTrue(out['sharp_covered'])
        self.assertEqual(out['status'], 'hold')

    def test_hex_tangential_shift_beyond_shortest_rough_flat(self):
        data = two_stages(sides=6, ideal_diameter_mm=[24, 25], across_mm=[19, 19],
                          coverage=dict(finish_across_mm=[18, 18], max_shift_mm=.3,
                                        side_stock_mm=[.2, .8]))
        out = allowance(data)
        self.assertTrue(out['coverage']['finish_corners_covered'])
        self.assertEqual(out['issues'], [dict(kind='longer_than_flat')])
        self.assertIsNone(out['required_lower_mm'])
        self.assertIsNone(out['on_grid_mm'])
        data['coverage']['max_shift_mm'] = .28
        self.assertEqual(allowance(data)['status'], 'review_only')

    def test_hex_limit_and_grid_exact_even_with_nested_root(self):
        d = two_stages(sides=6, ideal_diameter_mm=['22.726060896607898753', 24],
                       across_mm=[20, 20], max_offset_mm=0, radial_reserve_mm=0,
                       diameter_step_mm='1e-18',
                       coverage=dict(finish_across_mm=[18, 18], max_shift_mm=.2,
                                     side_stock_mm=[.8, 1.2]))
        out = allowance(d)
        self.assertEqual(out['status'], 'hold')
        self.assertEqual(out['on_grid_mm'], '22.726060896607898754')
        d['ideal_diameter_mm'][0] = out['on_grid_mm']
        self.assertEqual(allowance(d)['status'], 'review_only')

    def test_next_stage_larger_or_shifted_past_rough_plane(self):
        d = two_stages(ideal_diameter_mm=[32, 32])
        d['coverage'].update(finish_across_mm=[16, 16], side_stock_mm=[0, 1])
        result = allowance(d)
        self.assertFalse(result['coverage']['finish_corners_covered'])
        self.assertEqual(result['issues'], [dict(kind='short_side_stock'),
                                           dict(kind='longer_than_flat')])

    def test_zero_shift_includes_equal_faces(self):
        for n in (4, 6):
            d = two_stages(sides=n, across_mm=[16, 16], max_offset_mm=0,
                           radial_reserve_mm=0, coverage=dict(finish_across_mm=[16, 16],
                           max_shift_mm=0, side_stock_mm=[0, 0]))
            out = allowance(d)
            d['coverage'] = 'sharp'
            r = allowance(d)
            for k in ('on_grid_mm', 'required_lower_mm', 'status', 'issues'):
                self.assertEqual(out[k], r[k])

    def test_explicit_shift_and_bounds(self):
        for field, bad in (('max_shift_mm', -1), ('max_shift_mm', False),
                           ('side_stock_mm', [-1, 1]), ('side_stock_mm', [2, 1]),
                           ('finish_across_mm', [0, 1]), ('finish_across_mm', [1]),
                           ('centered_length_mm', 2), ('rotation_deg', 5)):
            d = two_stages()
            d['coverage'][field] = bad
            with self.subTest(field=field, bad=bad), self.assertRaises(ValueError):
                allowance(d)
        for field in two_stages()['coverage']:
            d = two_stages()
            del d['coverage'][field]
            with self.assertRaises(ValueError):
                allowance(d)


class RectangleCoverageTests(TestCase):
    def test_true_radius_can_fit_without_covering_sharp_corners(self):
        spec = rectangle()
        original = deepcopy(spec)
        r = allowance(spec)
        self.assertEqual(spec, original)
        self.assertFalse(r['sharp_covered'])
        self.assertEqual(r['scope'], 'rectangular_section_only')
        self.assertEqual(r['status'], 'review_only')
        self.assertFalse(r['approved'] or r['applied'] or r['released'])
        self.assertEqual(r['least_radial_stock_mm'], ['0.25']*2)
        self.assertEqual(r['required_lower_mm'], ['24.8']*2)
        self.assertEqual(r['on_grid_mm'], '25')
        spec['coverage']['corner_radius_mm'] = [0, 0]
        r = allowance(spec)
        self.assertEqual(r['issues'], [dict(kind='insufficient_coverage')])
        self.assertEqual(r['on_grid_mm'], '26.5')

    def test_minimum_radius_and_maximum_width_govern(self):
        spec = rectangle(ideal_diameter_mm=[24.8, 27])
        self.assertEqual(allowance(spec)['least_radial_stock_mm'], ['0.15']*2)
        self.assertEqual(allowance(spec)['status'], 'review_only')
        spec['coverage']['corner_radius_mm'][0] = '1.999999999999999999'
        self.assertEqual(allowance(spec)['status'], 'hold')
        spec['coverage']['corner_radius_mm'] = [2, 2.1]
        spec['across_mm']['Y'][1] = '20.000000000000000001'
        self.assertEqual(allowance(spec)['status'], 'hold')

    def test_known_center_and_remaining_uncertainty(self):
        for x, y in (([-3, 1], [1, 4]), ([0, 3], [-4, -1])):
            spec = rectangle(ideal_diameter_mm=[34.8, 35])
            spec['coverage']['center_mm'] = {'X': x, 'Y': y}
            result = allowance(spec)
            self.assertEqual(result['required_lower_mm'], ['34.8']*2)
            self.assertEqual(result['on_grid_mm'], '35')
            self.assertEqual(result['status'], 'review_only')
            spec['max_offset_mm'] = .251
            self.assertEqual(allowance(spec)['status'], 'hold')

    def test_full_footprint_agrees_with_sharp_square(self):
        for limit in (12, 22, 23, 28):
            spec = rectangle(ideal_diameter_mm=[limit, 31], across_mm=dict(X=[12, 15], Y=[12, 15]))
            spec['coverage']['corner_radius_mm'] = [0, 0]
            rect = allowance(spec)
            square = allowance(dict(spec, coverage='sharp', across_mm=[12, 15]))
            for key in ('sharp_covered', 'required_lower_mm', 'on_grid_mm', 'status', 'issues'):
                self.assertEqual(rect[key], square[key])

    def test_capsule_and_disk_at_limiting_radius(self):
        spec = rectangle(across_mm=dict(X=[8, 8], Y=[10, 10]), max_offset_mm=0, radial_reserve_mm=0)
        spec['coverage']['corner_radius_mm'] = [4, 4]
        del spec['ideal_diameter_mm'], spec['diameter_step_mm']
        spec['radius_bounds_mm'] = [5, 5.2]
        r = allowance(spec)
        self.assertEqual(r['required_lower_mm'], ['10']*2)
        self.assertIsNone(r['on_grid_mm'])
        self.assertEqual(r['least_radial_stock_mm'], ['0']*2)
        spec['across_mm']['Y'] = [8, 8]
        self.assertEqual(allowance(spec)['required_lower_mm'], ['8']*2)

    def test_near_irrational_limit_decided_before_display_rounding(self):
        spec = rectangle(across_mm=dict(X=[1, 1], Y=[1, 1]), max_offset_mm=0,
                         radial_reserve_mm=0, diameter_step_mm='1e-18')
        spec['coverage']['corner_radius_mm'] = [0, 0]
        floor, upper = '1.414213562373095048', '1.414213562373095049'
        spec['ideal_diameter_mm'] = [floor, 2]
        self.assertEqual(allowance(spec)['status'], 'hold')
        spec['ideal_diameter_mm'] = [upper, 2]
        result = allowance(spec)
        self.assertEqual(result['status'], 'review_only')
        self.assertEqual(result['on_grid_mm'], upper)

    def test_no_material_after_offset_even_if_squared_difference_is_large(self):
        result = allowance(rectangle(max_offset_mm=80))
        self.assertEqual(result['available_diameter_mm'], '0')
        self.assertEqual(result['status'], 'hold')
        self.assertEqual(result['least_radial_stock_mm'], ['-79.5']*2)

    def test_unsupported_geometry_and_missing_center(self):
        for patch in (dict(sides=6), dict(coverage='sharp'), dict(across_mm=dict(X=[2, 3])),
                      dict(coverage=dict(corner_radius_mm=[1, 2])),
                      dict(across_mm=dict(X=[-2, 3], Y=[6, 7]))):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                allowance(rectangle(**patch))
        for key, bad in (('corner_radius_mm', [0, 8]), ('corner_radius_mm', [-1, 0]),
                         ('center_mm', dict(X=[0, 0])), ('centered_length_mm', 1)):
            spec = rectangle()
            spec['coverage'][key] = bad
            with self.subTest(key=key), self.assertRaises(ValueError):
                allowance(spec)


class FlatCoverageTests(TestCase):
    def test_sharp_enclosure_and_grid(self):
        data = sample()
        original = deepcopy(data)
        r = allowance(data)
        self.assertEqual(r['issues'], [])
        self.assertEqual(r['scope'], 'regular_section_only')
        self.assertEqual(r['available_diameter_mm'], '23.3')
        self.assertTrue(r['sharp_covered'])
        self.assertFalse(r['approved'] or r['released'] or r['applied'])
        self.assertEqual(r['on_grid_mm'], '23.3')
        lb, ub = map(F, r['required_lower_mm'])
        self.assertLessEqual(3*(lb-F('.2'))**2, 1600)
        self.assertGreaterEqual(3*(ub-F('.2'))**2, 1600)
        a, b = map(F, r['centered_length_bound_mm'])
        self.assertLessEqual(3*a*a, F('19.9')**2)
        self.assertGreaterEqual(3*b*b, F('19.9')**2)
        self.assertEqual(data, original)

    def test_shorter_flat_not_full_vertices(self):
        d = dict(sides=4, across_mm=[8, 8], ideal_diameter_mm=[10.2, 10.4])
        r = allowance(limited(6, **d))
        self.assertEqual(r['status'], 'review_only')
        self.assertEqual(r['required_lower_mm'], ['10.2', '10.2'])
        self.assertEqual(r['centered_length_bound_mm'], ['6', '6'])
        self.assertFalse(r['sharp_covered'])
        self.assertEqual(r['on_grid_mm'], '10.2')
        self.assertEqual(allowance(sample(**d))['status'], 'hold')
        self.assertEqual(allowance(limited('6.000000000000000001', **d))['on_grid_mm'], '10.25')

    def test_different_limits_control_side_and_chord(self):
        cfg = limited(6, sides=4, across_mm=[5.99, 8], ideal_diameter_mm=[10.2, 10.4])
        for lower in (10.2, 400):
            cfg['ideal_diameter_mm'] = [lower, lower+1]
            r = allowance(cfg)
            self.assertEqual(r['issues'], [dict(kind='longer_than_flat')])
            self.assertIsNone(r['required_lower_mm'])
            self.assertIsNone(r['on_grid_mm'])
            self.assertEqual(r['centered_length_bound_mm'], ['5.99', '5.99'])
        cfg['across_mm'] = [6, 8]
        cfg['ideal_diameter_mm'] = ['10.199999999999999999', 11]
        self.assertEqual(allowance(cfg)['issues'], [dict(kind='insufficient_coverage')])

    def test_radius_bounds_and_unavailable_center(self):
        data = sample(radius_bounds_mm=[11.75, 12])
        del data['ideal_diameter_mm']
        self.assertEqual(allowance(data), allowance(sample()))
        data['max_offset_mm'] = 40
        r = allowance(data)
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['centered_length_bound_mm'], ['0', '0'])
        self.assertFalse(r['sharp_covered'])
        self.assertEqual(r['available_diameter_mm'], '0')

    def test_classification_independent_of_display_rounding(self):
        # The exact square root lies strictly between adjacent decimal inputs.
        for diameter, expected in [('1.414213562373095048', 'hold'),
                                   ('1.414213562373095049', 'review_only')]:
            r = allowance(sample(sides=4, max_offset_mm=0, radial_reserve_mm=0, across_mm=[1, 1],
                                 ideal_diameter_mm=[diameter, 2], diameter_step_mm='1e-18'))
            self.assertEqual(r['status'], expected)
            self.assertEqual(r['on_grid_mm'], '1.414213562373095049')

    def test_unrounded_offset_and_adjacent_grid(self):
        cfg = limited(3, sides=4, across_mm=[3, 4], max_offset_mm=.027,
                      radial_reserve_mm=.028, diameter_step_mm=.1)
        self.assertEqual(allowance(cfg)['on_grid_mm'], '5.2')
        cfg.pop('diameter_step_mm')
        r = allowance(cfg)
        self.assertIsNone(r['on_grid_mm'])
        self.assertEqual(r['required_lower_mm'], ['5.11', '5.11'])

    def test_small_grid_oracle(self):
        for sides, size, length, offset in product((4, 6), range(2, 7), (0, 1, 2, 3), (0, .1)):
            cfg = sample(sides=sides, across_mm=[size, size], diameter_step_mm=.2,
                         max_offset_mm=offset, radial_reserve_mm=.05)
            if length:
                cfg['coverage'] = dict(centered_length_mm=length)
            limit = F(size*size, 3 if sides == 6 else 1)
            required = F(length**2) if length else limit
            available = [(F(i, 5), F(i, 5)-2*F(str(offset))-F('0.1')) for i in range(1, 60)]
            valid = [d for d, v in available if v >= 0 and required <= limit
                     and v**2-size**2 >= required]
            result = allowance(cfg)
            if valid:
                self.assertEqual(F(result['on_grid_mm']), valid[0])
            else:
                self.assertIsNone(result['on_grid_mm'])

    def test_strict_specs(self):
        for patch in (dict(sides=5), dict(sides=4.0), dict(sides=False),
                      dict(units='in'), dict(radius_bounds_mm=[2, 3]), dict(stock_mm=14),
                      dict(across_mm=[-1, 3]), dict(ideal_diameter_mm=[4, 3]),
                      dict(diameter_step_mm=0), dict(coverage=True), dict(coverage={}),
                      dict(coverage='square'), dict(max_offset_mm=-.1), dict(radial_reserve_mm=-.2),
                      dict(coverage=dict(centered_length_mm=0)),
                      dict(coverage=dict(centered_length_mm=1, radius_mm=1))):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                allowance(sample(**patch))
        for key in ('coverage', 'sides', 'max_offset_mm', 'radial_reserve_mm', 'ideal_diameter_mm'):
            data = sample()
            del data[key]
            with self.assertRaises(ValueError):
                allowance(data)
        with self.assertRaises(ValueError):
            allowance(sample(), source={})
