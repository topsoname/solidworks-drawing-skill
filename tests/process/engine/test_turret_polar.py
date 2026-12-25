from math import cos, sin, radians, pi, degrees, dist
import unittest

from turret_polar import (sector, chains, point, plan, pitch_angles,
                          radial_order, delta)
from turret_clearance import project_moves


def ray(start, span, radius, center=(60., 55.)):
    return dict(c=center, r=radius, start=radians(start),
                span=radians(span), arrow=5.)


def angular(name,z):
    p=point(z['c'],z['r'],z['start']+z['span']/2)
    return dict(t=4,n=name,type=3,side=0,p=[*p,0],line=[],
                sector=z,text=[['30°',p[0]-2.,p[1]+1.,0.,3.5,0.]])


class PolarTests(unittest.TestCase):
    def test_sector_uses_actual_arc_across_zero(self):
        z=ray(350,30,50)
        a=point(z['c'],50.,radians(350))
        b=point(z['c'],50.,radians(20))
        arc=[0.]*4+[x*.001 for p in (b,a,z['c']) for x in (*p,0.)]
        got=sector([arc],radians(30),(110.,59.))
        self.assertAlmostEqual(delta(got['start'],z['start']),0.)
        self.assertAlmostEqual(got['r'],50.)
        self.assertIsNone(sector([arc],radians(24),(110.,59.)))

    def test_nested_sectors_and_equal_angles_are_not_duplicates(self):
        parts={('A','1'):ray(345,15,39),('A','2'):ray(0,15,38),
               ('A','3'):ray(15,30,38),('A','4'):ray(345,60,60),
               ('B','1'):ray(0,15,39),('A','5'):ray(0,15,39,(62.,55.))}
        runs=chains(parts)
        self.assertIn([('A','1'),('A','2'),('A','3')],runs)
        self.assertEqual(sorted(map(len,runs)),[1,1,1,3])

    def test_unwrap_ring_with_overlapping_alternatives(self):
        zs={('A',str(2*i+j)):ray(i*15,15,30+j*9) for i in range(24) for j in (0,1)}
        self.assertEqual([len(s) for s in chains(zs)],[24,24])

    def test_pose_has_one_radius_and_is_stable_on_replay(self):
        seq=[angular('a',ray(315,30,31)),angular('b',ray(345,30,48)),
             angular('c',ray(15,30,34))]
        ann={'A':seq}
        opts=dict(geometry={'A':{}},views={'A':dict(scale=1.)},limits=(0.,0.,141.,132.))
        moves,pending=plan(ann,**opts)
        self.assertFalse(pending)
        self.assertTrue(moves)
        actual=project_moves(ann,moves)
        rows=actual['A']
        radii={round(dist(a['p'][:2],a['sector']['c']),4) for a in rows}
        self.assertEqual(len(radii),1)
        self.assertEqual(seq[1]['sector']['r'],48.)
        self.assertEqual(plan(actual,**opts),([],[]))
        self.assertEqual(plan(ann,exclusions=[(0.,0.,141.,132.)],**opts)[0],[])

    def test_radial_order_and_crossing(self):
        self.assertGreater(radial_order((0,0,12,6),(0,6,12,0)),5.)
        self.assertEqual(radial_order((0,0,12,1),(0,6,12,7)),0.)
        self.assertEqual(radial_order((0,0,12,1),(0,6,-12,7)),0.)

    def locate(self,angles,operations=None):
        p=dict(center=[0.,0.],members=list(range(len(angles))))
        geo={i:[i,'c',cos(radians(t))*33,sin(radians(t))*33] for i,t in enumerate(angles)}
        openings=[dict(edge=i,operation=op) for i,op in enumerate(operations or ())]
        return pitch_angles(p,geo,openings)

    def test_regular_arrays_have_at_most_one_setting_angle(self):
        self.assertFalse(self.locate([0,60,120,180,240,300]))
        rows=self.locate([12+i*60 for i in range(6)]+[0,180],['A']*6+['B','B'])
        self.assertEqual(len(rows),1)
        self.assertAlmostEqual(degrees(rows[0]['span']),12.)

    def test_rotated_nonuniform_array_preserves_true_rays(self):
        rows=self.locate([12,35,-12,-35,192,215,168,145])
        self.assertEqual(sorted(round(degrees(z['span'])) for z in rows),[12,12,23,23])
        keys={('H',str(i)):dict(z,r=30.) for i,z in enumerate(rows)}
        self.assertEqual([len(s) for s in chains(keys)],[4])
        self.assertEqual(len(self.locate([180.,152.,119.,0.,270.])),2)


if __name__=='__main__':
    unittest.main()
