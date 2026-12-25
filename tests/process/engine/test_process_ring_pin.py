"""Finite pin clearances in radial drill setups, including the cone interior."""
from copy import deepcopy
from unittest import TestCase

from process_chain import bounds
from process_ring_travel import travel
from process_route import review
from process_sequence import sequence
from process_stage import stage
from .test_process_ring import model, route


def pin(size=24, reach=3, gap=.96, face='base', error=.02):
    return dict(diameter=[size, size], max_center_error=error, min_gap=gap,
                reach={'from': face, 'depth': [reach, reach]})


def drill(p, station=9, **kw):
    spec = dict(tool_diameter=[10, 10], point_angle=[90, 90], approach=[0, 0],
                full_exit=[.5, .5], mandrel=p)
    return travel({**spec, **kw}, bounds([10, 10]), bounds([48, 48]), bounds([26, 26]),
                  stations={'base': bounds([station, station])})['mandrel']


def job(p):
    plan = route()
    plan['operations'][0]['steps'][0]['breakthrough']['mandrel'] = p
    return plan


class FinitePinTests(TestCase):
    def test_nearest_point_is_not_necessarily_tip_or_full_diameter(self):
        # Tip to axis = 6.5. Pin radius 8.5. At u=2.5 the gaps along
        # both axes are 0.5, whereas at the two ends they are each 3.
        p = pin(size=17, reach=6, gap=.7071, error=0)
        v = drill(p)
        self.assertEqual(v['nearest_section'], 'flank')
        self.assertEqual(v['axial_projection_gap_lower'], '-2')
        self.assertAlmostEqual(float(v['clearance_lower']), .5**.5, places=11)
        with self.assertRaisesRegex(ValueError, '净空不足'):
            drill(dict(p, min_gap=.70711))

    def test_radial_obstacle_may_leave_a_gap_at_tip(self):
        v = drill(pin(size=8, reach=8, gap=2.5, error=0))
        self.assertEqual(v['nearest_section'], 'tip')
        # When the pin ends 1 mm before the drill axis, a 2.5 mm radial
        # separation leaves a diagonal gap. Once past it, only radius matters.
        self.assertAlmostEqual(float(v['clearance_lower']), (1+2.5**2)**.5, places=11)
        for depth in (9, 10):
            end = drill(pin(size=8, reach=depth, gap=2.5, error=0))
            self.assertEqual(end['clearance_lower'], '2.5')
            self.assertEqual(end['nearest_section'], 'tip')
            self.assertEqual(end['axial_projection_gap_lower'], str(4-depth))

    def test_shortening_pin_may_make_clearance_possible(self):
        p = pin(gap=1)
        self.assertEqual(drill(p)['clearance_lower'], '1')
        self.assertEqual(drill(p)['nearest_section'], 'rim')
        for reach in (4, 6, 12):
            with self.assertRaisesRegex(ValueError, '短销'):
                drill(pin(reach=reach, gap=0))
        with self.assertRaisesRegex(ValueError, '净空'):
            drill(dict(p, min_gap=1.000001))

    def test_changing_angle_endpoints_switches_worst_case(self):
        p = pin(size=17, reach=6, gap=.001, error=0)
        # Fixed full exit: a sharper drill has a longer tip.
        a = drill(p, point_angle=[90, 102])
        self.assertEqual(a['clearance_lower'], drill(p)['clearance_lower'])
        # Fixed tip: the larger angle gives less room on the flank.
        opts = dict(full_exit=[0, 5], tip_from_entry=[17.5, 17.5])
        b = drill(p, point_angle=[90, 102], **opts)
        self.assertEqual(b['clearance_lower'], drill(p, point_angle=[102, 102], **opts)['clearance_lower'])
        self.assertLess(float(b['clearance_lower']), float(a['clearance_lower']))

    def test_pin_from_the_far_end_is_measured_in_its_own_frame(self):
        d = job(pin())
        before = deepcopy(d)
        report = review(d)
        self.assertEqual(d, before)
        v = report['operations'][0]['changes'][0]['radial_travel']['mandrel']
        self.assertEqual(v['station_from_entry_end'], ['8.97', '9.03'])
        self.assertEqual(v['clearance_lower'], '0.97')
        self.assertEqual(review(job(pin(face='top')))['status'], 'hold')
        d = job(pin(face='top', gap=.95))
        r = review(d)
        v = r['operations'][0]['changes'][0]['radial_travel']['mandrel']
        self.assertEqual(v['station_from_entry_end'], ['8.95', '9.05'])
        self.assertEqual(v['clearance_lower'], '0.95')
        scan = sequence(d, [model(i) for i in range(5)], same_frame=True)
        self.assertEqual(scan['status'], 'review_only', scan.get('reason'))
        measured = scan['operations'][0]['actual'][0]['radial_travel']['mandrel']
        self.assertEqual(measured['station_from_entry_end'], ['9', '9'])
        self.assertEqual(measured['clearance_lower'], '1')

    def test_short_pin_does_not_depend_on_the_sign_or_origin_of_station(self):
        plan = job(pin(face='base', gap=.8))
        del plan['ring_indexing']
        op = plan['operations'][0]
        op['steps'][0]['along'] = {'from': 'top', 'size': [7.9, 8.1]}
        op['inspect_from'] = ['top', 'id']
        plan['operations'] = [op]
        result = stage(plan, '1', model(0), model(1, z0=4), same_frame=True)
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        measured = result['geometry']['actual'][0]['radial_travel']['mandrel']
        self.assertEqual(measured['station_from_entry_end'], ['10', '10'])
        self.assertEqual(measured['clearance_lower'], '2')

    def test_ambiguous_origin_bad_extent_and_unsupported_shape_are_rejected(self):
        for ext in [None, 8, {}, {'from': 'id', 'depth': [2, 3]}, {'from': 'base', 'depth': [0, 2]},
                    {'from': 'base', 'depth': [3, 2]}, {'from': 'base', 'depth': [1, 2], 'notch': True}]:
            with self.subTest(ext=ext):
                self.assertEqual(review(job(dict(pin(), reach=ext)))['status'], 'hold')
