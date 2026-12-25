"""Turned ends, annular shoulders and diameter frames at drawing scale."""
from math import tau,pi,dist
from types import SimpleNamespace as NS
from unittest import TestCase
from test_turning import blank
import association_guard as guard
import rim_planes
import axis_labels
from shop_actions import prepare
from plane_controls import receipt,verify
from turret_compact import verify_frames


def edge(z,r,theta=tau):
    c=NS(Identity=3002,CircleParams=[0,0,z*.001,0,0,1.,r*.001])
    cp=NS(UMaxValue=theta,UMinValue=0,StartPoint=(0,r*.001,z*.001),EndPoint=(0,r*.001,z*.001))
    return NS(GetCurve=c,GetCurveParams3=cp)


class TurnedEnds(TestCase):
    def test_axis_end_and_adjacent_plane(self):
        for flip in (True,False):
            data,s,items,planes=blank(flip=flip)
            s.face_at=lambda i:NS(GetEdges=[edge(0,12)])
            request=dict(kind='datum',label='A',face=planes[0])
            row,=prepare(data,s,[request],limits=(0,0,300,400))
            p=receipt(row,'v','A',g=data.G['L'][row['index']])
            q=p['tip']
            self.assertEqual(q[0],120)
            self.assertGreater(abs(q[1]-288),1.5)
            self.assertLess(abs(q[1]-288),10.6)
            self.assertEqual((row['xy'][0]>120),flip)
            actual=['edge',['circle',[0,0,0],[0,0,1],12,tau],[['face',4001,pi*144,
                [-12,-12,0,12,12,0],[0,0,-1]]]]
            rec=dict(kind=2,targets=[actual],text=[['A',3.5]],lines=[[row['xy'],q]])
            verify({('v','A'):rec},[p])
            for change in ('offset','wrong_normal','trimmed_edge','other_face'):
                from copy import deepcopy
                bad=deepcopy(rec)
                if change=='offset':bad['lines']=[[(108,q[1]+2),(120,q[1]+2)]]
                if change=='wrong_normal':bad['targets'][0][1][2]=[1,0,0]
                if change=='trimmed_edge':bad['targets'][0][1][4]=pi
                if change=='other_face':bad['targets'][0][2][0][4]=[0,0,1]
                with self.assertRaises(guard.AssociationError):verify({('v','A'):bad},[p])

    def test_only_exposed_annulus_is_eligible(self):
        data,s,jobs,planes=blank()
        s.faces[1]['code'][1]=pi*(18*18-12*12)
        s.face_at=lambda i:NS(GetEdges=[edge(23,18),edge(23,12)])
        sites=list(rim_planes.segments(data,s,1))
        self.assertEqual(len(sites),2)
        self.assertEqual({r[1] for r in sites},{2})
        self.assertEqual({tuple(r[2][3:6:2]) for r in sites},{(270,276),(300,306)})
        s.faces[1]['code'][1]-=.4
        self.assertFalse(list(rim_planes.segments(data,s,1)))
        s.faces[1]['code'][1]+=.4
        s.faces.append(dict(code=[4001,10,[-5,-18,2,5,18,2]],j=15))
        self.assertFalse(list(rim_planes.segments(data,s,1)))

    def test_full_edge_on_real_circle_only(self):
        data,s,jobs,planes=blank()
        v=NS(ModelToViewTransform=NS(ArrayData=data.views['L']['mat']))
        line=guard.shape(v,edge(0,12))
        self.assertEqual(line[0],'line')
        self.assertAlmostEqual(dist(*line[1:]),24.)
        self.assertIsNone(guard.shape(v,edge(0,12,pi)))
        self.assertIsNone(guard.end_projection((30,20),[.6,0,.8],5,tau,v.ModelToViewTransform.ArrayData))
        for test in ([edge(0,12,pi)],[edge(0,11)],[edge(1,12)],[edge(0,12)]*3):
            s.face_at=lambda i:NS(GetEdges=test)
            self.assertFalse(list(rim_planes.segments(data,s,0)))
        s.face_at=lambda i:NS(GetEdges=[edge(0,12)])
        data.G['L'][0][6]=3.
        self.assertFalse(list(rim_planes.segments(data,s,0)))

    def test_normal_of_edge_on_control_in_saved_projection(self):
        data,_,_,_=blank()
        ctrl=dict(view='L',name='g',kind=5,targets=[['edge',['circle',[0,0,0],
                  [0,0,1],12,tau]]],leaders=[[.1,.281,0,.12,.281,0]])
        pf=dict(views=dict(L=dict(transform=data.views['L']['mat'])),records=[ctrl])
        self.assertEqual(verify_frames(pf)['independent'],1)
        for a,b in ((.28,.281),(.3,.301),(.266,.266)):
            ctrl['leaders']=[[.1,a,0,.12,b,0]]
            with self.assertRaises(ValueError):verify_frames(pf)


