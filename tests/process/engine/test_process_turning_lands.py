"""Anonymous shoulders, bores and actual end contacts. Independent of CAD."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_rough_contour import trace
from process_turning_lands import land_review,working_lengths
from rough_profile_cases import solid,blind,stair,twin,sleeve,groove
from test_process_rough_limits import control


def sample(fn,*,axis=0,offset=(0,0,0)):
    data=trace(fn(axis=axis,offset=offset))
    limits={q['face']:q['start'][0] for q in data['profile'] if q['kind']==4001}
    a,b=min(limits,key=limits.get),max(limits,key=limits.get)
    rows=dict(axial=[],diameter=[],radius=[],chamfer=[],printed=[])
    groups={}
    for p in data['profile']:
        i=p['face']
        n='m'+str(i)
        kind=p['kind']
        if kind==4001 and i!=a:
            start=b if data['through'] and i!=b else a
            l,r=sorted((i,start),key=limits.get)
            rows['axial'].append(dict(name=n,faces=[l,r],printed_mm=str(limits[r]-limits[l]),
                    ends=[limits[l],limits[r]],reference=False))
        elif kind==4002:
            rows['diameter'].append(dict(name=n,face=i,printed_mm=str(2*p['start'][1])))
        elif kind==4005:
            groups.setdefault(str(round(abs(p['start'][0]-p['stop'][0]),6)),[]).append(i)
        elif kind==4003:
            value=str(abs(p['start'][0]-p['stop'][0]))
            rows['chamfer'].append(dict(face=i,name=n,leg_mm=value))
            rows['printed'].append(dict(name=n,kind='chamfer',printed_mm=value,reference=False))
    for r,members in groups.items():
        n='fillet'+r
        rows['radius'].append(dict(name=n,members=members,face=members[0]))
        rows['printed'].append(dict(name=n,kind='radius',printed_mm=r,
                                    quantity=len(members),reference=False))
    return data,rows


class WorkingLengths(TestCase):
    def test_direct_internal_depth_counts_both_corners(self):
        profile,controls=sample(sleeve)
        before=deepcopy(controls)
        v=working_lengths(profile,controls)
        self.assertEqual(controls,before)
        self.assertTrue(v['complete'])
        seg,=[r for r in v['cylinders'] if r['diameter_mm']==28]
        self.assertEqual(seg['span']['nominal_mm'],'8')
        self.assertEqual(seg['nominal_mm'],'4')
        self.assertEqual(seg['range_mm'],['3.4','4.6'])
        self.assertEqual((seg['start_cut'],seg['end_cut']),([5],[3]))
        # The value of the radius is subtracted again, this time radially,
        # from the shoulder width. The chamfer belongs to the mouth.
        face,=[r for r in v['planes'] if r['station_mm']==28]
        self.assertEqual((face['nominal_mm'],face['range_mm']),('2',['1.6','2.4']))
        mouth,=[r for r in v['planes'] if r['station_mm']==36]
        self.assertEqual(mouth['nominal_mm'],'4')
        self.assertIn('@C3',mouth['coefficients'])
        self.assertNotIn('@R5',mouth['coefficients'])

    def test_group_label_never_erases_a_second_corner(self):
        p,d=sample(groove)
        s=working_lengths(p,d)
        r,=[v for v in s['cylinders'] if v['diameter_mm']==28]
        self.assertEqual(r['span']['nominal_mm'],'9')
        self.assertEqual(r['nominal_mm'],'5')
        self.assertEqual(r['range_mm'],['4.2','5.8'])
        self.assertEqual(s['terms']['@R3']['name'],s['terms']['@R5']['name'])
        self.assertIn('@R3',r['coefficients'])
        self.assertIn('@R5',r['coefficients'])
        d['radius'][0]['members'].pop()
        with self.assertRaises(ValueError):working_lengths(p,d)

    def test_inner_outer_shoulders_may_cross_in_projection(self):
        def recess(**kw):
            return solid([(13,0),(13,11),(0,11),(0,18),(12.9,18),
                          (12.9,26),(24,26),(24,0)],**kw)
        p,d=sample(recess)
        v=working_lengths(p,d)
        self.assertTrue(v['complete'])
        self.assertEqual([i['nominal_mm'] for i in v['cylinders']],['13','12.9','11.1'])

    def test_short_flat_has_no_positive_length_at_one_limit(self):
        # Two separate dimensions from the same end, each with 0.2 deviation.
        for width,code in ((.4,'no_flat_length'),(.3,'transition_overlap')):
            p,d=sample(lambda **kw:solid([(0,0),(0,20),(14,20),(14,29),
                (14+width,29),(14+width,20),(45,20),(45,0)],**kw))
            s=working_lengths(p,d)
            self.assertFalse(s['complete'])
            chk,=s['checkpoints']
            self.assertEqual((chk['face'],chk['kind']),(3,code))

    def test_radial_overlap_detected_even_with_long_axial_straights(self):
        p,d=sample(lambda **kw:solid([(0,0),(0,18),(10,18),(12,20),
            (12,20.3),(26,20.3),(26,0)],{2:(10,20)},**kw))
        v=working_lengths(p,d)
        q,=v['checkpoints']
        self.assertEqual((q['face'],q['measure'],q['kind']),(3,'radial','transition_overlap'))
        self.assertEqual(q['range_mm'],['-0.2','0.8'])

    def test_optional_contact_lengths_and_limits(self):
        data=control()
        res=land_review(dict(assessment=data))
        self.assertTrue(res['complete'])
        self.assertFalse(res['guaranteed'])
        self.assertEqual(res['cylinders'][0]['range_mm'],['29.8','30.2'])
        item=dict(face=1,minimum_mm='29.8')
        self.assertTrue(land_review(dict(assessment=data,minimums=[item]))['complete'])
        item['minimum_mm']='29.801'
        result=land_review(dict(assessment=data,minimums=[item]))
        self.assertFalse(result['complete'])
        self.assertEqual(result['checkpoints'][0]['kind'],'insufficient_contact')
        self.assertEqual(result['cylinders'][0]['margin_mm'],'-0.001')
        item0=result['checkpoints'][0]
        self.assertEqual(item0['view'],'long')
        self.assertEqual(item0['contributors'][0]['text'],'30')
        self.assertEqual(item0['contributors'][0]['at_minimum_mm'],'29.8')
        self.assertIn('Φ24',item0['location'])
        self.assertIn('0.001 mm',item0['detail'])
        face=land_review(dict(assessment=data,minimums=[dict(face=2,minimum_mm='11.950000000000001')]))
        check,=face['checkpoints']
        self.assertEqual(check['contributors'][0]['text'],'Φ24')
        self.assertEqual(check['contributors'][0]['scale'],'0.5')
        self.assertIn('0.05 mm',check['detail'])
        self.assertFalse(land_review(dict(assessment=data,minimums=[item,item]))['complete'])
        self.assertFalse(land_review(dict(assessment=data,minimums=[dict(face=65,minimum_mm=5)]))['complete'])

    def test_general_corner_and_missing_dimension(self):
        p,d=sample(sleeve)
        d['chamfer'][0].update(source='general',name='note')
        d['printed']=[v for v in d['printed'] if v['kind']!='chamfer']
        s=working_lengths(p,d)
        self.assertTrue(s['complete'])
        self.assertEqual(s['terms']['@C3']['name'],'note')
        d['diameter'].pop()
        with self.assertRaises(ValueError):working_lengths(p,d)

    def test_shifted_rotated_profiles(self):
        for shape,axis in product((blind,twin,sleeve,stair,groove),range(3)):
            with self.subTest(axis=axis,shape=shape.__name__):
                p,d=sample(shape,axis=axis,offset=(-13,8.25,-21))
                v=working_lengths(p,d)
                self.assertTrue(v['complete'])
                self.assertEqual(len(v['cylinders']),len(p['segments']))
                self.assertEqual(len(v['planes']),len(d['axial'])+1)
