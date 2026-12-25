from copy import deepcopy
from types import SimpleNamespace as Obj
from unittest import TestCase

from association_guard import AssociationError
from dimension_evidence import check
from shop_actions import prepare, preflight
from size_envelope import SYMBOL, apply, plan, verify
from test_turning import blank
from test_bore_actions import CANVAS, model


def requirements(**kw):
    return dict(kind='envelope',id='test',size_range=[32.,32.025],**kw)


class Boundaries(TestCase):
    def test_two_diameters_inside_limits_do_not_prove_one_envelope(self):
        q=requirements(member='shaft',local_range=[32.,32.021])
        self.assertEqual(check(q)['issues'],['unknown_global_size'])
        v=check(dict(q,minimum_circumscribed=32.028))
        self.assertEqual(v['expected'],dict(max_material=32.025,min_material=32.,
                         local_margin=0.,global_margin=-.003))
        self.assertEqual(v['issues'],['envelope_exceeded'])
        self.assertFalse(check(dict(q,minimum_circumscribed=32.025))['issues'])
        with self.assertRaises(ValueError):check(dict(q,maximum_inscribed=32.001))

    def test_hole_extremes_are_reversed(self):
        q=requirements(member='hole',local_range=[32.001,32.025])
        self.assertFalse(check(dict(q,maximum_inscribed=32.))['issues'])
        h=check(dict(q,maximum_inscribed=31.999,compare=dict(max_material=32.025)))
        self.assertEqual(h['expected']['global_margin'],-.001)
        self.assertEqual(h['issues'],['envelope_exceeded','reference_conflict'])
        h=check(dict(q,maximum_inscribed=32.,local_range=[32.,32.026]))
        self.assertEqual(h['expected']['local_margin'],-.001)
        self.assertIn('least_material_limit_exceeded',h['issues'])
        self.assertIn('global_local_conflict',check(dict(q,maximum_inscribed=32.01))['issues'])
        with self.assertRaises(ValueError):check(dict(q,minimum_circumscribed=32.))

    def test_missing_extremes_and_unknowns_remain_unresolved(self):
        q=requirements(member='shaft',minimum_circumscribed=32.025,
                       compare={'local_margin':.002})
        self.assertEqual(check(q)['issues'],['unknown_local_extreme','undefined_comparison'])
        for opp in (dict(size_range=[32,32]),dict(local_range=[32.001,32]),
                    dict(member='slot'),dict(uniform_diameter=32.01),
                    dict(local_range=[True,32.]),dict(compare={'virtual_size':32.01})):
            with self.assertRaises(ValueError):check(dict(q,**opp))


class Mark(TestCase):
    def test_only_single_measured_members(self):
        s,h,d,op=model()
        spec={'fit':'H7','limits':[0.,.015],'envelope':True}
        for use_section in (False,True):
            h['section_diameter']=use_section
            rows=prepare(d,s,[dict(op,spec=spec)],limits=CANVAS,profiles=[h])
            preflight(d,s,rows)
            self.assertEqual(plan(rows[0])['fit'],['H7',''])
            rows[0]['proof']['series']=[1,2]
            with self.assertRaises(AssociationError):preflight(d,s,rows)
        data,scan,jobs,p=blank()
        for wrong in (dict(envelope=True),dict(envelope='Y',tol=2,limits=[-.01,0]),
                      dict(envelope=True,tol=2,limits=[-100,0])):
            with self.assertRaises((AssociationError,ValueError)):
                preflight(data,scan,prepare(data,scan,[dict(jobs[0],spec=wrong)]))
        with self.assertRaises(AssociationError):
            prepare(data,scan,[dict(kind='shaft_length',faces=p[:2],
                    spec=dict(envelope=True,tol=2,limits=[0,.03]))])
        data,scan,jobs,p=blank()
        rows=prepare(data,scan,[dict(jobs[0],spec=dict(fit='g6',limits=[-.02,-.007]))])
        self.assertNotIn('envelope',rows[0]['spec'])

    def test_insert_only_once_and_reject_unrelated_suffix(self):
        flags={}
        dd=Obj(GetOverride=False,IsHoleCallout=False,Type2=2,GetText=flags.get,
               SetText=lambda k,v:flags.update({k:v}))
        self.assertTrue(apply(dd,{'active':True}))
        self.assertFalse(apply(dd,{'active':True}))
        self.assertEqual(flags,{2:SYMBOL})
        with self.assertRaises(AssociationError):apply(dd,{'active':False})
        flags[2]='different'
        with self.assertRaises(AssociationError):apply(dd,{'active':True})

    def test_envelope_and_tolerance_survive_reopen(self):
        data,scan,jobs,p=blank()
        row,=prepare(data,scan,[dict(jobs[0],spec=dict(fit='g6',limits=[-.020,-.007],
                                                      envelope=True))])
        preflight(data,scan,[row])
        want=plan(row)
        record=dict(text=[['24',3.5],[SYMBOL,3.5]],dimension=dict(type=2,
                fields=['<MOD-DIAM>',SYMBOL,'',''],tolerance=dict(type=8,low=-.00002,
                high=-.000007,fit=['','g6'],follow=True)))
        verify(record,want)
        for err in ('label','copy','wrong','fit','high','follow','suffix'):
            row=deepcopy(record)
            dim=row['dimension']
            if err=='label':row['text'].pop()
            elif err=='copy':row['text'].append([SYMBOL,3.5])
            elif err=='wrong':dim['fields'][1]='<MOD-MMC>'
            elif err=='suffix':dim['fields'][1]=''
            else:dim['tolerance'][err]=dict(fit=['g6',''],high=0.,follow=False)[err]
            with self.assertRaises(AssociationError):verify(row,want)
