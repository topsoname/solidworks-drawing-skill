"""Exercise the full-section readback without requiring a local CAD licence."""
from types import SimpleNamespace as NS
import unittest

from association_guard import AssociationError
from bore_reveal import validate,verify,reserve
from offset_sections import verify_native


F=[1.,0.,0.,0.,1.,0.,0.,0.,1.,0.,0.,0.,1.]
U=[1.,0.,0.,0.,0.,1.,0.,-1.,0.,0.,0.,0.,1.]
cams={'F':F,'U':U}
bounds=[(0.,85.),(0.,7.),(0.,60.)]

def request(x=40.,z=12.,j=1):
    return dict(ids=[j],axis=1,center=[x,0.,z],r=6.,lo=0.,hi=7.,parent='U',child='F')

def make(*requests):
    ff=[]
    for q in requests:
        x,_,z=q['center']
        ff.append(dict(j=q['ids'][0],code=[4002,264.,[x-6,0.,z-6,x+6,7.,z+6]]))
    scan=NS(faces=ff,face_at=lambda j:NS(GetClosestPointOn=lambda *p:p))
    routes=[]
    reserve(routes,['spare'],requests,bounds,cams,scan)
    return routes

def mock():
    route,=make(request())
    route.update(k='a',local=route['line'])
    face=NS(GetBox=[.0,.0,.012,.034,.007,.012],GetArea=.000238)
    hatch=NS(Face=face,Pattern='metal',SolidFill=False,Angle=.78,Scale2=1.)
    child=NS(GetName2='A-A',ModelToViewTransform=NS(ArrayData=list(F)),
             GetVisibleComponents=['part'],GetVisibleEntities2=lambda *args:[1],
             GetFaceHatchCount=1,GetFaceHatches=[hatch])
    line=NS(GetSectionView=child,GetPartialSection=False,IsAligned=False,
            GetLineInfo=[.097,-.012,0.,.0922375,-.012,0.,-.012,-.012,0.,-.0072375,-.012,0.])
    return dict(U=NS(GetSectionLines=[line]),a=child),route,line,hatch

class Reveal(unittest.TestCase):
    def test_group_by_actual_plane(self):
        routes=make(request(),request(58.,12.,2),request(20.,31.,3))
        self.assertEqual([t['through'] for t in routes],[12.,31.])
        self.assertEqual(routes[0]['line'],[[97.,-12.],[-12.,-12.]])
        self.assertEqual(routes[1]['slot'],'spare')
        with self.assertRaises(AssociationError):
            make(request(),request(32.,42.,2),request(70.,24.,3))
        with self.assertRaises(AssociationError):
            make(dict(request(),axis=0))

    def test_mouth_needs_one_plain_bore_normal_to_child(self):
        t=dict(view='U',section_view='F')
        validate(t,[{'kind':'through'}])
        for q in ([{'kind':'blind'}],[{'kind':'through'}]*2,
                  [{'kind':'through','section_diameter':True}]):
            with self.assertRaises(AssociationError):validate(t,q)
        with self.assertRaises(AssociationError):
            validate(dict(t,section_view='D'),[dict(kind='through')])

    def test_straight_gb_end_strokes(self):
        views,r,line,_=mock()
        read=lambda:verify_native(views['U'],views['a'],r['local'],lambda v:v)
        read()
        src=line.GetLineInfo
        line.GetLineInfo=src[:3]+src[6:9]
        read()
        for ix,val in ((0,.07),(4,-.015),(9,-.016),(3,.098),(6,.097),(11,.001)):
            line.GetLineInfo=list(src)
            line.GetLineInfo[ix]=val
            with self.assertRaises(AssociationError):read()

    def test_hatches_and_section_direction(self):
        v,r,_,_=mock()
        proof=verify(v,r,lambda x:x)
        self.assertEqual(proof[0][:7],[0.,0.,12.,34.,7.,12.,238.])
        for bad in ('axis','face','solid','missing','plane','partial','edges','count','flat'):
            v,r,line,hatch=mock()
            if bad=='axis':v['a'].ModelToViewTransform.ArrayData[8]=-1.
            if bad=='face':hatch.Face=None
            if bad=='solid':hatch.SolidFill=True
            if bad=='missing':v['a'].GetFaceHatches=[None]
            if bad=='plane':hatch.Face.GetBox[5]+=.001
            if bad=='partial':line.GetPartialSection=True
            if bad=='edges':v['a'].GetVisibleEntities2=lambda *args:[]
            if bad=='count':v['a'].GetFaceHatchCount=0
            if bad=='flat':hatch.Pattern=''
            with self.assertRaises(AssociationError,msg=bad):verify(v,r,lambda x:x)
