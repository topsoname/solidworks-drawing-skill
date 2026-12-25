"""Verify projection direction, through-points, physical material and turn marks."""
import unittest
from importlib.util import find_spec
from math import pi,dist,atan2,degrees
from xml.etree import ElementTree as ET
from section_inclined import frame,inspect
from projection_frame import AXES,dot,basis
from study_views import render


class Camera(unittest.TestCase):
    def test_all_parents_and_pick_orders(self):
        for parent in AXES:
            for dx,dy in [(3,4),(-4,3),(4,-3),(-3,-4)]:
                p=[[5,2],[5+dx,2+dy]]
                arrows=[[dy,-dx],[2*dy,-2*dx]]
                f=frame(parent,p,arrows)
                g=frame(parent,p[::-1],arrows[::-1])
                for name in ('right','up','eye'):
                    self.assertLess(dist(f[name],g[name]),1.e-9)
                self.assertAlmostEqual(f['station_mm'],(5*dy-2*dx)/5)
                self.assertAlmostEqual(f['shown_rotation_deg'],0.)
                x,y,_=basis(parent)
                self.assertAlmostEqual(dot(x,f['eye']),-dy/5.)
                self.assertAlmostEqual(dot(y,f['eye']),dx/5.)

    def test_oblique_does_not_override_a_principal_or_inconsistent_trace(self):
        line=[[0,0],[3,2]]
        for pair,arrows in [(line,[[2,-3],[-2,3]]),(line,[[2,-4]]*2),
                         ([[0,0],[0,1]],[[1,0]]*2),([[1,1]]*2,[[2,-3]]*2)]:
            with self.assertRaises(ValueError):
                frame('F',pair,arrows)


@unittest.skipUnless(find_spec('OCP'),'optional geometry package')
class Sections(unittest.TestCase):
    def setUp(self):
        from OCP.gp import gp_Ax2,gp_Pnt,gp_Dir
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
        blank=BRepPrimAPI_MakeBox(gp_Pnt(-40,-20,-19),gp_Pnt(40,20,19)).Shape()
        cyl=gp_Ax2(gp_Pnt(0,0,-25),gp_Dir(0,0,1))
        self.part=BRepAlgoAPI_Cut(blank,BRepPrimAPI_MakeCylinder(cyl,5.,51.).Shape()).Shape()
        self.spec=dict(id='J',parent='F',kind='inclined',through=[[-8,-6],[4,3]],
                       arrows=[[3,-4],[6,-8]])

    def test_real_area_inner_ellipse_and_reversed_visibility(self):
        from section_planes import _bounds
        original=_bounds(self.part)
        sides=[]
        for direction in (1,-1):
            spec=dict(self.spec,arrows=[[3*direction,-4*direction]]*2)
            _,r=inspect(self.part,spec)
            self.assertEqual(r['status'],'planned')
            self.assertAlmostEqual(r['area_mm2'],40*38/.6-pi*25/.8,places=5)
            opening,=r['regions'][0]['openings']
            arc,=opening['edges']
            self.assertAlmostEqual(arc['semi_major'],6.25)
            self.assertAlmostEqual(arc['semi_minor'],5.)
            self.assertAlmostEqual(abs(arc['sweep_rad']),2*pi)
            sides.append(r['linework']['beyond'])
            _,bad=inspect(self.part,dict(spec,linework=dict(complete=True,drawn=[])))
            self.assertEqual(bad['status'],'review')
            fix=bad['linework']['revised']
            _,ok=inspect(self.part,dict(spec,linework=fix))
            self.assertEqual(ok['status'],'agrees')
        self.assertNotEqual(*sides)
        self.assertEqual(_bounds(self.part),original)

    def test_turn_is_explicit_and_hatching_tracks_the_view(self):
        for orient in (None,'horizontal','vertical'):
            spec=dict(self.spec,turn_to=orient) if orient else self.spec
            svg,info=render(self.part,dict(method='first',views=['F'],sections=[spec]))
            ET.fromstring(svg)
            sec,=info['sections']
            roll=sec['frame']['shown_rotation_deg']
            self.assertAlmostEqual(roll,(90 if orient=='vertical' else 0)-degrees(atan2(3,4))
                                   if orient else 0)
            self.assertEqual(svg.count('J—J'),1)
            self.assertEqual(svg.count('<polygon points='),2)
            self.assertEqual('M3 0A3' in svg,bool(orient))
            self.assertIn('fill-rule="evenodd"',svg)
            self.assertIn('A6.2500000 5.0000000',svg)
            self.assertEqual(len(sec['trace']['arms']),2)

    def test_never_clear_a_web_without_its_thickness_direction_and_actual_station(self):
        for p,n in [([5,2,-3],[3,0,-4]),([4,1,3],[4,0,3])]:
            with self.assertRaises(ValueError):
                inspect(self.part,dict(self.spec,ribs=[dict(id='w',point=p,thickness_axis=n)]))
