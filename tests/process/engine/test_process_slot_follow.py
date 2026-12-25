"""Synthetic projected stations and native display marks, including reverse enumeration."""
from copy import deepcopy
from math import dist
from unittest import TestCase

from process_slot_follow import follow
from process_slot_plan import slot_plan
from process_slot_targets import projection_pick
from test_process_slot_plan import example
from test_process_slot_scheme import recipe


def marks(scale=.5,origin='-X'):
    job=example(scale)
    job['datums']=recipe(origin=origin)
    plan=slot_plan(job)['plan']
    controls=[]
    shown={}
    for j,op in enumerate(plan['dimensions']):
        key='d'+str(j)
        tips=op.get('tips',[])
        controls.append(dict(key=key,name=key,axis=op.get('axis'),tips=tips,
                             role=op['role'],value=op['value_mm'],view=op['view'],slot=op.get('slot')))
        heads=[]
        for i,t in enumerate(tips):
            sign=(1-2*i)*(1 if op['arrow']=='inside' else -1)
            u,v=(sign,0) if op['type']=='h' else (0,sign)
            heads.append([t[0]/1000,t[1]/1000,0.,u,v,0.,.004,.001,op['heads'][i]])
        shown[key]=dict(t=4,view=op['view'],position=op['position_mm'][:],text=[op['text']],
                        dd=dict(display=[[op['text'],3.5]],arrows=heads[::-1]))
        if op['type']=='r':
            route=op['leader']
            c,t,e,f=[route[k+'_mm'] for k in ['center','tip','elbow','tail']]
            u=[(b-a)/dist(t,e) for a,b in zip(t,e)]
            shown[key]['dd'].update(
                arrows=[[t[0]/1000,t[1]/1000,0.,*u,0.,.004,.001,1]],
                segs=[[*a,0.,*b,0.] for a,b in ((e,t),(c,t),(e,f))])
    for j,v in enumerate(plan['skins']):
        shown['skin'+str(j)]=dict(t=7,view=v['view'],position=v['position_mm'][:],angle=v['angle'])
    return plan,job['paper']['style'],shown,controls


class SlotFollow(TestCase):
    def test_drop_axis_is_on_the_current_parent_center(self):
        for scale in (1/3,.5,1.,2.):
            point=[.06+.03*scale,.05+.022*scale]
            border=[.05,.04,.075+.06*scale,.061+.044*scale]
            for i in (0,1):
                for char,x in [('+',260.),('-',21.)]:
                    q=projection_pick(point,border,char+'XY'[i],x)
                    self.assertEqual(q['point_mm'][i],x)
                    self.assertEqual(q['point_mm'][1-i],point[1-i]*1000)
                    self.assertEqual(q['alignment'],2+i)
        for d,x in [('-Z',20.),('+X',60.),('+Y',float('inf')),('-X',150.)]:
            with self.assertRaises(ValueError):
                projection_pick([.07,.06],[.04,.03,.1,.08],d,x)

    def test_crowded_chain_uses_one_common_point_only(self):
        for origin,left,right in [('-X',[1,3],[3,1]),('+X',[3,1],[1,3])]:
            plan,style,shown,controls=marks(origin=origin)
            self.assertEqual(follow(plan,style,shown,controls)['checkpoints'],[])
            a,b=plan['dimensions'][3:5]
            self.assertEqual((a['heads'],b['heads']),(left,right))
            self.assertEqual(controls[3]['tips'][left.index(3)],controls[4]['tips'][right.index(3)])
            for key in ('d3','d4'):
                observed=deepcopy(shown)
                dot,=[h for h in observed[key]['dd']['arrows'] if h[8]==3]
                dot[8]=1
                error,=follow(plan,style,observed,controls)['checkpoints']
                self.assertEqual(error['key'],key)
                self.assertIn('实心点',error['detail'])

    def test_evidence_after_rebuild(self):
        plan,style,shown,controls=marks(1.)
        self.assertTrue(follow(plan,style,shown,controls[::-1])['complete'])
        self.assertTrue(all(op.get('heads',[1,1])==[1,1] for op in plan['dimensions']))
        for i in range(7):
            d=deepcopy(shown)
            if i==0:
                d['d0']['position'][0]+=1
            elif i==1:
                d['d1']['dd']['display'][0][1]=3.
            elif i==2:
                d['d0']['dd']['arrows'][1][3]*=-1
            elif i==3:
                d['d4']['dd']['arrows'][0][1]+=.01
            elif i==4:
                d['d5']['text']=['8']
            elif i==5:
                d['skin1']['angle']+=.25
            else:
                d['skin0']['position'][1]+=3.
            result=follow(plan,style,d,controls)
            self.assertFalse(result['complete'])
            self.assertEqual(len(result['checkpoints']),1)

    def test_authorized_endpoints_and_surfaces_are_all_accounted_for(self):
        plan,style,shown,controls=marks(1.)
        self.assertFalse(follow(plan,style,shown,controls[1:])['complete'])
        controls[5]['slot']=1-controls[5]['slot']
        self.assertFalse(follow(plan,style,shown,controls)['complete'])
