from math import cos,hypot,radians,sin
from unittest import TestCase
from dimension_evidence import check


def plate(*rows,**kwargs):
    return dict(kind='inclined_edges',id='standing',regular=dict(sides=5,side_mm=40),
                measure=list(rows),**kwargs)


class InverseTilt(TestCase):
    def test_indistinguishable_pairs_remain_two_even_with_an_answer(self):
        item=plate(dict(mm=35,count=2))
        r=check(item)
        self.assertEqual(r['issues'],['inclination_branches'])
        a,b=r['solutions']
        self.assertAlmostEqual(a['angle_deg'],30.599703431)
        self.assertAlmostEqual(b['angle_deg'],55.450758868)
        self.assertEqual([a['match'],b['match']],[[[1,4]],[[2,3]]])
        self.assertIn(r['distinguish']['edge'],(1,4))
        wrong=check(dict(item,compare_deg=65,angle_step_deg=1))
        self.assertEqual(wrong['solutions'],r['solutions'])
        self.assertAlmostEqual(wrong['compare']['primary_mm'][2],33.85180456)
        self.assertIn('inclination_conflict',wrong['issues'])
        right=check(dict(item,compare_deg=55.45,angle_step_deg=.01))
        self.assertEqual(right['solutions'],r['solutions'])
        self.assertEqual(right['issues'],r['issues'])

    def test_identified_pair_and_an_independent_reading(self):
        a=check(plate(dict(mm=35,edges=[2,3])))
        self.assertFalse(a['issues'])
        b=check(plate(dict(mm=35,count=2),dict(mm=24.86,step_mm=.01,edges=[1])))
        self.assertFalse(b['issues'])
        self.assertAlmostEqual(a['solutions'][0]['angle_deg'],b['solutions'][0]['angle_deg'])
        self.assertIn('inclination_impossible',check(
            plate(dict(mm=35,count=2),dict(mm=37,edges=[1])))['issues'])

    def test_endpoints_and_one_edge_parallel_to_hinge(self):
        for n in (3,4,5,6,7,12):
            item=plate(dict(mm=40,count=n))
            item['regular']['sides']=n
            self.assertAlmostEqual(check(item)['solutions'][0]['angle_deg'],0)
        r=check(plate(dict(mm=40,edges=[0])))
        self.assertEqual(r['solutions'][0]['range_deg'],[0,90])
        self.assertIn('inclination_interval',r['issues'])
        self.assertNotIn('angle_deg',r['solutions'][0])

    def test_arbitrary_outline_exact_secondary_projection(self):
        points=[[0,0],[3,4],[7,4],[7,8],[0,8]]
        item=dict(kind='inclined_edges',id='section',vertices=points,
                  measure=[dict(mm=2,projection='cross',edges=[1])])
        value=check(item)['solutions'][0]
        self.assertAlmostEqual(value['angle_deg'],30)
        self.assertAlmostEqual(value['primary_mm'][0],hypot(3*cos(radians(30)),4))
        for (x,y,z),(u,v) in zip(value['points_mm'],points):
            self.assertAlmostEqual(y,v)
            self.assertAlmostEqual(hypot(x,z),u)
        item['measure'][0]['mm']=4
        self.assertEqual(check(item)['solutions'][0]['angle_deg'],90)

    def test_overlapping_rounded_intervals(self):
        item=plate(dict(mm=35,step_mm=1,count=2))
        r=check(item)
        self.assertEqual(len(r['solutions']),2)
        self.assertTrue(all('angle_deg' not in a for a in r['solutions']))
        self.assertIn('inclination_interval',r['issues'])
        self.assertIn('inclination_conflict',check(dict(item,compare_deg=65))['issues'])
        self.assertIn('inclination_impossible',check(plate(dict(mm=35,count=3)))['issues'])

    def test_input_sanity(self):
        for row in (dict(mm=10,edges=[-1]),dict(mm=10,edges=[1,1]),
                    dict(mm=10,count=6),dict(mm=10,count=True),dict(mm=40,count=1,edges=[0]),
                    dict(mm=44,count=1,projection='no')):
            self.assertRaises(ValueError,check,plate(row))
