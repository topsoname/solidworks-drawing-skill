import unittest
from pathlib import Path
from unittest.mock import patch
from dimension_evidence import check
import check_stack
try:
    from OCP.gp import gp_Dir,gp_Pnt,gp_Ax2,gp_Ax1,gp_Vec,gp_Trsf
    from OCP.BRepBuilderAPI import (BRepBuilderAPI_MakeFace,BRepBuilderAPI_MakePolygon,
                                    BRepBuilderAPI_Transform)
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder,BRepPrimAPI_MakeBox,BRepPrimAPI_MakePrism
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
except ImportError:gp_Pnt=None


def inputs(**kw):
    return dict(dict(id='drive',kind='wedge_key',width=6,shaft_width=6.2,hub_width=6.3,
        shaft_offset=0,hub_offset=0,on_floor=True,coaxial=True,slope=.01,
        key_top=[[4,14.04],[36,14.36]],hub_roof=[[30,14.3],[8,14.08]]),**kw)


class WedgeTrace(unittest.TestCase):
    def test_signed_slope_and_overhang(self):
        row=check(inputs())
        self.assertEqual(row['engaged_x_mm'],[8,30])
        self.assertEqual(row['roof_gaps_mm'],[0,0])
        self.assertEqual(row['issues'],[])
        self.assertIn('no_working_span',check(inputs(hub_roof=[[40,14.4],[36,14.36]]))['issues'])
        self.assertIn('slope_outside_target:key_top',check(inputs(slope=-.01))['issues'])

    def test_tangent_along_one_edge_is_not_full_bearing(self):
        row=check(inputs(hub_roof=[[10,14.1],[30,14.1]]))
        self.assertIn('wedge_roof_interference',row['issues'])
        self.assertIn('unmatched_wedge_slopes',row['issues'])
        self.assertEqual(row['roof_gaps_mm'],[0,-.2])
        self.assertNotIn('roof_gaps_mm',check(inputs(on_floor=False)))

    def test_conflict_despite_missing_other_data(self):
        row=check(dict(id='loose',kind='wedge_key',width=6,shaft_width=5.8))
        self.assertIn('flank_interference:shaft',row['issues'])
        self.assertIn('confirm_hub_width',row['issues'])
        self.assertIn('confirm_key_top',row['issues'])

    def test_side_gap_and_half_round_end(self):
        row=check(inputs(width=[5.99,6.02],shaft_offset=.095,hub_offset=-.125))
        self.assertIn('flank_at_risk:shaft',row['issues'])
        self.assertEqual(row['hub_side_room_mm'],[[.015,.03],[.265,.28]])
        self.assertIn('flank_no_clearance:hub',check(inputs(hub_width=6))['issues'])
        row=check(inputs(width=8,shaft_width=10,hub_width=9,shaft_tip_room=1.99))
        self.assertEqual(row['shaft_end_min_room_mm'],2)
        self.assertIn('square_corner_hits_round_end',row['issues'])
        self.assertEqual(check(inputs(shaft_tip_room=3.1))['issues'],[])

    def test_invalid(self):
        for item in [dict(slope=0),dict(on_floor=1),dict(width=True),dict(hub_width=-5),
                     dict(clearance=.1),dict(shaft_offset=None),dict(slope=float('inf')),
                     dict(key_top=[[1,2],[1,3]]),dict(hub_roof=[[2,1.3]]),dict(width=[9,8])]:
            with self.assertRaises(ValueError):check(inputs(**item))


