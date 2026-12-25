"""One operation, one longitudinal turning view, one set of native measurements.

The caller supplies the authorized operation and the original projected view.
Paper predictions are never substituted for the rebuilt dimension display.
"""
from pathlib import Path

from process_chain import fields, require
from process_rough_contour import trace
from process_rough_radii import evaluate, fingerprint
from process_turning_axis import axis_plan, verify_axis
from process_turning_bevels import ordinary, plan_bevels, verify_bevels
from process_turning_joints import joints
from process_turning_layout import proposed
from process_turning_native import inspect_turning,verify_turning


def _drawn(request,display):
    """Replace cached strokes with those read from the same actual view."""
    source=request['scene']
    layout=source['layout']
    by_view={v['name']:k for k,v in layout.items()}
    require(len(layout)==len(by_view),'原生视图名重复')
    annotations={k:[] for k in layout}
    for row in display.values():
        if row.get('t')!=4:
            continue
        require(row.get('view') in by_view,'尺寸未在原生视图清单中')
        if row['type']==5:
            continue
        annotations[by_view[row['view']]].append(row)
    return dict(request,scene=dict(source,annotations=annotations))


def _radius_inputs(option,rounds):
    from math import isfinite
    from process_slot_layout import _box, _clear
    fields(option,('frame','usable'),('specs','metrics'))
    require(rounds,'本轮廓没有待标圆角')
    require(_clear(_box(option['usable']),_box(option['frame']),()),
            '圆角选位范围超出本张图框')
    specs=option.get('specs',[])
    require(isinstance(specs,list),'圆角要求需按实体面登记')
    used=set()
    for q in specs:
        fields(q,('face','requirement'))
        n=q['face']
        require(type(n) is int and n in rounds and n not in used and
                isinstance(q['requirement'],str) and q['requirement'].strip(),
                '圆角要求需对应唯一实际圆角')
        used.add(n)
    if 'metrics' in option:
        metrics=option['metrics']
        fields(metrics,('advance','height','arrow','arrow_width','shelf','tail'))
        require(all(type(v) in (float,int) and isfinite(v) and v>0 for v in metrics.values()),
                '圆角标注样式无效')


def _stock_inputs(spec,request,profile):
    from process_rough_limits import GRADE
    from process_turning_lands import _request
    fields(spec,('gap','basis'),('deferred','minimums','route','reserve_policy','diameter_cards'))
    if 'reserve_policy' in spec:
        from process_stock_review import validate_anchor
        validate_anchor(spec['reserve_policy'],profile)
    if 'route' in spec:
        from process_turning_scope import validate
        validate(spec['route'])
    gap=spec['gap']
    require(gap['stage_digest']==request['profile']['model_digest'] and
            gap['stage_config']==request['profile']['config'],'实面检查来源不属于本次工序模型')
    require(spec['basis']==GRADE,'请核实本张图框的未注尺寸公差标准、版次与等级')
    _request(spec.get('minimums',()),{q['face']:q for q in profile['profile']})
    require(isinstance(spec.get('deferred',[]),list),'暂留直段按本序实际位置列出')


def _nominal(job,plan=None):
    """Prove stock coverage before attempting the first native dimension."""
    if 'verify' not in job:
        return []
    from process_turning_scope import registered
    from process_deferred_cone import deferred_cone
    spec=job['verify']
    profile,measured=registered(job['request']['profile'],spec['gap'])
    if profile is None:
        return [dict(q,step='nominal') for q in measured['checkpoints']]
    issues=[]
    route={}
    if 'route' in spec:
        from process_turning_scope import inspect
        route=inspect(profile,spec['route'],spec['gap'])
        if plan is not None:
            plan['route']=route
        issues.extend(dict(q,step='route') for q in route['checkpoints'])
    used=set()
    for i,target in enumerate(spec.get('deferred',[])):
        item=deferred_cone(dict(profile=job['request']['profile'],gap=spec['gap'],deferred=target))
        key=item['side'],tuple(item['station_interval_mm']),item['stage_diameter_mm']
        require(key not in used,'同一推迟加工的直段重复')
        used.add(key)
        issues.extend(dict(p,step='deferred',index=i) for p in item['checkpoints'])
    if 'diameter_cards' in spec and not issues:
        from process_stock_schedule import before_drawing
        cards=before_drawing(spec['diameter_cards'],profile,job['request']['profile'],
                             spec['gap'],used,route,spec['basis'])
        if plan is not None:
            plan['diameter_cards']=cards
        issues.extend(dict(q,step='diameter_cards') for q in cards['checkpoints'])
    return issues


