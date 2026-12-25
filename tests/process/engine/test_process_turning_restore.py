"""Rebuild only the incorrectly cut envelope. Exercise both model directions."""
from copy import deepcopy
from itertools import product
from math import pi
from unittest import TestCase

from process_deferred_grooves import _support
from process_rough_contour import trace
from process_turning_scope import inspect
from process_turning_rebuild import _sketch
from process_turning_restore import verify
from rough_profile_cases import solid
from test_process_turning_scope import stock,route,rounded,observe


def family(count,*,bore=False):
    left=[(0,5 if bore else 0),(0,22)]
    wrong=[]
    end=17+count*30
    intended=[(2,0),(2,20)]
    for i in range(count):
        start=11+30*i
        intended.extend([(start,20),(start,13),(start+20,13),(start+20,20)])
        x=start+4
        wrong.extend([(x,22),(x,19),(x+12,19),(x+12,22)])
    intended.extend([(end+2,20),(end+2,28),(end+19,28),(end+19,20),
                    (end+40,20),(end+40,0)])
    tail=[(end-3,22),(end,25),(end,30),(end+21,30),(end+21,25),
          (end+24,22),(end+42,22),(end+42,0)]
    if bore:
        intended[0]=(2,7)
        intended[-1]=(end+40,7)
        intended.append(intended[0])
        tail[-1]=(end+42,5)
        tail.append(left[0])
    def profile(bad):
        front=left+(wrong if bad else [])
        return trace(solid(front+tail,{len(front):(end-3,25),len(front)+4:(end+24,25)}))
    order=route(outer_mm=[44,60,44],length_mm=end+42,inner_mm=[10] if bore else [],through=bore)
    return profile(True),profile(False),observe(intended),order


class Rework(TestCase):
    def test_native_generator_inputs_for_an_uninterrupted_diameter(self):
        item=inspect(stock(notch=True),route(),rounded())
        self.assertEqual(item['checkpoints'][1]['cuts_mm'],[[30.,42.]])
        recipe=item['restoration']
        self.assertEqual(len(recipe['wire']),3)
        self.assertAlmostEqual(recipe['added_mm3'],pi*(22**2-19**2)*12)
        self.assertEqual(verify(recipe,stock())['checked_segments'],3)
        self.assertFalse(recipe['approved'] or recipe['released'])
        with self.assertRaises(ValueError):
            verify(recipe,stock(notch=True))

    def test_restore_only_wrong_stations_keep_shoulder_roots_and_bore(self):
        for count,bore in product((1,2,3,8),(True,False)):
            with self.subTest(count=count,bore=bore):
                bad,good,obs,order=family(count,bore=bore)
                initial=deepcopy(bad)
                result=inspect(bad,order,obs)
                self.assertEqual(initial,bad)
                fix=result['restoration']
                self.assertEqual(len(fix['patches']),count)
                self.assertEqual(sum(q['kind']==4005 for q in fix['wire']),2)
                self.assertAlmostEqual(fix['added_mm3'],pi*(22**2-19**2)*count*12)
                stats=verify(fix,good)
                self.assertTrue(stats['requires_new_gap'])
                self.assertTrue(inspect(good,order,obs)['complete'])
                # An otherwise identical total size must not hide a changed corner.
                shifted=deepcopy(good)
                arc=next(q for q in shifted['profile'] if q['center'])
                arc['center'][0]+=.05
                with self.assertRaises(ValueError):verify(fix,shifted)

    def test_no_rework_on_unspecified_or_mixed_differences(self):
        bad,_,obs,order=family(2)
        for other in (dict(outer_mm=[48,60,44]),dict(through=True),
                      dict(length_mm=17),dict(inner_mm=[8]),dict(outer_mm=[44,60])):
            result=inspect(bad,dict(order,**other),obs)
            self.assertFalse(result['complete'])
            self.assertNotIn('restoration',result)
        order.pop('outer_grooves')
        self.assertNotIn('restoration',inspect(bad,order,obs))

    def test_mirrored_sketch_keeps_quarter_arc_directions(self):
        before,_,obs,order=family(1)
        recipe=inspect(before,order,obs)['restoration']
        reflect=[]
        for sign in (1,-1):
            matrix=[1,0,0,0,sign,0,0,0,sign,0,0,0,1]
            axis,wire=_sketch(recipe,1,matrix)
            self.assertLess(axis[0][0],0)
            self.assertEqual(wire[0][0],wire[-1][1])
            self.assertEqual(len(wire),len(recipe['wire'])+1)
            reflect.append([k[2][1] for k in wire if k[2]])
        self.assertEqual(reflect[0],[-r for r in reflect[1]])
        self.assertEqual(len(reflect[0]),2)

    def test_actual_short_span_is_clipped_at_each_arc(self):
        # R5 between a 15 radius floor and two higher walls. The outside
        # radius is 16 at 3 axial millimetres either side of the tangency.
        shape=trace(solid([(0,0),(0,22),(10,22),(10,20),(15,15),(27,15),
                           (32,20),(32,22),(54,22),(54,0)],{3:(15,20),5:(27,20)}))
        found,bad=_support(shape,2,40,32)
        self.assertEqual(found[0],30)
        self.assertEqual(bad,[[12,30]])
        self.assertEqual(_support(shape,17,28,32)[1],[[17,28]])
        self.assertEqual(_support(shape,2,40,30)[1],[])
