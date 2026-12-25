"""No drawing or saved case IDs. Reconstruct stage, end planes and nominal overall."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_rough_contour import trace
from process_turning_length import length_at_cut
from process_turning_sheet import turn_layout
from rough_profile_cases import blind, stair
from test_process_turning_layout import job


def source(axis=0, sign='-', length=44):
    return dict(state='cut',free_end=sign+'XYZ'[axis],kerf=[3,3],
                axial=dict(basis='F', toward_bar='-Z', pass_end=[-52,-52],
                           cut=dict(reference='bar',station=[-length-3]*2),
                           end_facing=dict(length=[length-1]*2,remove=[1,1])))


class Length(TestCase):
    def test_machine_station_independent_of_projection_and_part_axis(self):
        for axis,sign,rev,vertical in product(range(3),'+-',(True,False),(True,False)):
            data=dict(request=job(stair,axis=axis,reverse=rev,vertical=vertical),
                      parting=source(axis,sign))
            before=deepcopy(data)
            out=turn_layout(data)
            self.assertTrue(out['complete'],out['checkpoints'])
            whole=out['plan']['parting']
            self.assertEqual(whole['overall_mm'],'44')
            self.assertEqual(whole['source']['pass_reach'],['52','52'])
            self.assertEqual(whole['scope'],'nominal_overall')
            self.assertFalse(whole['released'])
            self.assertEqual([whole['free_face'],whole['opposite_face']],
                             [8,0] if sign=='+' else [0,8])
            self.assertEqual(data,before)

    def test_blind_end_is_never_the_second_outer_face(self):
        spec=source(length=25)
        data=dict(request=job(blind),parting=spec)
        state=turn_layout(data)['plan']['parting']
        self.assertTrue(state['complete'])
        self.assertEqual([state['free_face'],state['opposite_face']],[3,8])
        spec['state']='faced'
        row=turn_layout(data)
        self.assertFalse(row['complete'])
        self.assertEqual(row['checkpoints'][0]['step'],'parting')
        self.assertEqual(row['checkpoints'][0]['kind'],'stage_length')
        self.assertIn('另一道',row['checkpoints'][0]['detail'])
        data['parting']=dict(source(length=26),state='faced')
        self.assertTrue(turn_layout(data)['complete'])

    def test_profile_end_of_pass_cannot_replace_either_controlled_end(self):
        # Synthetic free end. The pass reaches past the finished face, the
        # separate cut is followed by finishing the resulting end.
        for axis,direction,reverse in product(range(3),(-1,1),(False,True)):
            req=job(stair,axis=axis,reverse=reverse)
            axial=dict(basis='free',toward_bar='-Z' if direction<0 else '+Z',
                       pass_end=[direction*45]*2,end_facing=dict(length=[44,44]))
            part=dict(state='faced',free_end='+'+'XYZ'[axis],axial=axial)
            missing=turn_layout(dict(request=req,parting=part))
            self.assertEqual(missing['checkpoints'][0]['kind'],'missing_cut')
            part.update(cut_length=[44.6,44.6])
            after=turn_layout(dict(request=req,parting=part))
            self.assertTrue(after['complete'],after)
            result=after['plan']['parting']
            self.assertEqual(result['overall_mm'],'44')
            self.assertEqual(result['source']['pass_reach'],['45','45'])
            self.assertEqual(result['source']['cut_length'],['44.6','44.6'])
            self.assertEqual(result['source']['to_remove'],['0.6','0.6'])
            part.update(state='cut')
            self.assertEqual(turn_layout(dict(request=req,parting=part))[
                             'checkpoints'][0]['kind'],'stage_length')

    def test_missing_evidence_and_sign(self):
        spec=source()
        data=dict(request=job(stair),parting=spec)
        spec['state']='faced'
        del spec['axial']['end_facing']
        self.assertEqual(turn_layout(data)['checkpoints'][0]['kind'],'missing_stage_length')
        del spec['axial']['cut']
        self.assertEqual(turn_layout(data)['checkpoints'][0]['kind'],'missing_cut')
        for key,val in [('free_end','-Y'),('state','blank'),('units','m')]:
            data['parting']=dict(source(),**{key:val})
            self.assertFalse(turn_layout(data)['complete'])

    def test_unrelated_control_wrong_face_or_unverified_binding(self):
        request=job(blind)
        p=trace(request['profile'])
        linear=turn_layout(dict(request=request))['plan']['linear']['dimensions']
        op,=[q for q in linear if q['role']=='overall']
        evidence=dict(operation=op,name='A',view='Q')
        check=lambda rows:length_at_cut(source(length=25),p,linear,binding=rows)
        self.assertEqual(check([evidence])['name'],'A')
        for rows in ([],[evidence,evidence],[dict(evidence,view='')],
                     [dict(evidence,operation=dict(op,origin=0))]):
            with self.assertRaises(ValueError):check(rows)
        op['faces'][0]=0
        with self.assertRaises(ValueError):check([evidence])

    def test_independent_previous_blade_position_conflicts_remain_visible(self):
        p=source()
        p['cut_length']=[43,43]
        result=turn_layout(dict(request=job(stair),parting=p))
        self.assertFalse(result['complete'])
        self.assertEqual([q['kind']for q in result['checkpoints']],['declared_length'])
