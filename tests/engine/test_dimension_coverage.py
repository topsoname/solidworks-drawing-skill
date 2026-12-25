"""A synthetic yoke illustrating confirmed symmetry and independent controls."""
from copy import deepcopy
from itertools import permutations
import unittest

from dimension_evidence import check
import review_plan


def yoke():
    axes=dict(u={'left':0,'journal':6,'web':14,'bore':52,'pocket':73,'toe':91,'right':110},
              v={'base':0,'lower':15,'axis':36,'upper':57,'top':72},
              w={'rear':0,'skin':11,'foot':18,'front':65})
    pairs=['left right','left bore','left journal','left web','pocket right','toe right',
           'base top','lower upper','rear front','rear skin','rear foot','round','through',
           'axis top','lower base']
    return dict(id='jaw',kind='coverage',axes=axes,sizes=dict(round=8,through=16,seat=6,depth=21),
        given=[dict(id='hole',nodes=['seat'],value=6),dict(id='stop',nodes=['depth'],value=21)],
        relations=[dict(rule='midpoint',id=name,confirmed=True,shown=True,nodes=ns.split())
                   for name,ns in [('body','base axis top'),('cut','lower axis upper')]],
        candidates=[dict(id=str(j),nodes=p.split()) for j,p in enumerate(pairs)])


class DimensionCoverage(unittest.TestCase):
    def test_complete_minimum_requires_explicit_evidence(self):
        a=yoke()
        before=deepcopy(a)
        r=check(a)
        self.assertEqual(a,before)
        self.assertEqual((r['required'],r['missing_before'],r['remaining']),(15,13,0))
        self.assertEqual([i['value'] for i in r['proposed']],
                         [110,52,6,14,37,19,72,42,65,11,18,8,16])
        self.assertEqual(r['issues'],[])
        self.assertEqual(set(r['skipped'][0]['via']),{'body','6'})
        self.assertEqual(set(r['skipped'][1]['via']),{'body','cut','6','7'})
        for tag in ('confirmed','shown'):
            a=yoke()
            for f in a['relations']:f[tag]=False
            r=check(a)
            self.assertEqual(r['missing_before'],15)
            self.assertIn('unproven_relation',r['issues'])
        a=yoke()
        a['axes']['v']['upper']+=.00001
        r=check(a)
        self.assertEqual(r['missing_before'],14)
        self.assertIn('geometry_conflict',r['issues'])
        self.assertIn('14',[p['id'] for p in r['proposed']])

    def test_reference_and_nominal_replay(self):
        a=yoke()
        r=check(a)
        a['given']+=r['proposed']
        a['candidates']=[p for p in a['candidates'] if p['id'] in ('13','14')]
        again=check(a)
        self.assertEqual(again['proposed'],[])
        self.assertEqual(again['remaining'],0)
        a['candidates']=[]
        a['given'][3]['reference']=True
        a['given'][-1]['value']=16.05
        report=review_plan.review({'evidence_checks':[a]})
        self.assertFalse(report['manufacturing_approved'])
        row=report['evidence'][0]
        self.assertEqual(row['remaining'],2)
        self.assertEqual(row['unresolved'],[dict(axis='u',origin='left',station='bore'),dict(size='through')])
        self.assertEqual(set(row['issues']),{'incomplete_dimensions','unconnected_reference','model_mismatch'})
        self.assertEqual(report['ai_review']['by_route']['evidence'],1)

    def test_ordered_uniform_and_aligned(self):
        a=dict(id='strip',kind='coverage',axes=dict(x=dict(d=-28,a=-14,b=0,c=14,t=0)),
               relations=[dict(id='run',rule='uniform',nodes=list('dabc'),confirmed=True,shown=True),
                          dict(id='share',rule='aligned',nodes=list('bt'),confirmed=True,shown=True)])
        for order in permutations(('dt','bc','ab')):
            r=check(dict(a,candidates=[dict(id=name,nodes=list(name)) for name in order]))
            self.assertEqual([p['id'] for p in r['proposed']],[order[0]])
            self.assertFalse(r['issues'])
            self.assertTrue(all('run' in p['via'] for p in r['skipped']))
        a['relations'][0]['nodes']=list('dbca')
        self.assertIn('geometry_conflict',check(a)['issues'])


    def test_zero_gap_is_not_the_fit_tolerance(self):
        a=dict(id='trial',kind='fit',hole=[0,.04],shaft=[-.023,0],
               compare=dict(clearance=[0,.063],fit_tolerance=0,relation='过渡'))
        r=check(a)
        self.assertEqual(r['expected'],dict(clearance=[0,.063],relation='间隙',fit_tolerance=.063))
        self.assertEqual(r['mismatches'],['relation','fit_tolerance'])
        b=dict(a,hole=[-.04,-.02],shaft=[-.02,0])
        self.assertEqual(check(b)['expected']['relation'],'过盈')
        std=check(dict(id='couple',kind='fit',nominal=30,designation='H7/h6'))
        self.assertEqual(std['expected']['fit_tolerance'],.034)
        self.assertEqual(std['expected']['clearance'],[0,.034])
        for d in (dict(shaft=[0,True]),dict(hole=[-.01,-.011]),dict(nominal=40),
                  dict(compare={'clearance':[-.1]}),dict(designation='H7/h6')):
            with self.assertRaises(ValueError):
                check(dict(a,**d))

    def test_control_not_downgraded_and_bad_input_not_used(self):
        a=yoke()
        a['given']+=[dict(id='a',nodes=['base','axis'],value=36,protected=True),
                     dict(id='b',nodes=['base','top'],value=72,protected=True)]
        r=check(a)
        self.assertEqual(r['issues'],['dependent_control'])
        self.assertEqual(r['findings'][0]['id'],'b')
        self.assertTrue(all(i.get('protected') for i in a['given'][-2:]))
        for pair in (['base','right'],['base','round'],['base'],['not-here'],['left','left']):
            with self.assertRaises(ValueError):
                check(dict(a,candidates=[dict(id='test',nodes=pair)]))
        for fields in (dict(id='a'),dict(protected=True,reference=True),dict(value=True),dict(reference=1)):
            with self.assertRaises(ValueError):
                check(dict(a,given=a['given']+[dict(dict(id='test',nodes=['round'],value=8),**fields)]))
        with self.assertRaises(ValueError):
            check(dict(a,compare=12))
