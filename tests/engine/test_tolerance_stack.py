from decimal import Decimal
from itertools import product
import json
import unittest
from xml.etree import ElementTree as ET

from dimension_evidence import check
import draw_fit
import review_plan


def term(name,sign,a,b,half=False):
    return dict(id=name,sign=sign,span=[a,b],diameter_to_radius=half)


def stack(*terms,**kw):
    return dict(id='length',kind='tolerance_stack',terms=list(terms),**kw)


def fits(options,mode='equal',**kw):
    return dict(id='seat',kind='fit_choice',nominal=28,criterion=mode,options=options,**kw)


class ChainExtremes(unittest.TestCase):
    def test_worst_case_is_not_any_selected_pair(self):
        row=check(stack(term('housing',1,56,56.32),term('cap',-1,8,8.02),
                  target=[.2,.5],unknown=dict(id='sleeve',sign=-1),
                  options={'A':47.7,'B':48.4},compare=47.7))
        self.assertEqual(row['issues'],['no_interchangeable_range','reference_conflict'])
        self.assertIsNone(row['guaranteed'])
        self.assertEqual(row['remaining_mm'],-.04)
        self.assertEqual(row['possible'],[47.48,48.12])
        self.assertTrue(row['options']['A']['possible'])
        self.assertFalse(row['options']['B']['possible'])
        self.assertEqual(row['comparison']['above_mm'],.12)

    def test_accept_a_conservative_solution(self):
        r=check(stack(term('axle',1,16,16.05),
                      target=[1.2,1.3],unknown=dict(id='ring',sign=-1,nominal=14.8),
                      compare=[14.76,14.78]))
        self.assertEqual(r['guaranteed'],[14.75,14.8])
        self.assertEqual(r['deviations'],[-.05,0])
        self.assertFalse(r['comparison']['widest'])
        self.assertFalse(r['issues'])

    def test_all_signs_both_radius_conversions_allow_both_endpoint_combinations(self):
        for signs in product((1,-1),repeat=3):
            for half in product((True,False),repeat=3):
                known=[term('u',signs[0],10,10.013,half[0]),term('v',signs[1],8,8.025,half[1])]
                unknown=dict(id='w',sign=signs[2],diameter_to_radius=half[2])
                first=check(stack(*known,target=[-.1,.07],unknown=unknown))
                low,high=first['guaranteed']
                r=check(stack(*known,term('w',signs[2],low,high,half[2]),target=[-.1,.07]))
                self.assertEqual(r['result'],[-.1,.07])
                self.assertFalse(r['issues'])
                values=[sum(Decimal(str(x))*s/(2 if h else 1) for x,s,h in zip(v,signs,half))
                        for v in product([10,10.013],[8,8.025],[low,high])]
                self.assertEqual([float(min(values)),float(max(values))],r['result'])

    def test_failure_on_one_end_even_though_width_fits(self):
        r=check(stack(term('seat',1,14,14.03),term('part',-1,13.88,13.92),
                      target=[.10,.18],compare=[.08,.15]))
        self.assertEqual(r['issues'],['closure_outside_target'])
        self.assertEqual(r['compliance']['below_mm'],.02)
        self.assertEqual(r['remaining_mm'],.01)
        self.assertEqual(r['contributors'][0]['at_min'],13.92)
        self.assertEqual(r['contributors'][0]['id'],'part')

    def test_zero_budget_and_invalid_inputs(self):
        u=dict(id='t',sign=1)
        a=term('a',1,1,2)
        self.assertEqual(check(stack(a,unknown=u,target=[5,6]))['issues'],['zero_tolerance_budget'])
        for r in (stack(a,a),stack(a,unknown=u),stack(a,target=[3,2]),stack(a,options={'a':1}),
                  stack(a,unknown=dict(id='a',sign=-1),target=[1,3]),stack(term('a',True,1,2)),
                  stack(term('b',1,0,1,1)),stack(a,compare=[2,float('inf')])):
            with self.assertRaises(ValueError):check(r)


class CompareFits(unittest.TestCase):
    def test_width_alone_is_insufficient(self):
        r=check(fits({'a':['H7/h6','H7/f6'],'b':['H7/f6','F7/h6']},compare=['a']))
        self.assertTrue(r['options']['a']['checks']['same_width'])
        self.assertTrue(r['options']['a']['checks']['relation'])
        self.assertEqual(r['matches'],['b'])
        self.assertEqual(r['reference_only'],['a'])
        self.assertEqual(r['missing_from_reference'],['b'])

    def test_noncomplementary_pair_and_unknown_do_not_force_a_choice(self):
        r=check(fits({'a':['H8/p7','P8/h7'],'b':['H9/h9','A0/h6']},'relation',compare=['a','b']))
        self.assertEqual(r['matches'],[])
        self.assertEqual(r['unresolved'],['b'])
        self.assertEqual(r['reference_only'],['a'])
        self.assertEqual(r['options']['a']['candidate']['relation'],'过盈')
        self.assertEqual(r['options']['a']['target']['relation'],'过渡')

    def test_permissible_interval_and_bad_fields(self):
        r=check(fits({'a':'H7/h6','b':'H7/f6'},'within',target=[.019,.055]))
        self.assertEqual(r['matches'],['b'])
        self.assertFalse(r['issues'])
        for opt in (fits({'a':'H7/h6'}),fits({'a':[]},target='H7/h6'),
                    fits({'a':'H7/h6'},target=[1,0]),fits({'x':'H7/h6'},target=[0,1],compare=['y'])):
            with self.assertRaises(ValueError):check(opt)

    def test_plot_matches_signed_limits_and_preserves_half_micron(self):
        s=draw_fit.diagram(dict(nominal=50,designation='H7/js8'))
        self.assertIn('−19.5',s)
        root=ET.fromstring(s)
        rects=root.findall('.//{http://www.w3.org/2000/svg}rect')[1:]
        self.assertEqual(len(rects),3)
        delta=[float(a.attrib['height']) for a in rects]
        self.assertAlmostEqual(delta[0]+delta[1],delta[2],places=4)
        for bad in (dict(nominal=20,designation='H7'),dict(nominal=-1,designation='H7/h6'),
                    dict(nominal=5,hole=[-5,0],shaft=[0,.01]),dict(nominal=8,designation='H7/k6',compare=0)):
            with self.assertRaises(ValueError):draw_fit.diagram(bad)

    def test_conflicts_route_to_ai_without_writing_or_suggesting_a_fit(self):
        d=review_plan.example()
        d['evidence_checks']=[fits({'a':'H7/h6'},'within',target=[-.15,-.1]),
                              stack(term('step',-1,13,14),target=[1,2])]
        r=review_plan.review(d)
        self.assertFalse(r['manufacturing_approved'])
        self.assertEqual(r['ai_review']['by_route']['evidence'],2)
        self.assertEqual({v['evidence']['id'] for v in r['ai_review']['tasks'] if 'evidence' in v and
                         isinstance(v['evidence'],dict) and 'id' in v['evidence']},{'seat','length'})
        json.dumps(r,allow_nan=False)
