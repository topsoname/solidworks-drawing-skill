"""Job-level preflight, evidence isolation and repeated readback."""
from copy import deepcopy
from itertools import product
from unittest import TestCase
from types import SimpleNamespace as Box

from process_turning_sheet import turn_layout,_sheet_notes,_drawn
from test_process_turning_bevels import section
from test_process_turning_layout import job
from rough_profile_cases import blind,stair,twin


class Operation(TestCase):
    def test_preview_keeps_original_and_exposes_all_physical_roots(self):
        for fn,reverse,vertical in product((blind,stair,twin),(True,False),(True,False)):
            r=job(fn,reverse=reverse,vertical=vertical)
            before=deepcopy(r)
            proposal=turn_layout(dict(request=r))
            self.assertEqual(r,before)
            self.assertEqual(proposal['status'],'plan_only')
            self.assertFalse(proposal['released'])
            p=proposal['plan']
            self.assertEqual(len(p['rounds']),2)
            self.assertEqual(p['axis']['view'],p['linear']['view'])
            self.assertTrue(p['needs_display'])

    def test_bevel_scope_is_explicit(self):
        r=section()
        self.assertFalse(turn_layout(dict(request=r))['complete'])
        args=dict(request=r,bevel_rule=dict(form='ordinary_45'))
        v=turn_layout(args)
        self.assertTrue(v['complete'])
        self.assertEqual(v['plan']['bevels']['corners'][0]['leg_mm'],2)
        self.assertFalse(turn_layout(dict(args,extension_mm=-1))['complete'])
        self.assertFalse(turn_layout(dict(args,bevel_rule=dict(form='ordinary_45',general_mm=5)))['complete'])
        self.assertFalse(turn_layout(dict(args,verify=dict(basis='m',
                         gap=dict(stage_digest='0'*64,stage_config='machined'))))['complete'])

    def test_empty_sheet_note_scan_has_no_dimension_dependency(self):
        a=Box(GetType=6,Visible=1,GetName='note')
        n=Box(GetAnnotation=a,GetText='technical')
        out=_sheet_notes(Box(GetFirstView=Box(GetNotes=[n])))
        self.assertEqual(out['auxiliary'],[dict(kind=6,text='technical',visible=1,name='note',view='')])

    def test_display_is_rebuilt_by_real_view_not_by_old_index(self):
        req=job(blind)
        actual={'item':dict(t=4,view='turned',type=11,name='length'),
                'radius':dict(t=4,view='turned',type=5,name='r')}
        got=_drawn(req,actual)
        self.assertEqual(got['scene']['annotations'],{'Q':[actual['item']]})
        actual['item']['view']='wrong'
        with self.assertRaises(ValueError):_drawn(req,actual)
        for key,record in [('proof',{}),('expected',[]),('display',{})]:
            p=turn_layout({'request':req,key:record})
            self.assertFalse(p['complete'])
            self.assertEqual(p['status'],'hold')
        self.assertFalse(turn_layout(dict(request=req,proof={},display={}))['complete'])

    def test_reject_unusable_stock_and_radius_parameters_before_writing(self):
        req=job(blind)
        inputs=dict(frame=[1,3,240,175],usable=[2,4,239,170])
        radii=turn_layout(dict(request=req,radius=inputs))['plan']['rounds']
        face=dict(face=radii[0],requirement='special')
        self.assertTrue(turn_layout(dict(request=req,radius=dict(inputs,specs=[face])))['complete'])
        for bad in [dict(usable=[0,0,8,12]),dict(usable=[12,13,11,60]),
                    dict(frame=[1,3,float('inf'),4]),dict(metrics={'height':3}),
                    dict(specs=[face,face]),dict(specs=[dict(face,face=99999)]),
                    dict(specs=[dict(face,requirement=' ')])]:
            trial=dict(request=req,radius=dict(inputs,**bad))
            self.assertFalse(turn_layout(trial)['complete'])
        from process_rough_limits import GRADE
        gap=dict(stage_digest=req['profile']['model_digest'],stage_config=req['profile']['config'])
        for bad in [dict(minimums=[dict(face=radii[0],minimum_mm=1.2)]),
                    dict(basis='old'),dict(deferred='axial')]:
            result=turn_layout(dict(request=req,verify=dict(dict(gap=gap,basis=GRADE),**bad)))
            self.assertFalse(result['complete'])
            self.assertNotIn('stage',result['checkpoints'][0]['detail'])

    def test_partial_native_job_neither_restarts_nor_needs_a_dimension_collector(self):
        from unittest.mock import patch
        from process_turning_sheet import apply_profile
        for name,kind in [('line',15),('round',4)]:
            view=Box(GetAnnotations=[Box(GetType=kind,GetName=name)],GetName2='turned')
            batch=Box(m=object(),b=Box(V={'Q':view}))
            with patch('process_turning_native._live',return_value=(view,None,[])):
                response=apply_profile(batch,dict(request=job(blind)),refresh=None)
            self.assertFalse(response['complete'])
            self.assertEqual(response['written'],0)
            self.assertEqual(response['checkpoints'][0]['kind'],'partial_existing')
            self.assertEqual(response['checkpoints'][0]['items'][0]['name'],name)

    def test_stock_shortfall_blocks_insertion_but_preserves_its_amount(self):
        from unittest.mock import patch
        from process_rough_limits import GRADE
        from process_turning_sheet import apply_profile
        from test_process_surface_gap import sample
        req=job(blind)
        gap=sample()
        for container in (gap,gap['observed'],gap['coverage']):
            container.update(stage_digest=req['profile']['model_digest'],stage_config=req['profile']['config'])
        gap.update(minimum_mm=1.1)
        task=dict(request=req,verify=dict(gap=gap,basis=GRADE))
        view=Box(GetAnnotations=[])
        batch=Box(m=object(),b=Box(V={'Q':view}))
        with patch('process_turning_native._live',return_value=(view,None,[])):
            actual=apply_profile(batch,task,refresh=None)
        self.assertFalse(actual['complete'])
        self.assertEqual(actual['written'],0)
        self.assertEqual(actual['checkpoints'],turn_layout(task)['checkpoints'])
        self.assertEqual(actual['checkpoints'][0]['short_by_mm'],.1)
        gap.update(minimum_mm=1.)
        # Even if the digest fields are copied, wrong surface records cannot pass.
        self.assertFalse(turn_layout(task)['complete'])

    def test_display_defect_is_located_by_real_targets_only(self):
        from process_turning_native import _pin,_shape
        data=job(blind)
        raw=_shape(data)
        ops=turn_layout(dict(request=data))['plan']['linear']['dimensions']
        op=next(d for d in ops if d['role']=='depth')
        refs=[]
        for ref in op['targets']:
            f=raw['by_id'][ref['face']]
            refs.append(['edge',['line',*ref['ends']],[['face',*f['code'],f['props']]]])
        errors={'kind':'printed_size','key':'item','detail':'changed'}
        display=dict(item=dict(view='turned',name='D4',value=op['value_mm']))
        records={'D4':dict(targets=refs)}
        def find():
            return _pin(errors,'turned',display,records,ops,raw)
        r=find()
        self.assertEqual(r['name'],'D4')
        self.assertEqual(r['control']['faces'],op['faces'])
        self.assertEqual(r['control']['position_mm'],op['position_mm'])
        display['item']['view']='another'
        self.assertNotIn('control',find())
        display['item']['view']='turned'
        refs.clear()
        self.assertNotIn('control',find())

    def test_arrow_side_must_agree_with_real_heads_even_on_diameters(self):
        from process_turning_native import _read_position
        plan=turn_layout(dict(request=job(blind)))['plan']['linear']
        for op in plan['dimensions']:
            k=op['direction']
            sign=1-2*int(op['outside'])
            heads=[]
            for i,(x,y) in enumerate(op['tips']):
                ar=[x*.001,y*.001,0.,0.,0.,0.,.00408,.001016,op['heads'][i]]
                ar[3+k]=(1-2*i)*sign
                heads.append(ar)
            row=dict(position=op['position_mm'],dd=dict(arrows=heads,display=[['value',plan['style']['height']]]))
            if op.get('jogs'):
                from test_process_jog import path
                row['dd']['segs']=path(op,1)
            for arrow in (3,int(op['outside'])):
                _read_position(dict(row,arrow=arrow),op,plan['style'])
            for arrow in (99,False,1-int(op['outside'])):
                with self.assertRaises(ValueError):_read_position(dict(row,arrow=arrow),op,plan['style'])
