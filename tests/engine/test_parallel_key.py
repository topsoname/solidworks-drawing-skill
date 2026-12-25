from unittest import TestCase, skipUnless
from unittest.mock import patch
from pathlib import Path
import check_stack
from dimension_evidence import check
from key_seats import measure
try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Pnt,gp_Ax1,gp_Ax2,gp_Dir,gp_Trsf,gp_Vec
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_SOLID
except ImportError:BRepPrimAPI_MakeBox=None


def values(**kw):
    return dict(dict(id='drive',kind='parallel_key',on_floor=True,coaxial=True,height=5,
                     shaft=dict(diameter=22,depth=3),hub=dict(diameter=22,depth=2.3)),**kw)


class KeyLimits(TestCase):
    def test_three_starts(self):
        for a in [dict(depth=3),dict(radial=8),dict(over=19)]:
            for b in [dict(depth=2.3),dict(radial=13.3),dict(over=24.3)]:
                row=check(values(shaft=dict(diameter=22,**a),hub=dict(diameter=22,**b)))
                self.assertEqual(row['top_gap_mm'],[.3,.3])
                self.assertFalse(row['issues'])

    def test_radii_do_not_replace_missing_depth_or_clearance(self):
        row=check(values(shaft=dict(diameter=22,corner_radius=2)))
        self.assertEqual(row['issues'],['confirm_shaft_depth'])
        self.assertEqual(row['shaft_depth_must_exceed_mm'],2.7)
        self.assertNotIn('top_gap_mm',row)
        row=check(values(hub=dict(diameter=22)))
        self.assertEqual(row['hub_depth_must_exceed_mm'],2)
        self.assertNotIn('hub_depth_mm',row)
        for k in ('coaxial','on_floor'):
            self.assertNotIn('top_gap_mm',check(values(**{k:False})))

    def test_opposite_generator_is_not_independent_of_depth(self):
        row=check(values(shaft=dict(diameter=[21.98,22],over=19),
                         hub=dict(diameter=[22,22.02],over=24.3),
                         height=[4.98,5],clearance=[.28,.32]))
        self.assertEqual(row['top_gap_mm'],[.28,.32])
        self.assertEqual(row['shaft_depth_mm'],[2.98,3])
        self.assertEqual(row['hub_depth_mm'],[2.28,2.3])
        self.assertFalse(row['issues'])

    def test_negative_zero_and_partial_overlap(self):
        for h,why in [(5.31,'key_interference'),(5.3,'key_no_clearance'),
                      ([5,5.3],'key_possible_contact'),([5,5.4],'key_possible_contact')]:
            self.assertIn(why,check(values(height=h))['issues'])
        self.assertEqual(check(values(clearance=[.05,.2]))['issues'],['key_gap_outside_limits'])
        self.assertIn('confirm_radial_engagement',check(values(height=2))['issues'])

    def test_invalid(self):
        for bad in [dict(height=True),dict(clearance=[.3,.1]),dict(coaxial='yes'),
                    dict(shaft=dict(diameter=22,depth=2,over=20)),
                    dict(hub=dict(diameter=22,over=20)),dict(height=[3,4,5]),
                    dict(shaft=dict(diameter=22,depth=12))]:
            with self.assertRaises(ValueError):check(values(**bad))


def box(a,b):
    return BRepPrimAPI_MakeBox(gp_Pnt(*a),gp_Pnt(*b)).Shape()


def sub(x,y):
    c=BRepAlgoAPI_Cut(x,y).Shape()
    it=TopExp_Explorer(c,TopAbs_SOLID)
    return it.Current()


def parts(roof=13.3,end=26,floor=8):
    ax=gp_Ax2(gp_Pnt(),gp_Dir(1,0,0))
    def cyl(r):return BRepPrimAPI_MakeCylinder(ax,r,24).Shape()
    shaft=sub(cyl(11),box((2,-2,8),(20,2,15)))
    key=box((3,-2,floor),(19,2,floor+5))
    hub=sub(sub(cyl(18),cyl(11)),box((-1,-2,1),(end,2,roof)))
    return shaft,key,hub


@skipUnless(BRepPrimAPI_MakeBox,'OCP')
class KeySolid(TestCase):
    axis=[1,0,0]
    org=[0,0,0]

    def test_volume_and_zero_gap_are_different(self):
        row=measure(*parts(13),self.axis,self.org)
        self.assertEqual(row['issues'],['key_no_clearance'])
        self.assertAlmostEqual(row['land_mm2'],64)
        self.assertAlmostEqual(row['hub_overlap_mm3'],0)
        row=measure(*parts(12.8),self.axis,self.org)
        self.assertAlmostEqual(row['hub_overlap_mm3'],12.8)
        self.assertIn('key_interference',row['issues'])
        row=measure(*parts(),self.axis,self.org)
        self.assertEqual(row['issues'],[])
        self.assertEqual(row['top_gap_mm'],[.3,.3])

    def test_partial_face_does_not_prove_complete_seating(self):
        row=measure(*parts(end=18),self.axis,self.org)
        self.assertIn('confirm_hub_roof',row['issues'])
        self.assertNotIn('top_gap_mm',row)
        row=measure(*parts(floor=8.1),self.axis,self.org)
        self.assertEqual(row['issues'],['confirm_key_seating'])
        self.assertNotIn('top_gap_mm',row)

    def test_rotated_translated_reversed_axis(self):
        t=gp_Trsf()
        t.SetRotation(gp_Ax1(gp_Pnt(),gp_Dir(1,1,-3)),1.6)
        t.SetTranslationPart(gp_Vec(400,20,90))
        solids=[BRepBuilderAPI_Transform(b,t,False).Shape() for b in parts()]
        row=measure(*solids,gp_Dir(-1,0,0).Transformed(t).Coord(),[400,20,90])
        self.assertFalse(row['issues'])
        self.assertEqual(row['top_gap_mm'],[.3,.3])
        self.assertIn('confirm_mating_journals',measure(*parts(),self.axis,[0,0,.1])['issues'])

    def test_existing_assembly_and_axial_solution(self):
        pieces=dict(zip('ABC',parts(13)))
        job=dict(axis=self.axis,models={k:k+'.step' for k in pieces},
                 keys=[dict(id='K',shaft='A',key='B',hub='C',origin=self.org)])
        with patch('step_preflight.read_solid',lambda p:(pieces[Path(p).stem],)):
            row=check_stack.solve(job,'.')
            self.assertEqual(row['issues'],['key_review:K'])
            job['stack']=dict(id='fit',kind='axial_stack',anchor=['A',0],
                              parts={n:dict(ref=0)for n in pieces},
                              relations=[dict(id=k,a=['A','ref'],b=[k,'ref'],gap=0)for k in 'BC'])
            row=check_stack.solve(job,'.')
            self.assertFalse(row['trial_available'])
            self.assertEqual(row['issues'],['key_review:K'])
            pieces.update(zip('ABC',parts()))
            row=check_stack.solve(job,'.')
            self.assertTrue(row['trial_available'])
            self.assertFalse(row['issues'])
