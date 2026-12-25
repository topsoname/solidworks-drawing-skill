"""Signed auxiliary projections must survive an unrelated sheet placement."""
from types import SimpleNamespace as Box
import unittest

from association_guard import AssociationError
from turret_auxiliary import demands, validate, projected, verify, discard_new

P=[1,0,0,0,1,0,0,0,1,.34,.65,0,.5]
N=(.6,.8,0)
M=(-.6,-.8,0)
K=[0,.8,.6,0,-.6,.8,1,0,0,.18,.74,0,.25]
J=[0,-.8,-.6,0,.6,-.8,1,0,0,.95,.21,0,.25]
A=[.4,.5,0,.37,.46,0]
B=A[3:]+A[:3]


class AuxiliaryView(unittest.TestCase):
    def test_only_real_mouth_demands_a_view(self):
        for mode in ('tip','flat','bottom'):
            h=dict(entry=dict(mode='open',normal=N),other=dict(mode=mode,normal=M))
            self.assertEqual(demands(M,dict(solid_profiles=[h])),[N])
        h['other']['mode']='open'
        self.assertEqual(demands(M,dict(solid_profiles=[h])),[M,N])
        self.assertEqual(demands(N,dict(holes=[dict(normal=M)])),[M])
        self.assertEqual(demands(M,{}),[M,N])

    def test_sign_roll_plane_and_projection_arrow(self):
        validate(P,K,N,A)
        validate(P,J,M,B)
        validate(P,K[:9]+[.79,.15,0,1],N,A)
        roll=[x*(-1 if i%3!=2 else 1) for i,x in enumerate(K[:9])]+K[9:]
        for m,d,a in [(K,M,A),(K,N,B),(K,N,[]),(J,N,A),(J,M,A),(roll,N,A),
                      (K,N,[1]*6),(K[:-1]+[0],N,A),(K,N,[float('nan')]*6)]:
            with self.assertRaises(AssociationError):
                validate(P,m,d,a)
        with self.assertRaises(AssociationError):
            projected(P,(.6,0.,.8))

    def test_native_arrow_must_target_the_same_view_and_label(self):
        p=Box(GetName2='Front',ModelToViewTransform=Box(ArrayData=P))
        v=Box(GetName2='Side',ModelToViewTransform=Box(ArrayData=K),GetBaseView=p)
        arrow=Box(GetView=p,GetProjectedView=v,GetLabel='K',GetCoordinates=A)
        v.GetProjectionArrow=arrow
        def read():
            verify({'F':p,'K':v},{'K':N},lambda x:x)
        read()
        for attr,value in (('GetLabel','J'),('GetView',v),('GetProjectedView',p),
                           ('GetCoordinates',B)):
            old=getattr(arrow,attr)
            setattr(arrow,attr,value)
            with self.assertRaises(AssociationError):
                read()
            setattr(arrow,attr,old)
        v.GetBaseView=v
        with self.assertRaises(AssociationError):
            read()
        with self.assertRaises(AssociationError):
            discard_new(Box(GetPathName='existing'),v,p,{})
