"""An inclined face is normal to the auxiliary view. Its bore need not be."""
from math import dist,sqrt,atan2,degrees
from unittest import TestCase

from projection_frame import basis,dot,register
from step_sight import review, export
from projection_choices import locate

F=dict(eye=[3,0,4],right=[4,0,-3],parent='F')
ANGLE=degrees(atan2(3,4))


class Direction(TestCase):
    def test_aligned_uses_hinge(self):
        (x,y,z),info=register('N',dict(frame=dict(eye=[3,0,4],parent='F')))
        self.assertFalse(info['rotation_mark'])
        self.assertEqual(info['arrow_in_parent'],[-.6,-.8])
        self.assertLess(dist((dot(x,z),dot(y,z),dot(x,y)),(0,0,0)),1e-10)
        h=(.8,0,-.6)
        self.assertLess(dist((dot(x,h),dot(y,h)),(.8,-.6)),1e-10)
        for v in ('U','D','L','R'):
            right,up,eye=basis(v)
            axes,plan=register('X',dict(frame=dict(eye=eye,parent='F')))
            self.assertLess(dist(axes[0],right),1e-10)
            self.assertLess(dist(axes[1],up),1e-10)
            self.assertFalse(plan['rotation_mark'])

    def test_roll_sign_and_full_turn(self):
        _,info=register('M',dict(frame=dict(F,shown_rotation_deg=ANGLE-360)))
        self.assertAlmostEqual(info['rotation_deg'],ANGLE)
        self.assertEqual(info['status'],'agrees')
        _,info=register('N',dict(frame=dict(parent='U',eye=[4,-3,0],right=[3,4,0])))
        self.assertAlmostEqual(info['rotation_deg'],ANGLE-90)
        _,info=register('N',dict(frame=dict(eye=[4,-3,0],right=[3,4,0])))
        self.assertNotIn('rotation_mark',info)

    def test_fail_closed(self):
        for f in ({},dict(eye=[0,0,1]),dict(F,right=[0,1,1]),dict(F,normal=[1,1,1]),
                  dict(F,right=[1,2]),dict(F,eye=[0,0,0]),dict(F,parent='R'),
                  dict(F,eye=[True,0,1]),dict(F,shown_rotation_deg=float('nan'))):
            with self.assertRaises(ValueError):register('M',dict(frame=f))
        with self.assertRaises(ValueError):register('F',dict(frame=F))
        with self.assertRaises(ValueError):register('A',dict(frame=F,sections=[]))
        with self.assertRaises(ValueError):register('A',dict(frame=F,layers=[]))


try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder,BRepPrimAPI_MakePrism
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace,BRepBuilderAPI_MakePolygon
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Pnt,gp_Dir,gp_Vec,gp_Ax2
except ImportError:
    pass
else:
    def profile(r):
        poly=BRepBuilderAPI_MakePolygon()
        for x,z in [(0,0),(50,0),(10,30),(0,30)]:
            poly.Add(gp_Pnt(x,-14,z))
        poly.Close()
        body=BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(poly.Wire()).Face(),gp_Vec(0,28,0)).Shape()
        hole=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(-1,-1,15),gp_Dir(1,0,0)),r,60).Shape()
        return BRepAlgoAPI_Cut(body,hole).Shape()


    class InclinedOpening(TestCase):
        wall=dict(id='rim',center=[15,-1],semi_major=10,semi_minor=6,expect='visible')

        def test_visible_rim_hidden_far_end_and_rotation(self):
            spec=dict(frame=dict(F,shown_rotation_deg=0),checks=[self.wall,
                dict(id='exit',center=[-9,-1],semi_major=6,semi_minor=3.6,rotation_deg=90,expect='hidden')])
            res=review(profile(6),dict(M=spec))
            self.assertEqual([r['status'] for r in res['M']['checks']],['agrees']*2)
            data=export(res,True)
            self.assertEqual(data['views']['M']['issues'],1)
            self.assertIn('旋转',data['projection_review']['tasks'][0]['reason'])
            self.assertTrue(res['M']['frame']['rotation_mark'])

        def test_probe_bounds_use_diagonal_in_original_model_coordinates(self):
            box=BRepPrimAPI_MakeBox(gp_Pnt(90,91,92),gp_Pnt(110,109,108)).Shape()
            r=review(box,dict(X=dict(probes=[[0,0]],scan=False,
                                    frame=dict(eye=[1,1,1],right=[1,-1,0]))))
            p=r['X']['probes'][0]
            self.assertEqual(p['state'],'solid')
            self.assertLess(dist(p['material'][0],(sqrt(3)*108,sqrt(3)*92)),1e-6)

        def test_use_independent_elliptic_edge_to_prune_candidates(self):
            m=dict(n=profile(6),b=profile(7))
            spec=dict(frame=F,hidden=False,checks=[self.wall])
            r=locate(m,dict(T=spec))
            self.assertEqual(r['selected'],'n')
            self.assertAlmostEqual(r['frames']['T']['rotation_deg'],ANGLE)
            with self.assertRaises(ValueError):
                locate(m,dict(T=dict(spec,frame=dict(F,shown_rotation_deg=-ANGLE))))
