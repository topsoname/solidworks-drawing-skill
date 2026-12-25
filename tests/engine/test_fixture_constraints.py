import unittest
from dimension_evidence import check
from fixture_constraints import evaluate,product,cross,sub
import review_plan

X=[1,0,0]
Y=[0,1,0]
Z=[0,0,1]
O=[0,0,0]
seat=dict(id='rest',normal=Z,points=[O,[12,0,0],[3,6,0]])
edge=dict(id='fence',normal=Y,points=[[2,0,3],[10,0,3]])
end=dict(id='end',normal=X,points=[[0,3,1]])
start=dict(id='start',axis=Z,points=[O])
pin=dict(id='pin',axis=Z,points=[[12,0,0]])
cut=[dict(id='track',normal=Y,points=[[1,2,6],[11,2,6]]),
     dict(id='bottom',normal=Z,points=[[2,1,3],[2,4,3],[8,3,3]])]


def case(*locators,required='all',mode='fixture'):
    return dict(kind='fixture_constraints',id='plan',mode=mode,locators=list(locators),required=required)


class Directions(unittest.TestCase):
    def test_plane_through_and_stopped_slot(self):
        self.assertTrue(check(case(seat,required=cut[1:]))['required_met'])
        r=check(case(seat,edge,required=cut))
        self.assertEqual((r['rank'],r['free_count'],r['state']),(5,1,'sufficient_partial'))
        self.assertEqual(r['issues'],[])
        q=case(seat,edge,required=cut+[end])
        r=check(q)
        self.assertFalse(r['required_met'])
        self.assertEqual(r['issues'],['uncontrolled_motion:end'])
        m,=r['uncontrolled']
        self.assertAlmostEqual(abs(m['witness']['translation'][0]),1.)
        self.assertEqual(review_plan.review(dict(evidence_checks=[q]))['ai_review']['by_route'],{'evidence':1})
        self.assertEqual(check(case(seat,edge,end))['state'],'fully_located')

    def test_six_points_but_only_one_plane(self):
        r=check(case(seat,dict(seat,id='more',points=[[1,1,0],[2,2,0],[5,3,0]])))
        self.assertEqual(r['rank'],3)
        self.assertIn('dependent_contact:more',r['issues'])
        self.assertFalse(r['required_met'])

    def test_pair_relief_and_sense(self):
        r=check(case(seat,start,pin))
        self.assertEqual(r['rank'],6)
        self.assertTrue(r['required_met'])
        self.assertEqual(r['issues'],['dependent_contact:pin'])
        r=check(case(seat,start,dict(pin,normal=Y)))
        self.assertEqual(r['rank'],6)
        self.assertEqual(r['issues'],[])
        r=check(case(seat,start,dict(pin,normal=X),required=[dict(id='yaw',rotation=Z)]))
        self.assertEqual(r['rank'],5)
        self.assertFalse(r['required_met'])
        self.assertEqual(r['stages'][-1]['rank_gain'],0)
        self.assertEqual(r['uncontrolled'][0]['id'],'yaw')

    def test_primary_secondary_tertiary(self):
        r=check(case(seat,edge,start,dict(id='outside',role='inactive'),mode='datums'))
        self.assertEqual([x['rank_gain'] for x in r['stages']],[3,2,1,0])
        self.assertEqual(len(r['stages'][2]['dependent_rows']),1)
        self.assertEqual(r['issues'],[])
        self.assertEqual(check(case(seat,edge,dict(start,normal=Y),mode='datums'))['issues'],
                         ['no_new_constraint:start','uncontrolled_motion:all'])

    def test_rotational_witness_obeys_real_offset(self):
        fixed=[seat,start]
        r=check(case(*fixed,required=[dict(id='on',normal=Y,points=[O]),
                                       dict(id='off',normal=Y,points=[[0,7,0],[6,3,1]])]))
        m,=r['uncontrolled']
        self.assertEqual((m['id'],m['indices']),('off',[1]))
        t=m['witness']
        def velocity(p):
            return sub(t['translation'],cross(t['rotation_per_mm'],sub(p,r['origin'])),-1.)
        for p in seat['points']:self.assertAlmostEqual(product(velocity(p),Z),0.)
        for n in [X,Y]:self.assertAlmostEqual(product(velocity(O),n),0.)
        self.assertGreater(abs(product(velocity([6,3,1]),Y)),.1)

    def test_different_scales_and_offsets(self):
        for scale in (1.e-3,1,1.e3):
            def change(e):
                pts=[[scale*x+off for x,off in zip(p,[7102,-1131,2033])] for p in e['points']]
                return dict(e,points=pts)
            r=check(case(change(seat),change(edge),required=list(map(change,cut))))
            self.assertEqual(r['state'],'sufficient_partial')
            self.assertEqual(r['rank'],5)

    def test_long_pin_versus_short_pin(self):
        long=dict(start,points=[O,[0,0,8]])
        tilt=[dict(id='tilt',rotation=Y)]
        self.assertEqual(check(case(long))['rank'],4)
        self.assertTrue(check(case(long,required=tilt))['required_met'])
        self.assertFalse(check(case(start,required=tilt))['required_met'])

    def test_clamps_unknowns_and_instability(self):
        for role in ['clamp','inactive','auxiliary']:
            self.assertFalse(check(case(seat,edge,dict(end,role=role)))['required_met'])
        self.assertTrue(check(case(seat,edge,dict(end,role='floating')))['required_met'])
        for item in [case(seat,edge,dict(end,role='unknown')),case(seat,required=None),
                     case(dict(seat,points=[O,[6,0,0],[2,1.e-7,0]]),edge,end)]:
            r=check(item)
            self.assertIsNone(r['required_met'])
            self.assertEqual(r['state'],'unassessed')
            self.assertTrue(r['issues'])

    def test_bad_evidence(self):
        for item in [case(start,start),case(seat,required=[]),case(dict(start,normal=Z)),
                     case(dict(start,points=[O,X])),case(dict(seat,role='floating')),
                     case(dict(end,normal=O)),case(seat,mode='auto'),case(dict(seat,role='rest'))]:
            with self.subTest(item=item),self.assertRaises(ValueError):evaluate(item)
