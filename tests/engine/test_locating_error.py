import unittest
from math import sqrt
import review_plan
from dimension_evidence import check
from locating_error import evaluate

X=[1,0,0]
Y=[0,1,0]
Z=[0,0,1]
down=[0,0,-1]
circle=dict(kind='locating_error',id='error',axis=X,measure=Z,reference='center')
vee=dict(circle,up=Z,angle_deg=90,support={'limits_mm':[20,20.08]})
mandrel=dict(circle,support={'nominal':30,'fit':'H7'},pin={'nominal':30,'fit':'g6'})
seated=dict(mandrel,contact='seated',shift_direction=down)
outer=dict(other={'nominal':40,'fit':'h7'},coax_diameter_mm=.02,reference='negative')


class LocationError(unittest.TestCase):
    def test_corner_and_single_support(self):
        r=dict(circle,normals=[Y,Z],support={'limits_mm':[20,20.04]})
        for target,expected in zip(('center','positive','negative'),(.02,.04,0.)):
            self.assertAlmostEqual(check(dict(r,reference=target))['variation_mm'],expected)
        self.assertAlmostEqual(check(dict(r,measure=[0,1,1]))['variation_mm'],sqrt(2)*.02)
        self.assertEqual(check(dict(r,normals=[Y]))['issues'],['direction_not_supported'])
        self.assertAlmostEqual(check(dict(r,normals=[Z]))['variation_mm'],.02)

    def test_same_surface_does_not_add_twice(self):
        for label,k in zip(('center','positive','negative'),(0,1,-1)):
            v=check(dict(vee,reference=label))
            self.assertAlmostEqual(v['variation_mm'],.04*(sqrt(2)+k))
            a=dict(vee)
            del a['angle_deg'],a['up']
            n=check(dict(a,normals=[[0,1,1],[0,-1,1]],reference=label))
            self.assertAlmostEqual(n['variation_mm'],v['variation_mm'])

    def test_distinct_cylinders_and_projected_coaxiality(self):
        v=dict(vee,support={'nominal':25,'fit':'h7'})
        r=check(dict(v,**outer,allowance_mm=.17/3,comparison_mm=.047,comparison_step_mm=.001))
        self.assertAlmostEqual(r['variation_mm'],.021/sqrt(2)+.0125+.02)
        self.assertTrue(r['allowance_met'])
        self.assertEqual(r['issues'],[])
        self.assertEqual(r['at_min']['other_mm'],40)
        self.assertEqual(r['at_max']['support_mm'],25)
        b=check(dict(v,measure=Y,coax_diameter_mm=.02))
        self.assertAlmostEqual(b['center_variation_mm'],0.)
        self.assertAlmostEqual(b['variation_mm'],.02)

    def test_actual_contact_assumptions(self):
        od=dict(outer,other={'nominal':50,'fit':'h6'},coax_diameter_mm=.015)
        for m,d in [(seated,.017),(dict(seated,contact='one_side_bound'),.0205),
                    (dict(mandrel,contact='free'),.041)]:
            r=check(dict(m,**od))
            self.assertAlmostEqual(r['max_projected_center_shift_mm'],.0205)
            self.assertAlmostEqual(r['center_variation_mm'],d)
            self.assertAlmostEqual(r['variation_mm'],d+.008+.015)
        self.assertAlmostEqual(check(dict(seated,**od,measure=Y))['variation_mm'],.023)

    def test_same_bore_generatrix_sampling(self):
        r=check(dict(seated,reference='positive'))
        self.assertAlmostEqual(r['variation_mm'],.013/2)
        self.assertAlmostEqual(check(dict(seated,reference='negative'))['variation_mm'],.021+.013/2)
        q=check(dict(mandrel,reference='positive',contact='free'))
        self.assertAlmostEqual(q['variation_mm'],.041)
        self.assertAlmostEqual(q['position_mm'][0],29.98/2)
        self.assertAlmostEqual(check(dict(seated,pin={'limits_mm':[29.99]*2},
                                          reference='positive'))['variation_mm'],0.)

    def test_shortfalls_and_unknowns_go_to_review(self):
        for spec,reason in [
            (mandrel,'contact_unknown'),
            (dict(seated,reference='positive',other={'limits_mm':[42,42.1]}),'axis_relation_unknown'),
            (dict(seated,support={'nominal':30,'fit':'H6','limits_mm':[30,30.021]}),'fit_limits_conflict:support'),
            (dict(seated,pin={'limits_mm':[29.99,30.01]}),'not_a_clearance_fit'),
            (dict(seated,comparison_mm=.04),'variation_conflict')]:
            req=dict(spec,allowance_mm=.05)
            r=check(req)
            self.assertIn(reason,r['issues'])
            self.assertIsNone(r['allowance_met'])
            self.assertEqual(review_plan.review({'evidence_checks':[req]})['ai_review']['by_route'],{'evidence':1})
        r=check(dict(mandrel,contact='free',allowance_mm=.04))
        self.assertFalse(r['allowance_met'])
        self.assertIn('locating_allowance_exceeded',r['issues'])

    def test_invalid_inputs(self):
        for row in [dict(vee,measure=X),dict(vee,reference='mystery'),
                    dict(vee,angle_deg=0),dict(vee,allowance_mm=-.1),dict(vee,comparison_step_mm=.01),
                    dict(seated,contact='free'),dict(seated,coax_diameter_mm=-.01),
                    dict(seated,reference='positive',coax_diameter_mm=.02),dict(seated,up=Y),
                    dict(vee,support={'limits_mm':[20,19]}),dict(vee,support={'nominal':20,'fit':'H7'}),
                    dict(vee,support={'nominal':20,'fit':'H7/g6'})]:
            with self.subTest(row=row),self.assertRaises(ValueError):evaluate(row)
