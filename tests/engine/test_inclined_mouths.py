"""Regression on independent tilted-face cylinders and true conic spans."""
from math import cos,sin,dist,pi,sqrt,tau
from unittest import TestCase
from projection_frame import register,dot
from projection_conics import image
from projected_ellipse import point
from inclined_mouths import collect


class AnalyticConics(TestCase):
    def test_reversed_span_svd_and_rotation(self):
        p=(30,14,-25)
        a=(16.,0.,12.)
        b=(0.,-7.,0.)
        lo,hi=2.64,7.33
        for k in range(13):
            yaw=.49*k
            eye=[cos(yaw),sin(yaw),.29]
            side=[-sin(yaw),cos(yaw),0]
            (x,y,z),_=register('W',dict(frame=dict(eye=eye,right=side)))
            row=image(p,a,b,lo,hi,x,y,False)
            reverse=dot(a,x)*dot(b,y)<dot(a,y)*dot(b,x)
            self.assertFalse(row['visible'])
            self.assertAlmostEqual(row['sweep_rad'],hi-lo)
            for j in range(9):
                t=lo+(hi-lo)*j/8
                pos=[q+r*cos(t)+s*sin(t) for q,r,s in zip(p,a,b)]
                xy=point(row,row['start_rad']+row['sweep_rad']*(1-j/8 if reverse else j/8))
                self.assertLess(dist(xy,(dot(pos,x),dot(pos,y))),1.e-8)

    def test_edge_on_return_keeps_interior_extremum(self):
        r=image((0,0,0),(7,0,0),(0,0,4),-pi/2,pi/2,(1,0,0),(0,1,0))
        self.assertLess(dist(r['a'],(0,0)),1.e-8)
        self.assertLess(dist(r['b'],(7,0)),1.e-8)

    def test_reject_folds_wrong_normals_and_bad_area(self):
        pair=[]
        for i,sign in [(0,-1),(1,1)]:
            pair.append(dict(plane=i,form='ellipse',center=(i*10.,0.,0.),normal=(.6*sign,0,.8),
                             semi_major=5,semi_minor=3,major_direction=(.8,0,-.6*sign),minor_direction=(0,1,0)))
        faces=[dict(code=[4001],props=p['normal']) for p in pair]
        faces.append(dict(j=2,rev=True,code=[4002,30*tau],props=[0,0,0,1000,0,0,3]))
        def found():
            return list(collect(faces,{2:pair},{'2':[[2,1],[0,2]]}))
        self.assertEqual(found()[0]['diameter'],6)
        faces[2]['code'][1]=32*tau
        self.assertFalse(found())
        faces[2]['code'][1]=30*tau
        faces[1]['props']=(-.6,0.,-.8)
        self.assertFalse(found())
        faces[1]['props']=pair[1]['normal']
        pair[1]['center']=(7.,0.,0.)
        faces[2]['code'][1]=21*tau
        self.assertFalse(found())


try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder,BRepPrimAPI_MakePrism
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace,BRepBuilderAPI_MakePolygon
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Pnt,gp_Dir,gp_Vec,gp_Ax2
    from step_preflight import solid_geometry, assess
except ImportError:
    pass
else:
    def tilted(start=-1.,end=80.,both=False):
        poly=BRepBuilderAPI_MakePolygon()
        for x,z in [(0,0),(76,0),(52,32),(12 if both else 0,32)]:
            poly.Add(gp_Pnt(x,-20,z))
        poly.Close()
        body=BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(poly.Wire()).Face(),gp_Vec(0,40,0)).Shape()
        hole=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(start,2,16),gp_Dir(1,0,0)),8,end-start).Shape()
        return BRepAlgoAPI_Cut(body,hole).Shape()


    class EndFaces(TestCase):
        def test_two_views_and_true_outline(self):
            plan={name:dict(scan=False) for name in 'UDRL'}
            plan['W']=dict(frame=dict(eye=(4,0,3),right=(3,0,-4),parent='F'),scan=False)
            out=assess(solid_geometry(tilted(),'mm',1.,views=plan),details=True)
            p,=out['geometry']['inclined_mouths']
            self.assertEqual(out['inclined_mouth_count'],1)
            self.assertEqual(out['other_inner_patches'],0)
            self.assertAlmostEqual(p['diameter'],16)
            self.assertNotIn('depth',str(p))
            def end(v):
                row=out['projection'][v]
                self.assertEqual(row['other_curves'],0)
                self.assertEqual(row['issues'],0)
                q,=row['inclined_mouths']
                self.assertEqual(q['status'],'traced')
                return next(m for m in q['ends'] if m['land_form']=='ellipse')
            self.assertEqual(end('D')['state'],'hidden')
            self.assertEqual(end('U')['state'],'visible')
            self.assertAlmostEqual(end('U')['screen']['semi_major'],8.)
            self.assertAlmostEqual(end('U')['screen']['semi_minor'],6.)
            self.assertAlmostEqual(end('W')['screen']['semi_major'],10.)
            self.assertAlmostEqual(end('W')['screen']['semi_minor'],8.)
            for v in 'RL':
                self.assertAlmostEqual(end(v)['screen']['radius'],8.)
                self.assertTrue(out['projection'][v]['inclined_mouths'][0]['shared_projection'])

        def test_both_ends_tilted(self):
            out=solid_geometry(tilted(both=True),'mm',1.)
            p,=out['inclined_mouths']
            self.assertEqual([r['form'] for r in p['ends']],['ellipse','ellipse'])
            self.assertAlmostEqual(p['diameter'],16.)

        def test_one_flat_floor_and_one_sloping_opening(self):
            out=solid_geometry(tilted(start=45.),'mm',1.)
            self.assertNotIn('inclined_mouths',out)