def _layout_request(job):
    """Predict the full visible quantity before choosing the chain side."""
    request=job['request']
    paper=request['paper']
    require('bevel_shelves' not in paper,'倒角占位由本序实际轮廓产生')
    if 'bevel_rule' not in job:
        return request
    from process_chamfer_groups import callouts
    from process_slot_layout import style
    profile=trace(request['profile'])
    if profile['has_internal']:
        return request
    rule=job['bevel_rule']
    view=request['scene']['layout'][request['view']]
    groups=callouts(profile,ordinary(profile,rule),view['scale'],style(paper['style'])['height'],
                    rule.get('grouping','auto'))
    return dict(request,paper=dict(paper,bevel_shelves=[g['faces'] for g in groups]))


def _preview(job):
    fields(job,('request',),('bevel_rule','radius','extension_mm','verify','parting'))
    request=_layout_request(job)
    layout=proposed(request)
    axes=axis_plan(request,extension_mm=job.get('extension_mm'))
    profile=trace(request['profile'])
    corners=[q for q in profile['profile'] if q['kind']==4003]
    rounds=[q['face'] for q in profile['profile'] if q['kind']==4005]
    require(not corners or 'bevel_rule' in job,
            '模型有锥面，须先区分本序一般倒角、功能引导面与后序锥面')
    c=ordinary(profile,job['bevel_rule']) if 'bevel_rule' in job else None
    if c is not None:
        from process_chamfer_groups import callouts
        c['callouts']=callouts(profile,c,layout['scale'],layout['style']['height'],
                               job['bevel_rule'].get('grouping','auto'))
    if 'radius' in job:
        _radius_inputs(job['radius'],rounds)
        if 'metrics' in job['radius']:
            require(abs(job['radius']['metrics']['tail']-layout['style']['tail'])<.001,
                    '半径箭头尾线应与本次实际图纸设置一致')
    if 'verify' in job:
        _stock_inputs(job['verify'],request,profile)
    plan=dict(linear=layout,axis=axes,bevels=c,rounds=rounds,
                view=layout['view'],model_digest=request['profile']['model_digest'],
                config=request['profile']['config'],needs_display=bool(rounds or corners))
    if 'parting' in job:
        from process_turning_length import length_at_cut
        plan['parting']=length_at_cut(job['parting'],profile,layout['dimensions'])
    return plan


def _unresolved(job,plan):
    length=plan.get('parting',{})
    return [dict(v,step='parting') for v in length.get('checkpoints',())]+_nominal(job,plan)


def _radius(job,request):
    from process_radius_candidates import style
    options=job.get('radius',{})
    scene,view=request['scene'],request['view']
    metrics=options.get('metrics')
    tail=request['paper']['style']['tail']
    if metrics is None:
        metrics=style(scene['annotations'][view],tail=tail)
    require(abs(tail-metrics['tail'])<.001,'半径箭头的尾线长度与本图文档属性不符')
    return dict(scene=scene,view=view,metrics=metrics,specs=options.get('specs',[]))


def _recheck(job,plan,proof,display,expected):
    request=_drawn(_layout_request(job),display)
    profile=request['profile']
    view=plan['view']
    key=request['view']
    output={}
    issues=[]

    def check(label,method,*args,**options):
        try:
            v=method(*args,**options)
            output[label]=v
            if not v['complete']:
                sample=v.get('checkpoints') or [dict(kind='incomplete',detail=str(v.get('change',[])))]
                issues.extend(dict(p,step=label) for p in sample)
        except (KeyError,TypeError,ValueError,IndexError,AttributeError,OverflowError) as err:
            issues.append(dict(step=label,kind='native_readback',view=view,detail=str(err)))

    check('linear',inspect_turning,request,proof,display)
    check('axis',verify_axis,request,proof,extension_mm=job.get('extension_mm'))
    drawing=dict(proof=proof,display=display,stage=request['stage'],units=request['units'],
                 station_rule=request['station_rule'],profile=profile,faces=profile['faces'],
                 axis=trace(profile)['axis'],view=view)
    linked=output.get('linear',{}).get('complete',False)
    if linked:
        check('joints',joints,drawing,key)
    if not plan['rounds'] or not linked:
        from process_turning_tips import clearance
        check('arrows',clearance,display,view)
    if 'parting' in job:
        from process_turning_length import length_at_cut
        check('parting',length_at_cut,job['parting'],trace(profile),plan['linear']['dimensions'],
              binding=output['linear']['bindings'] if linked else None)
    radius=None
    if linked and plan['rounds']:
        radius=_radius(job,request)
    if radius is not None and expected is not None:
        radius['expected']=expected
    if linked and plan['bevels'] is not None:
        check('bevels',verify_bevels,request,job['bevel_rule'],proof,display)
    if linked and plan['rounds']:
        check('radii',evaluate,dict(radius,report=profile,stage=request['stage'],
                                   units=request['units'],proof=proof,display=display))
    elif not plan['rounds'] and expected:
        issues.append(dict(step='radii',kind='unexpected_radius_plan',view=view))
    for name,row in display.items():
        if row['t']!=4:
            continue
        typ=row['type']
        if (typ not in (2,5,10,11,12) or row.get('view')!=view or
                (typ==10 and not plan['bevels']) or (typ==5 and not plan['rounds'])):
            issues.append(dict(step='scope',kind='unexpected_dimension',name=row['name'],view=row.get('view')))
    if not issues and 'selection' in plan['linear']:
        from process_turning_choices import verify_choice
        check('selection',verify_choice,trace(profile),request['station_rule'],
              plan['linear']['selection'],output)
    if issues and 'verify' in job:
        # A display error must not hide a separate stock shortfall.
        try:
            issues.extend(_nominal(job))
        except (KeyError,TypeError,ValueError,IndexError,AttributeError,OverflowError) as e:
            issues.append(dict(step='nominal',kind='stock_evidence',detail=str(e)))
    if not issues and 'verify' in job:
        from process_rough_limits import rough_limits
        from process_turning_lands import from_checked
        spec=job['verify']
        inputs=dict(drawing=drawing,**{n:v for n,v in spec.items() if n!='minimums'})
        if plan['rounds']:
            inputs['radius_scene']=radius
        if plan['bevels'] is not None:
            inputs['bevel_rule']=job['bevel_rule']
        check('limits',rough_limits,inputs)
        if not issues:
            check('lands',from_checked,profile,output['limits'],spec.get('minimums',()))
    return output,issues


