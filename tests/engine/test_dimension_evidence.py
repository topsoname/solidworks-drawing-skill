import json
from math import sin, pi
import unittest

import review_plan
from dimension_evidence import check, review


def result(kind,**fields):
    return check(dict(id='edge',kind=kind,**fields))


class DimensionEvidence(unittest.TestCase):
    def test_nominal_never_adjusted_by_popularity(self):
        raw=dict(size=28,other=28,third=27.99999)
        r=result('nominal',sources=raw,compare=28)
        self.assertEqual(r['issues'],['source_conflict'])
        self.assertNotIn('expected',r)
        self.assertFalse(result('nominal',sources=dict(a=13,b=13.),compare=13)['issues'])
        mismatch=result('nominal',sources=dict(part=23),compare=25)
        self.assertEqual(mismatch['issues'],['reference_conflict'])
        self.assertEqual(mismatch['delta_mm'],2)
        with self.assertRaises(ValueError):
            result('nominal',sources=dict(part=13.04),compare=13,display_step=1)

    def test_arc_geometry_and_rounding(self):
        self.assertAlmostEqual(result('arc',chord=8,height=2)['expected'],5)
        self.assertAlmostEqual(result('arc',radius=5,height=8)['expected'],8)
        r=result('arc',radius=5,chord=8,compare=2)
        self.assertEqual(r['issues'],['arc_branch_unknown'])
        self.assertAlmostEqual(r['alternatives']['major'],8)
        self.assertAlmostEqual(result('arc',radius=5,chord=8,branch='major')['expected'],8)
        self.assertEqual(result('arc',radius=5,chord=10)['expected'],5)
        self.assertFalse(result('arc',chord=8,radius=5,branch='minor',compare=2)['issues'])
        self.assertEqual(result('arc',radius=5,chord=11)['issues'],['chord_exceeds_diameter'])
        self.assertEqual(result('arc',radius=5,height=11)['issues'],['invalid_arc_height'])
        self.assertEqual(result('arc',radius=5,height=6,branch='minor')['issues'],['arc_branch_conflict'])
        args=dict(radius=13,height=3,compare=16.6)
        self.assertTrue(result('arc',**args)['issues'])
        self.assertTrue(result('arc',**args,display_step=.1)['rounded_display'])
        self.assertAlmostEqual(result('arc',chord=.2,radius=1e6,branch='minor')['expected'],5e-9,places=18)
        self.assertEqual(result('arc',chord=1,height=.5,compare=1,display_step=1)['issues'],['rounding_tie'])

    def test_pitch_convention(self):
        self.assertEqual(result('pitch',count=4,chord=17)['issues'],['unverified_spacing'])
        self.assertIn('unverified_two_hole_axis',result('pitch',count=2,chord=17,uniform=True)['issues'])
        self.assertEqual(result('pitch',count=2,chord=17,verified_axis=True,uniform=True)['expected'],17)
        for n in (3,4,5,6,9,11,15,27,53):
            for step in range(1,n):
                ch=47*sin(pi*step/n)
                r=result('pitch',count=n,steps=step,diameter=47,uniform=True)
                self.assertAlmostEqual(r['expected'],ch)
                rr=result('pitch',count=n,steps=step,chord=ch,uniform=True)
                self.assertAlmostEqual(rr['expected'],47)
        self.assertFalse(result('pitch',count=6,chord=30,uniform=True,compare=60)['issues'])

    def test_directed_stations(self):
        rows=[dict(key='ac',axis='x',start='a',end='c',value=15,reference=True),
              dict(key='ab',axis='x',start='a',end='b',value=38,limits=[-.1,.2]),
              dict(key='bc',axis='x',start='b',end='c',value=23,sign=-1,limits=[0,.15])]
        r=result('chain',links=rows)
        self.assertFalse(r['issues'])
        self.assertEqual(r['results'][0]['path_mm'],[14.75,15.2])
        rows[0]['value']=16
        self.assertEqual(result('chain',links=rows)['issues'],['conflict'])
        rows[1]['axis']='z'
        self.assertEqual(result('chain',links=rows)['issues'],['unconnected_reference'])

    def test_only_raise_exceptions(self):
        d=dict(evidence_checks=[dict(id='p',kind='nominal',sources={'step':28},compare=20),
                                dict(id='s',kind='arc',radius=32,chord=14),
                                dict(id='r',kind='pitch',diameter=13,count=4,uniform=True)])
        rep=review_plan.review(d)
        self.assertFalse(rep['manufacturing_approved'])
        self.assertEqual(rep['ai_review']['by_route'],{'evidence':2})
        self.assertEqual({t['evidence']['id'] for t in rep['ai_review']['tasks']},{'p','s'})
        json.dumps(rep,allow_nan=False)
        d['evidence_checks']=d['evidence_checks'][-1:]
        self.assertNotIn('ai_review',review_plan.review(d))
        d=review_plan.example()
        self.assertEqual(review_plan.review(dict(dimensions=d['dimensions']))['placement'],
                         review_plan.review(d)['placement'])
        with self.assertRaises((ValueError,KeyError)):
            review_plan.review(dict(dimensions=d['dimensions'],callouts=d['callouts']))

    def test_invalid(self):
        for obj in [dict(kind='nominal',sources={}),dict(kind='arc',height=False,radius=10),
                    dict(kind='pitch',chord=8,count=5,steps=0),dict(kind='pitch',chord=8,count=True),
                    dict(kind='arc',radius=5,branch='outside',height=3),
                    dict(kind='arc',height=1,chord=3,radius=7),
                    dict(kind='nominal',sources={'side':float('inf')}),
                    dict(kind='nominal',sources={'bore':21},comapre=20),
                    dict(kind='chain',links=[])]:
            with self.subTest(obj=obj),self.assertRaises(ValueError):result(**obj)
        with self.assertRaises(ValueError):
            review([dict(id='a',kind='nominal',sources={'master':1})]*2)
