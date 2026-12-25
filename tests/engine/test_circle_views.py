from math import acos,cos,degrees,radians,sqrt
from unittest import TestCase
from dimension_evidence import check
import review_plan


def read(minor,**params):
    return check(dict(dict(id='slot',kind='circular_projection',confirmed_circle=True,
                           minor=minor,diameter=40),**params))


class CircularProjection(TestCase):
    def test_complement_and_independent_forward_check(self):
        a=read(dict(front=0,plan=24))
        self.assertFalse(a['issues'])
        self.assertEqual(a['views']['side']['minor'],[32])
        self.assertEqual(a['views']['plan']['depth'],[32])
        self.assertEqual(a['views']['front']['plane_deg'],[90])
        self.assertAlmostEqual(a['views']['plan']['plane_deg'][0],degrees(acos(.6)))
        self.assertEqual(a['normal_signs'],'undetermined')

    def test_missing_view_and_line_of_sight(self):
        a=read(dict(plan=24))
        self.assertEqual(a['views']['side']['minor'],[0,32])
        b=read(dict(front=40))
        self.assertEqual(b['views']['plan']['minor'],[0])
        self.assertEqual(b['views']['side']['minor'],[0])
        q=read(dict(plan=24),compare=dict(side=dict(minor=8)))
        self.assertIn('side:minor_not_unique',q['issues'])

    def test_all_axes_must_be_compatible(self):
        for qa in [dict(plan=33,front=34),dict(plan=12,front=7,side=20)]:
            self.assertEqual(read(qa)['issues'],['incompatible_projections'])
        tilted=read(dict(plan=32,side=24),major=dict(side=36))
        self.assertIn('side:major_not_diameter',tilted['issues'])
        self.assertNotIn('views',tilted)
        self.assertIn('front:minor_exceeds_diameter',read(dict(front=42))['issues'])
        self.assertNotIn('views',read(dict(front=18),confirmed_circle=False))

    def test_uncertainty_is_not_computed_from_the_answer(self):
        b=read(dict(front=0,plan=dict(value=24,step=2)),
               compare=dict(plan=dict(plane_deg=dict(value=53,step=1))))
        self.assertEqual(b['views']['plan']['minor'],[23,25])
        self.assertIn('plan:plane_deg_not_unique',b['issues'])
        self.assertAlmostEqual(b['views']['side']['minor'][0],sqrt(40**2-25**2))
        self.assertAlmostEqual(b['views']['side']['minor'][1],sqrt(40**2-23**2))
        b=read(dict(plan=20),compare=dict(plan=dict(plane_deg=30)))
        self.assertIn('plan:plane_axis_swapped',b['issues'])
        self.assertAlmostEqual(b['views']['plan']['implied_minor'][0],40*cos(radians(30)))

    def test_angular_discrepancy_and_review(self):
        spec=dict(id='pin',kind='circular_projection',confirmed_circle=True,diameter=80,
                  minor=dict(plan=40),compare=dict(plan=dict(plane_deg=57)))
        data=review_plan.example()
        data['evidence_checks']=[spec]
        issue,=review_plan.review(data)['ai_review']['tasks']
        self.assertIn('倾角',issue['reason'])
        self.assertIn('plan:plane_deg_conflict',issue['evidence']['issues'])
        with self.assertRaises(ValueError):read(dict(front=6),compare=dict(side=dict(axis_deg=125)))
        with self.assertRaises(ValueError):read(dict(profile=7))
        with self.assertRaises(ValueError):read(dict(plan={'value':7,'step':-1}))
        with self.assertRaises(ValueError):read(dict(front=True))
