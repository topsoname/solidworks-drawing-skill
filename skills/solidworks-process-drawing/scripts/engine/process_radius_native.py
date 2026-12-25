"""Create the planned native radius dimensions only in a registered process drawing.

The caller owns the working copy, rebuild, and ReleaseWorkflow. Do not save on
failure. On repeated calls accept already-correct references without rewriting them.
"""
from process_chain import require
from process_compare import geometry_signature
from process_radius_check import _match_arc, _near
from process_rough_radii import _basis, evaluate, fingerprint


def _live(batch,job):
    report,scene,key,data=_basis(job)
    view=scene['layout'][key]
    batch.api['require_copy'](batch.m)
    require(not batch.m.IsOpenedReadOnly,'工序工程图工作副本不可写')
    vw=batch.b.V[key]
    model=vw.ReferencedDocument
    require(model is not None and view['name']==vw.GetName2 and
            vw.ReferencedConfiguration==report['config']==model.ConfigurationManager.ActiveConfiguration.Name
            and fingerprint(model.GetPathName)==report['model_digest'],'当前工序模型或配置不符')
    require(_near(view['mat'][:13],list(vw.ModelToViewTransform.ArrayData)[:13],.0000002)
            and view['type']==vw.Type,'视图方向、位置或比例发生变化')
    require(geometry_signature(batch.faces)==geometry_signature(report['faces']),'当前实体已改变')
    batch.read()
    active=[]
    for k,v in batch.b.V.items():
        expected={d['name']:d for d in scene['annotations'][k] if d.get('type')!=5}
        found=set()
        for a in v.GetAnnotations or ():
            if a.GetType!=4:
                continue
            di=a.GetSpecificAnnotation
            require(not di.GetOverride and not a.IsDangling and a.Visible==1,'原生标注被覆盖、悬空或隐藏')
            if di.Type2==5:
                require(k==key,'已有其他视图的半径标注')
                active.append(a)
                continue
            name=a.GetName
            require(name not in found and name in expected,'图面标注清单已改变')
            found.add(name)
            row=expected[name]
            require(di.Type2==row['type'] and
                    _near([x*1000 for x in a.GetPosition[:2]],row['position'][:2],.002) and
                    abs(di.GetDimension2(0).SystemValue*1000-row['value'])<.0005,
                    '尺寸数值或位置改变，需重新读取图面')
        require(found==set(expected),'图纸缺少预览中的原生尺寸')
    return vw,view,data,active


def _target(batch,vw,view,job,data,target):
    from turret_proof import _Geometry
    raw={f['j']:f for f in job['report']['faces']}
    geom=_Geometry(vw.GetName2,batch.api['call'])
    return _match_arc(geom.target(target),data,view['mat'],raw)


class _Miss(ValueError):
    """The view has not yielded the requested, fully verified model arc."""


def _locations(arc):
    """Try the middle, then both flanks without sampling either tangency."""
    from math import cos,sin,pi
    for degrees in (45,30,60,18,72):
        a=degrees*pi/180
        yield [c+q*arc['radius']*v for c,q,v in zip(arc['center'],arc['quadrant'],(cos(a),sin(a)))]


def _outline(batch,vw,view,job,data,p):
    m=batch.m
    sm=m.SelectionManager
    arc=p['arc']
    wanted=p['face'],p['side']
    def identify(obj):
        if obj is None or int(obj.GetCurve.Identity)!=3002:
            return None
        try:
            root,opt=_target(batch,vw,view,job,data,obj)
        except ValueError:
            return None
        return root['face'],opt['side']
    def selected():
        return (sm.GetSelectedObjectCount2(-1)==1 and sm.GetSelectedObjectType3(1,-1)==46 and
                sm.GetSelectedObjectsDrawingView2(1,-1).GetName2==vw.GetName2 and
                identify(sm.GetSelectedObject6(1,-1))==wanted)

    # This index lives for one display state and never survives a new
    # annotation. A direct hit still needs a fresh read of the selection.
    state=data.get('_probe_state',{}) if data is not None else {}
    def direct():
        matches=state['arcs'].get(wanted,())
        if len(matches)==1:
            m.ClearSelection2(True)
            dt=sm.CreateSelectData
            dt.View=vw
            return matches[0].Select2(False,dt) and selected()
        return False
    if 'arcs' in state and direct():
        return
    # A ray can hit the adjacent straight generator. Always read back
    # the support, both tangent endpoints and true model-space centre.
    tol=min(.085,.1*arc['radius'])*.001
    for x,y in _locations(arc):
        m.ClearSelection2(True)
        if m.Extension.SelectByRay(x*.001,y*.001,1.,0.,0.,-1.,tol,46,False,0,0) and selected():
            return
    if 'arcs' not in state:
        m.ClearSelection2(True)
        components=batch.api['call'](vw.GetVisibleComponents)
        require(components and len(components)==1,'回转视图的模型来源不唯一')
        arcs={}
        for edge in vw.GetVisibleEntities2(components[0],4) or ():
            key=identify(edge)
            if key is not None:
                arcs.setdefault(key,[]).append(edge)
        state['arcs']=arcs
        if direct():
            return
    raise _Miss('未能在指定视图中取得实际圆角轮廓边')


