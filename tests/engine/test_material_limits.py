"""Unrelated fictional dimensions. No inspection or design approval."""
import json
from unittest import TestCase
from association_guard import AssociationError
from geometric_frames import normalize,expected,write,capture,preflight
from test_geometric_frames import NativeFrame,call
from dimension_evidence import check


def calc(side='hole',requirement='MMR',**kw):
    base=dict(id='p',kind='material',member=side,size_range=[31.88,32.16],
              tolerance=.06,condition=requirement,uniform_diameter=32.09)
    base.update(kw)
    return check(base)


class MaterialLimits(TestCase):
    def test_reversal(self):
        for side,kind,virtual,amount in [('hole','MMR',31.82,.21),('shaft','LMR',31.82,.21),
                ('hole','LMR',32.22,.07),('shaft','MMR',32.22,.07)]:
            with self.subTest(side=side,kind=kind):
                r=calc(side,kind,compare=dict(virtual_size=virtual,bonus=amount,max_bonus=.28,
                       max_allowance=.34,allowance=.27 if amount==.21 else .13))
                self.assertFalse(r['issues'])
                a=r['expected']
                self.assertEqual(a['max_material'],31.88 if side=='hole' else 32.16)
                self.assertEqual(a['min_material'],32.16 if side=='hole' else 31.88)

    def test_compensation_at_the_limit_and_at_decimal_equality(self):
        r=calc(tolerance=0,uniform_diameter=31.88,zone_error=0)
        self.assertEqual(r['expected']['allowance'],0)
        self.assertEqual(calc(zone_error=.27)['issues'],[])
        self.assertEqual(calc(zone_error=.27)['expected']['margin'],0)
        self.assertEqual(calc(zone_error=.271)['issues'],['exceeds_diametral_allowance'])
        self.assertEqual(calc(zone_error=.271)['expected']['margin'],-.001)
        self.assertEqual(calc(tolerance=.01,zone_error=.27)['expected']['margin'],-.05)
        self.assertEqual(calc(requirement='independent',zone_error=.07)['issues'],
                         ['exceeds_diametral_allowance'])
        self.assertEqual(calc(requirement='independent')['expected']['max_allowance'],.06)

    def test_do_not_assume_diameters_or_apply_bonus_twice(self):
        r=calc(uniform_diameter=31.879)
        self.assertIn('outside_size_limits',r['issues'])
        self.assertNotIn('allowance',r['expected'])
        base=dict(id='x',kind='material',member='shaft',size_range=[6.98,7],condition='MMR',tolerance=.03)
        r=check(base)
        self.assertEqual(r['expected']['max_allowance'],.05)
        self.assertNotIn('allowance',r['expected'])
        self.assertEqual(check(dict(base,zone_error=.04))['issues'],['uniform_diameter_unknown'])
        self.assertEqual(check(dict(base,compare={'allowance':.05}))['issues'],['undefined_comparison'])
        self.assertEqual(calc(compare={'allowance':.48})['mismatches'],['allowance'])
        self.assertIn('undefined_comparison',calc(requirement='independent',compare={'virtual_size':31.82})['issues'])

    def test_missing_tolerance_cannot_be_backsolved_from_an_answer(self):
        args=dict(id='pilot',kind='material',member='shaft',condition='LMR',
                  size_range=[7.96,7.99],uniform_diameter=7.97,zone_error=.011)
        r=check(dict(args,compare={'max_at':7.99,'max_allowance':.08,'bonus':.01}))
        self.assertEqual(r['expected'],dict(min_material=7.96,max_material=7.99,
            specified_at=7.96,max_at=7.99,max_bonus=.03,bonus=.01))
        self.assertEqual(r['issues'],['missing_tolerance','undefined_comparison'])
        self.assertEqual(r['unresolved'],['max_allowance'])
        explicit=check(dict(args,tolerance=0))
        self.assertEqual(explicit['expected']['max_allowance'],.03)
        self.assertAlmostEqual(explicit['expected']['margin'],-.001)
        self.assertEqual(explicit['issues'],['exceeds_diametral_allowance'])
        outside=check(dict(args,tolerance=None,uniform_diameter=8))
        self.assertNotIn('bonus',outside['expected'])
        self.assertIn('outside_size_limits',outside['issues'])

    def test_unreadable_sign_is_not_independence(self):
        import review_plan
        data=dict(id='mark',kind='material',member='hole',size_range=[5,5.12],
                  tolerance=.015,uniform_diameter=5.10,zone_error=.01)
        r=check(data)
        self.assertEqual(r['expected'],{'min_material':5.12,'max_material':5})
        self.assertEqual(r['issues'],['material_condition_unknown'])
        missing=dict(data,id='blank',condition='MMR',tolerance=None)
        out=review_plan.review({'evidence_checks':[data,missing]})['ai_review']
        self.assertEqual(out['by_route'],{'evidence':2})
        self.assertIn('修饰符',json.dumps(out,ensure_ascii=False))
        self.assertIn('公差值',json.dumps(out,ensure_ascii=False))
        a=check(dict(missing,condition='independent'))
        self.assertEqual(a['expected']['max_bonus'],0)
        self.assertNotIn('max_at',a['expected'])
        self.assertNotIn('allowance',a['expected'])
        for side,mode,first,last in [('shaft','MMR',5.12,5),('hole','MMR',5,5.12),
                                     ('hole','LMR',5.12,5),('shaft','LMR',5,5.12)]:
            e=check(dict(data,member=side,condition=mode))['expected']
            self.assertEqual((e['specified_at'],e['max_at']),(first,last))

    def test_wrong_input(self):
        for spec in [dict(size_range=[0,.02]),dict(size_range=[1,-.001]),dict(size_range=[5,5]),
                     dict(condition='MRP'),dict(condition='independent',tolerance=0),
                     dict(tolerance=-1),dict(tolerance=100),dict(member='wall'),
                     dict(zone_error=-.3),dict(datum='A'),dict(tolerance=True),
                     dict(compare={'radius':1}),dict(uniform_diameter=float('nan'))]:
            with self.subTest(spec=spec),self.assertRaises(ValueError):calc(**spec)

    def test_review_identifies_only_the_mismatches(self):
        import review_plan
        d=dict(id='end',kind='material',member='hole',size_range=[49.92,50.05],
               condition='MMR',tolerance=.01,uniform_diameter=50.02)
        data=review_plan.review(dict(evidence_checks=[d,dict(d,id='rim',zone_error=.115)]))
        self.assertFalse(data['manufacturing_approved'])
        q=data['ai_review']
        self.assertEqual(q['by_route'],{'evidence':1})
        self.assertEqual(q['tasks'][0]['evidence']['id'],'rim')
        self.assertEqual(q['tasks'][0]['evidence']['inputs']['zone_error'],.115)
        json.dumps(data,allow_nan=False)


