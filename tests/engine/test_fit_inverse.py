import json
from itertools import product
import unittest
from xml.etree import ElementTree as ET
from dimension_evidence import check
from fit_inverse import evaluate
import review_plan
import draw_fit


def request(**changes):
    item=dict(id='range',kind='fit_inverse',nominal=50,target='H8/f7',
              radial_layers_mm=dict(hole=[.008,.012],shaft=[.008,.012]))
    item.update(changes)
    return item


class DesignStudy(unittest.TestCase):
    def test_member_intervals_all_corners(self):
        r=check(request(compare='F7/e6'))
        self.assertEqual(r['issues'],[])
        self.assertEqual(r['required_before'],dict(hole=[.024,.055],shaft=[-.066,-.049],gap=[.073,.121]))
        ref=r['comparison']
        self.assertEqual(r['candidates'][0],ref)
        self.assertGreater(len(r['candidates']),1)
        self.assertEqual(ref['hole_after'],[.001,.034])
        self.assertEqual(ref['shaft_after'],[-.05,-.026])
        self.assertEqual(ref['clearance'],[.027,.084])
        for c in r['candidates']:
            for h,s,th,ts in product(c['hole_before'],c['shaft_before'],(.008,.012),(.008,.012)):
                self.assertTrue(0<=round(h-2*th,8)<=.039)
                self.assertTrue(-.05<=round(s+2*ts,8)<=-.025)
        json.dumps(r,allow_nan=False)

    def test_passing_gap_cannot_replace_member_requirements(self):
        q=request(compare='H7/d6')
        r=check(q)
        self.assertEqual(r['comparison']['clearance'],[.032,.089])
        self.assertEqual(r['comparison']['failed'],['hole','shaft'])
        self.assertIn('proposal_outside_limits',r['issues'])
        self.assertEqual(review_plan.review(dict(evidence_checks=[q]))['ai_review']['by_route'],{'evidence':1})
        by_gap=check(dict(q,target=[.025,.089],basis='hole'))
        self.assertEqual(by_gap['comparison']['failed'],[])

    def test_untreated_missing_and_impossible(self):
        layers=dict(hole=[0,0],shaft=[.008,.012])
        r=check(request(radial_layers_mm=layers))
        self.assertEqual(r['required_before']['hole'],[0,.039])
        self.assertIn('H8/e6',[c['designation'] for c in r['candidates']])
        del layers['hole']
        self.assertEqual(check(request(radial_layers_mm=layers))['issues'],['layer_unknown:hole'])
        layers['hole']=[0,.02]
        r=check(request(radial_layers_mm=layers))
        self.assertIn('impossible_range:hole',r['issues'])
        self.assertIsNone(r['required_before']['hole'])
        self.assertEqual(r['candidates'],[])

    def test_inverse_clearance_grade_difference_and_basis(self):
        for n,g,c,b in [(35,[.05,.125],'H8/e7','hole'),(40,[-.075,-.035],'H6/u5','hole'),
                        (60,[-.032,.046],'H8/k7','hole'),(100,[-.094,-.034],'S7/h6','shaft')]:
            r=evaluate(dict(nominal=n,target=g,basis=b,grade_difference=[0,1],compare=c))
            self.assertEqual(r['comparison'],r['candidates'][0])
            self.assertEqual(r['issues'],[])
            for entry in r['candidates']:
                self.assertIn(entry['grade_difference'],(0,1))
                self.assertTrue(g[0]<=entry['clearance'][0]<=entry['clearance'][1]<=g[1])
        r=evaluate(dict(nominal=23,target=[.4,.401],basis='either'))
        self.assertEqual(r['issues'],['no_catalogue_candidate'])
        self.assertEqual(evaluate(dict(nominal=55,target='H7/js6'))['required_before']['shaft'],[-.0095,.0095])

    def test_missing_basis_and_negative_thickness(self):
        for bad in [dict(target=[-.05,.04]),dict(grade_difference=[True]),
                    dict(grade_difference=[1,1]),dict(target='H7'),dict(basis='best'),
                    dict(radial_layers_mm={'hole':[.068,.012]}),dict(radial_layers_mm={'shaft':[-.01,0]}),
                    dict(radial_layers_mm=0),dict(nominal=True),dict(nominal=501)]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):check(request(**bad))

    def test_fit_sheet_respects_physical_scale_and_distinct_patterns(self):
        q=[dict(nominal=30,designation=d,label='A < B') for d in ('H7/h6','H7/f6')]
        s=draw_fit.sheet(dict(cases=q,common_scale=True))
        root=ET.fromstring(s)
        fills=[r for r in root.iter() if r.get('fill','').startswith('url(')]
        keys=[r.get('id') for r in root.iter() if r.get('id')]
        self.assertEqual(len(set(keys)),6)
        self.assertEqual({f'url(#{k})' for k in keys},{r.get('fill') for r in fills})
        self.assertEqual(fills[0].get('y'),fills[3].get('y'))
        self.assertEqual(fills[0].get('height'),fills[3].get('height'))
        self.assertIn('A &lt; B',s)
        for bad in [dict(cases=[]),dict(cases=q,columns=True),dict(cases=q,common_scale=1)]:
            with self.assertRaises(ValueError):draw_fit.sheet(bad)
