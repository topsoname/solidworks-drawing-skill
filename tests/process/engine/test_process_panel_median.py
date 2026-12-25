"""Parallel section checks for an existing blank, a located wall and a centred cut."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
from unittest import TestCase

from process_panel_view import _measure
from process_route import review
from .test_process_panel_positions import spec, stations
from .test_process_panel_stage import route, validate


def trial(origin='left', form='channel', **control):
    t=route(form)
    details=t['operations'][0]['steps'][0]
    details['spans'][0]={'from':origin,'width':[30,30.4],**control}
    t['stock']['right']['size']=[59.8,60.2]
    return t


class Median(TestCase):
    def test_two_distinct_width_contributions_and_no_spurious_one(self):
        for origin in ('left','right'):
            for data,expected in [
                    (dict(margin=[14.9,15.1]),['-0.2','0.4']),
                    (dict(near_from_center=[-15.1,-14.9]),['-0.1','0.3']),
                    (dict(center_shift=[-.1,.1]),['-0.1','0.1'])]:
                plan=trial(origin,**data)
                before=deepcopy(plan)
                self.assertEqual(spec(plan)['center_range'],expected)
                self.assertEqual(plan,before)

    def test_an_existing_offset_is_used_once_and_with_its_sign(self):
        controls=dict(limits=[-.22,.28],reference_shift=[-.08,.12])
        req=trial(center_shift=[-.14,.16],median_check=controls)
        answer=spec(req)['median_check']
        self.assertEqual(answer['resulting'],['-0.22','0.28'])
        self.assertEqual(answer['available'],['-0.14','0.16'])
        for key,pair in [('limits',[-.22,.27999]),('reference_shift',[-.081,.12]),
                         ('reference_shift',[-.5,.12])]:
            r=deepcopy(req)
            r['operations'][0]['steps'][0]['spans'][0]['median_check'][key]=pair
            checked=review(r)
            self.assertEqual(checked['status'],'hold')
            self.assertIn('中面偏移',checked['reason'])

    def test_opposite_margin_and_far_station_share_the_same_stock(self):
        t,s=stations()
        s.update(wall_positions=[[14.75,15.25],[44.75,45]],opposite_margin=[14.875,15.375])
        t['stock']['right']['size']=[59.75,60.25]
        values=[]
        for total,a,b in product(range(478,483),range(118,123),range(358,361)):
            tail=total-b
            if 119<=tail<=123:
                values.append(Fraction(a-tail,16))
        expected=[min(values),max(values)]
        self.assertEqual(list(map(Fraction,spec(t)['center_range'])),expected)
        s['median_check']={'limits':[float(q) for q in expected]}
        self.assertEqual(review(t)['status'],'review_only')
        s['median_check']['limits'][1]-=.001
        self.assertEqual(review(t)['status'],'hold')

    def test_projected_midpoint_and_inward_distance_across_mirrors(self):
        for origin,dx in (('left',.125),('right',-.125)):
            t=trial(origin,near_from_center=[-15,-15],median_check={'limits':[0,.2]})
            proof=validate(t,'channel',width=30.25,offset=dx)
            self.assertEqual(proof['status'],'review_only',proof.get('reason'))
            result=proof['outgoing']['slot']
            dim=result['dimensions']['X']
            self.assertEqual((dim['near_from_center'],dim['center_shift']),('-15','0.125'))
            targets=proof['panel_views']['plan']
            for scale,mirror,rotated in product((.25,.5,2),(1,-1),(True,False)):
                def project(p):
                    x,y=p[0]*scale*mirror,p[1]*scale
                    return [y+2,x-3] if rotated else [x+2,y-3]
                edges={t['role']:[project(x) for x in t['segment']] for t in targets}
                answer=_measure(result,targets,edges,False,scale)
                self.assertEqual(answer['center_shift']['X'],.125)
                self.assertEqual(answer['near_from_center']['X'],-15)
                change=deepcopy(result)
                change['dimensions']['X']['origin_side']=int(origin=='left')
                with self.assertRaises(ValueError):_measure(change,targets,edges,False,scale)
            failed=validate(t,'channel',width=30.25,offset=0.)
            self.assertIn('中点到近壁',failed['reason'])

    def test_do_not_merge_positioning_rules_or_treat_a_width_as_an_offset(self):
        for q in (dict(margin=[15,15]),dict(center_shift=[0,0]),
                  dict(median_check={'limits':.1}),dict(median_check={'limits':[0,1],'width':.2}),
                  dict(median_check={'reference_shift':[.1,.1]})):
            self.assertEqual(review(trial(near_from_center=[-15,-15],**q))['status'],'hold')
