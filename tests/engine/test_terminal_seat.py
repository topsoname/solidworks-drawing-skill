"""A nut between two ears can look aligned while it bears on nothing."""
from unittest import TestCase
from dimension_evidence import check
import check_stack


class Direction(TestCase):
    def spec(self,**more):
        a=dict(id='nut',kind='terminal_seat',external=True,
               contacts_mm=[-8,12,-3],span_mm=[-1,3])
        return dict(a,**more)

    def test_external_only(self):
        row=check(self.spec())
        self.assertEqual(row['target_mm'],12)
        self.assertEqual(row['shift_mm'],13)
        self.assertEqual(row['issues'],['seat_displaced'])
        for q in (dict(self.spec(),external=False),self.spec(contacts_mm=[])):
            self.assertNotIn('target_mm',check(q))
        missing=self.spec()
        del missing['external']
        self.assertEqual(check(missing)['issues'],['confirm_seat_function'])

    def test_overlap_at_the_intended_station_and_real_tip(self):
        t=dict(male=[13,19],female=[.25,3.75],tip=19.5)
        q=check(self.spec(thread=t))
        self.assertEqual(q['thread']['overlap_mm'],2.75)
        self.assertEqual(q['thread']['extension_mm'],3.5)
        self.assertIn('confirm_partial_thread',q['issues'])
        t.update(min_engagement=2.5,min_projection=4)
        q=check(self.spec(span_mm=[12,16],thread=t))
        self.assertEqual(q['issues'],['end_projection_short'])
        t.update(male=[4,8],tip=11)
        problems=check(self.spec(thread=t))['issues']
        self.assertIn('no_thread_engagement',problems)
        self.assertNotIn('confirm_partial_thread',problems)

    def test_reject_bad_assumptions(self):
        for q in [dict(external=1),dict(contacts_mm=[float('nan')]),dict(span_mm=[2,2]),
                  dict(thread=dict(male=[2,4],female=[0,5],tip=5)),
                  dict(thread=dict(male=[2,4],female=[0,3],tip=3))]:
            with self.assertRaises(ValueError):check(self.spec(**q))
        with self.assertRaises(ValueError):check_stack.solve(dict(seat={}),'.')


try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut,BRepAlgoAPI_Fuse
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Pnt,gp_Dir,gp_Ax1,gp_Ax2,gp_Trsf
    from OCP.TopAbs import TopAbs_SOLID
except ImportError:
    pass
else:
    from section_planes import _objects
    from terminal_seat import inspect_solids

    def solid(x):
        a,=_objects(x,TopAbs_SOLID)
        return a

    def box(x1,x2,y1,y2,z1,z2):
        return BRepPrimAPI_MakeBox(gp_Pnt(x1,y1,z1),gp_Pnt(x2,y2,z2)).Shape()

    def disk(x,z,r):
        return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x,0,0),gp_Dir(1,0,0)),r,z).Shape()

    def ring(x):
        return solid(BRepAlgoAPI_Cut(disk(x,4,6),disk(x-1,6,3)).Shape())

    def jaw(height):
        q=box(-12,18,-7,7,-12,height)
        for x in (-10,6):q=BRepAlgoAPI_Fuse(q,box(x,x+3,-7,7,-10,8)).Shape()
        return solid(BRepAlgoAPI_Cut(q,disk(-15,31,4)).Shape())

    class RealSeats(TestCase):
        spec=dict(id='t',kind='terminal_seat',external=True,
                  axis=[1,0,0],support='fork',moving='ring')

        def test_displaced_outer_nut_never_on_inner_face(self):
            r=inspect_solids(self.spec,dict(fork=jaw(-7),ring=ring(1)))
            self.assertTrue(r['trial_available'])
            self.assertEqual(r['contacts_mm'],[9.,-7.])
            self.assertEqual(r['translation_mm'],[8.,0.,0.])
            self.assertEqual(r['issues'],['seat_displaced'])
            again=inspect_solids(self.spec,dict(fork=jaw(-7),ring=ring(9)))
            self.assertEqual(again['issues'],[])
            self.assertEqual(again['translation_mm'],[0.,0.,0.])

        def test_distant_lip_is_an_obstacle_not_a_bearing_face(self):
            r=inspect_solids(self.spec,dict(fork=jaw(-5),ring=ring(1)))
            self.assertFalse(r['trial_available'])
            self.assertEqual(r['target_mm'],9.)
            self.assertFalse(r['contacts'][0]['straddles_axis'])
            self.assertGreater(r['trial_overlap_mm3']['fork'],0)
            self.assertIn('check_entry_obstruction',r['issues'])

        def test_oblique_axis_and_unrelated_neighbor(self):
            import math
            t=gp_Trsf()
            t.SetRotation(gp_Ax1(gp_Pnt(),gp_Dir(0,0,1)),math.pi/3)
            bodies={n:BRepBuilderAPI_Transform(x,t,False).Shape()
                    for n,x in dict(fork=jaw(-7),ring=ring(0),other=ring(12)).items()}
            d=dict(self.spec,axis=[1,math.sqrt(3),0])
            r=inspect_solids(d,bodies)
            self.assertAlmostEqual(r['target_mm'],9)
            self.assertAlmostEqual(r['translation_mm'][0],4.5)
            self.assertIn('other',r['trial_overlap_mm3'])
            self.assertFalse(r['trial_available'])
            r=inspect_solids(dict(d,origin=[0,0,2]),bodies)
            self.assertIn('confirm_bearing_axis',r['issues'])
            self.assertNotIn('target_mm',r)

        def test_reversed_axis_and_inset_seat(self):
            q=solid(BRepAlgoAPI_Fuse(disk(8,2,7),disk(10,3,2)).Shape())
            r=inspect_solids(dict(self.spec,axis=[-1,0,0],origin=[0,0,0],setback_mm=3),
                             dict(fork=ring(10),ring=q))
            self.assertEqual(r['target_mm'],-10.)
            self.assertEqual(r['issues'],[])
            self.assertEqual(r['outer_end_mm'],-8.)
