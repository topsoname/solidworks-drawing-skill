from math import pi
from unittest import TestCase,skipUnless
from surface_view import inspect
from step_sight import review,export

try:
    from OCP.gp import gp_Pnt,gp_Dir,gp_Ax2
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from test_projection_frame import F,profile
except ImportError:BRepPrimAPI_MakeBox=None


@skipUnless(BRepPrimAPI_MakeBox,'optional STEP')
class FaceBoundary(TestCase):
    def test_inclined_rim_keep_ellipse_omit_far_edge_and_platform(self):
        data=dict(A=dict(frame=F,scan=False,true_face=dict(point=[30,10,15])))
        m=profile(6)
        q=review(m,data)['A']['true_face']
        self.assertEqual(q['status'],'projected',q)
        self.assertEqual(q['openings'],1)
        self.assertAlmostEqual(q['perimeter_mm'],207.0539977268,places=6)
        self.assertAlmostEqual(q['area_mm2'],50*28-pi*10*6,places=4)
        ell=[e for e in q['visible'] if isinstance(e,dict)]
        self.assertTrue(ell)
        self.assertAlmostEqual(sum(x['sweep_deg'] for x in ell),360.)
        self.assertAlmostEqual(ell[0]['semi_major'],10)
        self.assertAlmostEqual(ell[0]['semi_minor'],6)
        self.assertEqual(sum(isinstance(t,list) for t in q['visible']),4)
        data['A']['true_face']['draft']=dict(visible=q['visible']+[[[-14,14],[-14,-14]]])
        result=review(m,data)
        r=result['A']['true_face']['draft']
        self.assertEqual(r['status'],'different')
        self.assertEqual(len(r['edits']['remove']),1)
        self.assertTrue(export(result,True)['projection_review']['tasks'])
        data['A']['true_face']['draft']=r['revised']
        self.assertEqual(review(m,data)['A']['true_face']['status'],'agrees')

    def test_outward_normal_and_real_point_on_material(self):
        m=profile(6)
        for p in ([30,-1,15],[10,1,30],[30,10,15.5]):
            with self.subTest(p=p):
                self.assertEqual(inspect(m,'F',dict(point=p))['reason'],'check_interior_point')
        q=inspect(m,'B',dict(point=[30,-14,3]))
        self.assertEqual(q['reason'],'align_to_outward_normal')
        q=inspect(m,'F',dict(point=[30,-14,3]))
        self.assertEqual(q['openings'],0)

    def test_actual_front_obstruction_not_just_one_clear_ray(self):
        b=BRepPrimAPI_MakeBox(20,20,20).Shape()
        c=BRepPrimAPI_MakeBox(gp_Pnt(-1,4,7),19,17,7).Shape()
        body=BRepAlgoAPI_Cut(b,c).Shape()
        q=inspect(body,'U',dict(point=[8,14,7]))
        self.assertEqual(q['reason'],'obstructed_face')
        self.assertNotIn('visible',q)

    def test_reject_wrong_rotation_and_hidden_field(self):
        spec=dict(frame=dict(F,shown_rotation_deg=0),true_face=dict(point=[30,10,15]),scan=False)
        q=review(profile(6),{'A':spec})['A']
        self.assertEqual(q['true_face']['reason'],'unconfirmed_view_frame')
        with self.assertRaises(ValueError):
            inspect(profile(6),'F',dict(point=[3,-14,2],draft=dict(visible=[],hidden=[])))

    def test_rear_recess_excluded_only_on_its_opposite_single_face(self):
        from unittest.mock import patch
        from step_sight import _project
        body=BRepPrimAPI_MakeBox(65,35,15).Shape()
        for x in (15,44):
            for r,z in ((4.,-1),(7.,9)):
                stub=gp_Ax2(gp_Pnt(x,17,z),gp_Dir(0,0,1))
                body=BRepAlgoAPI_Cut(body,BRepPrimAPI_MakeCylinder(stub,r,20).Shape()).Shape()
        plan={name:dict(scan=False,true_face=dict(point=[1,9,z],isolate=True))
              for name,z in [('U',15),('D',0)]}
        with patch('step_sight._project',wraps=_project) as count:
            result=review(body,plan)
        self.assertEqual(count.call_count,4)  # one solid view and one face per side
        for v,keep,exclude,state in [('D',4.,7.,'hidden'),('U',7.,4.,'visible')]:
            report=result[v]['true_face']['isolation']
            self.assertEqual(report['status'],'isolated')
            self.assertEqual([(r['observed'],r['stroke']['radius']) for r in report['excluded']],
                             [(state,exclude)]*2)
            visible=report['revised']['visible']
            self.assertEqual([s['radius'] for s in visible if isinstance(s,dict)],[keep,keep])
            spec=dict(plan[v]['true_face'],draft=report['revised'])
            self.assertEqual(inspect(body,v,spec)['status'],'agrees')
            self.assertEqual(inspect(body,v,spec,source=([],1))['status'],'review')

    def test_hole_and_counterbore_ring(self):
        m=BRepPrimAPI_MakeBox(30,20,10).Shape()
        for r,z in ((6,6),(3,-1)):
            cyl=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(15,10,z),gp_Dir(0,0,1)),r,15).Shape()
            m=BRepAlgoAPI_Cut(m,cyl).Shape()
        annulus=inspect(m,'U',dict(point=[19,10,6]))
        self.assertEqual(annulus['status'],'projected')
        self.assertEqual(annulus['openings'],1)
        self.assertAlmostEqual(annulus['area_mm2'],27*pi)
        self.assertEqual(sorted(r['radius'] for r in annulus['visible']),[3.,6.])
