"""An edge can join two existing corners and still be missing."""
import unittest
from importlib.util import find_spec
from math import sqrt
from isometric_study import check_draft


class Paper(unittest.TestCase):
    def test_unchanged_scale_and_junctions(self):
        base=[((0,0),(8,3)),((4,1.5),(7,0)),((8,3),(9,1)),((7,0),(9,1))]
        draw=dict(origin_mm=[-2.,10.],visible=[[(-2,10),(6,13)],[(5,10),(7,11)],[(7,11),(6,13)]])
        result=check_draft(base,draw)
        self.assertEqual(result['status'],'different')
        self.assertFalse(result['edits']['remove'])
        add=result['edits']['add']
        self.assertEqual(len(add),1)
        for p,q in zip(add[0]['stroke'],[(2,11.5),(5,10)]):
            for x,y in zip(p,q):self.assertAlmostEqual(x,y)
        fixed=dict(draw,**result['revised'])
        self.assertEqual(check_draft(base,fixed)['status'],'agrees')
        self.assertEqual(len(draw['visible']),3)

    def test_no_registration_or_non_linework(self):
        with self.assertRaises(ValueError):check_draft([],dict(visible=[]))
        args=dict(origin_mm=[0,0],visible=[])
        r=check_draft([[(0,0),(1,2),(2,0)]],args)
        self.assertEqual(r['status'],'review')


@unittest.skipUnless(find_spec('OCP'),'optional geometry package')
class DraftOnBody(unittest.TestCase):
    def test_hidden_edges_are_not_required(self):
        from isometric_study import render
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
        solid=BRepPrimAPI_MakeBox(15,13,7).Shape()
        plan=dict(eye=[1,-1,1],scale=2,draft=dict(origin_mm=[23,65],visible=[]))
        _,r=render(solid,plan)
        strokes=r['draft']['revised']['visible']
        self.assertEqual(len(strokes),9)
        plan['draft']['visible']=strokes
        self.assertEqual(render(solid,plan)[1]['draft']['status'],'agrees')
        strokes.pop(4)
        repair=render(solid,plan)[1]['draft']
        self.assertEqual(len(repair['edits']['add']),1)
        self.assertFalse(repair['edits']['remove'])
        xs=[p[0] for pair in repair['revised']['visible'] for p in pair]
        self.assertAlmostEqual(min(xs),23)
        self.assertAlmostEqual(max(xs),23+28*sqrt(3))

    def test_no_polyline_substitution_for_a_curve(self):
        from isometric_study import render
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
        plan=dict(eye=[-1,1,1],draft=dict(origin_mm=[0,0],visible=[]))
        _,r=render(BRepPrimAPI_MakeCylinder(8,13).Shape(),plan)
        self.assertEqual(r['draft']['reason'],'curved_isometric_outline')
