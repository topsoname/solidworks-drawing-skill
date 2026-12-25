"""A median plane is a derived width feature, even in the presence of nearby cylindrical sizes."""
from unittest import TestCase
from copy import deepcopy
from test_keyways import piece, section, _requests
from test_slot_sizes import fixture, chain, records, pair
from shop_rules import face_key
from association_guard import AssociationError
from shop_actions import prepare, preflight
from geometric_frames import normalize, expected, review_items
from plane_controls import receipt, verify
from turret_compact import verify_frames


def control(key='slot_width'):
    return dict(kind='gtol',feature='median',dimension=key,frames=[['SYMMETRY','0.02',['A']]])


def hub():
    scan,key=piece(True)
    data=section(_requests([key],scan)[0])
    data.views['F']['outline']=[170.,114.,190.,137.]
    return data,scan,key


class MedianTests(TestCase):
    def test_two_real_flanks_not_bottom_or_diameter(self):
        data,scan,key=hub()
        jobs=prepare(data,scan,[key,control()],limits=(2.,2.,380.,286.))
        preflight(data,scan,jobs)
        size,span,mark=jobs
        self.assertEqual((size['ids'],size['value']),([4,5],6.))
        self.assertEqual((mark['view'],mark['xy']),('F',size['xy']))
        self.assertLess(size['xy'][0],177.)
        q=expected(normalize(mark['frames'],'median'))[0]
        self.assertFalse(any(q['diameter']))
        self.assertEqual(q['datums'],['A','',''])
        for bad in [control('slot_span'),dict(control(),view='side'),dict(control(),feature='axis')]:
            with self.assertRaises(AssociationError):
                preflight(data,scan,prepare(data,scan,[key,bad],limits=(2.,2.,380.,286.)))
        with self.assertRaises(AssociationError):
            prepare(data,scan,[dict(size),control()])
        size['proof']['geometry'][1]=size['proof']['geometry'][0]
        with self.assertRaises(AssociationError):preflight(data,scan,jobs)

    def test_no_diameter_band_single_wall_or_unconfirmed_material_modifier(self):
        for feature in ['edge','axis','face','plane']:
            with self.assertRaises(AssociationError):normalize(control()['frames'],feature)
        for row in [('SYMMETRY','0.05',[]),('SYMMETRY','0.05',['A','B']),
                    ('SYMMETRY','0.05 M','A'),('SYMMETRY','0.05/50','A'),
                    ('SYMMETRY','D0.04','A'),('FLAT','0.01',[]),('PERP','D0.05 M','A')]:
            with self.assertRaises(AssociationError):normalize(row,'median')
        bad=control()
        bad.pop('dimension')
        self.assertEqual(len(list(review_items([control(),bad]))),1)

    def test_obround_single_and_native_receipt(self):
        d,s,ff=fixture()
        a=chain(ff,'width',id='w')
        items=prepare(d,s,[a,control('w')])
        preflight(d,s,items)
        size,mark=items
        sr=records(d,ff,size)
        sr.update(name='N',view='F')
        link=receipt(mark,'F','S',dimension='N')
        frame=dict(view='F',name='S',kind=5,frames=link['frames'],targets=[['dimension','N']])
        proof=dict(records=[sr,frame])
        widths=[dict(size['proof'],binding=['F','N'])]
        verify({('F','N'):sr,('F','S'):frame},[link])
        self.assertEqual(verify_frames(proof,sizes=widths)['on_dimension'],1)
        for altered in [[],[dict(widths[0],binding=['T','N'])],[dict(widths[0],measure='overall')],
                        [dict(widths[0],count=2)],[dict(widths[0],value=size['value']+1.)]]:
            with self.assertRaises(ValueError):verify_frames(proof,sizes=altered)
        false=deepcopy(proof)
        false['records'][1]['targets']=sr['targets'][:1]
        with self.assertRaises(ValueError):verify_frames(false,sizes=widths)
        with self.assertRaises(AssociationError):
            prepare(d,s,[chain(ff,'overall',id='w'),control('w')])
        d,s,ff=pair()
        group=chain(ff,'width',id='w',same_operation=[[face_key(ff[i]) for i in (107,105)]])
        with self.assertRaises(AssociationError):
            prepare(d,s,[group,control('w')])
