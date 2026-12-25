from math import cos, radians, sin, hypot, dist
from unittest import TestCase
from dimension_evidence import check
import review_plan


def case(phases=None, **kw):
    if phases is None:
        phases = [[60,0,'dwell'],[120,14,'linear'],[30,0,'dwell'],[150,-14,'harmonic']]
    return dict(kind='cam', id='drive', phases=phases, **kw)


def geom(**kw):
    return {**dict(start_deg=90, rotation='cw', base_mm=22., roller_mm=4.),**kw}


def get(obj, t):
    return next(r for r in obj['stations'] if abs(r['at_deg']-t)<1.e-8)


class CamDrawing(TestCase):
    def test_chart_needs_no_radius_and_starts_above_zero(self):
        d=check(case([[90,-20,'parabolic'],[90,0,'dwell'],[180,20,'harmonic']],
                     step_deg=60, compare=[dict(at_deg=22.5,lift_mm=17.5)]))
        self.assertFalse(d['issues'])
        self.assertEqual(get(d,0)['lift_mm'],20.)
        self.assertAlmostEqual(get(d,270)['lift_mm'],10.)
        self.assertNotIn('xy_mm',get(d,0))
        self.assertEqual(get(d,90)['lift_mm'],0.)
        self.assertEqual(get(d,45)['lift_mm'],10.)

    def test_inverse_ray_rotates_opposite_to_the_crank(self):
        for rot,x in [('cw',-25.5), ('ccw',25.5)]:
            result=check(case(geometry=geom(rotation=rot,roller_mm=0)))
            self.assertEqual(result['velocity_jump_deg'],[60,180])
            self.assertAlmostEqual(get(result,90)['xy_mm'][0],x)
            self.assertAlmostEqual(get(result,90)['xy_mm'][1],0)
            self.assertLess(dist(get(result,0)['xy_mm'],get(result,360)['xy_mm']),1.e-10)

    def test_theoretical_roller_circle_is_not_the_surface(self):
        r=check(case([[360,0,'dwell']],geometry=geom()))
        self.assertEqual(r['base_mm'],22.)
        self.assertEqual(r['pitch_min_mm'],26.)
        self.assertTrue(all(s['ray_bounds_mm']==[22.,22.] for s in r['stations']))
        self.assertFalse(r['issues'])
        other=geom()
        del other['base_mm']
        other['pitch_min_mm']=26.
        self.assertEqual(check(case(geometry=other)),check(case(geometry=geom())))

    def test_envelope_ray_agrees_with_independent_pitch_normal(self):
        # At 120 degrees travel intersect the normal of the linear pitch
        # spiral with a physical roller. Then query the corresponding ray.
        from math import degrees, atan2, pi
        p=33.
        dr=14./radians(120.)
        x=p-4.*p/hypot(p,dr)
        y=4.*dr/hypot(p,dr)
        t=120+degrees(atan2(y,x))
        for rotation,sign in [('cw',1), ('ccw',-1)]:
            d=check(case(geometry=geom(rotation=rotation),
                         compare=[dict(at_deg=t, ray_mm=hypot(x,y))]))
            self.assertEqual(d['issues'],[])
            s=get(d,120)
            self.assertLess(s['ray_mm'],s['pitch_mm']-4.-.08)
            r=get(d,t)
            self.assertLessEqual(r['ray_bounds_mm'][0],hypot(x,y)+1.e-9)
            self.assertGreaterEqual(r['ray_bounds_mm'][1],hypot(x,y)-1.e-9)
            normal=s['normal_contact']
            self.assertEqual(normal['state'],'consistent')
            self.assertLess(dist(normal['xy_mm'],r['xy_mm']),.001)
            angle=pi/2+sign*radians(120.)
            self.assertAlmostEqual(dist(normal['xy_mm'],(p*cos(angle),p*sin(angle))),4.)
            self.assertEqual(get(d,60)['normal_contact']['state'],'corner')

    def test_overlapping_disks_mask_a_normal_contact(self):
        obj=case([[25,16,'harmonic'],[25,-16,'harmonic'],[310,0,'dwell']],
                 geometry=geom(base_mm=9,roller_mm=13))
        out=review_plan.review({'evidence_checks':[obj]})
        r=out['evidence'][0]
        self.assertIn('25:contact_blocked',r['issues'])
        self.assertEqual(get(r,25)['normal_contact']['state'],'blocked')
        self.assertIn('滚子',out['ai_review']['tasks'][0]['reason'])

    def test_graph_can_disagree_in_a_single_station(self):
        m=case(compare=[dict(at_deg=40,lift_mm=0),dict(at_deg=90,lift_mm=0)])
        self.assertEqual(check(m)['issues'],['90:conflict_lift_mm'])
        self.assertEqual(check(case([[330,1,'cycloidal']]))['issues'],['cycle_angle','cycle_lift'])
        for bad in [case([[360,0,'linear']]),case(geometry=geom(roller_mm=-1)),
                    case(geometry=geom(offset=10)),case(geometry=geom(pitch_min_mm=26)),
                    case(step_deg=False),case(geometry=geom(rotation='reverse')),
                    case(compare=[dict(at_deg=361,lift_mm=0)])]:
            with self.assertRaises(ValueError):
                check(bad)