def turn_layout(job):
    """Read-only plan or full recheck. Saving and reopening remain with ReleaseWorkflow."""
    status=dict(released=False,approved=False,complete=False,status='hold')
    try:
        require(isinstance(job,dict),'缺少本次粗车图任务')
        proofs=('proof','display','expected')
        plan=_preview({k:v for k,v in job.items() if k not in proofs})
        if not any(k in job for k in proofs):
            issues=_unresolved(job,plan)
            return dict(status,complete=not issues,status='hold' if issues else 'plan_only',
                        plan=plan,checkpoints=issues)
        require('proof' in job and 'display' in job,'复开须同时提供关联证据和显示数据')
        out,issues=_recheck(job,plan,job['proof'],job['display'],job.get('expected'))
        result=dict(status,complete=not issues,status='hold' if issues else 'review_only',
                    checks=out,checkpoints=issues,plan=plan)
        if 'verify' in job:
            limits=out.get('limits',{})
            result['stock_status']=limits.get('stock_status','not_evaluated')
            result['stock_attention']=limits.get('stock_review',{}).get('attention',[])
        if issues:
            required=['linear','axis','joints']
            if 'selection' in plan['linear']:
                required.append('selection')
            if plan['bevels'] is not None:
                required.append('bevels')
            if plan['rounds']:
                required.append('radii')
            if 'verify' in job:
                required.extend(['limits','lands'])
            result['pending']=[name for name in required if name not in out
                               and not any(v['step']==name for v in issues)]
        return result
    except (ValueError,KeyError,TypeError,IndexError,AttributeError,OverflowError) as exc:
        return dict(status,checkpoints=[dict(step='plan',detail=str(exc))])


def _shown(batch):
    """Use the measured line and glyph runs, including native arrow orientations."""
    from process_slot_native import _appearance
    display={}
    for view in batch.b.V.values():
        for a in view.GetAnnotations or ():
            if a.GetType!=4:
                continue
            value=_appearance(a,view.GetName2,batch.api['call'])
            value['arrow']=a.GetSpecificAnnotation.ArrowSide
            display[str(len(display))]=value
    return display


def _actual(batch,model):
    from turret_proof import take
    return take(batch.m,Path(model.GetPathName),batch.api['call']),_shown(batch)


def _sheet_notes(doc):
    """A blank view has no dimensions for the native proof collector yet."""
    rows=[]
    for note in doc.GetFirstView.GetNotes or ():
        a=note.GetAnnotation
        if a.GetType==6:
            rows.append(dict(kind=6,text=note.GetText,visible=a.Visible,name=a.GetName,view=''))
    return dict(auxiliary=rows)