def solids(sw=6.2,slope=.01,seat=9,slot=-.5,hw=6.3):
    def cyl(r,x,l):
        ax=gp_Ax2(gp_Pnt(x,0,0),gp_Dir(1,0,0))
        return BRepPrimAPI_MakeCylinder(ax,r,l).Shape()
    def tool(a,b,w,z,s):
        path=BRepBuilderAPI_MakePolygon()
        for x,h in [(a,z),(b,z),(b,14+b*s),(a,14+a*s)]:path.Add(gp_Pnt(x,-w/2,h))
        path.Close()
        face=BRepBuilderAPI_MakeFace(path.Wire()).Face()
        return BRepPrimAPI_MakePrism(face,gp_Vec(0,w,0)).Shape()
    def sub(x,y):
        return TopExp_Explorer(BRepAlgoAPI_Cut(x,y).Shape(),TopAbs_SOLID).Current()
    r=sw/2
    end=slot+r
    tip=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(end,0,9),gp_Dir(0,0,1)),r,8).Shape()
    floor=BRepPrimAPI_MakeBox(gp_Pnt(end,-r,9),gp_Pnt(42,r,16)).Shape()
    shaft=sub(cyl(11,-6,46),BRepAlgoAPI_Fuse(floor,tip).Shape())
    hub=sub(sub(cyl(19,8,22),cyl(11,5,30)),tool(6,35,hw,3,slope))
    return shaft,tool(4,36,6,seat,.01),hub


@unittest.skipUnless(gp_Pnt,'OCP')
class WedgeModels(unittest.TestCase):
    org=[0,0,0]
    axis=[1,0,0]

    def test_contacts_and_overhang(self):
        from wedge_seats import measure
        row=measure(*solids(),self.axis,self.org,slope=.01)
        self.assertEqual(row['issues'],[])
        self.assertAlmostEqual(row['land_mm2'],192)
        self.assertAlmostEqual(row['roof_projected_mm2'],132)
        self.assertEqual(row['journal_x_mm'],[8,30])
        self.assertEqual(row['measured']['shaft_width'],6.2)
        self.assertEqual(row['measured']['hub_width'],6.3)

    def test_wrong_width_and_end(self):
        from wedge_seats import measure
        row=measure(*solids(sw=5.8),self.axis,self.org)
        self.assertIn('flank_interference:shaft',row['issues'])
        self.assertGreater(row['shaft_overlap_mm3'],0)
        row=measure(*solids(slot=1.75),self.axis,self.org)
        self.assertNotIn('flank_interference:shaft',row['issues'])
        self.assertGreater(row['shaft_overlap_mm3'],0)
        self.assertLess(max(x[1] for x in row['shaft_collision_x_mm']),5)
        self.assertIn('confirm_key_seating',row['issues'])

    def test_wrong_roof_and_mating_axis(self):
        from wedge_seats import measure
        row=measure(*solids(slope=.02),self.axis,self.org)
        self.assertIn('unmatched_wedge_slopes',row['issues'])
        self.assertIn('confirm_wedge_contact',row['issues'])
        self.assertEqual(row['roof_contact_mm2'],0)
        self.assertIn('confirm_mating_journals',measure(*solids(),self.axis,[0,0,.2])['issues'])

    def test_rotated_reversed_and_shifted(self):
        from wedge_seats import measure
        t=gp_Trsf()
        t.SetRotation(gp_Ax1(gp_Pnt(),gp_Dir(3,1,7)),.91)
        t.SetTranslationPart(gp_Vec(44,50,10))
        parts=[BRepBuilderAPI_Transform(b,t,False).Shape() for b in solids()]
        row=measure(*parts,gp_Dir(-1,0,0).Transformed(t).Coord(),[44,50,10],slope=-.01)
        self.assertEqual(row['issues'],[])
        self.assertEqual(row['engaged_x_mm'],[-30,-8])

    def test_must_not_auto_approve_the_type(self):
        parts=dict(zip('SKH',solids()))
        spec=dict(id='drive',shaft='S',key='K',hub='H',origin=self.org)
        job=dict(models={k:k+'.step' for k in parts},axis=self.axis,keys=[spec])
        with patch('step_preflight.read_solid',lambda p:(parts[Path(p).stem],)):
            row=check_stack.solve(job,'.')
            self.assertIn('confirm_key_type',row['keys'][0]['issues'])
            self.assertEqual(row['review']['count'],1)
            spec['kind']='wedge_key'
            self.assertEqual(check_stack.solve(job,'.')['issues'],[])
            spec['clearance']=.1
            with self.assertRaises(ValueError):check_stack.solve(job,'.')
