"""Exercise elevations use the original solid and register physical face heights."""
from itertools import product
from unittest import TestCase, skipUnless
from xml.etree import ElementTree as ET

from isometric_study import render
try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Ax2, gp_Pnt, gp_Dir
except ImportError:
    BRepPrimAPI_MakeBox = None


@skipUnless(BRepPrimAPI_MakeBox,'optional geometry kernel')
class Elevations(TestCase):
    def setUp(self):
        self.block = BRepPrimAPI_MakeBox(25,42,16).Shape()
        self.plan = dict(eye=[-1,-1,1],elevations=True,auto_axes=True)

    def test_top_corner_and_height_alignment(self):
        for (x,y),expected in zip(product((-1,1),repeat=2),('LF','BL','FR','RB')):
            svg,r = render(self.block,dict(self.plan,eye=[x,y,1],scale=.5))
            ET.fromstring(svg)
            outline = r['elevations']
            self.assertEqual(''.join(outline['views']),expected)
            self.assertAlmostEqual(outline['width_mm'],(42+25)*.5+12)
            self.assertAlmostEqual(outline['height_mm'],8)
            self.assertEqual(outline['height_links'],2)
            self.assertFalse(r['automatic_axes'])

    def test_corner_is_removed_only_in_final_shape(self):
        cut = dict(parent='U',cut_path=[[-3,23],[17,23],[17,-6]],arrows=[[0,1],[1,0]],lining='solid')
        a,b = (render(self.block,config) for config in (self.plan,dict(self.plan,cut=cut)))
        self.assertEqual(a[1]['elevations'],b[1]['elevations'])
        self.assertFalse(a[1]['section_mm2'])
        self.assertEqual(b[1]['section_mm2'],{'L':16.*23,'F':17.*16})
        self.assertIn('id="elevations"',b[0])
        self.assertNotIn('id="elevations"',render(self.block,dict(eye=[1,1,1]))[0])
        with self.assertRaises(ValueError):
            render(self.block,dict(self.plan,paper=[54,80]))

    def test_half_trough_gets_one_axis_but_closed_cavity_none(self):
        def trough(x,z):
            tool = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x,-1,z),gp_Dir(0,1,0)),6.,19.).Shape()
            return BRepAlgoAPI_Cut(self.block,tool).Shape()
        svg,r = render(trough(17,16),self.plan)
        axis, = r['automatic_axes']
        self.assertEqual(axis['axis'],'Y')
        self.assertAlmostEqual(axis['start'][1],0.)
        self.assertAlmostEqual(axis['end'][1],18.)
        self.assertIn('id="axes"',svg)
        inside = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(8,9,4),gp_Dir(0,0,1)),3.,8.).Shape()
        blind = BRepAlgoAPI_Cut(self.block,inside).Shape()
        self.assertFalse(render(blind,self.plan)[1]['automatic_axes'])
        self.assertFalse(render(trough(25,16),self.plan)[1]['automatic_axes'])
        explicit = dict(self.plan,axes=[[[17,-3,16],[17,21,16]]])
        self.assertFalse(render(trough(17,16),explicit)[1]['automatic_axes'])

    def test_no_axis_for_the_removed_part(self):
        cut = dict(parent='U',cut_path=[[-3,23],[17,23],[17,-6]],arrows=[[0,1],[1,0]],lining='solid')
        tool = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(7,8,-1),gp_Dir(0,0,1)),3.,22.).Shape()
        part = BRepAlgoAPI_Cut(self.block,tool).Shape()
        self.assertEqual(len(render(part,self.plan)[1]['automatic_axes']),1)
        self.assertFalse(render(part,dict(self.plan,cut=cut))[1]['automatic_axes'])

    def test_connected_steps_share_a_full_axis(self):
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
        low = BRepPrimAPI_MakeCylinder(9,14).Shape()
        top = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0,0,14),gp_Dir(0,0,1)),5,11).Shape()
        body = BRepAlgoAPI_Fuse(low,top).Shape()
        axis, = render(body,self.plan)[1]['automatic_axes']
        self.assertEqual(axis['radii_mm'],[5.,9.])
        self.assertEqual([axis[k][2] for k in ('start','end')],[0,25])

    def test_reject_non_booleans(self):
        for flag in ('elevations','auto_axes'):
            with self.assertRaises(ValueError):
                render(self.block,dict(self.plan,**{flag:1}))
