from copy import deepcopy
from math import radians, sqrt, tan
from unittest import TestCase

from process_recheck import recheck


def sample(**changes):
    data = dict(method='dovetail', units='mm', setup='slot_floor', given='width',
                value_mm=[25, 25], target_mm=[14.95, 15.05], width_height_mm=[10.3]*2,
                roller_diameter_mm=[8]*2, angle_deg=[60]*2, support_run_mm=[.5, 13],
                flank_height_mm=[.5, 10.3])
    data.update(changes)
    return data


class DovetailTests(TestCase):
    def test_width_at_top_of_incline_excludes_straight_mouth(self):
        data = sample()
        original = deepcopy(data)
        r = recheck(data)
        self.assertEqual(data, original)
        self.assertEqual(r['status'], 'review_only')
        self.assertFalse(r['contact_verified'] or r['released'] or r['approved'] or r['applied'])
        self.assertEqual(r['calculated'], 'reading')
        self.assertEqual(r['finding'], 'within_target')
        self.assertEqual(r['flank_contact_height_mm'], ['6', '6'])
        x = 25+20.6/sqrt(3)-8*(1+sqrt(3))
        lo, hi = map(float, r['closed'])
        self.assertLessEqual(lo, x)
        self.assertGreaterEqual(hi, x)
        self.assertLess(hi-lo, 2e-12)
        self.assertAlmostEqual(float(r['support_contact_mm'][0]), 4*sqrt(3))

    def test_reading_back_to_width_does_not_clip_measured_limits(self):
        data = sample(given='reading', value_mm=[14.99, 15.05], target_mm=[24.98, 25.05])
        r = recheck(data)
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['calculated'], 'width')
        self.assertEqual(r['finding'], 'remeasure')
        self.assertLess(float(r['closed'][0]), 24.98)
        data['target_mm'] = [25.1, 25.2]
        self.assertEqual(recheck(data)['finding'], 'outside_target')

    def test_base_and_bridge_use_different_contact_angles(self):
        data = sample(value_mm=[65]*2, width_height_mm=[0, 0], roller_diameter_mm=[16]*2,
                      support_run_mm=[0, 20], flank_height_mm=[1, 20],
                      target_mm=[108.7, 108.8], setup='rail_base')
        r = recheck(data)
        self.assertEqual(r['flank_contact_height_mm'], ['12', '12'])
        self.assertAlmostEqual(float(r['closed'][1]), 65+16*(1+sqrt(3)))
        self.assertEqual(r['status'], 'review_only')
        data.update(setup='slot_bridge', target_mm=[39.7, 39.8], opposite_plane_mm=[21]*2)
        r = recheck(data)
        self.assertEqual(r['flank_contact_height_mm'], ['4', '4'])
        self.assertAlmostEqual(float(r['closed'][0]), 65-16*(1+1/sqrt(3)))
        self.assertEqual(r['status'], 'review_only')
        data.update(setup='slot_floor')
        r = recheck(data)
        self.assertEqual(r['finding'], 'outside_target')
        self.assertAlmostEqual(float(r['closed'][0]), 65-16*(1+sqrt(3)))

    def test_interior_angle_governs_at_roller_contact_height(self):
        data = sample(angle_deg=[55, 65], width_height_mm=[6, 6], target_mm=[10, 10.06])
        r = recheck(data)
        lo, hi = map(float, r['closed'])
        self.assertAlmostEqual(hi, 25-8-2*sqrt(12))
        self.assertEqual(r['finding'], 'remeasure')
        endpoints = []
        for a in (55, 65):
            u = 1/tan(radians(a/2))
            endpoints.append(25-8-2*u-6/u)
        self.assertAlmostEqual(lo, min(endpoints))
        self.assertLess(max(endpoints), 10.06)
        self.assertGreater(hi, 10.06)

    def test_interior_minimum_for_external_measurement(self):
        data = sample(setup='rail_base', angle_deg=[50, 70], width_height_mm=[6, 6],
                      target_mm=[39.95, 41])
        r = recheck(data)
        self.assertAlmostEqual(float(r['closed'][0]), 33+2*sqrt(12))
        self.assertEqual(r['finding'], 'remeasure')

    def test_height_and_angle_correlation_for_slot_bridge(self):
        r = recheck(sample(setup='slot_bridge', given='reading', value_mm=[19, 19.1],
                           opposite_plane_mm=[11, 12], width_height_mm=[1.9, 2.1],
                           angle_deg=[50, 70], roller_diameter_mm=[7.9, 8.1],
                           target_mm=[32, 36]))
        lo, hi = map(float, r['closed'])
        self.assertAlmostEqual(lo, 19+7.9+2*sqrt((7.9-1.9)*1.9))
        u = [tan(radians(a/2)) for a in (50, 70)]
        self.assertAlmostEqual(hi, 19.1+8.1+max(6*v+2.1/v for v in u))

    def test_contact_cannot_be_at_edge_of_face_or_in_relief(self):
        for patch, issue in ((dict(flank_height_mm=[6, 11]), 'flank_contact'),
                             (dict(flank_height_mm=[.1, 6]), 'flank_contact'),
                             (dict(flank_height_mm=[6.1, 10]), 'flank_contact'),
                             (dict(support_run_mm=[0, 6.9]), 'support_contact'),
                             (dict(support_run_mm=[7, 10]), 'support_contact'),
                             (dict(setup='slot_bridge', opposite_plane_mm=[8, 9],
                                   flank_height_mm=[0, 7]), 'opposite_plane')):
            with self.subTest(patch=patch):
                r = recheck(sample(**patch))
                self.assertEqual(r['status'], 'hold')
                self.assertNotIn('closed', r)
                self.assertIn(issue, r['issues'])

    def test_pins_must_be_separated_and_width_must_stay_positive(self):
        r = recheck(sample(value_mm=[20, 21], width_height_mm=[0, 0]))
        self.assertIn('rollers_touch', r['issues'])
        r = recheck(sample(setup='rail_base', given='reading', value_mm=[21]*2,
                           width_height_mm=[10, 10]))
        self.assertIn('invalid_width', r['issues'])

    def test_validate_inputs(self):
        for patch in (dict(setup='slot'), dict(given='measured'), dict(units='in'),
                      dict(angle_deg=[20, 90]), dict(roller_diameter_mm=[0, 1]),
                      dict(support_run_mm=[3, 3]), dict(flank_height_mm=[-.1, 10]),
                      dict(width_height_mm=[-.1, 0]), dict(target_mm=[1, 0]),
                      dict(opposite_plane_mm=[2, 3]), dict(setup='slot_bridge'),
                      dict(slope_height=1)):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                recheck(sample(**patch))
