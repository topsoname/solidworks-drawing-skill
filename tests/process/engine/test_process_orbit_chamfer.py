from copy import deepcopy
from math import sqrt
from unittest import TestCase

from process_access import access


def setup(**change):
    data = dict(method='orbit_chamfer', units='mm', bore_diameter_mm=[30, 30],
                tool=dict(included_angle_deg=[90, 90], flat_diameter_mm=[2, 2],
                          major_diameter_mm=[16, 16], documented_band_mm=[8, 15]),
                target=dict(basis='radial', size_mm=[1.95, 2.05], angle_to_axis_deg=[45, 45]),
                depth_basis='flat', depth_mm=[6, 6], clear_depth_mm=[7, 7],
                orbit_radius_mm=[10, 10], max_center_error_mm=0, approach_radius_mm=[6, 6])
    data.update(change)
    return data


class OrbitChamferTests(TestCase):
    def test_real_and_theoretical_tip_give_same_cut(self):
        plan = setup()
        snapshot = deepcopy(plan)
        a = access(plan)
        self.assertEqual(a, access(plan))
        self.assertEqual(snapshot, plan)
        b = access(setup(depth_basis='apex', depth_mm=[7, 7]))
        self.assertTrue(a['feasible'] and b['feasible'])
        self.assertFalse(a['released'] or a['approved'] or a['applied'])
        self.assertEqual(a['geometry'], b['geometry'])
        self.assertEqual(a['geometry']['mouth_diameter_mm'], ['34', '34'])
        self.assertEqual(b['physical_depth_mm'], ['6', '6'])
        self.assertEqual(b['bottom_gap_mm'], '1')
        self.assertEqual(a['approach_gap_mm'], '2')
        self.assertEqual(access(setup(depth_basis='apex'))['issues'], ['size'])

    def test_tip_flat_is_not_counted_twice(self):
        p = setup(depth_basis='apex', depth_mm=[7, 7])
        p['tool']['flat_diameter_mm'] = [0, 4]
        r = access(p)
        self.assertEqual(r['physical_depth_mm'], ['5', '7'])
        self.assertEqual(r['geometry']['radial_mm'], ['2', '2'])
        self.assertEqual(r['geometry']['axial_mm'], ['2', '2'])
        self.assertEqual(r['issues'], ['bottom'])
        p.update(depth_basis='flat', depth_mm=[6, 6])
        self.assertEqual(access(p)['geometry']['axial_mm'], ['1', '3'])

    def test_eccentricity_changes_width_but_not_mouth_diameter(self):
        p = setup(max_center_error_mm=.05)
        self.assertTrue(access(p)['feasible'])
        p['max_center_error_mm'] = '.05000000000000001'
        self.assertEqual(access(p)['issues'], ['size'])
        p.update(max_center_error_mm=.1, orbit_radius_mm=[9.9, 10.1], bore_diameter_mm=[30, 30.2])
        g = access(p)['geometry']
        self.assertEqual(g['radial_mm'], ['1.7', '2.2'])
        self.assertEqual(g['used_diameters_mm'], ['9.6', '14'])
        self.assertEqual(g['mouth_diameter_mm'], ['33.8', '34.2'])

    def test_limited_data_is_separate_from_physical_tool_size(self):
        p = setup()
        p['tool']['documented_band_mm'] = [10, 14]
        self.assertTrue(access(p)['feasible'])
        for band in ([10.01, 14], [10, 13.99]):
            p['tool']['documented_band_mm'] = band
            self.assertEqual(access(p)['issues'], ['band_unverified'])
        r = access(setup(depth_mm=[7, 7.1]))
        self.assertIn('beyond_cone', r['issues'])
        self.assertIsNone(r['geometry'])
        self.assertIsNone(r['approach_gap_mm'])

    def test_oblique_cut_and_axial_specification(self):
        p = setup(depth_basis='apex', depth_mm=[4, 4])
        p['tool']['included_angle_deg'] = [120, 120]
        p['target'].update(angle_to_axis_deg=[60, 60], size_mm=[1.11, 1.12], basis='axial')
        r = access(p)
        self.assertTrue(r['feasible'])
        for k, v in [('axial_mm', 4-5/sqrt(3)), ('radial_mm', 4*sqrt(3)-5)]:
            a, b = map(float, r['geometry'][k])
            self.assertLessEqual(a, v)
            self.assertGreaterEqual(b, v)
            self.assertLess(b-a, 2e-9)
        p['target']['basis'] = 'radial'
        self.assertEqual(access(p)['issues'], ['size'])
        p['target']['angle_to_axis_deg'] = [45, 45]
        self.assertIn('angle', access(p)['issues'])

    def test_entry_touches_or_bottoms(self):
        r = access(setup(approach_radius_mm=[7, 8], clear_depth_mm=[6, 7]))
        self.assertEqual(r['issues'], ['approach', 'bottom'])
        self.assertFalse(r['feasible'])

    def test_absent_cut_or_face_at_wall(self):
        for vals, issue in ((dict(depth_mm=[4, 6]), 'incomplete'),
                            (dict(orbit_radius_mm=[10, 14]), 'flat_at_wall'),
                            (dict(depth_basis='apex', depth_mm=[.9, 5]), 'incomplete')):
            r = access(setup(**vals))
            self.assertIn(issue, r['issues'])
            self.assertIsNone(r['geometry'])

    def test_bad_inputs(self):
        for change in (dict(depth_basis='tip'), dict(max_center_error_mm=10),
                       dict(approach_radius_mm=[5, 11]), dict(units='in'), dict(width=3),
                       dict(bore_diameter_mm=[38, 33]), dict(orbit_radius_mm=[False, 7])):
            with self.assertRaises(ValueError):
                access(setup(**change))
        for change in (dict(included_angle_deg=[90, 180]), dict(flat_diameter_mm=[-1, 0]),
                       dict(documented_band_mm=[0, 14]), dict(major_diameter_mm=[14, 16])):
            p = setup()
            p['tool'].update(change)
            with self.assertRaises(ValueError):
                access(p)
