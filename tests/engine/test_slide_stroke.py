from unittest import TestCase, skipUnless
from slide_stroke import inspect_solids
from check_stack import solve
from tempfile import TemporaryDirectory
from pathlib import Path

try:
    from OCP.gp import gp_Pnt,gp_Trsf,gp_Ax1,gp_Dir
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeSphere
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.STEPControl import STEPControl_Writer,STEPControl_AsIs
except ImportError:BRepPrimAPI_MakeBox=None


def bar(x,length,y=0):
    return BRepPrimAPI_MakeBox(gp_Pnt(x,y,0),length,8,10).Shape()


def slide(pos=16):
    parts=dict(tool=bar(pos,5),anvil=bar(-2,5),guide=bar(85,2))
    spec=dict(id='opening',kind='slide_stroke',moving=['tool'],fixed=['anvil','guide'],
              axis=[3,0,0],gap=dict(moving=['tool',[pos,1,1]],fixed=['anvil',[3,7,7]]))
    return spec,parts


@skipUnless(BRepPrimAPI_MakeBox,'optional OCP')
class Slide(TestCase):
    def test_one_opening_at_three_poses(self):
        for loc in (3,16,80):
            q,b=slide(loc)
            r=inspect_solids(dict(q,shown=dict(range_mm=[0,77])),b)
            self.assertFalse(r['issues'])
            self.assertEqual(r['candidate_shift_mm'],[3-loc,80-loc])
            self.assertEqual(r['expected']['maximum_mm'],77)
            self.assertAlmostEqual(r['limits']['open'][0]['area_mm2'],80)
            self.assertEqual(r['limits']['close'][0]['fixed'],'anvil')
            self.assertTrue(r['swept'])

    def test_engagement_limits_and_positive_minimum(self):
        q,b=slide()
        q.update(engagement=[dict(id='lead',moving_mm=[19,61],fixed_mm=[52,86],minimum_mm=7)])
        r=inspect_solids(dict(q,shown=dict(maximum_mm=77,travel_mm=77)),b)
        self.assertEqual(r['proposal']['range_mm'],[11,73])
        self.assertEqual(r['expected']['travel_mm'],62)
        self.assertCountEqual(r['issues'],['check_maximum_mm','check_travel_mm'])
        self.assertEqual(r['limits']['open'][0]['constraint'],'overlap')
        r=inspect_solids(dict(q,shown=dict(current_mm=13)),b)
        self.assertEqual(r['issues'],['working_range_missing'])
        q['engagement'][0]['minimum_mm']=11
        r=inspect_solids(q,b)
        self.assertEqual(r['issues'],['current_outside_limits'])
        self.assertNotIn('expected',r)

    def test_floating_and_tied_stops(self):
        q,b=slide()
        b['guide']=bar(85,2,8)
        r=inspect_solids(q,b)
        self.assertIn('open_stop_unresolved',r['issues'])
        self.assertNotIn('expected',r)
        b['guide']=bar(85,2,5)
        b['second']=bar(85,2,-4)
        q['fixed'].append('second')
        r=inspect_solids(q,b)
        self.assertEqual(len(r['limits']['open']),2)
        self.assertEqual(r['expected']['maximum_mm'],77)

    def test_middle_interference_even_with_two_clear_ends(self):
        q,b=slide()
        q['fixed'].append('sphere')
        b['sphere']=BRepPrimAPI_MakeSphere(gp_Pnt(48,5,5),2).Shape()
        r=inspect_solids(dict(q,shown={}),b)
        self.assertIn('tool/sphere:open:check_swept_path',r['issues'])
        self.assertNotIn('expected',r)
        self.assertNotIn('proposal',r)
        b['sphere']=BRepPrimAPI_MakeSphere(gp_Pnt(18,5,5),1).Shape()
        r=inspect_solids(q,b)
        self.assertIn('tool/sphere:initial_interference',r['issues'])

    def test_not_a_bounding_box_or_axis_locked_test(self):
        from math import cos,sin
        q,b=slide()
        t=gp_Trsf()
        t.SetRotation(gp_Ax1(gp_Pnt(),gp_Dir(0,0,1)),.84)
        b={k:BRepBuilderAPI_Transform(s,t,True).Shape() for k,s in b.items()}
        q['axis']=[cos(.84),sin(.84),0]
        for ref in q['gap'].values():ref[1]=list(gp_Pnt(*ref[1]).Transformed(t).Coord())
        r=inspect_solids(q,b)
        self.assertEqual(r['issues'],[])
        self.assertAlmostEqual(r['expected']['maximum_mm'],77)

    def test_reject_invented_contact_faces_and_bad_axis(self):
        q,b=slide()
        for updates in (dict(axis=[-1,0,0]),dict(axis=[True,0,0]),dict(fixed=['guide']),
                        dict(moving=['tool','guide']),dict(shown=dict(travel_mm='77')),
                        dict(gap=dict(moving=['tool',[16,0,2]],fixed=['anvil',[3,7,7]]))):
            with self.assertRaises(ValueError):inspect_solids(dict(q,**updates),b)

    def test_step_job_and_review_task(self):
        q,b=slide()
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            files={k:k+'.step' for k in b}
            for k,shape in b.items():
                w=STEPControl_Writer()
                w.Transfer(shape,STEPControl_AsIs)
                w.Write(str(p/files[k]))
            r=solve(dict(slide=dict(q,shown={}),models=files),p)
            self.assertEqual(r['issues'],['working_range_missing'])
            self.assertEqual(r['review']['tasks'][0]['route'],'evidence')
            self.assertEqual(r['proposal']['range_mm'],[0.,77.])
            r=solve(dict(slide=dict(q,shown=r['proposal']),models=files),p)
            self.assertFalse(r['issues'])
            self.assertNotIn('review',r)
