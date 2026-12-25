"""Numerical checks independently selected at boundaries and on real feature roles."""
from copy import deepcopy
from math import inf,nan
import unittest

import fit_standard as gb
from drawing_triage import build
from shop_actions import prepare,preflight
from size_limits import member_spec
from test_fit_members import circular
from test_keyways import piece
from shop_rules import face_key


def example():
    return dict(standard=gb.STANDARD,pair=dict(nominal=8,hole=dict(fit='H7'),shaft=dict(fit='n6')))


class StandardFits(unittest.TestCase):
    def test_range_edges_and_unusual_cases(self):
        for nominal,code,lo,hi in [
                (3,'H7',0,.01),(3.00001,'H7',0,.012),(10,'n6',.010,.019),
                (10.001,'n6',.012,.023),(20,'K8',-.023,.010),(30,'k6',.002,.015),
                (31,'h7',-.025,0),(32,'M7',-.025,0),(70,'d11',-.29,-.1),
                (80,'M8',-.041,.005),(130,'H6',0,.025),(251,'M6',-.041,-.009),
                (8,'N9',-.036,0),(315,'J6',-.007,.025),(500,'P7',-.108,-.045),
                (20,'JS7',-.0105,.0105),(20,'js6',-.0065,.0065)]:
            self.assertEqual(gb.limits(nominal,code),[lo,hi],(nominal,code))
        for x,code in [(0,'H7'),(500.1,'g6'),(1,'h5'),(-1,'H7'),(True,'H7'),(nan,'H7'),(inf,'H7'),
                       (8,'H07'),(12,'Y6'),(2,'J11'),(20,'k14'),(28,'Js7'),(8,'h6/H7'),(9,'H7/F6')]:
            with self.subTest(x=x,code=code),self.assertRaises(ValueError):gb.assess(x,code)

    def test_all_supported_bands_in_every_range(self):
        for prefix,(a,b) in gb.GRADES.items():
            for grade in range(a,b+1):
                for i,x in enumerate(gb._STOP):
                    code=prefix+str(grade)
                    lo,hi=gb.limits(x,code)
                    self.assertAlmostEqual((hi-lo)*1000,gb._IT[grade][i],msg=(x,code))
                    low=gb._STOP[i-1] if i else 1.
                    self.assertEqual(gb.limits((low+x)/2,code),[lo,hi])

    def test_signed_relation_is_not_a_grade_letter(self):
        for designation,expected,minimum,maximum in [
             ('K8/h7','过渡',-.023,.031),('K8/h6','过渡',-.023,.023),
             ('H7/h6','间隙',0.,.034),('H7/p6','过盈',-.035,-.001)]:
            x=gb.assess(20,designation)
            self.assertEqual(x['clearance'],[minimum,maximum])
            self.assertEqual(x['relation'],expected)
        a=gb.assess(8,'H7/n6')
        self.assertEqual(a['clearance'],[-.019,.005])
        self.assertEqual(a['shaft']['sizes'],[8.01,8.019])
        self.assertEqual(gb.assess(30,'H7/h6')['basis'],['基孔制','基轴制'])

    def test_basic_deviation_subranges_are_separate_from_it_widths(self):
        self.assertEqual(gb.limits(140.,'r8'),[.063,.126])
        self.assertEqual(gb.limits(140.00001,'r8'),[.065,.128])
        self.assertEqual(gb.limits(65.,'s6'),[.053,.072])
        self.assertEqual(gb.limits(65.00001,'s6'),[.059,.078])
        self.assertEqual(gb.limits(180.,'u6'),[.210,.235])
        self.assertEqual(gb.limits(40.,'t6'),[.048,.064])
        self.assertEqual(gb.limits(24.,'U7'),[-.054,-.033])
        self.assertEqual(gb.limits(24.00001,'U7'),[-.061,-.040])
        self.assertEqual(gb.limits(50.,'U7'),[-.086,-.061])
        self.assertEqual(gb.limits(355.,'R8'),[-.197,-.108])
        for code in ('t6','T7'):
            with self.assertRaises(ValueError):gb.limits(24,code)
        a=gb.assess(140.,'H8/r8')
        self.assertEqual((a['over'],a['through'],a['relation']),(120,140,'过盈'))
        self.assertEqual(a['clearance'],[-.126,0.])
        b=gb.assess(180.,'H7/u6')
        self.assertEqual((b['over'],b['through'],b['clearance']),(160,180,[-.235,-.170]))

    def test_edge_straddling_a_fundamental_boundary_must_stop(self):
        spec=dict(standard=gb.STANDARD,pair=dict(nominal=65.,hole=dict(fit='H7'),shaft=dict(fit='s6')))
        for side in ('hole','shaft'):
            with self.assertRaises(ValueError):member_spec(spec,65.000001,side)
        self.assertEqual(member_spec(spec,64.999999,'shaft')['limits'],[.053,.072])

    def test_calculation_in_sparse_g_column_is_visible(self):
        a=gb.assess(80,'G10/h10')
        self.assertEqual(a['clearance'],[.01,.25])
        self.assertEqual(a['hole']['calculated_from'],'GB/T 1800.1-2020')
        self.assertNotIn('calculated_from',gb.assess(50,'G10')['hole'])
        self.assertNotIn('calculated_from',gb.assess(180,'G8')['hole'])

    def test_each_certified_press_step_at_its_upper_bound(self):
        for prefix,(a,b) in gb.SUBGRADES.items():
            for n in gb._PRESS[prefix.lower()][0]:
                for g in range(a,b+1):
                    code=prefix+str(g)
                    value=gb.assess(n,code)
                    lo,hi=gb.limits(n,code)
                    self.assertAlmostEqual((hi-lo)*1000,gb._IT[g][gb._nominal(n)])
                    self.assertEqual(value['through'],n)
                    self.assertEqual(gb.limits((value['over']+n)/2.,code),[lo,hi])

    def test_direct_and_two_sided_apply(self):
        for is_hole,role in [(True,'hole'),(False,'shaft')]:
            d,s,t=circular(is_hole)
            for sp in (example(),dict(standard=gb.STANDARD,fit='H7' if is_hole else 'n6')):
                previous=deepcopy(sp)
                job,=prepare(d,s,[dict(t,spec=sp)])
                self.assertEqual(job['spec'],dict(fit='H7',limits=[0,.015]) if is_hole
                                 else dict(fit='n6',limits=[.010,.019]))
                self.assertEqual(sp,previous)
                preflight(d,s,[job])
                self.assertEqual(member_spec(sp,8,role),job['spec'])

    def test_unknown_or_conflicting_standard_does_not_silently_replace_limits(self):
        for rev in ('',None,'other','GB/T 1800.2-2009'):
            with self.assertRaises(ValueError):member_spec(dict(example(),standard=rev),8,'shaft')
        for what in ('wrong','missing','other','near','bad_value'):
            x=example()
            if what=='wrong':x['pair']['hole']['limits']=[0,.021]
            if what=='missing':del x['pair']['shaft']['fit']
            if what=='other':x['pair']['shaft']['limits']=[.01,.016]
            if what=='near':
                x['pair']['nominal']=10
                with self.assertRaises(ValueError):member_spec(x,10.00001,'hole')
                continue
            if what=='bad_value':x['pair']['shaft']['limits']=[True,.019]
            with self.assertRaises(ValueError):member_spec(x,8,'hole')
        manual=dict(fit='H7',limits=[0,.018])
        self.assertEqual(member_spec(manual,8,'hole'),manual)

    def test_review_points_to_actual_role_and_the_relevant_rule(self):
        s,op=piece()
        ff={f['j']:f for f in s.faces}
        keys={i:face_key(f) for i,f in ff.items()}
        from keyways import suggestions
        slots=suggestions(s.faces,s.bores,keys)
        op.update(diameter=True,diameter_spec=dict(fit='H7',standard=gb.STANDARD))
        bad=example()
        bad['pair']['hole']['limits']=[0,.021]
        t=dict(kind='size',value=8,spec=bad,view='top')
        before=deepcopy([op,t])
        issues=list(gb.review_items([op,t],ff,keys,slots))
        q=build(({},{}),{},extra=issues,stage='inspect')
        self.assertEqual(q['by_route'],{'fit':2})
        rec=next(r for r in q['tasks'] if r.get('view')=='top')
        self.assertEqual(rec['evidence']['recomputed']['hole']['limits'],[0,.015])
        self.assertEqual([op,t],before)
        op['diameter_spec']['fit']='k6'
        self.assertEqual(list(gb.review_items([op],ff,keys,slots)),[])


if __name__=='__main__':
    unittest.main()