def _probe(draw,try_all,pan=None,*,replan=None):
    """Prove the preferred layout before allowing a change of representative.

    An unselectable arc can be a display sampling issue. Try the unchanged
    plan in all display states first. Neither pass changes drawing scale.
    """
    from process_outline_window import offsets
    attempts=[try_all] if replan is None else [try_all,replan]
    for index,select in enumerate(attempts):
        for ratio in (1.,1./.824,1.33,.824):
            if index or ratio!=1.:
                draw(ratio)
            try:
                select()
            except _Miss:
                continue
            return
        if pan is not None:
            for move in offsets():
                pan(move)
                try:
                    select()
                except _Miss:
                    continue
                return
    raise ValueError('未能在同一显示状态下取得整组实际圆角轮廓边')


def _pick(batch,vw,view,job,data,p):
    from association_guard import select
    m=batch.m
    m.ClearSelection2(True)
    require(m.ActivateView(vw.GetName2),'无法激活目标纵向视图')
    arc=p['arc']
    sm=m.SelectionManager
    if not data['section']:
        return _outline(batch,vw,view,job,data,p)
    key=job['view']
    matches=[i for i,g in batch.b.G[key].items() if g[1]=='c' and abs(g[5]-90.)<.001 and
             abs(g[4]-2*p['radius'])<.0001 and _near(g[2:4],arc['center']) and
             _near(g[9],arc['model_center'])]
    require(len(matches)==1,'无法从当前图中唯一重取剖切圆弧')
    edge=batch.verify_edge(key,matches[0])
    select(m,vw,edge)
    kind=1
    require(sm.GetSelectedObjectCount2(-1)==1 and sm.GetSelectedObjectType3(1,-1)==kind and
            sm.GetSelectedObjectsDrawingView2(1,-1).GetName2==vw.GetName2,'选取对象或所属视图不符')
    root,opt=_target(batch,vw,view,job,data,sm.GetSelectedObject6(1,-1))
    require(root['face']==p['face'] and opt['side']==p['side'],'当前选择并非指定圆角')


def _attached(batch,vw,view,job,data,ann):
    from association_guard import confirm
    confirm(vw,ann)
    require(ann.Visible==1 and not ann.IsDangling and ann.GetAttachedEntityCount3==1,
            '半径标注没有保持唯一可见关联')
    obj,=ann.GetAttachedEntities3
    root,opt=_target(batch,vw,view,job,data,obj)
    di=ann.GetSpecificAnnotation
    require(di.Type2==5 and not di.GetOverride and not di.IsHoleCallout and
            abs(di.GetDimension2(0).SystemValue*1000-root['radius'])<.0001,
            '原生半径的类型或实测值错误')
    return root['face'],opt['side']


def _metadata(ann,p,data):
    di=ann.GetSpecificAnnotation
    require(di.GetText(1)==p['prefix']+'R' and not di.GetText(2) and
            di.GetDimension2(0).Tolerance.Type==0 and di.ArrowSide==p['arrow_side'] and
            _near([x*1000 for x in ann.GetPosition[:2]],p['position'],.002),
            '已有原生标注的数量、角标、箭头或尺寸位置不符')


def _create(batch,vw,view,job,data,p):
    _pick(batch,vw,view,job,data,p)
    x,y=[v/1000 for v in p['position']]
    doc=batch.m
    insert=doc.AddRadialDimension2 if data['section'] else doc.AddDimension2
    di=insert(x,y,0.)
    doc.ClearSelection2(True)
    require(di is not None and di.Type2==5 and not di.GetOverride and not di.IsHoleCallout,
            '未创建真实原生半径尺寸')
    ann=di.GetAnnotation
    require(di.GetText(1)=='R' and not di.GetText(2),'原始尺寸前后缀包含附加要求')
    if p['prefix']:
        di.SetText(1,p['prefix']+di.GetText(1))
    sizes=data['metrics']
    style=ann.GetTextFormat(0)
    fonts={r['dd']['font'][0] for r in job['scene']['annotations'][job['view']]
           if r['dd'].get('font') and abs(r['dd']['font'][1]-sizes['height'])<.005}
    require(len(fonts)<=1,'存在不同的尺寸字体，请核对本视图样式')
    # Leave the document format untouched. Only the inserted dimension can
    # inherit a local override already used by this view.
    if fonts and (style.TypeFaceName not in fonts or abs(style.CharHeight*1000-sizes['height'])>.005):
        style.TypeFaceName=next(iter(fonts))
        style.CharHeight=sizes['height']*.001
        ann.SetTextFormat(0,False,style)
    di.ArcExtensionLineOrOppositeSide=False
    di.ArrowSide=p['arrow_side']
    ann.SetPosition2(x+.00008,y,0.)
    ann.SetPosition2(x,y,0.)
    require(_attached(batch,vw,view,job,data,ann)==(p['face'],p['side']),'原生尺寸改挂其他圆角')
    _metadata(ann,p,data)
    return ann


