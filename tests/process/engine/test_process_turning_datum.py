"""Non-proprietary examples for the single shared operation datum."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_rough_contour import trace
from process_rough_stations import _origin, _trace
from process_turning_controls import scheme
from process_turning_datum import measure_stations
from process_turning_layout import proposed
from process_turning_tips import crowded
from test_process_turning_controls import setup,observed
from test_process_turning_layout import job
from rough_profile_cases import blind, sleeve, stair, twin


class CommonDatum(TestCase):
    def test_opposite_bore_keeps_entry_but_uses_one_external_datum(self):
        for factory,sign,entry_depth in ((blind,'+',11.),(sleeve,'-',8.)):
            for axis in range(3):
                profile=trace(factory(axis=axis,offset=(15.,-14.,16.)))
                p=scheme(profile,setup(sign+'XYZ'[axis]))
                rows=observed(p)
                for j,d in enumerate(rows):
                    d['view']='face' if j%2 else 'section'
                calc=measure_stations(p,list(reversed(rows)))
                self.assertTrue(calc['complete'])
                floor,=calc['recesses']
                self.assertEqual(floor['depth_mm'],entry_depth)
                self.assertEqual(abs(floor['offset_mm']),p['maximum_mm']['length']-entry_depth)
                self.assertNotEqual(floor['entry'],calc['datum_face'])
                bad=deepcopy(rows)
                bad[-1]['span']+=.07
                self.assertFalse(measure_stations(p,bad)['complete'])
                other=scheme(profile,setup(('-' if sign=='+' else '+')+'XYZ'[axis]))
                self.assertFalse(measure_stations(p,observed(other))['complete'])

    def test_equal_values_cannot_switch_physical_sides(self):
        profile=trace(twin())
        plan=scheme(profile,setup('-X','chain'))
        rows=observed(plan)
        for j,d in enumerate(rows):
            d['view']='reversed' if j%2 else 'main'
        self.assertTrue(measure_stations(plan,rows)['complete'])
        self.assertFalse(measure_stations(plan,rows+rows[-1:])['complete'])
        wrong=observed(scheme(profile,setup('+X','chain')))
        self.assertFalse(measure_stations(plan,wrong)['complete'])

    def test_each_orientation_is_one_side_with_room(self):
        for f,axis,vertical,reverse in product((blind,sleeve,stair,twin),range(3),(True,False),(True,False)):
            a=job(f,axis=axis,vertical=vertical,reverse=reverse)
            p=proposed(a)
            self.assertFalse(p['axial_sides']['split'])
            k=p['axis']
            center=(p['body'][1-k]+p['body'][3-k])/2
            signs={d['level']>center for d in p['dimensions']
                   if d['role']!='diameter' and d.get('zone')!='cavity'}
            self.assertEqual(len(signs),1)
            for d in p['dimensions']:
                if d['role'] in ('depth','bore_station'):
                    self.assertEqual(d['zone'],'cavity')
                    self.assertLess(abs(d['level']-center),d['radius_mm'])
                    self.assertEqual(d['shift'],0.)
                    self.assertNotIn('jogs',d)

    def test_selected_finite_section_edge_can_receive_a_tip_directly(self):
        mat=[1,0,0,0,1,0,0,0,1,.12,.08,.01,.5]
        line=['edge',['line',[4,-6,0],[4,6,0]]]
        circle=['edge',['circle',[4,0,0],[1,0,0],6]]
        tip=[122.,81.]
        self.assertEqual(_trace([],122.,tip,0,_origin(line,tip,0,mat)),0.)
        for ref,p in ((line,[122.,83.1]),(line,[122.1,81.]),(circle,tip)):
            with self.assertRaises(ValueError):
                _trace([],122.,p,0,_origin(ref,p,0,mat))

    def test_legible_gap_and_shared_dot_can_change_choice_before_contact(self):
        self.assertTrue(crowded(14.,4.,4.,3.5))
        self.assertFalse(crowded(14.,4.,4.,3.5,[1,3]))
        self.assertFalse(crowded(18.,4.,4.,3.5))
