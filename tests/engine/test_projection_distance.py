import math,unittest
from itertools import product
from projection_distance import closest,evaluate
from dimension_evidence import check


def sample():
    return dict(id='minimum',kind='projection_distance',points=dict(
        P=dict(front=[12,40],plan=[12,-5]),
        A=dict(front=[0,36],plan=[0,-8]),
        B=dict(front=[20,36],plan=[20,-8])),
        features=[['P'],['A','B']])


def measured():
    return dict(sample(),measure_print=True,decimals=2,print_scale=dict(
        uniform=True,bar_units=10,bar_error=.1,length_mm=10,coordinate_error=.05))


class Projections(unittest.TestCase):
    def test_perpendicular_is_spatial_in_general(self):
        q=sample()
        r=check(q)
        self.assertEqual(r['parameters'],[0.,.6])
        self.assertEqual(r['length_mm'],5.)
        self.assertEqual(r['projected_feet'][1]['front'],(12.,36.))
        q['points']['B']['front'][1]=56
        r=check(q)
        self.assertAlmostEqual(r['parameters'][1],.4)
        self.assertAlmostEqual(r['length_mm'],math.sqrt(41))
        self.assertGreater(r['length_mm'],max(r['front_mm'],r['plan_mm']))

    def test_registered_rotated_and_inverted_screen(self):
        q=sample()
        q.update(y_down=True,axis=[[5,12],[5,23]],mm_per_unit=.5)
        for p in q['points'].values():
            for k,(x,y) in p.items():p[k]=[2*y+5,2*x+12]
        r=evaluate(q)
        self.assertEqual(r['length_mm'],5)
        self.assertEqual(tuple(r['projected_feet'][1]['plan']),(-11,36))
        q['points']['B']['plan'][1]+=2
        self.assertNotIn('length_mm',evaluate(q))

    def test_nominal_and_print_precision_do_not_mix(self):
        q=measured()
        r=evaluate(q)
        self.assertIn('print_rounding_uncertain',r['issues'])
        self.assertNotIn('exercise_mm',r)
        for s,delta in product((.99,1.01),(-.1,.1)):
            self.assertLessEqual(r['range_mm'][0],(5+delta)/s)
            self.assertGreaterEqual(r['range_mm'][1],(5+delta)/s)
        self.assertEqual(evaluate(dict(q,decimals=0))['exercise_mm'],5)
        r=evaluate(dict(q,extend=[False,True]))
        self.assertIn('print_infinite_extension',r['issues'])
        self.assertNotIn('range_mm',r)
        self.assertNotIn('exercise_mm',evaluate(dict(q,resolution_mm=3.,
            points=dict(q['points'],P=dict(front=[12,40],plan=[13,-5])))))

    def test_no_mixed_sources_or_automatic_unlimited_axis(self):
        for args in (dict(mm_per_unit=2),dict(answer=5),dict(measure_print=False),
                     dict(print_scale={}),dict(extend=[True,True]),dict(decimals=True),
                     dict(features=[['P'],['A','A']])):
            with self.assertRaises(ValueError):evaluate(dict(measured(),**args))

    def test_picture_has_projection_and_true_length_and_respects_review(self):
        from projector_sheet import minimum
        from xml.etree import ElementTree as ET
        q=sample()
        text=minimum(q,evaluate(q))
        ET.fromstring(text)
        self.assertIn('5 mm',text)
        q=measured()
        self.assertIn('PRINT ESTIMATE',minimum(q,evaluate(q)))
        q.update(extend=[False,True])
        self.assertIsNone(minimum(q,evaluate(q)))

    def test_extension_needs_authorization(self):
        q=sample()
        for pt in q['points']['P'].values():pt[0]=31
        r=evaluate(q)
        self.assertAlmostEqual(r['length_mm'],math.sqrt(146))
        self.assertEqual(r['where'],['point','end'])
        r=evaluate(dict(q,extend=[False,True]))
        self.assertAlmostEqual(r['length_mm'],5)
        self.assertEqual(r['where'],['point','extension'])


class Segments(unittest.TestCase):
    def test_interior_and_boundary(self):
        a=[[0,0,0],[3,0,0]]
        b=[[1,1,2],[1,-1,2]]
        r,issues=closest(a,b,[False,False],1.e-7)
        self.assertEqual((r['length_mm'],issues),(2,[]))
        self.assertEqual(r['where'],['interior']*2)
        b=[[4,1,2],[4,-1,2]]
        r,_=closest(a,b,[False,False],1.e-7)
        self.assertAlmostEqual(r['length_mm'],math.sqrt(5))
        self.assertEqual(r['where'],['end','interior'])
        b=[[5,2,0],[4,0,0]]
        r,_=closest(b,a,[False,True],1.e-7)
        self.assertEqual(r['length_mm'],0.)
        self.assertEqual(r['where'],['end','extension'])

    def test_parallel_overlap_and_touch(self):
        a=[[0,0,0],[3,0,0]]
        b=[[4,1,2],[1,1,2]]
        r,issues=closest(a,b,[False,False],1.e-7)
        self.assertAlmostEqual(r['length_mm'],math.sqrt(5))
        self.assertIn('nonunique_feet',issues)
        b[1][0]=3
        r,issues=closest(a,b,[False,False],1.e-7)
        self.assertFalse(issues)
        self.assertEqual(r['parameters'],[1.,1.])

    def test_witness_is_supporting_pair_on_both_domains(self):
        # For convex parameter ranges, supporting planes at the nearest
        # pair give an independent lower bound equal to its length.
        for j,k in product(range(-2,4),repeat=2):
            a=[[j,1,3],[2,0,k]]
            b=[[1,k,0],[j+1,j+3,k+2]]
            for flags in product((True,False),repeat=2):
                r,_=closest(a,b,flags,1.e-7)
                x,y=r['feet_mm']
                self.assertAlmostEqual(r['length_mm'],math.dist(x,y))
                for p,q,src,full in zip((x,y),(y,x),(a,b),flags):
                    for u in src:
                        gap=sum((i-j)*(k-j) for i,j,k in zip(u,p,q))
                        if full:self.assertAlmostEqual(gap,0.,places=7)
                        else:self.assertLessEqual(gap,1.e-7)