class ParentRetention(TestCase):
    def test_snap_restores_only_original_driver(self):
        ref=object()
        class Ann:
            GetSpecificAnnotation=NS(GetDimension2=lambda i:NS(SystemValue=.012),GetOverride=False)
            IsDangling=False
            GetAttachedEntities3=(ref,)
            GetPosition=(.38,.29,0.)
            moves=0
            def SetPosition2(self,*p):
                self.moves+=1
                self.GetPosition=p
        a=Ann()
        state=guard.driver_position(a)
        self.assertFalse(guard.keep_driver(a,state))
        a.GetPosition=(.36,.29,0)
        self.assertTrue(guard.keep_driver(a,state))
        self.assertEqual(a.GetPosition,state[0])
        self.assertEqual(a.moves,1)
        a.GetAttachedEntities3=(object(),)
        with self.assertRaises(guard.AssociationError):guard.keep_driver(a,state)

    def test_upper_lower_limits_and_stack_heights(self):
        d=dict(kind='size',spec={'tol':2,'limits':[-.02,0.]},xy=(43,28),value=19,axis='v')
        c=dict(kind='gtol',frames=[['PERP','D.06 M','A'],['STRAIGHT','D.02 M',[]]])
        xy,_=next(axis_labels._pack((18.5,37.5),c,d))
        self.assertLess(xy[1],18.5)
        self.assertEqual(next(axis_labels._pack((0,56),c,d))[0],d['xy'])
        xy,_=next(axis_labels._pack((11,45),c,d))
        self.assertTrue(28<xy[1]<45)
        d.update(axis='h')
        self.assertEqual(next(axis_labels._pack((0,86),c,d))[0],d['xy'])

    def test_batch_refreshes_once_and_restores_the_display(self):
        from unittest.mock import patch
        from plane_controls import align_frames
        log=[]
        screen=NS(EnableGraphicsUpdate=False)
        doc=NS(ActiveView=screen,GraphicsRedraw2=lambda:log.append(screen.EnableGraphicsUpdate))
        batch=NS(b=NS(m=doc,call=lambda x:x(),move=object()))
        jobs=[(object(),object(),object(),[30.,35.]) for _ in range(5)]
        with patch('association_guard.perpendicular_frame',return_value=True) as setter:
            align_frames(batch,jobs)
            self.assertEqual(setter.call_count,5)
        self.assertEqual(log,[True])
        self.assertFalse(screen.EnableGraphicsUpdate)
        with patch('association_guard.perpendicular_frame',return_value=False):
            with self.assertRaises(guard.AssociationError):align_frames(batch,jobs)
        self.assertFalse(screen.EnableGraphicsUpdate)
        align_frames(batch,[])
        self.assertEqual(log,[True,True])

    def test_actual_frame_is_clear_of_own_witness(self):
        row=dict(lines=[[(3,1),(3,8)],[(3,1),(38,1)],[(38,1),(38,8)],[(3,8),(38,8)]])
        parent=dict(lines=[[(5,10),(5,8)]],dimension={'type':2})
        axis_labels.verify(row,parent)
        parent['lines'].append([(0,4),(16,4)])
        with self.assertRaises(guard.AssociationError):axis_labels.verify(row,parent)
