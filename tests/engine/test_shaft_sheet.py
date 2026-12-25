"""Paper space belongs to the projection, including its real extension lines."""
from unittest import TestCase
from types import SimpleNamespace
from math import pi

from association_guard import AssociationError
from plane_controls import receipt
from test_plane_controls import setup,plan
from shop_rules import face_key
from turning import AxialLength
from shaft_sheet import propose,ratio
from journal_controls import _clearance
from sheet_layout import overlap
from keyways import _lines


def two_lands():
    fs=[]
    for j,(r,a,b) in enumerate(((9.,0.,57.),(13.,57.,149.))):
        fs.append(dict(j=j,code=[4002,2*pi*r*(b-a),[a,-r,-r,b,r,r]],
                       rev=False,props=[0.,0.,0.,1.,0.,0.,r]))
    return SimpleNamespace(faces=fs,span=(149.,26.,26.)),dict(
        actions=[dict(kind='journal',face=face_key(f)) for f in fs])


class ShaftSheetTests(TestCase):
    def test_section_space_is_allocated_by_shape(self):
        scan,targets=two_lands()
        seats=[dict(axis=0,width_axis=2,center=[x,0.,0.]) for x in (21.,115.)]
        layout=propose(scan,targets,seats)
        self.assertEqual(ratio(layout['denominator']),(2.,1.))
        self.assertEqual(ratio(2.5),(1.,2.5))
        c=layout['centers']
        self.assertEqual(c['D'][0],c['F'][0])
        self.assertEqual(c['U'][0],c['F'][0])
        self.assertEqual(c['B'][0],layout['aux'][0][0])
        self.assertGreater(layout['aux'][0][0]-c['D'][0],2*scan.span[0]+85.)
        self.assertGreater(layout['aux'][0][1],620.)
        self.assertLess(c['B'][0]+scan.span[0],1177.)
        self.assertGreater(c['R'][0]-scan.span[-1],27.)
        self.assertIsNone(propose(scan,targets,[dict(seats[0],width_axis=1),seats[1]]))
        self.assertIsNone(propose(scan,targets,[dict(seats[0],center=[21.,1.,0.])]))
        targets['actions'][0]['xy']=[33.,55.]
        self.assertIsNone(propose(scan,targets,seats))

    def test_large_tolerances_do_not_enlarge_box_work(self):
        scan,targets=two_lands()
        scan.span=(120.,179.,121.)
        self.assertIsNone(propose(scan,targets,[]))
        scan.span=(475.,26.,26.)
        self.assertGreaterEqual(propose(scan,targets,[])['denominator'],2.)

    def test_true_station_witness_and_finish_foot(self):
        data=SimpleNamespace(views={'F':{'mat':[1,0,0,0,1,0,0,0,1,.1,.1,0,2,0,0,0]}})
        length=AxialLength(view='F',axis='h',xy=[142.,51.],edges=[
            dict(center=[0,0,0],diameter=16),dict(center=[42,0,0],diameter=24)])
        length.reserve(data)
        self.assertEqual(length.paper_lines,((100.,84.,100.,49.),(184.,76.,184.,49.),
                                             (100.,51.,184.,51.)))
        rail=dict(direction=0,normal=-1,station=76.)
        toe,text=_clearance(rail,{'kind':'finish'},[207.,76.],(176.,65.,210.7,75.68))
        self.assertTrue(overlap(text,(184.,49.,184.,76.)))
        self.assertFalse(overlap(toe,(184.,49.,184.,76.)))
        self.assertFalse(any(overlap(a,(190.,75.,190.,104.)) for a in (toe,text)))
        self.assertTrue(overlap(toe,(206.,75.,206.,104.)))

    def test_offset_from_closed_keyseat_keeps_its_witness(self):
        data=SimpleNamespace(views={'a':dict(scale=2.)},G={'a':{
            4:[4,'l',145.,12.,145.,17.],5:[5,'l',122.,10.,122.,16.]}})
        self.assertEqual(_lines(data,'a',[4,5],dict(axis='h',xy=[133.,34.])),
                         ((145.,17.,145.,36.),(122.,16.,122.,36.),(145.,34.,122.,34.)))

    def test_section_extension_leaves_the_exposed_corner(self):
        s,h,d,ac=setup()
        g=d.G['a'][17]
        g[3]=178.5
        g[8][1]=28.5
        d.G['a'][47]=[47,'l',258.,180.,280.,180.]
        d.G['a'][48]=[48,'l',249.,178.5,258.,178.5]
        mark,=plan(s,h,d,ac[2:3])
        self.assertEqual(mark['owner'],0)
        self.assertEqual(mark.witness[:2],(258.,180.))
        self.assertGreater(mark['pick'][1],180.)
        self.assertEqual(mark['pick'][0],258.)
        self.assertEqual(mark['view'],'a')
        self.assertTrue(receipt(mark,'section','p',g=g)['extension'])
        d.G['a'][47]=[47,'l',249.,180.,258.,180.]
        with self.assertRaises(AssociationError):plan(s,h,d,ac[2:3])

    def test_do_not_use_an_unproven_extension(self):
        s,h,d,ac=setup()
        g=d.G['a'][17]
        g[3]=178.5
        g[8][1]=28.5
        with self.assertRaises(AssociationError):plan(s,h,d,ac[2:3])
        d.G['a'][47]=[47,'l',258.,180.,280.,180.]
        d.G['a'][48]=[48,'l',251.,182.,267.,182.]
        with self.assertRaises(AssociationError):plan(s,h,d,ac[2:3])
