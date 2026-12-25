"""Compute auxiliaries from anonymous solids. No finished sheet is supplied."""
from math import cos, sin, pi
from unittest import TestCase, skipUnless
from xml.etree import ElementTree as ET
from isometric_study import render
from isometric_profiles import _regular
try:
    from OCP.gp import gp_Pnt, gp_Vec
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
except ImportError:
    gp_Pnt = None


def prism(poly,z,h):
    w = BRepBuilderAPI_MakePolygon()
    for x,y in poly:
        w.Add(gp_Pnt(x,y,z))
    w.Close()
    f=BRepBuilderAPI_MakeFace(w.Wire()).Face()
    return BRepPrimAPI_MakePrism(f,gp_Vec(0,0,h)).Shape()


def ring(n,r,phase=0):
    return [(r*cos(phase+2*pi*j/n),r*sin(phase+2*pi*j/n)) for j in range(n)]


class RealPolygon(TestCase):
    def test_star_is_not_regular_outline(self):
        pts=[(*p,0) for p in ring(5,13)]
        self.assertIsNone(_regular(list(zip(pts,pts[2:]+pts[:2])),2))
        self.assertIsNotNone(_regular(list(zip(pts,pts[1:]+pts[:1])),2))


@skipUnless(gp_Pnt,'optional geometry kernel')
class Auxiliary(TestCase):
    def setUp(self):
        self.plan=dict(eye=[1,1,1],profiles=True)

    def test_coaxial_aligned_faces(self):
        for n in (5,6,8):
            s=BRepAlgoAPI_Cut(prism(ring(n,27),0,15),prism(ring(n,15),-1,17)).Shape()
            svg,report=render(s,dict(self.plan,scale=.5))
            ET.fromstring(svg)
            a,=report['profiles']
            self.assertEqual((a['type'],a['n'],a['plane']),('polygon',n,'XY'))
            self.assertAlmostEqual(a['side'],54*sin(pi/n),5)
            self.assertAlmostEqual(a['normal_gap_mm'],12*cos(pi/n),5)
            self.assertEqual(svg.count('<circle '),2)

    def test_rotated_inner_does_not_assert_constant_wall(self):
        s=BRepAlgoAPI_Cut(prism(ring(6,22),0,12),prism(ring(6,12,.31),-2,16)).Shape()
        _,rep=render(s,self.plan)
        self.assertEqual(len(rep['profiles']),2)
        self.assertFalse(any('normal_gap_mm' in r for r in rep['profiles']))

    def test_equal_slopes_share_one_taper(self):
        p=prism([(2,0),(26,0),(33,7),(-5,7)],2,8)
        svg,rep=render(p,self.plan)
        t,=rep['profiles']
        self.assertTrue(t['closing_edge'])
        self.assertEqual(t['angle_deg'],45.)
        self.assertEqual(sorted(t['widths_mm']),[24.,38.])
        self.assertIn('id="profiles"',svg)
        self.assertNotIn('id="profiles"',render(p,dict(eye=[1,1,1]))[0])
        with self.assertRaises(ValueError):render(p,dict(self.plan,profiles=1))
        with self.assertRaises(ValueError):render(p,dict(self.plan,paper=[30,20]))

    def test_non_symmetrical_slopes_are_not_made_equal(self):
        p=prism([(0,0),(19,0),(28,8),(-6,8)],0,6)
        _,rep=render(p,dict(self.plan,elevations=True))
        self.assertEqual(sorted(r['run_mm'] for r in rep['profiles']),[6,9])
        self.assertIn('elevations',rep)
        s=prism([(0,0),(25,0),(25,14),(0,14)],0,20)
        self.assertFalse(render(s,self.plan)[1]['profiles'])
