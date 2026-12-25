from types import SimpleNamespace as Obj
from unittest import TestCase
from association_guard import AssociationError, bind_new_datum
from axis_datum import verify, mirrored, restore
from test_plane_controls import setup, plan
from plane_controls import receipt


def entry():
    s,h,d,ac=setup()
    dim,mark=plan(s,h,d,[ac[0],dict(kind='datum',dimension='pilot',label='B')])
    return receipt(mark,'CUT','TAG','D'),dim


class Tags(TestCase):
    def test_only_fresh_and_empty(self):
        base=Obj(GetType=4,GetName='dia',GetSpecificAnnotation=Obj(GetOverride=False),IsDangling=False)
        tag=Obj(GetType=2,GetName='b',GetAttachedEntityCount3=0,GetAttachedEntities3=[],IsDangling=False)
        view=Obj(GetAnnotations=[tag,base])
        def attach(a,b):
            self.assertIs(b,base.GetSpecificAnnotation)
            a.GetAttachedEntities3=[b]
            a.GetAttachedEntityCount3=1
            return True
        with self.assertRaises(AssociationError):bind_new_datum(Obj(GetAnnotations=[base]),base,tag,attach=attach)
        self.assertTrue(bind_new_datum(view,base,tag,attach=attach))
        self.assertFalse(bind_new_datum(view,base,tag,attach=attach))
        tag.GetAttachedEntities3=[object()]
        with self.assertRaises(AssociationError):bind_new_datum(view,base,tag,attach=attach)
        tag.GetAttachedEntities3=[]
        with self.assertRaises(AssociationError):bind_new_datum(view,base,tag,attach=attach)

    def test_preserve_witness_and_original_side(self):
        link,dim=entry()
        ref=link['datum_location']
        x,y=ref['xy']
        self.assertEqual((ref['end'],ref['span']),(154.,[146.,154.]))
        self.assertLess(dim['xy'][1],146.)
        flip=[x,2*ref['end']-y]
        self.assertTrue(mirrored(flip,ref))
        for p in ([x+1.,flip[1]],[x,y],[x,y-5.]):self.assertFalse(mirrored(p,ref))
        parent={'dimension':dict(type=2,axis='v')}
        record=dict(position=[x,y],lines=[[[x,155.524],[x,y]]])
        verify(record,parent,ref)
        for bad in (dict(record,position=flip),dict(record,lines=[[[x,152.476],[x,y]]]),
                    dict(record,lines=[]),dict(record,lines=[[[x+1.,155.524],[x,y]]])):
            with self.assertRaises(AssociationError):verify(bad,parent,ref)
        q=Obj(GetType=4,GetName='D',GetPosition=[v/1000 for v in dim['xy']],
              IsDangling=False,GetSpecificAnnotation=Obj(GetOverride=False))
        a=Obj(GetType=2,GetName='TAG',GetPosition=[v/1000 for v in flip],
              GetAttachedEntities3=[q],GetAttachedEntityCount3=1,IsDangling=False)
        a.SetPosition2=lambda *p:setattr(a,'GetPosition',p)
        calls=[]
        views=dict(cut=Obj(GetName2='CUT',GetAnnotations=[a,q]))
        def run():return restore(Obj(GraphicsRedraw2='redraw'),views,[link],calls.append)
        self.assertEqual((run(),run(),calls),(1,0,['redraw']))
        a.GetPosition=[v/1000 for v in flip]
        a.GetAttachedEntities3=[]
        with self.assertRaises(AssociationError):run()

    def test_section_and_end_projection_use_actual_end(self):
        from axis_datum import plan as place
        from bore_actions import Measurement
        from test_plane_controls import CANVAS
        s,h,d,ac=setup()
        parent=Measurement(kind='size',id='cut',axis='v',view='a',value=8.,ids=[0,1],
                           proof={'role':'section_diameter'},xy=[241.,150.])
        request=dict(kind='datum',dimension='cut',label='A')
        def side():
            return place(d,parent,request,CANVAS,[]).location
        a=side()
        self.assertEqual((a['side'],a['end']),(-1,146.))
        parent['ids']=[1,0]
        self.assertEqual(side()['end'],154.)
        row=dict(position=a['xy'],lines=[[[241.,144.476],a['xy']]])
        verify(row,{'dimension':dict(type=2,axis='v')},a)
        # Same label, same parent, same position, yet the leader goes across the diameter.
        row['lines'][0][0][1]=152.476
        with self.assertRaises(AssociationError):verify(row,{'dimension':dict(type=2,axis='v')},a)
        parent['spec']={'reference':True}
        with self.assertRaises(AssociationError):side()
        parent['spec']={}
        parent['native_group']={'members':[1,2]}
        with self.assertRaises(AssociationError):side()

    def test_radial_stem_and_drawing_limits(self):
        ref=dict(axis='d',center=[30.,40.],radius=12.,xy=[57.,76.])
        record=dict(position=ref['xy'],lines=[[[38.1,50.8],ref['xy']]])
        args=dict(dimension=dict(type=6))
        verify(record,args,ref)
        for p in ([40.,51.],[33.,44.],[30.,40.]):
            with self.assertRaises(AssociationError):
                verify(dict(record,lines=[[p,ref['xy']]]),args,ref)
        with self.assertRaises(AssociationError):
            verify(dict(position=[207.,276.],lines=[[[38.1,50.8],[207.,276.]]]),args,ref)
