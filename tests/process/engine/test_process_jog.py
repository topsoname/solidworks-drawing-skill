"""Retain compatibility tests for previously authored native witness paths."""
from copy import deepcopy
from itertools import product
from types import SimpleNamespace
from unittest import TestCase

from process_turning_native import _place_jogs, _read_jogs
from process_turning_layout import proposed
from test_process_turning_layout import job


def path(operation,sign):
    k=operation['direction']
    result=[]
    def pt(a,b):
        return [b,a,0.] if k else [a,b,0.]
    for tip,leg in zip(operation['tips'],operation['jogs']):
        x,y=tip[k],tip[1-k]
        start=y+sign*31.
        key=x-operation['shift']
        points=[pt(key,start),pt(key,start-sign*leg['start']),
                pt(x,start-sign*leg['stop']),pt(x,y-sign)]
        result.extend(a+b for a,b in zip(points,points[1:]))
    return result


def historical_witness(vertical=False,reverse=False):
    # Archived double offsets may still need to be verified on existing
    # files. Do not ask the current cavity planner to produce obsolete jogs.
    k=int(vertical)
    pts=[[72.,92.],[88.,92.]]
    return dict(direction=k,tips=[pt[::-1] if k else pt for pt in pts],
                shift=-2.6 if reverse else 2.6,
                jogs=[dict(start=s,stop=s+2.6) for s in (1.5,2.8)])


class Witness(TestCase):
    def test_both_visible_paths_survive_reversal_rotation_and_edge_order(self):
        for sign,vertical,reverse in product((-1,1),(True,False),(False,True)):
            op=historical_witness(vertical=vertical,reverse=reverse)
            lines=path(op,sign)
            _read_jogs(lines,op)
            _read_jogs([s[3:]+s[:3] for s in lines[::-1]],op)
            for i in range(6):
                with self.subTest(i=i,sign=sign,vertical=vertical,reverse=reverse):
                    test=deepcopy(lines)
                    test[i][0]+=.08
                    with self.assertRaises(ValueError):
                        _read_jogs(test,op)
            for altered in (lines[1:],lines[:-1],lines+lines[1:2],lines[:3]*2,[]):
                with self.assertRaises(ValueError):
                    _read_jogs(altered,op)

    def test_retry_only_inactive_leg_then_check_pair(self):
        for mode in ('ok','stale','returns_true','replaces_first','wrong_offset'):
            with self.subTest(mode=mode):
                state={}
                calls=[]
                op=historical_witness()
                def set_leg(i,enabled,*p):
                    self.assertTrue(enabled)
                    calls.append(i)
                    state[i]=list(p)
                    if i==0 and (mode=='returns_true' or mode=='stale' and len(calls)==1):
                        state[i]=[0.,0.,0.]
                    if mode=='wrong_offset':state[i][-1]*=.85
                    if i==1 and mode=='replaces_first':state.pop(0,None)
                    return mode!='stale'
                def apply():
                    _place_jogs(SimpleNamespace(SetJogParameters=set_leg),op,
                                lambda:calls.append('redraw'),lambda _,i:state.get(i))
                if mode in ('ok','stale'):
                    apply()
                    self.assertEqual(calls,[0,1] if mode=='ok' else [0,'redraw',0,1])
                else:
                    with self.assertRaises(ValueError):apply()

    def test_only_annotation_axis_is_snapped_to_the_paper_readback_grid(self):
        for ratio in (.5,.625,.75,1.03125):
            for op in proposed(job(ratio=ratio))['dimensions']:
                i=op['direction']
                self.assertEqual(round(op['level'],3),op['level'])
                self.assertEqual(op['level'],op['position_mm'][1-i])
                a,b=op['tips']
                if op['role']!='diameter':
                    self.assertAlmostEqual(abs(b[i]-a[i]),ratio*op['value_mm'],5)
