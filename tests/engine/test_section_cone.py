"""Trim actual recesses and keep the analytic intersection on the parent view."""
from importlib.util import find_spec
from math import acos, cos, hypot, pi, sin, sqrt, tau
import unittest
from section_cone import limits,clip
import projection_saddles as ps


def window(rows,planes):
    for plane in planes:
        rows=[item for edge in rows for item in clip(edge,plane,1.e-8)]
    return rows


class Rims(unittest.TestCase):
    def test_clipped_both_sides_and_reverse_cut(self):
        for a,b,radii in [(4,8,[2,4]),(8,4,[4,2])]:
            plane=list(limits(0,-1,a,b,radii))
            line,=window([dict(a=[6,-12],b=[6,12])],plane)
            self.assertAlmostEqual(line['a'][1],-4.)
            self.assertAlmostEqual(line['b'][1],2.)
            self.assertFalse(window([dict(a=[4,1.5],b=[5,2.5])],plane))
        line,=window([dict(a=[-12,6],b=[12,6])],limits(1,-1,4,8,[2,4]))
        self.assertAlmostEqual(line['a'][0],-4.)
        self.assertAlmostEqual(line['b'][0],2.)

    def test_conic_arcs_are_not_trimmed_to_a_chord(self):
        for major,minor,phi in [(3,3,0),(4,2,pi/3)]:
            curve=dict(center=[2,3],start_rad=0.,sweep_rad=tau)
            if major==minor:curve.update(radius=major)
            else:curve.update(semi_major=major,semi_minor=minor,rotation_rad=phi)
            parts=window([curve],[(1,0,2)])
            self.assertAlmostEqual(sum(q['sweep_rad'] for q in parts),pi)
            for q in parts:
                for i in range(13):
                    t=q['start_rad']+q['sweep_rad']*i/12
                    self.assertLessEqual(major*cos(t)*cos(phi)-minor*sin(t)*sin(phi),1.e-7)

    def test_quadratic_term_survives_both_roots_and_round_trip(self):
        for factor in (.25,3.):
            row=dict(axis=0,center=[0.,-1.],difference_mm2=9.,factor=factor,
                     sign=1,span=[-20.,20.],visible=True)
            for part in list(ps.clip(row,(1,2,4),1.e-8))+window([row],[(0,1,4)]):
                for x in part['span']:
                    self.assertTrue(abs(x)<1.e-7 or abs(factor*x*x-16)<1.e-6)
            pieces=window([row],[(-.2,1,3)])
            self.assertAlmostEqual(sum(p['span'][1]-p['span'][0] for p in pieces),
                                   2*sqrt(.8**2+7*(factor-.04))/(factor-.04))
            pts=list(ps.points(row,3))
            for a,b in zip(pts,pts[1:]):
                x,y=((p+q)*.5 for p,q in zip(a,b))
                self.assertLessEqual(abs(y+1-sqrt(9+factor*x*x))*3,.003)
            line=[dict(a=(0,0),b=(8,0),visible=True)]
            draft=dict(visible=[[(0,0),(8,0)]],intersections=[dict(row,factor=1.)])
            fix=ps.audit(line,draft,[row],1)
            self.assertEqual(fix['status'],'different')
            self.assertEqual(ps.audit(line,fix['revised'],[row],1)['status'],'agrees')
            with self.assertRaises(ValueError):ps._read(dict(row,factor=-1.))


@unittest.skipUnless(find_spec('OCP'),'optional geometry package')
class Counterseat(unittest.TestCase):
    def body(self,side):
        from OCP.gp import gp_Pnt,gp_Dir,gp_Ax2
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder,BRepPrimAPI_MakeCone
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
        def axis(p,d):
            return gp_Ax2(gp_Pnt(*p),gp_Dir(*d))
        def cyl(p,d,r,h):return BRepPrimAPI_MakeCylinder(axis(p,d),r,h).Shape()
        m=cyl((-32,0,0),(1,0,0),18,80)
        z=(0,0,side)
        taper=BRepPrimAPI_MakeCone(axis((0,0,16*side),z),3,6,3).Shape()
        for tool in [cyl((-9,0,0),(1,0,0),3,63),cyl((0,0,0),z,3,20),taper]:
            m=BRepAlgoAPI_Cut(m,tool).Shape()
        return m

    def test_project_only_inside_generators_and_recover_parent(self):
        from section_planes import sections
        from study_views import render
        from step_sight import _project
        for side in (-1,1):
            m=self.body(side)
            spec=dict(id='A',parent='F',kind='removed',at=0)
            row,=sections(m,'L',[dict(spec,linework={})])
            self.assertEqual(row['status'],'planned')
            self.assertEqual(sorted(p['mode'] for p in row['local_projection']),
                             ['axial_opening','tapered_opening'])
            edges=row['linework']['beyond']
            self.assertAlmostEqual(sum(e['sweep_deg'] for e in edges if e.get('radius')==3),180)
            # On the outer surface the boundary lies on both x²+z²=18² and |x|=|z|-13.
            h=(13+sqrt(2*18**2-13**2))/2
            self.assertAlmostEqual(sum(e['sweep_deg'] for e in edges if e.get('radius')==18),
                                   acos(h/18)*360/pi,places=5)
            extra=[]
            _,unknown=_project(m,'F',paper=extra)
            self.assertEqual(unknown,len(extra))
            curve,=ps.merge(extra)
            self.assertAlmostEqual(curve['factor'],.5)
            self.assertEqual(curve['sign'],side)
            for x,z in ps.points(curve,3):
                self.assertAlmostEqual(x*x+18**2-z*z,(abs(z)-13)**2,places=6)
            svg,_=render(m,dict(method='first',views=['F'],scale=1.,
                                sections=[dict(spec,view='L')]))
            self.assertIn('<svg',svg)
