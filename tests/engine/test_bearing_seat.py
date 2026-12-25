"""Load frame, tabulated size breaks, contact identity and annotation intent."""
import json
import unittest
from copy import deepcopy

from dimension_evidence import check
from assembly_review import capture_assembly,analyze_assembly
from test_review_adapters import assembly_case
from test_axial_contact import journals
from bearing_seat import _properties
from review_plan import review


def general(**kw):
    q=dict(scope='general',grade='normal',family='deep_groove',internal_clearance='N',
           moving_ring='inner',load_frame='stationary',Pr=12,Cr=100,
           axial='easy',structure='solid',process='ground')
    q.update(kw)
    return q


def seat(**kw):
    return check(dict(id='seat',kind='bearing_seat',**general(**dict(dict(nominal=30,seat='housing'),**kw))))


def assembly():
    doc,_,path=assembly_case()
    model=json.loads(json.dumps(capture_assembly(doc,path)))
    part=next(iter(model['interfaces']['parts'].values()))
    part['props']['名称']='球轴承'
    return model,model['interfaces']['leaves'][0]['name']


def codes(r):
    return [q['code'] for q in r['candidates']]


class Bearings(unittest.TestCase):
    def test_not_just_the_diameter(self):
        fixed=seat(shown=dict(fit='H7'))
        rotating=seat(moving_ring='outer',axial='fixed',shown=dict(fit='M7'))
        self.assertFalse(fixed['issues']+rotating['issues'])
        self.assertEqual(codes(fixed),['H7','G7'])
        self.assertEqual(codes(rotating),['M7'])
        self.assertEqual(fixed['comparison']['clearance'],[0,.030])
        self.assertEqual(rotating['comparison']['clearance'],[-.021,.009])
        self.assertEqual(rotating['comparison']['relation'],'过渡')
        self.assertEqual(fixed['ring_limits_mm'],[-.009,0])
        self.assertTrue(fixed['candidate_only'])
        self.assertEqual(codes(seat(structure='split')),['H7'])
        self.assertEqual(codes(seat(moving_ring='outer',load_frame='outer')),['H7','G7'])
        self.assertEqual(codes(seat(load_frame='inner',axial='fixed')),['M7'])
        self.assertEqual(codes(seat(moving_ring='outer',axial='easy')),[])
        self.assertIn('fit_outside_row',seat(shown=dict(fit='M7'))['issues'])

    def test_limits_from_mean_diameters(self):
        q=seat(seat='shaft',axial='fixed')
        self.assertEqual(codes(q),['k5'])
        self.assertEqual(q['ring_limits_mm'],[-.010,0])
        self.assertEqual(q['candidates'][0]['clearance'],[-.021,-.002])
        self.assertEqual(q['cylindricity_mm'],.004)
        self.assertEqual(q['shoulder_axial_runout_mm'],.010)
        self.assertEqual(q['runout_reference'],'journal_axis')
        self.assertEqual(codes(seat(seat='shaft',moving_ring='outer')),['f6','g6'])
        self.assertEqual(codes(seat(seat='shaft',load_frame='inner',axial='fixed')),['h6','j6'])
        self.assertEqual(codes(seat(seat='shaft',family='angular_contact',axial='fixed')),['k5','k6'])
        self.assertEqual(codes(seat(seat='shaft',family='spherical_roller',nominal=500,axial='fixed')),['r6'])
        r=seat(seat='shaft',Pr=12.001,axial='fixed')
        self.assertIn('check_increased_internal_clearance',r['issues'])
        self.assertEqual(codes(r),[])

    def test_limit_versus_informative_table(self):
        for n,q in [(30,.0105),(50,.0125),(120,.0175),(400,.0285),(500,.0315)]:
            r=seat(nominal=n,axial='possible',load_class='impact',shown={'fit':'JS7'})
            got=r['comparison']
            self.assertEqual(got['limits_mm'],[-q,q])
            self.assertEqual(got['limit_source'],'GB/T 1800.2-2020')
            self.assertAlmostEqual(got['informative_annex_limits_mm'][1],q-.0005)
        self.assertNotIn('informative_annex_limits_mm',seat(nominal=80,shown={'fit':'JS7'})['comparison'])
        q=seat(family='tapered_roller',nominal=50,grade='6X',shown={'fit':'JS6'})
        self.assertEqual(q['ring_limits_mm'],[-.014,0])
        self.assertEqual(q['comparison']['limits_mm'],[-.008,.008])
        self.assertEqual(q['comparison']['informative_annex_limits_mm'],[-.0085,.0085])

    def test_boundary_and_process(self):
        for p,k in [(6,'light'),(6.001,'normal'),(12,'normal'),(12.001,'heavy')]:
            self.assertEqual(seat(Pr=p)['load_class'],k)
        q=seat(grade='6',nominal=150)
        self.assertEqual(q['ring_limits_mm'],[-.015,0])
        self.assertEqual(seat(grade='6',nominal=150.01)['ring_limits_mm'],[-.018,0])
        self.assertEqual(seat()['cylindricity_mm'],.006)
        self.assertEqual(seat()['shoulder_axial_runout_mm'],.015)
        self.assertEqual(seat(nominal=30.001)['shoulder_axial_runout_mm'],.020)
        self.assertEqual(seat(process='turned')['candidates'][0]['seat_ra_um'],3.2)
        self.assertEqual(seat(process='turned')['candidates'][0]['end_ra_um'],6.3)
        self.assertEqual(seat(nominal=80,seat='shaft',axial='fixed')['candidates'][0]['seat_ra_um'],.4)
        self.assertEqual(seat(nominal=80.1,seat='shaft',axial='fixed')['candidates'][0]['seat_ra_um'],.8)
        self.assertEqual(codes(seat(family='cylindrical_roller',moving_ring='outer',axial='fixed')),['N7'])
        self.assertEqual(codes(seat(family='cylindrical_roller',moving_ring='outer',axial='fixed',Pr=6)),['K7'])
        for n in [2,3,10,18,30,50,80,100,120,140,150,160,180,200,250,315,400,500]:
            for side in ('shaft','housing'):
                for grade in ('normal','6'):
                    row=_properties(n,side,grade,'deep_groove')
                    self.assertLess(row['ring_limits_mm'][0],0)
                    self.assertEqual(row['ring_limits_mm'][1],0)
                    self.assertLess(row['cylindricity_mm'],row['shoulder_axial_runout_mm'])

    def test_no_guess_for_unknowns_or_conflicts(self):
        a=dict(id='x',kind='bearing_seat',seat='housing',nominal=48)
        self.assertEqual(check(a)['issues'],['check_standard_scope'])
        self.assertEqual(seat(scope='special')['issues'],['special_application'])
        self.assertNotIn('cylindricity_mm',seat(scope='special'))
        self.assertEqual(seat(grade='6X')['issues'],['check_tapered_grade'])
        self.assertFalse(seat(internal_clearance='other')['candidates'])
        self.assertIn('wrong_member_case',seat(shown=dict(fit='h7'))['issues'])
        self.assertIn('load_class_conflict',seat(load_class='light')['issues'])
        self.assertIn('relative_load_conflict',seat(relative_load='rotating')['issues'])
        self.assertIn('confirm_relative_load',check(dict(a,scope='general'))['issues'])
        self.assertEqual(codes(seat(load_frame='indeterminate',axial='fixed')),['K7'])
        self.assertFalse(codes(seat(axial='fixed',structure='split',load_frame='indeterminate')))
        shown=dict(shoulder_axial_runout_mm=.015,runout_reference='other',seat_ra_um=3.2,
                   end_ra_um=1.6,cylindricity_mm=.006,fit='H7')
        self.assertEqual(set(seat(shown=shown)['issues']),
                         {'verify_runout_axis','check:seat_ra_um','check:end_ra_um'})
        for d in [dict(unknown=4),dict(grade=0),dict(nominal=0),dict(nominal=501),
                  dict(Pr=-1),dict(Pr=True),dict(Cr=0),dict(shown=dict(fit='invalid'))]:
            with self.assertRaises(ValueError):seat(**d)


