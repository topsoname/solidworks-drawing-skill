"""Resolve native targets by real edge + two faces. No live CAD is needed."""
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch
from math import pi

from process_slot_native import _resolve, _targets, _validate_live, apply_slots
from process_slot_plan import prepare
from test_process_slot_plan import example


def scene():
    job=example()
    report,(stock,shape,main,side)=prepare(job)
    names={v['name']:k for k,v in job['layout'].items()}
    adj={k:{} for k in names.values()}
    edges={}
    views={}
    model=NS(GetPathName='sample.sldprt',ConfigurationManager=NS(ActiveConfiguration=NS(Name='base')))
    for k,v in job['layout'].items():
        views[k]=NS(GetName2=v['name'],Type=v['type'],GetAlignment=v['alignment'],GetVisible=True,
                    ReferencedDocument=model,ReferencedConfiguration='base',GetBaseView=views.get(v['parent']),
                    ModelToViewTransform=NS(ArrayData=v['matrix']),Position=[x/1000 for x in v['position']],
                    ScaleDecimal=v['scale'],GetAnnotations=[])
    def face(f):
        props=f['props']
        return ['face',*f['code'],[v/1000 for v in props] if len(props)==7 else props]
    seen=set()
    for _,op,refs in _targets(report['plan']):
        k=names[op['view']]
        for r in refs:
            key,skin=r['edge'],r['skin']
            if (k,skin,key) in seen:
                continue
            seen.add((k,skin,key))
            cap=stock['caps'][int(skin=='front')]
            flank=stock['walls'][key]
            row=stock[skin][key]
            data=(['line',*row['segment']] if 'segment' in row else
                  ['circle',row['center'],[0.,0.,1.],row['diameter']/2,pi,*row['endpoints']])
            i=len(seen)
            edges[k,i]=['edge',data,[face(cap),face(flank)]]
            adj[k][i]=[cap['j'],flank['j']]
    batch=NS(b=NS(V=views),m=NS(IsOpenedReadOnly=False),adj=adj,
             api=dict(call=lambda x:x,require_copy=lambda m:None),faces=job['stock']['faces'],
             verify_edge=lambda k,i:edges[k,i])
    return batch,job,report,stock,main,side,names,edges


class SlotBindings(TestCase):
    def test_capture_follows_the_actual_parent(self):
        for index in range(6):
            b,job,report,_,m,s,names,_=scene()
            side=b.b.V['side']
            label=NS(GetType=6,Visible=0,IsDangling=False,GetAttachedEntityCount3=0,
                     GetDisplayData=NS(GetTextCount=0,GetLineCount=0,GetArrowHeadCount=0))
            side.GetAnnotations.append(label)
            with patch('process_slot_native.fingerprint',return_value='a'*64):
                views,_,active=_validate_live(b,job,report,m,s)
                self.assertEqual((views,active),(names,[]))
                if index==0:side.GetBaseView=None
                if index==1:side.Position[1]+=.001
                if index==2:label.GetDisplayData.GetTextCount=1
                if index==3:side.ReferencedConfiguration='unrelated'
                if index==4:side.GetAlignment=0
                if index==5:b.m.IsOpenedReadOnly=True
                with self.assertRaises(ValueError):
                    _validate_live(b,job,report,m,s)

    def test_full_preflight_precedes_the_first_write(self):
        for index in range(4):
            b,job,report,stock,m,s,names,edges=scene()
            with patch('turret_proof._Geometry',return_value=NS(target=lambda edge:edge)), \
                 patch('process_slot_native.fingerprint',return_value='a'*64), \
                 patch('process_slot_native._write_dimension') as write:
                check=_resolve(b,names,stock,s,report['plan'])
                self.assertEqual(len(check),len(edges))
                k,i=next(iter(edges))
                if index==0:del b.adj[k][i]
                if index==1:
                    b.adj[k][902]=b.adj[k][i]
                    edges[k,902]=edges[k,i]
                if index==2:edges[k,i][2][0][2]+=.1
                if index==3:edges[k,i][1][1][0]+=1
                with self.assertRaises(ValueError):
                    apply_slots(b,job)
                write.assert_not_called()

    def test_existing_native_dimensions_are_never_overwritten(self):
        b,job,*_=scene()
        b.b.V['front'].GetAnnotations.append(NS(GetType=4,Visible=1,IsDangling=False))
        with patch('process_slot_native.fingerprint',return_value='a'*64), \
             patch('process_slot_native._existing',return_value={'complete':True}) as review, \
             patch('process_slot_native._write_dimension') as write:
            out=apply_slots(b,job)
            self.assertEqual(out['written'],0)
            review.assert_called_once()
            write.assert_not_called()
