import math
from unittest import TestCase
from dimension_evidence import check


def crank(**change):
    return dict(dict(id='slot',kind='slotted_lever',pivot=[0,0],drive=[0,80],
                     radius_mm=30,tip_mm=150),**change)


def slot(**change):
    return dict(dict(ends_mm=[30,127],width_mm=20,diameter_mm=20),**change)


def sleeve(**change):
    return dict(dict(stops_mm=[35,51],plate_mm=[40,48],length_mm=14,
                lip_mm=3,lip_diameter_mm=24),**change)


class SlottedLever(TestCase):
    def test_nominal_fit_does_not_prove_endplay(self):
        x=check(crank(slot=slot(roller=sleeve())))
        self.assertEqual(x['slot']['end_gaps_mm'],[10,7])
        both=x['slot']['roller']['alternatives']
        self.assertEqual(both['low']['origin_range_mm'],[35,37])
        self.assertEqual(both['high']['origin_range_mm'],[37,37])
        self.assertIn('roller_float_requirement_missing',x['issues'])
        self.assertNotIn('flange',x['slot']['roller'])
        y=check(crank(slot=slot(roller=sleeve(min_float_mm=.1,flange='high'))))
        self.assertEqual(y['slot']['roller']['flange'],'low')
        self.assertEqual(y['issues'],['roller_side_conflict'])

    def test_mirror_and_floating_roller(self):
        x=check(crank(slot=slot(roller=sleeve(plate_mm=[38,46],min_float_mm=1))))
        self.assertFalse(x['issues'])
        self.assertEqual(x['slot']['roller']['flange'],'high')
        x=check(crank(slot=slot(roller=sleeve(plate_mm=[39,47],min_float_mm=.5))))
        self.assertEqual(x['issues'],['roller_orientation_open'])
        x=check(crank(slot=slot(roller=sleeve(plate_mm=[36,50]))))
        self.assertEqual(x['issues'],['roller_no_orientation'])
        x=check(crank(slot=slot(width_mm=25,roller=sleeve())))
        self.assertIn('flange_fits_slot_check_stop',x['issues'])

    def test_extremes_inside_but_rim_collides(self):
        x=check(crank(slot=slot(ends_mm=[42,119],width_mm=19)))
        self.assertEqual(x['pin_stations_mm'],[50,110])
        self.assertEqual(x['slot']['end_gaps_mm'],[-2,-1])
        self.assertEqual(x['issues'],['slot_near_end_interference',
            'slot_far_end_interference','slot_too_narrow'])
        y=check(crank(slot=slot(ends_mm=[40,121])))
        self.assertIn('slot_end_touch',y['issues'])

    def test_swing_and_tangent_points(self):
        x=check(crank(drive=[-100,0],radius_mm=50))
        self.assertAlmostEqual(x['half_swing_deg'],30)
        self.assertAlmostEqual(x['constant_speed_time_ratio'],2)
        self.assertAlmostEqual(x['tip_chord_mm'],150)
        self.assertAlmostEqual(math.dist(*x['limit_tips_mm']),150)
        self.assertAlmostEqual(x['limits_deg'][1],210)
        y=check(crank(radius_mm=80))
        self.assertEqual(y['issues'],['pin_at_pivot'])
        self.assertNotIn('constant_speed_time_ratio',y)
        z=check(crank(radius_mm=90))
        self.assertEqual(z['mode'],'rotating')
        self.assertNotIn('limits_deg',z)

    def test_acceleration_from_independent_neighbor_positions(self):
        # X to the right, CCW positive. Guide above a slotted rocker.
        def at(t):
            ang=math.radians(135)+t*4*math.pi
            x=150*math.cos(ang)
            y=400+150*math.sin(ang)
            q=math.atan2(y,x)
            l=math.hypot(x,y)
            return q,700*math.cos(q)+math.sqrt(200**2-(700-700*math.sin(q))**2),l
        dt=.00001
        s=check(crank(drive=[0,400],radius_mm=150,tip_mm=700,
            pose=dict(crank_deg=135,rpm=120,
                slider=dict(guide=[[0,700],[2,700]],branch=1,rod_mm=200))))['pose']
        self.assertLess(s['lever_rad_s2'],0)
        for (a,b,c),label,unit in zip(zip(at(-dt),at(0),at(dt)),
                ('lever','slider','sliding'),('rad','mm','mm')):
            self.assertAlmostEqual(s[label+'_'+unit+'_s'],(c-a)/(2*dt),delta=.0001)
            self.assertAlmostEqual(s[label+'_'+unit+'_s2'],(a+c-2*b)/dt**2,delta=.01)

    def test_reverse_arm_oblique_guide_reversed_input(self):
        def run(rpm):
            return check(crank(pivot=[-100,0],drive=[0,0],radius_mm=200,tip_mm=-150,
                pose=dict(crank_deg=60,rpm=rpm,
                    slider=dict(guide=[[-100,0],[-100,5]],branch=1,rod_mm=500))))['pose']
        a,b=run(-120),run(120)
        self.assertAlmostEqual(a['slider_mm_s'],812.545126,places=5)
        self.assertAlmostEqual(a['rod_rad_s'],-1.810004567)
        self.assertAlmostEqual(a['slider_mm_s'],-b['slider_mm_s'])
        self.assertAlmostEqual(a['slider_mm_s2'],b['slider_mm_s2'])
        self.assertEqual(a['slider_mm'],b['slider_mm'])

    def test_unreachable_or_toggle(self):
        for r,issue in [(25,'slider_unreachable'),(50,'slider_toggle')]:
            x=check(crank(pose=dict(crank_deg=90,rpm=60,
                  slider=dict(guide=[[0,100],[1,100]],branch=-1,rod_mm=r))))
            self.assertIn(issue,x['issues'])
            self.assertNotIn('slider_mm_s',x['pose'])

    def test_no_implicit_direction_and_no_malformed_measurements(self):
        for opt in [dict(slot=slot(ends_mm=[5,0])),dict(slot=slot(roller=sleeve(lip_mm=True))),
            dict(radius_mm=float('nan')),dict(drive=[0,0]),dict(slot=slot(roller=sleeve(
                min_float_mm=-.1))),dict(slot=slot(roller=sleeve(flange='left'))),
            dict(pose=dict(crank_deg=0,rpm=50,slider=dict(guide=[[0,1],[1,1]],rod_mm=1)))]:
            self.assertRaises(ValueError,check,crank(**opt))