class ModifiedFrame(TestCase):
    def test_native_two_rows_and_no_datum_contamination(self):
        b=NativeFrame()
        a=normalize([['PERP','D0.04 M',['A-B']],['STRAIGHT','D0.015 L',[]]],'axis')
        write(b,a,call)
        self.assertEqual(b.GetFrameValues(1),('0.04','','A-B','',''))
        self.assertEqual(b.GetFrameSymbols3(1)[1:],['<MOD-MMC>','','','',''])
        self.assertEqual(b.GetFrameSymbols3(2)[1:],['<MOD-LMC>','','','',''])
        b.rows[2]['symbols'][1]=''
        self.assertNotEqual(capture(b,call),expected(a))

    def test_reject_unsupported_material_claims(self):
        args=[('STRAIGHT','D.01 M',[],'plane'),('POSI','D0.03 M','AB','edge'),
              ('POSI','.01 M','AB','axis'),('SRUN','0.05 M','A','face'),
              ('POSI','D0.01 M R','A','axis'),('POSI','D0.01 M CZ','A','axis'),
              ('PERP','D0.1 L',['A M'],'axis'),('PARA','D.02/55 M','A','axis'),
              ('CONC','D0.02 L','A','axis'),('FLAT','0 L',[],'plane')]
        for code,n,ds,feature in args:
            with self.subTest(n=n),self.assertRaises(AssociationError):
                normalize((code,n,ds),feature)
        self.assertEqual(expected(normalize(['POSI','D0 M','ABC'],'axis'))[0]['values'][0],'0')

    def test_no_implicit_approval_or_reference_size(self):
        dim=dict(kind='size',axis='d',view='r',id='c',spec=dict(tol=2,limits=[0,.11]))
        fc=dict(kind='gtol',view='r',dimension='c',feature='axis',frames=['POSI','D0.08 M','ABC'])
        preflight([dim,fc])
        for x in [dict(dim,axis='h'),dict(dim,spec={}),dict(dim,spec={'reference':True})]:
            with self.assertRaises(AssociationError):preflight([x,fc])
        from control_space import frame_mm
        self.assertGreater(frame_mm(fc['frames'])[0],frame_mm(['POSI','D0.08','ABC'])[0]+5)