class FromAssembly(unittest.TestCase):
    def test_same_pair_in_both_directions(self):
        data,name=assembly()
        saved=deepcopy(data)
        auto=analyze_assembly(data)
        self.assertIsNone(next(q for q in auto['groups'] if q['role']=='bearing')['roughness']['option_um'])
        self.assertIn('check_standard_scope',auto['bearing_checks'][0]['issues'])
        result=review(dict(bearing_conditions={name:general(shown={'fit':'H7'})}),assembly_evidence=data)
        self.assertFalse(result['manufacturing_approved'])
        bore,=result['evidence']
        self.assertFalse(bore['issues'])
        self.assertEqual(bore['face'],1)
        self.assertEqual(bore['span'],[0,8])
        self.assertEqual(bore['shoulder_candidates'],[0])
        self.assertEqual(bore['nominal'],6.25)
        self.assertEqual(bore['assessment']['ring'],'outer')
        self.assertEqual(data,saved)
        rec=journals()
        name=rec['interfaces']['leaves'][0]['name']
        out=review(dict(bearing_conditions={name:general(axial='fixed')}),assembly_evidence=rec)
        self.assertEqual(out['evidence'][0]['assessment']['ring'],'inner')
        self.assertIn('ai_review',out)

    def test_do_not_swap_instances_or_reuse_incomplete_geometry(self):
        data,name=assembly()
        rule=dict(bearing_conditions={name:general()})
        with self.assertRaises(ValueError):review(rule)
        with self.assertRaises(ValueError):review(dict(bearing_conditions={name:dict(nominal=85)}),assembly_evidence=data)
        r=review(dict(bearing_conditions={'wrong':general()}),assembly_evidence=data)
        self.assertTrue(any('missing_ring_contact' in q['issues'] for q in r['evidence']))
        for mode,code in [('area','confirm_complete_seat'),('origin','confirm_ring_mate'),
                          ('mate','confirm_ring_mate'),('shoulder','check_shoulder_contact')]:
            model=deepcopy(data)
            peer=next(iter(model['interfaces']['parts'].values()))
            if mode=='area':peer['faces'][1]['area']*=.5
            if mode=='origin':model['mates']['mates'][1]['entities'][1]['ref'][0]+=.2
            if mode=='mate':model['mates']['mates'].pop(1)
            if mode=='shoulder':model['mates']['mates'].pop(0)
            q,=review(rule,assembly_evidence=model)['evidence']
            self.assertIn(code,q['issues'])
            if mode!='shoulder':self.assertNotIn('assessment',q)

    def test_carrier_is_not_a_ring(self):
        data,_=assembly()
        for name in ('轴承座','轴承隔圈','轴承挡圈','轴承压盖'):
            next(iter(data['interfaces']['parts'].values()))['props']['名称']=name
            self.assertNotIn('bearing_checks',analyze_assembly(data))
