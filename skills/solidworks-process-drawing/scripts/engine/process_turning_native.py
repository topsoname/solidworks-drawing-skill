"""Write authorized turning sizes on a registered scratch DrawingBatch.

The caller owns the model, template, views and release workflow. Resolve every
entity before writing. If an existing drawing differs, never paper over it
with another set of dimensions. Do not save a failed scratch attempt.
"""
from math import dist, isclose, pi
from pathlib import Path

from process_chain import require
from process_compare import geometry_signature
from process_diameter_check import check_diameters, _cylinder
from process_printed_size import printed_sizes
from process_rough_contour import trace
from process_rough_radii import fingerprint
from process_rough_stations import _plane, readback
from process_slot_native import _appearance
from process_turning_controls import planes_of
from process_turning_layout import proposed


def _same(a,b):
    return len(a)==len(b) and dist(a,b)<.0002


def _ends(a,b):
    return len(a)==len(b)==2 and any(_same(a[0],b[i]) and _same(a[1],b[1-i]) for i in (0,1))


def _support(face,live):
    kind,area,bounds=face['code']
    if live[:2]!=['face',kind] or not _same(live[3],bounds):
        return False
    if not isclose(area,live[2],rel_tol=3.e-6,abs_tol=.003):
        return False
    params=face['props'] if kind==4001 else [x*.001 for x in face['props']]
    return _same(params,live[4])


def _match(obj,ref,profile):
    if ref['kind']=='silhouette':
        face=profile['by_id'][ref['face']]
        return (len(obj)==6 and obj[:2]==['silhouette',3001] and face['code'][0]==4003
                and _ends(obj[2:4],ref['ends']) and _support(face,obj[5]))
    if obj[0]!='edge' or len(obj)!=3:
        return False
    curve=obj[1]
    axis=profile['axis']
    if ref['kind']=='circle':
        return (curve[0]=='circle' and _same(curve[1],ref['center'])
                and abs(abs(curve[2][axis])-1.)<1.e-6
                and all(abs(p)<1.e-6 for j,p in enumerate(curve[2]) if j!=axis)
                and abs(curve[3]-ref['radius'])<.0001 and abs(curve[4]-2*pi)<.00001
                and len(obj[2])==2 and all(sum(_support(profile['by_id'][j],s) for s in obj[2])==1
                    for j in ref['adjacent']))
    if curve[0]!='line' or not _ends(curve[1:],ref['ends']):
        return False
    face=profile['by_id'][ref['face']]
    if face['code'][0]==4003:
        cones=[s for s in obj[2] if s[:2]==['face',4003]]
        return (len(cones)==1 and _same([x*.001 for x in face['props']],cones[0][4])
                and any(isclose(face['code'][1]*part,cones[0][2],rel_tol=.000003,abs_tol=.003)
                        for part in (.5,1.)))
    if face['code'][0]==4002:
        _cylinder(obj,axis,profile['origin'],face['props'][6])
        return True
    other=[j for j in range(3) if j!=axis]
    selected=_plane(obj,profile['planes'],axis,other,profile['origin'])
    return selected['face']==ref['face']


def _check_targets(actual,op,profile):
    refs=list(op['targets'])
    require(len(actual)==len(refs),'尺寸实际关联数量不同')
    for obj in actual:
        candidates=[i for i,ref in enumerate(refs) if _match(obj,ref,profile)]
        require(len(candidates)==1,'原生尺寸未指向指定台肩、实际圆边或截断母线')
        refs.pop(candidates[0])


def _shape(request):
    raw=request['profile']
    profile=trace(raw)
    profile.update(planes=planes_of(profile),by_id={r['j']:r for r in raw['faces']})
    return profile


def _size_identity(item):
    return ('d',item['face']) if 'face' in item else ('a',*item['faces'])