def apply_profile(batch,job,*,refresh,capture=None,typeface=None,expected=None,final_capture=None):
    """Build or verify dimension, axis and radius associations, without saving.

    refresh(m) regenerates native display. capture(m) returns a fresh BMP of
    the current sheet after all other marks, including the view labels. The
    final_capture(m), when supplied, returns a separate (BMP path, physical
    frame) for final glyph checks, including on reuse. The calling host owns
    the registered scratch copy, notes and release checks.
    Return a fresh report for reuse, never append over a partial or edited job.
    """
    from process_turning_native import _live,apply_turning
    from process_turning_axis import apply_axis
    from process_turning_bevels import apply_bevels
    from process_radius_native import apply_radii

    require(final_capture is None or callable(final_capture),'缺少印字复核图像采集方法')
    plan=_preview(job)
    request=_layout_request(job)
    _,model,existing=_live(batch,request,plan)
    doc=batch.m

    def finish(written,targets):
        from process_radius_restore import recoverable,restore
        def read():
            if final_capture is not None:
                from process_printed_ink import final_readback
                proof,display,ink=final_readback(batch,final_capture,lambda:_actual(batch,model))
            else:
                proof,display=_actual(batch,model)
            result=turn_layout(dict(job,proof=proof,display=display,expected=targets))
            if result['complete'] and final_capture is not None:
                result['checks']['ink']=ink
                if not ink['complete']:
                    result.update(status='hold',complete=False)
                    result['checkpoints'].extend(dict(c,step='ink') for c in ink['checkpoints'])
            return dict(result,written=written,expected=targets),display
        checked,display=read()
        work=recoverable(checked,targets)
        if not work:
            return checked
        drawn=_drawn(request,display)
        radius=dict(stage=request['stage'],units=request['units'],report=request['profile'],
                    **_radius(job,drawn))
        return restore(batch,radius,work,refresh,lambda:read()[0])

    if existing:
        return finish(0,expected)
    pending=[dict(view=other.GetName2,name=a.GetName,kind=a.GetType)
             for other in batch.b.V.values() for a in other.GetAnnotations or () if a.GetType in (4,15)]
    issues=([dict(step='scope',kind='partial_existing',items=pending)] if pending else _unresolved(job,plan))
    if issues:
        return dict(status='hold',complete=False,written=0,approved=False,released=False,
                    plan=plan,checkpoints=issues)

    require(expected is None,'新建前请勿混入其他工程图的落点记录')
    require(not plan['rounds'] or ('radius' in job and callable(capture)),
            '自动圆角选位需要本次图框、可用区域和显示采集')
    require(callable(refresh),'需要工作图原生刷新方法')
    if plan['rounds']:
        require(not job['radius'].get('specs'),'有附加要求的圆角需保留原生要求，不能直接套用普通圆角')
    if plan['bevels'] is not None:
        from process_chamfer_check import _general
        _general(trace(request['profile']),_sheet_notes(doc),job['bevel_rule'])
        # Confirm every extra C view and label can be planned before writing.
        plan_bevels(request,job['bevel_rule'])
    # Tail lengths and centre overshoot apply at document level. Do not
    # adjust existing marks on another drawing sheet as a side effect.
    require(len(doc.GetSheetNames)==1,'需要单张已建视图的工作副本')
    tail=plan['linear']['style']['tail']
    require(doc.Extension.SetUserPreferenceDouble(26,0,.001*tail) and
            abs(1000*doc.Extension.GetUserPreferenceDouble(26,0)-tail)<.001,
            '未能应用本张图的尺寸线外伸长度')
    new=apply_turning(batch,request,typeface=typeface)
    count=new['written']
    if not plan['linear']['section']:
        # Recreate silhouettes after the actual diameter dimensions appeared.
        refresh(doc)
        batch.read()
    axis=apply_axis(batch,request,extension_mm=job.get('extension_mm'))
    count+=axis['written']
    refresh(doc)
    batch.read()
    proof,display=_actual(batch,model)
    verify_turning(request,proof,display)
    verify_axis(request,proof,extension_mm=job.get('extension_mm'))
    if plan['bevels'] is not None:
        base=_drawn(request,display)
        cut=apply_bevels(batch,base,job['bevel_rule'],typeface=typeface)
        count+=cut['written']
        if cut['written']:
            refresh(doc)
            batch.read()
            proof,display=_actual(batch,model)
            verify_bevels(base,job['bevel_rule'],proof,display)
    targets=None
    if plan['rounds']:
        blank=_drawn(request,display)
        bmp=Path(capture(doc))
        radius=dict(stage=request['stage'],units=request['units'],report=request['profile'],
                    bitmap_sha256=fingerprint(bmp),frame=job['radius']['frame'],
                    usable=job['radius']['usable'],**_radius(job,blank))
        added=apply_radii(batch,radius,bmp)
        count+=added['written']
        if not added['complete']:
            return dict(status='hold',complete=False,written=count,approved=False,released=False,
                        plan=plan,checkpoints=added['checkpoints'])
        targets=added['placements']
        refresh(doc)
        batch.read()
    return finish(count,targets)
