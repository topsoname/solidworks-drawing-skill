from math import pi,sqrt
from types import SimpleNamespace as NS
from unittest import TestCase
from sheet_layout import Layout
from turret_scan import _geometry,_projector
from turret_patterns import _front
from projection_rims import segments


IDENTITY=[1.,0.,0.,0.,1.,0.,0.,0.,1.,.20,.15,0.,1.]


def rim(normal=(1.,0.,0.),start=(0.,.02,0.),end=None,span=2*pi,mat=IDENTITY,closest=None):
    edge=NS(GetCurveParams3=NS(StartPoint=start,EndPoint=end or start,UMinValue=0.,UMaxValue=span),
            GetCurve=NS(Identity=3002,CircleParams=(0.,0.,0.,*normal,.02)),GetClosestPointOn=closest)
    return _geometry(10,edge,_projector(mat),lambda v:v,lambda p:[1000*q for q in p])


def lines(row,scale=1.):
    return [p for _,_,p in Layout({},{'S':{10:row}},{'S':scale}).lines]


class OrthographicRims(TestCase):
    def test_edge_on_seam_at_full_radius_cannot_create_a_fake_hole(self):
        for start in ((0.,.02,0.),(0.,0.,.02)):
            g=rim(start=start)
            self.assertFalse(_front(g,1.))
            self.assertEqual(g[9],[0.,0.,0.])
            self.assertEqual(lines(g),[(200.,130.,200.,170.)])
        # A real front opening is still usable by the native centre writer.
        g=rim(normal=(0.,0.,-1.))
        self.assertEqual(len(g),10)
        self.assertTrue(_front(g,1.))
        self.assertGreater(len(lines(g)),15)

    def test_half_circle_and_oblique_only_use_projected_space(self):
        g=rim(end=(0.,-.02,0.),span=pi)
        self.assertEqual(lines(g),[(200.,130.,200.,170.)])
        g=rim(normal=(sqrt(.75),0.,.5),mat=IDENTITY[:12]+[.5])
        self.assertFalse(_front(g,.5))
        x,y=zip(*(p[:2] for p in lines(g,.5)))
        self.assertEqual((min(x),max(x)),(195.,205.))
        self.assertEqual((min(y),max(y)),(140.,160.))
        self.assertEqual(len(g),12)

    def test_trim_end_order_and_interior_extremum(self):
        for p,q in [((0,0,.02),(0,.02,0)),((0,.02,0),(0,0,.02))]:
            self.assertEqual(lines(rim(start=p,end=q,span=pi/2)),[(200.,150.,200.,170.)])
        a=.01*sqrt(2)
        g=rim(start=(0,a,a),end=(0,a,-a),span=pi/2)
        l,=lines(g)
        self.assertAlmostEqual(l[1],150+10*sqrt(2))
        self.assertAlmostEqual(l[3],170)
        # A verified lower half must not occupy the upper free space.
        g=rim(start=(0,0,.02),end=(0,0,-.02),span=pi,
              closest=lambda x,y,z:(0,min(y,0),z))
        l,=lines(g)
        self.assertAlmostEqual(l[1],130.)
        self.assertAlmostEqual(l[3],150.)

    def test_rotation_and_view_scale_only_apply_once(self):
        m=[0,1,0,-1,0,0,0,0,1,.12,.21,0,1.5]
        g=rim(mat=m)
        self.assertEqual(lines(g,1.5),[(90.,210.,150.,210.)])
        p,=segments((0.,0.),12.,[(.6,.8),(0.,0.),2*pi])
        self.assertAlmostEqual(p[2]-p[0],14.4)
        self.assertAlmostEqual(p[3]-p[1],19.2)