def _read_jogs(segments,op):
    """Follow both real witness paths from model station through jog to tip."""
    k=op['direction']
    tol=.003
    paths=[]
    for s in segments:
        require(isinstance(s,(list,tuple)) and len(s)==6,'缺少尺寸界线显示段')
        p,q=(s[k],s[1-k]),(s[3+k],s[4-k])
        paths.extend(((p,q),(q,p)))
    diagonals=0
    for a,b in paths[::2]:
        if min(abs(a[j]-b[j])for j in (0,1))>tol:diagonals+=1
    require(diagonals==2 and len(op['jogs'])==len(op['tips'])==2,'内凹尺寸的双侧折弯数量变化')
    shift=op['shift']
    for tip,leg in zip(op['tips'],op['jogs']):
        x,y=tip[k],tip[1-k]
        sloped=[(a,b)for a,b in paths if abs(b[0]-x)<tol and abs(a[0]-(x-shift))<tol
                and abs(abs(a[1]-b[1])-(leg['stop']-leg['start']))<tol
                and (a[1]-b[1])*(b[1]-y)>0.]
        require(len(sloped)==1,'内凹尺寸界线没有按对应台肩折向箭头')
        a,b=sloped[0]
        first=[p for p,q in paths if dist(q,a)<tol and abs(p[0]-a[0])<tol
               and abs(abs(p[1]-a[1])-leg['start'])<tol and (p[1]-a[1])*(a[1]-b[1])>0]
        last=[q for p,q in paths if dist(p,b)<tol and abs(q[0]-x)<tol
              and min(q[1],b[1])-tol<=y<=max(q[1],b[1])+tol]
        require(len(first)==len(last)==1,'尺寸界线的起段、折点或箭头处断开')


def _read_position(entry,op,st):
    if op.get('jogs'):
        _read_jogs(entry['dd']['segs'],op)
    k=op['direction']
    if op['role']!='diameter':
        require(entry.get('prefix','')==op.get('prefix',''),'轴向数量前缀与本次排版不一致')
    require(_same(op['position_mm'],entry['position'][:2]),'复开后原生尺寸标注位置变化')
    if 'arrow' in entry:
        require(type(entry['arrow']) is int and entry['arrow'] in (int(op['outside']),3),
                '尺寸箭头内外属性与本次排版不符')
    if 'diameter_ink' in op:
        ink=op['diameter_ink']
        mark,digits=entry['dd']['display']
        p,q=mark[2],digits[2]
        start=p[k]+ink['leading_mm']
        end=q[k]+len(digits[0])*st['advance']-ink['trailing_mm']
        limit=max(t[k] for t in op['tips'])-st['arrow']
        require(mark[0]=='<MOD-DIAM>' and 'Φ'+digits[0]==op['text'] and
                all(abs(t[3]-k*pi/2)<.0001 for t in (mark,digits)) and
                abs(q[1-k]-p[1-k])<.003 and abs(q[k]-p[k]-ink['symbol_mm'])<.003 and
                abs(start-ink['baseline']-ink['clearance_mm'])<.005 and
                abs(limit-end-ink['clearance_mm'])<.005,
                '内标直径实际字宽、方向或轴线与箭底余隙变化')
    heads=sorted(entry['dd']['arrows'],key=lambda h:h[k])
    require(len(heads)==2 and all(abs(t[1]-st['height'])<.005 for t in entry['dd']['display']),
            '箭头数或原生字高变化')
    for i,(head,tip,style) in enumerate(zip(heads,op['tips'],op['heads'])):
        require(dist([v*1000 for v in head[:2]],tip)<.003 and int(head[8])==style,
                '原生端点或共端圆点未保持')
        if style==1:
            sign=(1-2*i)*(-1 if op['outside'] else 1)
            require(abs(head[3+k]-sign)<.0001 and abs(head[4-k])<.0001,'原生尺寸箭头方向不符')


def _scope(op):
    """Name the actual controlled span, not just its possibly repeated dimension value."""
    return {k:op[k] for k in ('role','text','faces','face','ends','side','position_mm') if k in op}


def _pin(error,view,rows,records,ops,profile):
    issue=dict({'view':view},**error)
    label=rows.get(error.get('key'),{})
    if label.get('name'):
        issue.update(name=label['name'],view=label.get('view',view))
    name=issue.get('name')
    # Derive the likely affected physical control only from an exact binding.
    # Never attach a broken annotation to the nearest or equally sized feature.
    if issue['view']==view and name in records:
        choices=[]
        for op in ops:
            try:
                _check_targets(records[name]['targets'],op,profile)
                choices.append(op)
            except (ValueError,KeyError,IndexError,TypeError,AttributeError,OverflowError):
                continue
        if len(choices)==1:
            issue['control']=_scope(choices[0])
    return issue


