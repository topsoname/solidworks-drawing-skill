"""A smooth fillet ring is not a license to draw every tangent seam."""
import math
import unittest
from unittest.mock import patch
from projection_intervals import compare
from projection_frame import basis
from projection_round_end import recover,_inside_disk
from step_sight import _project
try:
    from OCP.BRepBuilderAPI import (BRepBuilderAPI_MakeEdge,BRepBuilderAPI_MakeWire,
                                    BRepBuilderAPI_MakeFace,BRepBuilderAPI_Transform)
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeRevol,BRepPrimAPI_MakeBox
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.GC import GC_MakeArcOfCircle
    from OCP.gp import gp_Pnt,gp_Dir,gp_Ax1,gp_Trsf,gp_Vec
except ImportError:gp_Pnt=None


def blank(t=1.414):
    def p(x,r):return gp_Pnt(x,0,r)
    wire=BRepBuilderAPI_MakeWire()
    last=p(0,5)
    for row in [(0,8),(2-t,8+t,2,10),(18,10),(18+t,8+t,20,8),(20,5),(0,5)]:
        end=p(*row[-2:])
        if len(row)==2:edge=BRepBuilderAPI_MakeEdge(last,end)
        else:edge=BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(last,p(*row[:2]),end).Value())
        wire.Add(edge.Edge())
        last=end
    return BRepPrimAPI_MakeRevol(BRepBuilderAPI_MakeFace(wire.Wire()).Face(),
                                 gp_Ax1(gp_Pnt(),gp_Dir(1,0,0))).Shape()


def result(shape,direction,center=(0,0)):
    shapes,_=_project(shape,direction)
    return [r['actual'] for r in compare([dict(id=str(r),center=center,radius=r)
                                            for r in (10.,8.,5.)],shapes)]


@unittest.skipUnless(gp_Pnt,'OCP')
class EndEnvelope(unittest.TestCase):
    def test_full_contour_only(self):
        for t in [math.sqrt(2),1.4142,1.414]:
            body=blank(t)
            for name in ['L','R']:
                outer,inner,bore=result(body,name)
                self.assertEqual(outer,'visible')
                self.assertNotEqual(inner,'visible')
                self.assertEqual(bore,'visible')

    def test_envelope_must_enclose_diagonals(self):
        box=BRepPrimAPI_MakeBox(gp_Pnt(0,-10,-10),gp_Pnt(20,10,10)).Shape()
        with patch('projection_round_end._rings',return_value=[(10.,(0.,0.))]):
            self.assertEqual(recover(box,None,basis('R'),[]),[])
        self.assertTrue(_inside_disk(blank(),basis('R'),(0,0),10,1.e-5))
        self.assertFalse(_inside_disk(blank(),basis('R'),(0,0),8,1.e-5))

    def test_notch_and_origin(self):
        tr=gp_Trsf()
        tr.SetTranslation(gp_Vec(32,7,-2))
        shifted=BRepBuilderAPI_Transform(blank(),tr,False).Shape()
        self.assertEqual(result(shifted,'L',(-7,-2))[0],'visible')
        tool=BRepPrimAPI_MakeBox(gp_Pnt(-1,-2,7),gp_Pnt(21,2,13)).Shape()
        body=BRepAlgoAPI_Cut(blank(),tool).Shape()
        self.assertNotEqual(result(body,'L')[0],'visible')

    def test_full_ring_not_duplicated(self):
        arc=dict(center=(0,0),radius=10,visible=True,start_rad=0,sweep_rad=math.tau)
        with patch('projection_round_end._rings',return_value=[(10.,(0.,0.))]):
            self.assertEqual(recover(blank(),None,basis('L'),[arc]),[])
