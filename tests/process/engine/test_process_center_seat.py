"""Synthetic coaxial cones, axial contact extent, nose and back clearance."""
from copy import deepcopy
from itertools import product
from math import radians, tan
from unittest import TestCase

from process_access import access


def sample(**patch):
    spec = dict(method='center_seat', units='mm',
                socket=dict(mouth=[8, 8.4], pilot=[2, 2.2], full_depth=[5, 6], included_deg=90),
                center=dict(end=[1, 1.2], back=[9, 10], included_deg=90),
                trim=[.2, .3], min_seat=2.6, min_tip_clearance=1.3, min_back_clearance=.5)
    return {**spec, **patch}


class CenterSeatTests(TestCase):
    def test_exact_touch_at_all_three_limits(self):
        spec = sample()
        original = deepcopy(spec)
        r = access(spec)
        self.assertEqual(r['status'], 'review_only')
        self.assertEqual(r['axial_overlap'], ['2.6', '3'])
        self.assertEqual(r['tip_at'], ['3.4', '3.7'])
        self.assertEqual(r['tip_clearance'], ['1.3', '2.6'])
        self.assertEqual(r['back_clearance'], ['0.5', '1.3'])
        self.assertEqual(r['throat_at'], ['2.9', '3.2'])
        self.assertEqual(r['trim_window'], ['0.2', '0.3'])
        self.assertFalse(r['issues'] or r['released'] or r['approved'] or r['applied'])
        self.assertEqual(original, spec)

    def test_tip_clearance_cancels_facing_and_controls_unusable_window(self):
        ref = access(sample())
        for trim in ([0, 0], [.1, .5], [3, 4]):
            r = access(sample(trim=trim, min_tip_clearance=1.301))
            self.assertEqual(r['status'], 'hold')
            self.assertEqual(r['tip_clearance'], ref['tip_clearance'])
            self.assertIn('tip_clearance', r['issues'])
            self.assertIsNone(r['trim_window'])

    def test_original_depth_must_include_some_full_diameter(self):
        spec = sample()
        spec['socket']['full_depth'] = [3.2, 4]
        r = access(spec)
        self.assertEqual(r['issues'], ['pilot_length', 'tip_clearance'])
        self.assertIsNone(r['trim_window'])

    def test_back_restriction_and_too_much_trim(self):
        for trim, issue in (([.199, .24], 'back_clearance'), ([.24, .301], 'seat_length')):
            r = access(sample(trim=trim))
            self.assertEqual(r['issues'], [issue])
            self.assertEqual(r['trim_window'], ['0.2', '0.3'])
        too_much = access(sample(trim=[3.2, 4]))
        self.assertEqual(too_much['axial_overlap'], ['0', '0'])
        self.assertEqual(too_much['status'], 'hold')

    def test_short_center_segment_and_shared_mouth(self):
        center = dict(end=[3, 3.2], back=[6, 6.2], included_deg=90)
        r = access(sample(center=center, trim=[0, 0]))
        self.assertEqual(r['axial_overlap'], ['1.4', '1.6'])
        self.assertEqual(r['issues'], ['back_clearance', 'seat_length'])
        self.assertIsNone(r['trim_window'])

    def test_angle_mismatch_does_not_produce_contact_estimate(self):
        spec = sample()
        spec['center']['included_deg'] = 60
        r = access(spec)
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['issues'], ['angle_mismatch'])
        self.assertNotIn('axial_overlap', r)
        self.assertIsNone(r['trim_window'])

    def test_nominal_apex_has_no_flat(self):
        spec = sample(min_tip_clearance=.8)
        spec['center']['end'] = [0, 0]
        r = access(spec)
        self.assertEqual(r['tip_clearance'], ['0.8', '2'])
        self.assertEqual(r['status'], 'review_only')

    def test_signed_runs_against_endpoint_coordinates(self):
        for angle, end, back in product((40, 60, 80, 90, 120), ([0, 0], [1, 3], [3, 4]),
                                        ([5, 6], [7, 10], [10, 12])):
            data = sample()
            hole, nose = data['socket'], data['center']
            hole.update(included_deg=angle, full_depth=[13, 14])
            nose.update(included_deg=angle, end=end, back=back)
            r = access(data)
            values = {k: [] for k in ('axial_overlap', 'tip_clearance', 'back_clearance')}
            k = 1/(2*tan(radians(angle/2)))
            for m, p, d, t, a, b in product(hole['mouth'], hole['pilot'], hole['full_depth'],
                                             data['trim'], end, back):
                z1, z2, z3 = k*(m-p), k*(m-a), k*(m-b)
                values['axial_overlap'].append(max(0, min(z1, z2)-max(t, z3)))
                values['tip_clearance'].append(d-z2)
                values['back_clearance'].append(t-z3)
            for name, xs in values.items():
                self.assertAlmostEqual(min(xs), float(r[name][0]), delta=1.1e-9)
                self.assertAlmostEqual(max(xs), float(r[name][1]), delta=1.1e-9)

    def test_rejects_underspecified_profiles_and_dimensions(self):
        for which, patch in [('socket', dict(mouth=[2.1, 4])), ('socket', dict(included_deg=180)),
                             ('socket', dict(protective_angle=120)), ('socket', dict(full_depth=[5])),
                             ('center', dict(end=[-1, 1])), ('center', dict(end=[1, 9])),
                             ('center', dict(included_deg=0)), ('center', dict(nose_radius=.5)),
                             ('', dict(trim=[-.1, 0])), ('', dict(min_tip_clearance=0)),
                             ('', dict(min_seat=True)), ('', dict(min_back_clearance=-1))]:
            data = sample()
            (data[which] if which else data).update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                access(data)
