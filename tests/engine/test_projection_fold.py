from math import dist,sqrt
from itertools import product
import unittest
from xml.etree import ElementTree as ET
from dimension_evidence import check
from draw_projectors import solve


def at(x,y,z):return dict(front=[x,z],plan=[x,y])


def job(**kw):
    return dict(kind='fold_axis',id='normal',points=dict(A=at(3,-4,8),B=at(3,-4,21),
                T=at(9,-4,12)),edge=['A','B'],offsets_mm=[20,26],
                perpendicular={'from':'T','to':'H','sense':'axis_cross_radius','length_mm':7})|kw


class Folds(unittest.TestCase):
    def test_normal_sign_is_independent_of_layout(self):
        for p,q in product((-1,1),repeat=2):
            j=job(sides=[p,q])
            row=check(j)
            self.assertEqual(row['issues'],[])
            self.assertEqual(row['result'],dict(front=[9,12],plan=[9,3]))
            self.assertEqual(row['foot_mm'],(3,-4,12))
            self.assertEqual(check(dict(j,edge=['B','A']))['result']['plan'],[9,-11])
            self.assertAlmostEqual(dist(row['end']['A'],row['end']['H']),sqrt(85))
            self.assertAlmostEqual(dist(row['end']['T'],row['end']['H']),7)

    def test_auxiliary_planes_transfer_signed_distance(self):
        j=job()
        j['points']['B']=at(16,8,-4)
        j['points']['T']=at(20,52,14)
        for p,q in product((-1,1),repeat=2):
            j['sides']=[p,q]
            r,svg=solve(j)
            ET.fromstring(svg)
            self.assertAlmostEqual(dist(r['first']['A'],r['first']['B']),sqrt(457))
            self.assertLess(dist(r['end']['A'],r['end']['B']),1.e-7)
            self.assertAlmostEqual(dist(r['end']['T'],r['end']['H']),7)
            for fold,where,h in zip(r['folds'],([3,-4],r['first']['A']),[20,26]):
                n=fold['normal']
                self.assertAlmostEqual(fold['station_mm']-sum(x*y for x,y in zip(n,where)),h)
            v=r['points_mm']
            self.assertAlmostEqual(dist(v['T'],r['foot_mm']),dist(r['end']['A'],r['end']['T']))

    def test_rotation_reversal_and_pixel_axis(self):
        j=job(y_down=True,axis=[[40,50],[40,60]],mm_per_unit=.5)
        for info in j['points'].values():
            for k,(x,y) in info.items():info[k]=[40+2*y,50+2*x]
        self.assertEqual(check(j)['result']['plan'],[46,68])
        j['perpendicular']['sense']='radius_cross_axis'
        self.assertEqual(check(j)['result']['plan'],[18,68])

    def test_included_vs_acute_angle(self):
        j=job(faces=[['R','T'],['Q']])
        del j['perpendicular']
        j['points'].update(R=at(15,-4,14),Q=at(-2,-4+5*sqrt(3),2))
        r,svg=solve(j)
        self.assertIn('120.000°',svg)
        self.assertAlmostEqual(r['included_deg'],120.)
        self.assertAlmostEqual(r['plane_angle_deg'],60.)
        self.assertLess(max(r['fit_error_mm']),1.e-9)
        j['points']['R']['plan'][1]+=.13
        r,svg=solve(j)
        self.assertFalse(svg)
        self.assertIn('nonplanar',r['issues'])
        self.assertNotIn('included_deg',r)
        self.assertGreater(r['sample_deg'][1]-r['sample_deg'][0],.4)

    def test_invalid_direction_and_ambiguity(self):
        j=job()
        j['points']['T']=at(3,-4,-5)
        self.assertEqual(check(j)['issues'],['on_axis'])
        j['points']['T']['front'][0]+=3
        self.assertEqual(check(j)['issues'],['T:misaligned'])
        for x in [job(offsets_mm=[0,3]),job(sides=[1,0]),job(edge=['A','A']),
                  job(faces=[['T'],['T']]),job(perpendicular={'sense':'cw'})]:
            with self.assertRaises(ValueError):check(x)