def inspect_turning(request,proof,display):
    """Read all available linear bindings. Keep the failed control and any downstream effects."""
    plan=proposed(request)
    profile=_shape(request)
    view=plan['view']
    raw=request['profile']
    submitted=request['scene']['layout'][request['view']]
    require(_same(submitted['mat'][:13],proof['views'][view]['transform'][:13]),
            '纵向视图的变换与原计划有差异')
    data=dict(stage=request['stage'],units=request['units'],proof=proof,display=display)
    marks=printed_sizes(data)
    axial=readback(dict(data,profile=raw,faces=raw['faces'],axis=profile['axis'],view=view,
                        station_rule=request['station_rule']))
    diameters=check_diameters(profile,proof,display,view,marks['sizes'],
                              mode=request['station_rule'].get('diameter_groups','auto'))
    records={r['name']:r for r in proof['records'] if r['kind']==4 and r['view']==view
             and r['dimension']['type'] in (2,11,12)}
    controls=plan['dimensions']
    def identify(item):
        return _pin(item,view,display,records,controls,profile)
    errors=[identify(q) for q in marks['checkpoints']]
    known={row.get('name') for row in errors if row.get('name')}
    secondary=[]
    for link in axial['checkpoints']+diameters['checkpoints']:
        if link.get('view',view)==view and link.get('name') in known:
            secondary.append(link)
        elif link['kind'] in ('missing_span','unlocated_station','direct_missing','diameter_missing'):
            secondary.append(link)
        else:
            errors.append(identify(link))
    by_name={d['name']:d for d in display.values() if d.get('view',view)==view and d['t']==4}
    # This writer planned exactly one longitudinal view. A dimension in
    # a separate view must never satisfy a missing local annotation by name.
    for d in axial['measurements']:
        if d.get('view',view)!=view and not d['reference'] and 'representative' not in d:
            errors.append(dict(kind='unplanned_view',view=d['view'],name=d['name'],faces=d['faces']))
    observed={_size_identity(d):d['name'] for d in axial['measurements']+diameters['measurements']
              if d.get('view',view)==view and not d.get('reference') and 'representative' not in d}
    result=[]
    missing=[]
    for op in controls:
        identity=_size_identity(op)
        if identity not in observed:
            missing.append(dict(kind='missing_control',view=view,control=_scope(op)))
            continue
        name=observed.pop(identity)
        if name in known:
            continue
        try:
            record=records.pop(name)
            _check_targets(record['targets'],op,profile)
            _read_position(by_name[name],op,plan['style'])
        except (ValueError,KeyError,IndexError,TypeError,AttributeError,OverflowError) as e:
            errors.append(dict(view=view,kind='control_readback',name=name,control=_scope(op),detail=str(e)))
            continue
        result.append(dict(name=name,view=request['view'],operation=op))
    if not errors:
        errors.extend(missing)
    else:
        secondary.extend(missing)
    if not errors and secondary:
        errors,secondary=secondary,[]
    if not errors and (observed or records or len(result)!=len(controls)):
        errors.append(dict(view=view,kind='unexpected_controls',names=sorted(records)))
    if errors:
        return dict(complete=False,bindings=result,plan=plan,checkpoints=errors,affected=secondary)
    verified=dict(complete=True,bindings=result,plan=plan)
    if 'selection' in plan:
        # The live display and the saved drawing can use different local
        # lookup keys for the same SW dimension. Persist the native view
        # and name, not the caller's transient enumeration index.
        def identified(rows):
            return [dict(d,key=d['view']+'/'+d['name']) for d in rows]
        verified['observed']=dict(printed=identified(marks['sizes']),axial=axial['measurements'],
                                  diameter=identified(diameters['measurements']))
    return verified


def verify_turning(request,proof,display):
    """Fail before changing a drawing if even one original control cannot be verified."""
    out=inspect_turning(request,proof,display)
    require(out['complete'],'原生标注内容或测量面复核失败 '+str(out.get('checkpoints',[])[:2]))
    return out


