"""Actual B-rep projections, including the remaining wall behind a removed area."""
from math import asin, dist, hypot, isclose, pi, tau
from unittest import TestCase, skipUnless
from xml.etree import ElementTree as ET

from section_break import trace
from step_sight import review, export, _project
from study_views import render
from projection_cylinders import _walk
try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeBox
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
    from OCP.gp import gp_Pnt,gp_Dir,gp_Ax2
except ImportError:
    BRepPrimAPI_MakeBox = None


def cyl(at,axis,r,h):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*at),gp_Dir(*axis)),r,h).Shape()


def port():
    shell = cyl((0,0,0),(0,0,1),16,32)
    boss = cyl((0,-21,13),(0,1,0),6,21)
    part = BRepAlgoAPI_Fuse(shell,boss).Shape()
    part = BRepAlgoAPI_Cut(part,cyl((0,0,-1),(0,0,1),11,34)).Shape()
    return BRepAlgoAPI_Cut(part,cyl((0,-23,13),(0,1,0),3,23)).Shape()


class ControlHull(TestCase):
    def test_matching_end_points_cannot_hide_an_excursion(self):
        with self.assertRaises(ValueError):
            list(_walk([1+0j,1+.5j,1-.5j,1+0j],1.))


@skipUnless(BRepPrimAPI_MakeBox, 'optional geometry kernel')
class Boundaries(TestCase):
    def setUp(self):
        self.block=BRepPrimAPI_MakeBox(24,14,40).Shape()
        self.spec=dict(at=7,side='right',wave=[[10,-2],[12,11],[12,28],[14,43]])

    def _cut(self,y,height):
        tool=cyl((12,y,20),(0,1,0),4,height)
        return BRepAlgoAPI_Cut(self.block, tool).Shape()

    def test_aperture_with_material_behind_is_still_interrupted(self):
        for height in (10,17):
            part=self._cut(-1,height)
            row=trace(part,'F',self.spec)
            self.assertEqual(row['status'],'resolved')
            a,b=row['draw']
            self.assertAlmostEqual(a[0][1],0.)
            self.assertAlmostEqual(a[-1][1],16.)
            self.assertAlmostEqual(b[0][1],24.)
            self.assertAlmostEqual(b[-1][1],40.)
            self.assertEqual(len(row['omit']),3)
            before=sum(dist(p,q) for p,q in zip(self.spec['wave'],self.spec['wave'][1:]))
            self.assertAlmostEqual(row['drawn_mm']+row['removed_mm'],before)

    def test_do_not_break_the_front_wall_over_a_rear_pocket(self):
        part=self._cut(4,12)
        forward=trace(part,'F',self.spec)
        self.assertEqual(len(forward['draw']),1)
        reverse=trace(part,'B',dict(self.spec,wave=[[-x,y] for x,y in self.spec['wave']]))
        self.assertEqual(len(reverse['draw']),2)

    def test_generated_in_an_approved_band_without_drawing_through_void(self):
        cfg=dict(side='right',at=7,band=[9,15])
        r=trace(self._cut(-1,17),'F',cfg)
        self.assertEqual(len(r['draw']),2)
        for line in r['draw']:
            self.assertTrue(all(9<=x<=15 for x,_ in line))
        for band in ([8,7],[0,30],[0,0]):
            with self.assertRaises(ValueError):
                trace(self.block,'F',dict(cfg,band=band))

    def test_section_depth_and_connection_are_not_guessed(self):
        plan = dict(self.spec,at=17)
        bad=review(self.block,{'F':dict(scan=False,breakout=plan)})
        self.assertEqual(bad['F']['issues'],1)
        self.assertIn('局部剖',str(export(bad,True)['projection_review']))
        self.assertEqual(trace(self.block,'F',dict(self.spec,wave=[[3,0],[5,11],[3,32]]))['status'],'review')
        for wave in ([[5,0],[6,41]],[[4,-1],[4,20],[4,41]],[[9,0],[8,31],[7,30],[9,42]]):
            with self.assertRaises(ValueError):
                trace(self.block,'F',dict(self.spec,wave=wave))

    def test_true_cylindrical_intersection_matches_end_view_only(self):
        solid=port()
        for v in ('F','U'):
            lines,other=_project(solid,v)
            self.assertEqual(other,0)
            arcs=[e['sweep_rad'] for e in lines if 'radius' in e
                  and isclose(e['radius'],6 if v=='F' else 16)]
            if v=='F':
                # The boss rim and its intersection each sweep one turn.
                self.assertAlmostEqual(sum(arcs),2*tau,places=5)
            else:
                spans=[a for a in arcs if a<pi]
                self.assertAlmostEqual(max(spans),2*asin(6/16),places=5)
        # A transverse view is a different space curve. Do not fit a circle.
        self.assertGreater(_project(solid,'L')[1],0)

    def test_two_views_of_same_tube_have_different_openings(self):
        front=dict(side='right',at=0,wave=[[-3,-1],[-1,10],[.5,17],[3,34]])
        top=dict(side='bottom',at=13,wave=[[-18,-9],[-5,-7],[4,-8],[17,-10]])
        job=dict(method='first',views=['F','U'],scale=1.2,breakouts=dict(F=front,U=top))
        svg,r=render(port(),job)
        ET.fromstring(svg)
        self.assertEqual(svg.count('class="break-line"'),4)
        self.assertIn('url(#hatch-F)',svg)
        self.assertIn('url(#hatch-U)',svg)
        for v,radius,y in [('F',3.,13.),('U',11.,0.)]:
            a,b=r['views'][v]['breakout']['draw']
            for x,z in (a[-1],b[0]):
                self.assertAlmostEqual(hypot(x,z-y),radius,places=5)
        with self.assertRaises(ValueError):
            render(port(),dict(job,views=['F']))