def _choices(data,kept,allowed):
    """Only restrict eligible *leaders*. Keep the full geometry and counts."""
    options=data['options'].copy()
    found=set()
    for group in data['groups']:
        faces=group['faces']
        fixed={k for k in kept if k[0] in faces}
        require(len(fixed)<=1,'同一圆角组已有多处标注')
        found.update(fixed)
        restrict=fixed or allowed.get(tuple(faces))
        if restrict is not None:
            for face in faces:
                options[face]=[opt for opt in options[face] if (face,opt['side']) in restrict]
    require(found==set(kept),'已有不同范围的圆角标注')
    return dict(data,options=options)


def _arrange(job,bitmap,data,kept,allowed):
    from process_rough_radii import _plan
    subset=_choices(data,kept,allowed)
    return _plan(job,bitmap,job['report'],job['scene'],job['view'],subset)


def _needed(plan,kept,data):
    needed={(p['face'],p['side']):p for p in plan['placements']}
    require(len(needed)==len(plan['placements']),'同一代表弧不能重复使用')
    require(kept.keys()<=needed.keys(),'已有不同范围的圆角标注')
    for key,ann in kept.items():
        _metadata(ann,needed[key],data)
    return needed


def _test_plan(plan,kept,data,pick,arrange):
    """Before writing, retry a proven equivalent arc in the same view.

    The native enumerator can omit or duplicate a silhouette. Keep every
    member of the group in the layout and reconsider the whole sheet.
    Only a selection miss triggers this search. No geometry, model or
    association errors are converted into a different requirement.
    """
    state={}
    probe=dict(data,_probe_state=state)
    denied=set()
    allowed={}
    trial=plan
    while True:
        needed=_needed(trial,kept,data)
        work={k:p for k,p in needed.items() if k not in kept}
        for key,p in work.items():
            try:
                pick(probe,p)
            except _Miss:
                if arrange is None:
                    raise
                require(key not in denied,'重排未排除已失效的圆角落点')
                denied.add(key)
                group=tuple(p['members'])
                viable={k for k,edges in state.get('arcs',{}).items()
                        if k[0] in group and k not in denied and len(edges)==1}
                # GetVisibleEntities2 is not exhaustive. A true projected
                # quadrant can still be selected by ray, even if the API
                # listed it twice or not at all. Never trust the projection
                # alone. _outline must prove the selected object again.
                for f in group:
                    for opt in data.get('options',{}).get(f,()):
                        k=f,opt['side']
                        if (k not in denied and opt.get('face')==f and
                                {'center','quadrant','radius'}<=opt.keys()):
                            viable.add(k)
                if not viable:
                    raise
                allowed[group]=viable
                trial=arrange(allowed)
                if not trial['complete']:
                    raise
                break
        else:
            return trial,needed,work,state


def apply_radii(batch,job,bitmap):
    """Apply once to a live DrawingBatch only. The before image remains immutable.

    A selection ray is a search aid. Check both model-space tangent endpoints,
    normal, centre, radius and supporting torus before and after insertion.
    Reuse requires the same blank request. A changed drawing needs new evidence.
    """
    require(not any(k in job for k in ('display','proof','expected')),'禁止以复核数据创建标注')
    plan=evaluate(job,bitmap)
    if not plan['complete']:
        return dict(plan,bindings=[],written=0)
    vw,view,data,active=_live(batch,job)
    kept={}
    for ann in active:
        key=_attached(batch,vw,view,job,data,ann)
        require(key not in kept,'同一代表弧重复标注')
        kept[key]=ann
    def arrange(allowed):
        return _arrange(job,bitmap,data,kept,allowed)
    if kept.keys()-{(p['face'],p['side']) for p in plan['placements']}:
        # A previous call may have had to change representative.
        prior=arrange({})
        require(prior['complete'],'无法复核上次保存的代表弧')
        plan.update(prior)
    needed=_needed(plan,kept,data)
    work={k:p for k,p in needed.items() if k not in kept}
    if work:
        m=batch.m
        from process_outline_window import Window
        display=Window(m,vw,batch.api['call'])
        state={}
        def check(retry=None):
            nonlocal needed,work,state
            def pick(probe,p):
                _pick(batch,vw,view,job,probe,p)
            choice,needed,work,state=_test_plan(plan,kept,data,pick,retry)
            plan.update(choice)
        try:
            _probe(display.zoom,check,display.pan,replan=lambda:check(arrange))
            for k,p in work.items():
                ann=_create(batch,vw,view,job,dict(data,_probe_state=state),p)
                state.clear()
                kept[k]=ann
                batch.record('rough_radius',job['view'],ann.GetName,p)
        finally:
            state.clear()
            display.restore()
        batch.read()
    bindings=[]
    for k,p in needed.items():
        ann=kept[k]
        require(_attached(batch,vw,view,job,data,ann)==k,'相邻标注影响了已建关联')
        _metadata(ann,p,data)
        bindings.append(dict(face=p['face'],side=p['side'],name=ann.GetName,created=k in work))
    return dict(plan,bindings=bindings,written=len(work))