def _live(batch,request,plan):
    batch.api['require_copy'](batch.m)
    require(not batch.m.IsOpenedReadOnly,'工序图副本不可写')
    key=request['view']
    view=batch.b.V[key]
    model=view.ReferencedDocument
    snapshot=request['scene']['layout'][key]
    raw=request['profile']
    require(view.GetName2==plan['view'] and view.Type==snapshot['type'] and model is not None
            and view.ReferencedConfiguration==model.ConfigurationManager.ActiveConfiguration.Name==raw['config']
            and fingerprint(model.GetPathName)==raw['model_digest']
            and geometry_signature(batch.faces)==geometry_signature(raw['faces']),'当前模型、配置或实际面已变化')
    require(dist(snapshot['mat'][:13],list(view.ModelToViewTransform.ArrayData)[:13])<2.e-7,
            '当前纵向视图方向或比例已改变')
    batch.read()
    existing=[]
    for vw in batch.b.V.values():
        for a in vw.GetAnnotations or ():
            if a.GetType!=4:
                continue
            di=a.GetSpecificAnnotation
            require(a.Visible==1 and not a.IsDangling and not di.GetOverride,'尺寸悬空、隐藏或被替代')
            if di.Type2 not in (5,10):
                require(vw.GetName2==view.GetName2 and di.Type2 in (2,11,12),
                        '已有其他类型或其他视图标注，请先核对本序范围')
                existing.append(a)
    return view,model,existing


def _edge(batch,key,body,ref):
    if ref['kind']=='cut':
        found=[i for i,g in batch.b.G[key].items() if g[1]=='l' and _ends(g[8:10],ref['ends'])]
        require(len(found)==1,'从当前剖视图未能唯一重取真实直边')
        return batch.verify_edge(key,found[0])
    found=[]
    for edge in body:
        curve=edge.GetCurve
        if curve.Identity!=3002:
            continue
        p=curve.CircleParams
        if (abs(p[6]*1000-ref['radius'])>.0001 or
                not _same([v*1000 for v in p[:3]],ref['center']) or
                abs(abs(p[3+ref['axis']])-1)>1.e-7):
            continue
        cp=edge.GetCurveParams3
        if abs(abs(cp.UMaxValue-cp.UMinValue)-2*pi)<1.e-7:
            found.append(edge)
    require(len(found)==1,'当前实体缺少唯一同轴整圆')
    return found[0]


def _pick(batch,view,op,entities,profile,geom):
    import association_guard as guard
    doc=batch.m
    doc.ClearSelection2(True)
    require(doc.ActivateView(view.GetName2),'无法激活纵向视图')
    sm=doc.SelectionManager
    for i,(edge,ref) in enumerate(zip(entities,op['targets'],strict=True)):
        if ref['kind']=='circle':
            selection=sm.CreateSelectData
            selection.View=view
            require(edge.Select4(bool(i),selection),'未能在当前投影选择圆边')
        else:
            guard.select(doc,view,edge,bool(i))
        require(sm.GetSelectedObjectCount2(-1)==i+1 and sm.GetSelectedObjectType3(i+1,-1)==1
                and sm.GetSelectedObjectsDrawingView2(i+1,-1).GetName2==view.GetName2
                and _match(geom.target(sm.GetSelectedObject6(i+1,-1)),ref,profile),
                '实际选中对象、视图或邻面不符')


def _heads(di,ann,op):
    if 3 not in op['heads']:
        return
    dd=ann.GetDisplayData
    require(dd.GetArrowHeadCount==2,'缺少原生箭头')
    order=[]
    for i in (0,1):
        h=dd.GetArrowHeadAtIndex(i)
        candidates=[j for j,p in enumerate(op['tips']) if dist([q*1000 for q in h[:2]],p)<.003]
        require(len(candidates)==1 and candidates[0] not in order and int(h[8])==1,
                '端点预先指定了其他样式或不在实际接点')
        order.append(candidates[0])
    require(di.SetArrowHeadStyle2(False,*(op['heads'][j] for j in order)),'无法建立原生接点')


def _read_leg(di,index):
    import pythoncom as com
    from win32com.client import VARIANT
    fields=[VARIANT(com.VT_BYREF|com.VT_BOOL,False)]
    fields.extend(VARIANT(com.VT_BYREF|com.VT_R8,0.)for _ in range(3))
    if not di.GetJogParameters(index,*fields) or not fields[0].value:
        return None
    return [f.value for f in fields[1:]]


