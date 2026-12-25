from copy import deepcopy
from math import cos, radians, sin, sqrt, tan
from unittest import TestCase

from process_access import access


def sample(**changes):
    spec = dict(method='radial_blind', units='mm', outside_diameter=[50, 50.2],
                inside_diameter=[5.9, 6], length=[17, 17.2], from_end=[8, 8.1],
                diameter=[11.9, 12], point_angle=[90, 90], depth=[13.9, 14],
                depth_to='full', equal_count=6, max_pitch_loss_deg=0,
                minimum=dict(bore=1, ends=1, between=.5, straight=10))
    spec.update(changes)
    return spec


class RadialBlindTests(TestCase):
    def test_six_positions_most_critical_at_end_of_straight_wall(self):
        spec = sample()
        original = deepcopy(spec)
        r = access(spec)
        self.assertEqual(spec, original)
        self.assertEqual(r['status'], 'review_only')
        self.assertFalse(r['released'] or r['applied'] or r['approved'])
        self.assertEqual(r['pitch_deg'], '60')
        self.assertEqual(r['point_height'], ['5.95', '6'])
        self.assertEqual(r['tip_depth'], ['19.85', '20'])
        checks = r['checks']
        self.assertEqual(checks['bore']['lower'], '2')
        self.assertEqual(checks['near_end']['lower'], '2')
        self.assertEqual(checks['far_end']['lower'], '2.9')
        self.assertEqual(checks['between']['governing'], 'shoulder')
        self.assertAlmostEqual(float(checks['between']['lower']), 11-6*sqrt(3))
        self.assertAlmostEqual(float(checks['straight']['lower']), 13.9-25+sqrt(589))

    def test_neighbor_interference_before_drilling_into_bore(self):
        r = access(sample(depth=[15, 15]))
        self.assertFalse(r['feasible'])
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['issues'], ['between'])
        self.assertTrue(r['checks']['bore']['sufficient'])
        self.assertLess(float(r['checks']['between']['lower']), 0)

    def test_bore_web_can_govern_with_opposed_holes(self):
        row = access(sample(equal_count=2, depth=[16, 16], minimum={}))
        self.assertEqual(row['issues'], ['bore'])
        self.assertEqual(row['checks']['bore']['lower'], '0')
        self.assertEqual(row['checks']['between']['governing'], 'tip')
        self.assertEqual(row['checks']['between']['lower'], '6')

    def test_exact_opposed_tip_clearance_keeps_decimal_limit(self):
        spec = sample(equal_count=2, depth_to='tip', depth=['20.0000000000000001']*2,
                      minimum={'between': '9.9999999999999998'})
        row = access(spec)
        self.assertTrue(row['feasible'])
        self.assertEqual(row['checks']['between']['lower'], '9.9999999999999998')

    def test_fixed_tip_tracks_shared_radius(self):
        spec = sample(depth_to='tip', depth=[20, 20], diameter=[6, 12])
        row = access(spec)
        self.assertTrue(row['feasible'])
        self.assertEqual(row['full_depth'], ['14', '17'])
        self.assertEqual(row['checks']['bore']['lower'], '2')
        self.assertAlmostEqual(float(row['checks']['between']['lower']), 11-6*sqrt(3))

    def test_different_point_extremes_for_the_two_depth_bases(self):
        spec = sample(depth_to='tip', depth=[19, 19], point_angle=[80, 110], minimum={})
        a = access(spec)
        self.assertEqual(a['checks']['bore']['lower'], '3')
        self.assertAlmostEqual(float(a['checks']['between']['lower']),
                               6+6/tan(radians(55))-6*sqrt(3), places=8)
        b = access(dict(spec, depth_to='full', depth=[14, 14]))
        self.assertAlmostEqual(float(b['checks']['bore']['lower']),
                               25-14-6/tan(radians(40))-3, places=8)
        self.assertAlmostEqual(float(b['checks']['between']['lower']), 11-6*sqrt(3))

    def test_point_angle_matches_pitch(self):
        for by, depth in (('tip', 20), ('full', 14)):
            a = access(sample(equal_count=4, depth_to=by, depth=[depth]*2))
            nearest = a['checks']['between']
            self.assertEqual(nearest['governing'], 'flank')
            self.assertAlmostEqual(float(nearest['lower']), 5*sqrt(2))

    def test_pitch_loss_not_a_common_rotation(self):
        small = access(sample(max_pitch_loss_deg=1))
        self.assertEqual(small['issues'], ['between'])
        self.assertAlmostEqual(float(small['checks']['between']['lower']), .389049971)
        row = access(sample(max_pitch_loss_deg=3))
        self.assertLess(float(row['checks']['between']['lower']), 0)
        self.assertEqual(row['least_pitch_deg'], '57')
        self.assertEqual(row['issues'], ['between'])
        a = radians(28.5)
        self.assertAlmostEqual(float(row['checks']['between']['lower']), 22*sin(a)-12*cos(a))

    def test_early_breakout_at_axial_ends(self):
        row = access(sample(from_end=[6, 11]))
        self.assertEqual(row['issues'], ['near_end', 'far_end'])
        self.assertEqual(row['checks']['near_end']['lower'], '0')
        self.assertEqual(row['checks']['far_end']['lower'], '0')

    def test_mouth_sagitta_cannot_be_counted_as_full_wall(self):
        spec = sample(outside_diameter=[20, 20], depth=[2, 2], minimum={}, inside_diameter=[1, 1])
        row = access(spec)
        self.assertEqual(row['mouth_setback_upper'], '2')
        self.assertEqual(row['checks']['straight']['lower'], '0')
        self.assertEqual(row['issues'], ['straight'])
        self.assertEqual(row['checks']['between']['status'], 'not_evaluated')
        spec.update(equal_count=2, depth=[2.1, 2.2], minimum=dict(straight=.1))
        self.assertTrue(access(spec)['feasible'])

    def test_short_cone_or_crossing_center_stays_on_hold(self):
        for d, key in ((5, 'straight'), (26, 'bore')):
            row = access(sample(depth=[d, d], depth_to='tip'))
            self.assertIn(key, row['issues'])
            self.assertFalse(row['feasible'])
            self.assertEqual(row['checks']['between']['status'], 'not_evaluated')

    def test_tip_separation_at_three_positions_when_point_is_sharper(self):
        row = access(sample(equal_count=3, depth_to='tip', depth=[20, 20], point_angle=[80, 100]))
        self.assertEqual(row['checks']['between']['governing'], 'tip')
        self.assertAlmostEqual(float(row['checks']['between']['lower']), 5*sqrt(3))
        self.assertTrue(row['feasible'])

    def test_validate_scope_and_physical_inputs(self):
        for patch in (dict(units='in'), dict(depth_to='apex'), dict(length=[0, 0]),
                      dict(point_angle=[90, 180]), dict(diameter=[10, 50]),
                      dict(equal_count=True), dict(equal_count=1), dict(equal_count=6.5),
                      dict(max_pitch_loss_deg=60), dict(max_pitch_loss_deg=-1),
                      dict(inside_diameter=[20, 50]), dict(minimum=dict(bore=-1)),
                      dict(minimum=dict(web=1)), dict(offset=1), dict(depth=[5, 4])):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                access(sample(**patch))
        for k in ('from_end', 'depth_to', 'inside_diameter', 'point_angle', 'max_pitch_loss_deg'):
            spec = sample()
            del spec[k]
            with self.assertRaises(ValueError):
                access(spec)
