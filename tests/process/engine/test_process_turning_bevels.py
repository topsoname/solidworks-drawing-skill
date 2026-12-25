"""Synthetic bevels for separate operations and common technical notes."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_chamfer_check import check_chamfers
from process_rough_contour import trace
from process_turning_bevels import ordinary, plan_bevels
from rough_profile_cases import solid,sleeve
from test_process_turning_layout import job


def note(value='2'):
    return dict(visible=1,kind=6,name='operations',view='',
                text='技术要求\r\n1. 去毛刺。\r\n2. 未注倒角 C'+value+'。')


def shaft():
    return solid([(0,0),(0,13),(2,15),(28,15),(28,19),(30,21),(54,21),
                  (54,24),(56,26),(80,26),(82,24),(82,18),(104,18),(106,16),(106,0)])


def section(vertical=False,reverse=False,ratio=1.):
    data=job(sleeve,vertical=vertical,reverse=reverse,offset=(0,0,0),ratio=ratio)
    scene=data['scene']
    for j,sign in enumerate((-1,1)):
        def p(x,y):
            u=(-x if reverse else x)*ratio
            w=y*sign*ratio
            return [100+w,125+u] if vertical else [100+u,125+w]
        i=2100+j
        scene['geometry']['Q'][str(i)]=[i,'l',*p(36,16),*p(34,14),13.,13.,
                                        [36,16*sign,0],[34,14*sign,0]]
        scene['adj']['Q'][str(i)]=[-2,-2]
    return data


def general(profile,notes):
    proof=dict(auxiliary=notes,records=[],views={'S':dict(transform=[1.,0.,0.,0.,1.,0.,0.,0.,1.,0.,0.,0.,1.])})
    return check_chamfers(profile,proof,{},'S',[],rule={'form':'ordinary_45','general_mm':2.})


class TurningBevel(TestCase):
    def test_one_common_note_for_five_features_on_both_ends(self):
        s=trace(shaft())
        q=ordinary(s,dict(form='ordinary_45',general_mm=2.))
        self.assertEqual(len(q['groups']),1)
        self.assertEqual([v['direction']for v in q['corners']],[-1,-1,-1,1,1])
        r=general(s,[note()])
        self.assertTrue(r['complete'])
        self.assertEqual({d['face']for d in r['measurements']},{1,4,7,9,12})
        self.assertEqual({d['name']for d in r['measurements']},{'operations'})

    def test_no_hidden_duplicate_or_mismatched_note(self):
        s=trace(shaft())
        for group in ([],[note('3')],[note(),note()],[dict(note(),visible=0)],
                      [dict(note(),view='S')],[note('2或3')]):
            r=general(s,group)
            self.assertFalse(r['complete'])
            self.assertIn('general_chamfer',[x['kind'] for x in r['checkpoints']])

    def test_mixed_legs_and_functional_taper(self):
        s=trace(solid([(0,0),(0,13),(2,15),(55,15),(58,12),(58,0)]))
        result=general(s,[note()])
        self.assertFalse(result['complete'])
        self.assertEqual(result['checkpoints'],[{'kind':'unaccounted_cone','face':3}])
        with self.assertRaises(ValueError):ordinary(s,dict(form='guide_entry'))
        with self.assertRaises(ValueError):
            ordinary(trace(solid([(0,0),(0,12),(6,15),(31,15),(31,0)])),dict(form='ordinary_45'))

    def test_cut_bevel_and_true_plane(self):
        for v,r,t in product((False,True),(False,True),(.35,1.,1.25)):
            data=section(v,r,t)
            before=deepcopy(data)
            req=dict(form='ordinary_45')
            q=plan_bevels(data,req)
            self.assertEqual(data,before)
            op,=q['placements']
            self.assertEqual(op['text'],'C2')
            self.assertEqual(op['side'],'inner')
            self.assertEqual([a['face'] for a in op['targets']],[3,2])
            self.assertEqual(op['targets'][0]['ends'][0],[34,op['sign']*14,0])
            data['scene']['geometry']['Q']['2100'][6]+=1
            with self.assertRaises(ValueError):plan_bevels(data,req)