def _place_jogs(di,op,redraw,read=_read_leg):
    """A busy display may report Jogged with all three offsets still zero."""
    wanted=[[q['start']*.001,q['stop']*.001,op['shift']*.001]for q in op['jogs']]
    require(len(wanted)==2,'内凹尺寸需核实两条尺寸界线')
    def matches(i):
        current=read(di,i)
        return current is not None and dist(current,wanted[i])<1.e-8
    for i,values in enumerate(wanted):
        di.SetJogParameters(i,True,*values)
        if not matches(i):
            redraw()
            di.SetJogParameters(i,True,*values)
            require(matches(i),'内凹尺寸界线偏移或折弯未生效')
    require(all(matches(i)for i in (0,1)),'设置第二条折弯后第一条界线发生变化')


def _insert(batch,op,profile,geom,st,face):
    doc=batch.m
    x,y=[v*.001 for v in op['position_mm']]
    method=doc.AddHorizontalDimension2 if op['direction']==0 else doc.AddVerticalDimension2
    di=method(x,y,0.)
    doc.ClearSelection2(True)
    require(di is not None and di.Type2 in (2,11,12) and not di.GetOverride and not di.IsHoleCallout,
            '未能建立原生轴向或直径标注')
    ann=di.GetAnnotation
    prefix=op.get('prefix','')+('<MOD-DIAM>' if op['role']=='diameter' else '')
    if prefix and di.GetText(1) in ('','<MOD-DIAM>') and di.GetText(1)!=prefix:
        di.SetText(1,prefix)
    require(di.GetText(1)==prefix and not di.GetText(2),'新尺寸包含额外的前后缀')
    fmt=ann.GetTextFormat(0)
    if face:
        fmt.TypeFaceName=face
    fmt.CharHeight=st['height']*.001
    require(ann.SetTextFormat(0,False,fmt),'原生标注未能使用指定字高')
    if op.get('jogs'):
        def redraw():
            call=batch.api['call']
            call(ann.GetDisplayData)
            call(doc.GraphicsRedraw2)
        _place_jogs(di,op,redraw)
    di.CenterText=False
    di.ArrowSide=int(op['outside'])
    ann.SetPosition2(x+.00008,y,0.)
    ann.SetPosition2(x,y,0.)
    _heads(di,ann,op)
    require(ann.Visible==1 and not ann.IsDangling and ann.GetAttachedEntityCount3==len(op['targets'])
            and abs(di.GetDimension2(0).SystemValue*1000-op['value_mm'])<.0001,'尺寸关联或量取结果异常')
    _check_targets([geom.target(v) for v in ann.GetAttachedEntities3 or ()],op,profile)
    return ann


def apply_turning(batch,request,*,typeface=None):
    """Call once after projection, and once after display regeneration to verify reuse."""
    from turret_proof import _Geometry, take
    plan=proposed(request)
    profile=_shape(request)
    key=request['view']
    view,model,existing=_live(batch,request,plan)
    call=batch.api['call']
    if existing:
        actual={}
        for vw in batch.b.V.values():
            for ann in vw.GetAnnotations or ():
                if ann.GetType==4:
                    row=_appearance(ann,vw.GetName2,call)
                    row['arrow']=ann.GetSpecificAnnotation.ArrowSide
                    actual[str(len(actual))]=row
        proof=take(batch.m,Path(model.GetPathName),call)
        return dict(verify_turning(request,proof,actual),written=0)
    geom=_Geometry(view.GetName2,call)
    bodies=model.GetBodies2(0,False)
    require(len(bodies)==1,'仅处理单实体回转件')
    circular=tuple(call(bodies[0].GetEdges)) if not plan['section'] else ()
    selections=[]
    marked=[]
    try:
        for op in plan['dimensions']:
            refs=[_edge(batch,key,circular,r) for r in op['targets']]
            _pick(batch,view,op,refs,profile,geom)
            selections.append((op,refs))
        for op,refs in selections:
            _pick(batch,view,op,refs,profile,geom)
            ann=_insert(batch,op,profile,geom,plan['style'],typeface)
            marked.append(dict(name=ann.GetName,view=key,operation=op))
            batch.record('turning_dimension',key,ann.GetName,op)
    finally:
        batch.m.ClearSelection2(True)
        batch.read()
    return dict(complete=False,plan=plan,bindings=marked,written=len(marked),needs_readback=True)
