from math import asin, degrees, pi, tau, sqrt
from unittest import TestCase, skipUnless
from section_break_edges import _portions
from section_planes import Unclear
from step_sight import review, export
try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
except ImportError:BRepPrimAPI_MakeCylinder=None


class Wave(TestCase):
    def test_sides_of_a_zigzag_are_disjoint_and_exhaustive(self):
        pts=[(i,(-1)**i) for i in range(6)]
        edge=dict(a=[0,0],b=[5,0])
        l=list(_portions(edge,pts,1,1))
        r=list(_portions(edge,pts,1,-1))
        self.assertEqual([round(q['a'][0],9) for q in l],[.5,2.5,4.5])
        self.assertEqual([round(q['b'][0],9) for q in r],[.5,2.5,4.5])
        self.assertAlmostEqual(sum(e['b'][0]-e['a'][0] for e in l+r),5.)
        with self.assertRaises(Unclear):
            list(_portions(dict(a=[0,1],b=[1,-1]),pts,1,-1))

    def test_oblique_ellipse_parameter_is_not_the_polar_angle(self):
        e=dict(center=[2,3],semi_major=6,semi_minor=2,rotation_rad=pi/4,start_rad=0,sweep_rad=tau)
        # x-y=-1+sqrt(2) is parallel to the major axis
        w=[(-10,-9-sqrt(2)),(2,3-sqrt(2)),(14,15-sqrt(2))]
        out=list(_portions(e,w,0,1))
        self.assertAlmostEqual(sum(row['sweep_rad'] for row in out),2*pi/3)

    def test_tangent_does_not_create_an_extra_fragment(self):
        e=dict(center=[0,0],radius=2,start_rad=.7,sweep_rad=tau)
        w=[(-2,-4),(-2,0),(-2,4)]
        self.assertEqual(list(_portions(e,w,0,-1)),[])
        row,=_portions(e,w,0,1)
        self.assertAlmostEqual(row['sweep_rad'],tau)


@skipUnless(BRepPrimAPI_MakeCylinder,'optional geometry kernel')
class ThroughPort(TestCase):
    def test_restore_only_the_arc_seen_beyond_the_section(self):
        def cylinder(p,d,r,h):
            return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*p),gp_Dir(*d)),r,h).Shape()
        z=(0,0,1)
        m=cylinder((0,0,0),z,21,45)
        for tool in (cylinder((0,0,-2),z,6,49),cylinder((0,0,16),z,13,30),
                     cylinder((0,-23,28),(0,1,0),4,23)):
            m=BRepAlgoAPI_Cut(m,tool).Shape()
        w=dict(side='bottom',wave=[[-24,-8],[0,-9],[24,-7]],at=28,linework={})
        job={'U':dict(scan=False,breakout=w)}
        out=review(m,job)
        seen=out['U']['breakout']['linework']
        a=degrees(asin(4/13))
        rim,=[e for e in seen['beyond'] if abs(e.get('radius',0)-13)<.001]
        self.assertAlmostEqual(rim['sweep_deg'],2*a,places=5)
        self.assertAlmostEqual(rim['start_deg'],270-a,places=5)
        others=[p for p in seen['visible'] if abs(p.get('radius',0)-13)>.0001]
        arc=dict(radius=13,center=[0,0],start_deg=270+a,sweep_deg=360-2*a)
        drawing=[dict(r,id=str(i)) for i,r in enumerate(others+[arc])]
        w['linework']=dict(drawn=drawing,complete=True)
        out=review(m,job)
        report=out['U']['breakout']
        self.assertEqual(report['status'],'review')
        self.assertIn('missing_beyond',str(export(out,True)['projection_review']))
        extra,=report['linework']['add']
        self.assertAlmostEqual(extra['sweep_deg'],2*a,places=5)
        self.assertEqual(report['linework']['remove'],[])
        fixed=report['linework']['revised']
        recheck=review(m,{'U':dict(scan=False,breakout=dict(w,linework=fixed))})
        self.assertEqual(recheck['U']['issues'],0)
        self.assertNotIn('revised',recheck['U']['breakout']['linework'])
        drawing.append(dict(extra,id='fixed'))
        final=review(m,job)['U']['breakout']
        self.assertEqual(final['status'],'resolved')
        self.assertEqual(final['linework']['missing_beyond'],[])
        self.assertEqual(final['linework']['add'],[])
