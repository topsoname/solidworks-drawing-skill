"""Projection and display sampling must not dictate the paper layout."""
from unittest import TestCase

from process_outline_window import offsets
from process_radius_native import _Miss,_probe,_test_plan
from process_radius_space import _intersections,_crossing_cost


class ExactLayout(TestCase):
    def test_the_second_zoom_can_keep_the_whole_row(self):
        events=[]
        def choose():
            events.append('select')
            if len(events)==1:
                raise _Miss()
        _probe(events.append,choose,events.append,replan=self.fail)
        self.assertEqual(events,['select',1./.824,'select'])

    def test_last_pan_of_first_pass_keeps_original_before_changes(self):
        steps=[]
        def attempt():
            if not steps or steps[-1]!=list(offsets())[-1]:
                raise _Miss()
        _probe(steps.append,attempt,steps.append,replan=self.fail)
        self.assertEqual(steps[3:],list(offsets()))

    def test_original_zoom_restored_for_second_pass_and_only_miss_retries(self):
        steps=[]
        def fail():raise _Miss()
        def fallback():steps.append('replan')
        _probe(steps.append,fail,steps.append,replan=fallback)
        self.assertEqual(steps[-2:],[1.,'replan'])
        with self.assertRaisesRegex(ValueError,'support'):
            _probe(self.fail,lambda:(_ for _ in ()).throw(ValueError('support')),
                   self.fail,replan=self.fail)
        with self.assertRaisesRegex(ValueError,'同一显示状态'):
            _probe(lambda n:None,fail,replan=fail)

    def test_first_pass_cannot_displace_an_already_aligned_example(self):
        row=[3,7,12]
        plan=dict(complete=True,placements=[dict(face=3,side=1,members=row)])
        def wrong(state,p):
            state['_probe_state']['arcs']={(7,-1):['listed']}
            raise _Miss()
        with self.assertRaises(_Miss):
            _test_plan(plan,{},dict(groups=[dict(faces=row)]),wrong,None)
        self.assertEqual(plan['placements'][0]['face'],3)


class CrossingAngle(TestCase):
    def test_rank_by_real_angle_for_one_shared_witness(self):
        a,b=(0.,0.),(12.,9.)
        lines=[[(6.,-5.),(6.,12.)],[(6.,13.),(6.,-5.)]]
        hits=_intersections(a,b,lines,.85)
        self.assertEqual(len(hits),1)
        for sampled in ((1,.084),(1,.196),(0,0.)):
            self.assertAlmostEqual(_crossing_cost(a,b,hits,sampled),.2)
        p=[[(0.,11.),(12.,-5.)]]
        self.assertAlmostEqual(_crossing_cost(a,b,_intersections(a,b,p,.85),(1,.17)),0.)
        self.assertEqual(_crossing_cost(a,b,hits,(2,.63)),.63)
        self.assertEqual(_crossing_cost(a,b,[],(1,.37)),.37)
