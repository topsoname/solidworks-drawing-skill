"""A broken-out section may save a separate projection. Its cut has to be real."""
import unittest
from types import SimpleNamespace
from test_shaft_ports import stock,one
from association_guard import AssociationError
from bore_actions import match_profiles
from shaft_breakout import plan,verify


def camera(axis=1,scale=1):
    # screen right along shaft Z, up along Y, sight toward -X
    return [0,0,-axis,0,1,0,axis,0,0,.32,.42,0.,scale,0,0,0]


class NativeBreak(unittest.TestCase):
    def test_requires_a_confirmed_diametral_port(self):
        act=dict(kind='solid_bore',face=1,mode='plain',local_section=True)
        for value in (False,1,None,'auto'):
            with self.assertRaises(AssociationError):
                list(match_profiles([one(20)],[dict(act,local_section=value)],int))
        for item in (one(20,offset=.15),one(20,cap=-8)):
            with self.assertRaises(AssociationError):list(match_profiles([item],[act],int))
        (_,h,_),=match_profiles([one(20)],[act],int)
        self.assertTrue(h['local_section'])
        self.assertIsNone(h['local_view'])

    def test_caps_outside_stock_and_depth_from_frontmost_face(self):
        faces=stock(23.)[0]
        faces[2]=dict(code=[4001,3.,[-31,-10,101,35,12,107]])
        rec,=plan([one(23.)],faces,dict(B=camera(-1),F=camera()))
        self.assertEqual(rec['view'],'F')
        self.assertAlmostEqual(rec['depth'],31.)
        self.assertEqual(rec['walls'],[18.,28.])
        self.assertEqual(rec['cut_extent'],[-25.,25.])
        self.assertEqual(rec['path'][0][0],rec['path'][-1][-1])
        for q in rec['path']:
            if len(q)==2:self.assertGreater(abs(q[0][1]),25)
        other,=plan([dict(one(23.),local_view='B')],faces,dict(B=camera(-1),F=camera()))
        self.assertAlmostEqual(other['depth'],35.)
        self.assertLess(other['path'][0][0][0],-28.)
        with self.assertRaises(AssociationError):
            plan([one(23.)],faces,dict(F=camera(1,.05)))
        faces[3]=dict(code=[4001,5,[-6.,3.,25.,1.,8.,36.]])
        with self.assertRaises(AssociationError):plan([one(23.)],faces,dict(F=camera()))

    def test_new_cut_faces_must_prove_both_walls(self):
        rec,=plan([one(40.)],stock(40.)[0],dict(F=camera()))
        m=rec['margin']
        class Face:
            GetSurface=SimpleNamespace(IsPlane=True)
            GetArea=rec['area']*1.e-6
            def __init__(self,z,Z):
                self.GetBox=[0,-.025,z/1000.,0,.025,Z/1000.]
        left=SimpleNamespace(Face=Face(35-m*1.1,35))
        right=SimpleNamespace(Face=Face(45,45+m*1.1))
        feat=SimpleNamespace(GetDefinition=SimpleNamespace(Depth=.025))
        view=SimpleNamespace(GetBreakOutSectionCount=1,GetBreakOutSections=[feat],
            ModelToViewTransform=SimpleNamespace(ArrayData=camera()))
        def check(*rows):
            view.GetFaceHatches=rows
            verify({'F':view},[rec],lambda x:x)
        check(right,left)
        for wrong in [(left,),(right,right),(left,right,right)]:
            with self.assertRaises(AssociationError):check(*wrong)
        feat.GetDefinition.Depth=.0245
        with self.assertRaises(AssociationError):check(left,right)
        feat.GetDefinition.Depth=.025
        right.Face.GetArea*=.93
        with self.assertRaises(AssociationError):check(left,right)
