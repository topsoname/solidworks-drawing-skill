"""Ordinary 45 degree chamfers on the current turning operation only.

The operation specifies the dimension convention. An equal-leg cone alone
does not authorize replacing a functional entry angle or a deferred taper.
"""
from collections import defaultdict
from math import dist, hypot, isfinite

from process_chain import fields, require
from process_chamfer_groups import callouts,quantity_prefix
from process_radius_space import _crosses_box, _meet
from process_rough_contour import trace
from process_rough_stations import _project
from process_slot_layout import _clear, _pt, _xy
from process_turning_layout import _size, arrange
from process_turning_targets import prepare, _cut_lines, _edge, _point


def ordinary(profile,rule):
    """Determine each actual corner once, irrespective of projection side or setup."""
    fields(rule,('form',),('general_mm','leader','grouping'))
    require(rule.get('grouping','auto') in ('auto','individual'),'未知倒角合标方式')
    require(rule.get('leader','template') in ('template','along_edge'),'未知倒角引线样式')
    require(rule['form']=='ordinary_45','需按本工序区分一般倒角与有功能要求的引导面')
    entries=profile['profile']
    result=[]
    for i,wall in enumerate(entries):
        if wall['kind']!=4003:
            continue
        (x,r),(y,s)=wall['start'],wall['stop']
        require(abs(abs(x-y)-abs(r-s))<.00001,'实际锥面并非 45 度倒角')
        pair=[entries[i-1],entries[(i+1)%len(entries)]]
        require(sorted(q['kind'] for q in pair)==[4001,4002],
                '本倒角未连接一个端面和一段圆柱')
        if pair[0]['kind']==4002:
            pair.reverse()
            x,y,r,s=y,x,s,r
        plane,land=pair
        sign=1 if x>y else -1
        require(plane['side']==sign and land['side']==wall['side'] and
                ((r<s)==(wall['side']=='outer')) and
                [x,r] in (plane['start'],plane['stop']) and [y,s] in (land['start'],land['stop']),
                '相邻端面、圆柱和倒角的材料侧不符')
        result.append(dict(face=wall['face'],plane=plane['face'],cylinder=land['face'],
                           end=[x,r],root=[y,s],side=wall['side'],direction=sign,
                           leg_mm=round(abs(x-y),7)))
    groups=defaultdict(list)
    for q in result:
        groups[q['leg_mm']].append(q['face'])
    general=rule.get('general_mm')
    if general is not None:
        require(type(general) in (int,float) and isfinite(general) and general>0 and
                general in groups,'未注倒角尺寸与本序几何不符')
    return dict(corners=result,
                groups=[dict(leg_mm=leg,faces=members,count=len(members),
                         by_note=leg==general) for leg,members in sorted(groups.items())],
                general_mm=general)


def _features(profile,targets,scene,key,corner):
    frame=targets['frame']
    plane,=[v for v in targets['stations'] if v['face']==corner['plane']]
    cut=targets['section']
    lines=_cut_lines(scene,key,frame) if cut else []
    for sign in (-1,1):
        def point(p):
            return (p[0],sign*p[1])
        start,stop=map(point,(corner['root'],corner['end']))
        def paper(p):
            return _xy([_project(p,i,frame['matrix']) for i in range(2)])
        if cut:
            edge=_edge(lines,frame,corner['face'],start,stop)
            other=plane['choices'][0 if sign<0 else -1]
            c,d=map(paper,other['ends'])
            if dist(paper(edge['ends'][1]),d)<.0002:
                c,d=d,c
        else:
            require(not profile['has_internal'] and corner['side']=='outer' and
                    abs(plane['outside']-stop[1]*sign)<.0002,
                    '纵向外形图只标实际可见的外缘倒角')
            edge=dict(kind='silhouette',face=corner['face'],
                      ends=[_point(frame,*q)for q in (start,stop)])
            other,=plane['choices']
            c=paper(_point(frame,*stop))
            d=paper(_point(frame,stop[0],sign*plane['inside']))
        a,b=map(paper,edge['ends'])
        require(dist(b,c)<.0002 and abs(dist(a,b)-abs(frame['scale'])*corner['leg_mm']*2**.5)<.0002,
                '倒角实长或投影位置不符')
        f=.42 if len(plane['choices'])>1 else .21
        picks=[_xy([(u+v)/2 for u,v in zip(a,b)]),_xy([u+f*(v-u) for u,v in zip(c,d)])]
        # Extend out of the part, away from the next land or the bore.
        far,tip=(b,a) if corner['side']=='outer' else (a,b)
        yield dict(sign=sign,tip=tip,root_mm=far,targets=[edge,other],picks=picks)


def _strokes(plan,scene,key):
    lines=[(g[2:4],g[4:6]) for g in scene['geometry'][key].values() if g[1]=='l']
    text=[]
    st=plan['style']
    for op in plan['dimensions']:
        x,y=op['position_mm']
        k=op['direction']
        height=st['height']+.6
        width=len(op['text'])*st['advance']/2
        text.append([x-width,y,x+width,y+height] if k==0 else [x-height,y-width,x,y+width])
        lines.append(tuple(op['tips']))
        for j,tip in enumerate(op['tips']):
            if op['outside'] and op['heads'][j]==1:
                end=tip[:]
                end[k]+=(2*j-1)*st['tail']
                lines.append((tip,end))
    for ann in scene.get('annotations',{}).get(key,()):
        if ann.get('t')==4 and ann.get('type') in (2,11,12):
            lines.extend((e[:2],e[3:5])for e in ann['dd']['segs'])
    return lines,text


def _options(corner,features,frame,plan,lines,obstacles):
    st=plan['style']
    k=frame['k']
    text=corner.get('prefix','')+'C'+_size(corner['leg_mm'])
    w=st['advance']*len(text)/2
    h=st['height']/2
    direct=corner['direction']*(1 if frame['scale']>0 else -1)
    if corner['side']=='outer':
        direct=-direct
    for feature in features:
        tip=feature['tip']
        radial=feature['sign']
        # Use the adjacent whitespace and keep the shelf short. If an
        # outside diameter or a caption occupies it, try the other side.
        for du in (st['first']+.5,st['step'],st['first']+st['step']):
            for dv in (1.,.75*st['height'],st['height']+1.,st['step']):
                delta=_pt(k,direct*du,radial*dv)
                x,y=_xy([p+d for p,d in zip(tip,delta)])
                box=[x-w,y-h-.32,x+w,y+h+.1]
                if not _clear(box,plan['frame'],obstacles):
                    continue
                if any(_crosses_box(a,b,box,.15) for a,b in lines):
                    continue
                elbow=[x-w if x>tip[0] else x+w,y-st['advance']]
                if any(_crosses_box(tip,elbow,b,.1) for b in obstacles):
                    continue
                count=sum(_meet(tip,elbow,a,b) for a,b in lines if min(dist(tip,a),dist(tip,b))>.002)
                cost=(count,abs(du-st['first'])+dv,hypot(*delta),feature['sign'])
                yield cost,dict(**corner,**feature,position_mm=[x,y],text=text,
                                box=_xy(box),estimated_crossings=count),elbow


def _along_options(corner,features,plan,lines,obstacles,level=None):
    """Place a full shelf beyond the 45 degree continuation, on either side."""
    st=plan['style']
    h=st['height']
    text=corner.get('prefix','')+'C'+_size(corner['leg_mm'])
    w=st['advance']*len(text)/2
    for feature in features:
        tip=feature['tip']
        dx,dy=[1 if a>b else -1 for a,b in zip(tip,feature['root_mm'])]
        choices=(1.5,1.,2.,.75,2.5,3.,3.5,4.,4.5) if level is None else ((level-tip[1])*dy/h,)
        for ratio in choices:
            if not .74999<=ratio<=4.50001:
                continue
            run=ratio*h
            elbow=_xy([tip[0]+dx*run,tip[1]+dy*run])
            for spare in (.5*h,.2*h,h,1.5*h,2*h):
                x,y=_xy([elbow[0]+dx*(w+spare),elbow[1]+st['advance']])
                outer=_xy([x+dx*w,elbow[1]])
                box=_xy([x-w,elbow[1]-.32,x+w,elbow[1]+h+.6])
                if not _clear(box,plan['frame'],obstacles):
                    continue
                parts=[(tip,elbow),(elbow,outer)]
                if any(_crosses_box(a,b,box,.15) for a,b in lines) or any(
                        _crosses_box(p,q,block,.1) for p,q in parts for block in obstacles):
                    continue
                count=sum(_meet(p,q,a,b) for p,q in parts for a,b in lines
                          if p!=tip or min(dist(tip,a),dist(tip,b))>.002)
                # On SW 2021 prefer the sloping direction whose native witness
                # normally coincides. Every actual segment is verified afterwards.
                close=any(_crosses_box(a,b,box,.24*h)for a,b in lines)
                offset=abs(abs(x-tip[0])-st['first'])+int(close)*h
                cost=(dx==dy,count,offset,abs(ratio-1.5),run+spare,feature['sign'])
                yield cost,dict(dict(corner,**feature),position_mm=[x,y],text=text,box=box,
                                leader='along_edge',elbow_mm=elbow,outer_mm=outer,
                                estimated_crossings=count),elbow


def _compatible(a,b):
    """Leave the two full native shelves readable and the leaders uncrossed."""
    if all(a['box'][k] < b['box'][k+2]+.35 and b['box'][k]<a['box'][k+2]+.35
           for k in (0,1)):
        return False
    def segments(op):
        bend=op['elbow_mm']
        return [(op['tip'],bend),(bend,op['outer_mm'])]
    for p,q in ((a,b),(b,a)):
        if any(_crosses_box(u,v,q['box'],.15) for u,v in segments(p)):
            return False
    return not any(_meet(p,q,r,s) for p,q in segments(a) for r,s in segments(b))


def _together(sets):
    """Keep the best independent choices if possible, otherwise search the joint layout."""
    if not sets:
        return []
    if len(sets)==1:
        return [min(sets[0],key=lambda item:item[0])[1]]
    def score(entry):
        (stray,crossings,offset,slope,reach,_),op,_=entry
        return (int(stray),crossings,round(offset+.8*slope+.02*reach,5))
    choices=[sorted([(score(entry),entry[1]) for entry in rows],key=lambda item:item[0])
             for rows in sets]
    order=sorted(range(len(sets)),key=lambda i:sum(not s[0] for s,_ in choices[i]))
    def total(a,b):
        return tuple(x+y for x,y in zip(a,b))
    lower=[(0,0,0.) for _ in range(len(sets)+1)]
    for j in reversed(range(len(sets))):
        lower[j]=total(choices[order[j]][0][0],lower[j+1])
    result=best=None
    selected={}
    def visit(j,spent):
        nonlocal result,best
        if j==len(sets):
            best=spent
            result=[selected[i] for i in range(j)]
            return
        i=order[j]
        for score,op in choices[i]:
            value=total(spent,score)
            if best is not None and total(value,lower[j+1])>=best:
                break
            if any(not _compatible(op,other)for other in selected.values()):
                continue
            selected[i]=op
            visit(j+1,value)
            selected.pop(i)
    visit(0,(0,0,0.))
    require(result is not None,'普通倒角之间缺少容纳完整文字和斜引线的空间')
    return result


def _level_shelves(ops,plan,lines,obstacles):
    """Try common baselines. Keep the chosen targets and do not add crossings."""
    h=plan['style']['height']
    result=ops[:]
    def direction(i):
        op=ops[i]
        return op['elbow_mm'][1]>op['tip'][1]
    def y(i):
        return ops[i]['elbow_mm'][1]
    pending=sorted(range(len(ops)),key=lambda i:(direction(i),y(i)))
    while len(pending)>=2:
        i=pending[0]
        cluster=[j for j in pending if direction(j)==direction(i) and y(j)-y(i)<=2*h]
        while len(cluster)>1:
            if y(cluster[-1])==y(i):
                break
            a,b=y(i),y(cluster[-1])
            other=[q for k,q in enumerate(result) if k not in cluster]
            variants=[]
            for level in dict.fromkeys(((a+b)/2,a+.25*(b-a),b-.25*(b-a),a,b)):
                if max(level-a,b-level)>1.5*h:
                    continue
                sets=[]
                for j in cluster:
                    op=ops[j]
                    options=[entry for entry in _along_options(op,[op],plan,lines,obstacles,level)
                             if entry[1]['estimated_crossings']<=op['estimated_crossings']
                             and all(_compatible(entry[1],q)for q in other)]
                    if not options:
                        break
                    sets.append(options)
                if len(sets)!=len(cluster):
                    continue
                try:
                    trial=_together(sets)
                except ValueError:
                    continue
                cost=(sum(x['estimated_crossings']for x in trial),
                      max(level-a,b-level),
                      sum(abs(abs(q['tip'][0]-q['position_mm'][0])-plan['style']['first'])
                          for q in trial))
                variants.append((cost,trial))
            if variants:
                best=min(variants,key=lambda entry:entry[0])[1]
                for j,q in zip(cluster,best,strict=True):
                    result[j]=q
                break
            cluster.pop()
        pending=pending[len(cluster):]
    return result


def plan_bevels(request,rule):
    """Plan a native C callout after linear dimensions and before leader placement."""
    linear,targets=prepare({k:v for k,v in request.items() if k!='paper'})
    profile=trace(request['profile'])
    inventory=ordinary(profile,rule)
    plan=arrange(linear,targets,request['paper'])
    key,scene=request['view'],request['scene']
    lines,text=_strokes(plan,scene,key)
    if not plan['section']:
        from process_radius_candidates import paper_contour
        lines+=paper_contour(profile,scene['layout'][key],scene['geometry'][key].values())
    obstacles=list(request['paper']['reserved'])+text
    chosen=[]
    sets=[]
    groups=callouts(profile,inventory,plan['scale'],plan['style']['height'],rule.get('grouping','auto'))
    by_face={c['face']:c for c in inventory['corners']}
    for group in groups:
        faces=group['faces']
        prefix=quantity_prefix(len(faces))
        candidates=[]
        def reach(i):
            return sum(dist(by_face[i]['end'],by_face[j]['end'])for j in faces)
        for face in sorted(faces,key=reach):
            c=dict(by_face[face],members=faces,prefix=prefix)
            features=list(_features(profile,targets,scene,key,c))
            if rule.get('leader')=='along_edge':
                candidates.extend(_along_options(c,features,plan,lines,obstacles))
            else:
                candidates.extend(_options(c,features,targets['frame'],plan,lines,obstacles))
        require(candidates,'倒角引线及文字无法避开邻项')
        if rule.get('leader')=='along_edge':
            sets.append(candidates)
            continue
        _,op,elbow=min(candidates,key=lambda t:t[0])
        obstacles.append(op['box'])
        lines.append((op['tip'],elbow))
        chosen.append(op)
    if sets:
        chosen=_level_shelves(_together(sets),plan,lines,obstacles)
    return dict(**inventory,callouts=groups,placements=chosen,view=targets['view'],style=plan['style'])


def verify_bevels(request,rule,proof,display):
    """Check assigned and general chamfers against physical corners, once each."""
    from process_chamfer_check import check_chamfers
    from process_printed_size import printed_sizes
    from process_turning_native import _shape,_check_targets,verify_turning
    verify_turning(request,proof,display)
    profile=_shape(request)
    plan=plan_bevels(request,rule)
    sizes=printed_sizes(dict(stage=request['stage'],units=request['units'],display=display,proof=proof))
    observed=check_chamfers(profile,proof,display,plan['view'],sizes['sizes'],rule=rule)
    require(sizes['complete'] and observed['complete'],'倒角检查未通过 '+str(observed['checkpoints'][:2]))
    live={q['face']:q for q in observed['measurements'] if q.get('source') not in ('general','repeat')}
    require(len(live)==len(plan['placements']),'倒角数量不一致')
    records={r['name']:r for r in proof['records'] if r['kind']==4 and r['view']==plan['view']}
    shown={r['name']:r for r in display.values() if r['t']==4 and r.get('view',plan['view'])==plan['view']}
    bindings=[]
    for op in plan['placements']:
        require(op['face'] in live,'原生倒角没有量到指定斜边')
        match=live.pop(op['face'])
        name=match['name']
        actual=[q['face'] for q in observed['measurements'] if q['name']==name and
                q.get('source')!='general']
        require(sorted(actual)==sorted(op['members']),'倒角合标所指的实际成员发生变化')
        if op.get('leader')=='along_edge':
            require(all(dist(match['path'][key],op[coord])<.003 for key,coord in (
                ('start','tip'),('elbow','elbow_mm'),('outer','outer_mm'))),
                '沿边式引线的起点、转折处或文字横线与排版不符')
        _check_targets(records[name]['targets'],op,profile)
        row=shown[name]
        require(dist(row['position'][:2],op['position_mm'])<.003 and row['text']==[op['text']]
                and all(abs(v[1]-plan['style']['height'])<.005 for v in row['dd']['display']),
                '原生倒角文字、位置或字高不符')
        bindings.append(dict(name=name,view=request['view'],operation=op))
    return dict(complete=True,bindings=bindings,plan=plan,observed=observed)


def _set_along(doc,proof):
    """This is a document property. Never restyle a saved drawing or existing C marks."""
    require(not doc.GetPathName and len(doc.GetSheetNames)==1 and not any(
        r['kind']==4 and r['dimension']['type']==10 for r in proof['records']),
        '沿边式只应用于新建且没有其他倒角标注的单张工艺副本')
    ext=doc.Extension
    # swDetailingChamferDimLeaderStyle, swDetailingChamferDimension,
    # swDetailChamferDimLeaderAlongEdge. Keep the template C text.
    require(ext.GetUserPreferenceInteger(155,203)==4 and
            ext.SetUserPreferenceInteger(154,203,5) and
            ext.GetUserPreferenceInteger(154,203)==5 and
            ext.GetUserPreferenceInteger(155,203)==4,'未能在当前工艺副本启用沿边式 C 倒角')


class _Miss(ValueError):
    """A new display sample is needed to recover the true trimmed silhouette."""


def _all_at_one_scale(window,probe):
    from process_outline_window import offsets
    # The display may lack an outline at one magnification. Re-prove the
    # whole group after every display change, before writing its first C.
    for zoom in (1.,2.,1.4,2.5,.824,3.):
        if zoom!=1.:
            window.zoom(zoom)
        try:
            probe()
            return zoom
        except _Miss:
            pass
    for move in offsets():
        window.pan(move)
        try:
            probe()
            return 1.
        except _Miss:
            pass
    raise ValueError('无法在同一窗口位置核实整组倒角母线')


def _outline_pair(batch,view,op,rim,profile,geom):
    """Select and re-read the actual generator and the exposed end ring."""
    from process_turning_native import _match
    doc=batch.m
    sm=doc.SelectionManager
    ref,circle=op['targets']
    require(ref['kind']=='silhouette' and circle['kind']=='circle' and
            doc.ActivateView(view.GetName2),'未能激活外形倒角所在纵向视图')

    def target(i,kind,expected):
        return (sm.GetSelectedObjectType3(i,-1)==kind and
                sm.GetSelectedObjectsDrawingView2(i,-1).GetName2==view.GetName2 and
                _match(geom.target(sm.GetSelectedObject6(i,-1)),expected,profile))

    def selected():
        return sm.GetSelectedObjectCount2(-1)==1 and target(1,46,ref)

    # SW can omit or duplicate visible entities. One hit is sufficient only
    # if it identifies the entire 3-D trim, cone surface and active view.
    p,q=op['tip'],op['root_mm']
    tol=min(.075,.08*dist(p,q))*.001
    for fraction in (.5,.35,.65):
        doc.ClearSelection2(True)
        x,y=[(a+(b-a)*fraction)*.001 for a,b in zip(p,q)]
        if doc.Extension.SelectByRay(x,y,1.,0.,0.,-1.,tol,46,False,0,0) and selected():
            break
    else:
        doc.ClearSelection2(True)
        components=batch.api['call'](view.GetVisibleComponents)
        require(components and len(components)==1,'外形视图未引用唯一的本序模型')
        direct=[e for e in view.GetVisibleEntities2(components[0],4) or ()
                if e is not None and _match(geom.target(e),ref,profile)]
        data=sm.CreateSelectData
        data.View=view
        if not (len(direct)==1 and direct[0].Select2(False,data) and selected()):
            raise _Miss('未能在本视图取得对应的圆锥斜母线')
    data=sm.CreateSelectData
    data.View=view
    require(rim.Select4(True,data) and sm.GetSelectedObjectCount2(-1)==2 and
            target(1,46,ref) and target(2,1,circle),'选择相邻圆边后倒角轮廓或端面不符')


def apply_bevels(batch,request,rule,*,typeface=None):
    """Create ordinary C dimensions only after linear controls are verified."""
    from pathlib import Path
    from turret_proof import _Geometry,take
    from association_guard import select,confirm
    from process_chamfer_check import _general
    from process_turning_native import (_live,_shape,_edge as entity,_check_targets,
                                         _appearance,verify_turning)
    plan=plan_bevels(request,rule)
    view,model,_=_live(batch,request,dict(view=plan['view']))
    profile=_shape(request)
    key=request['view']
    call=batch.api['call']
    geom=_Geometry(view.GetName2,call)
    m=batch.m
    shown={}
    for vw in batch.b.V.values():
        for a in vw.GetAnnotations or ():
            if a.GetType==4:
                shown[str(len(shown))]=_appearance(a,vw.GetName2,call)
    proof=take(m,Path(model.GetPathName),call)
    if any(d['type']==10 for d in shown.values()) or not plan['placements']:
        return dict(verify_bevels(request,rule,proof,shown),written=0)
    verify_turning(request,proof,shown)
    _general(profile,proof,rule)
    bindings=[]
    pairs=[]
    outer=not profile['has_internal']
    window=None
    if outer:
        from process_outline_window import Window
        window=Window(m,view,call)
        body,=model.GetBodies2(0,False)
        rings=tuple(call(body.GetEdges))
    try:
        for op in plan['placements']:
            if outer:
                rim=entity(batch,key,rings,op['targets'][1])
                edges=[rim]
            else:
                edges=[entity(batch,key,(),ref)for ref in op['targets']]
                _check_targets([geom.target(e) for e in edges],op,profile)
            pairs.append((op,edges))
        if outer:
            def preflight():
                current=_Geometry(view.GetName2,call)
                for item,(other,) in pairs:
                    _outline_pair(batch,view,item,other,profile,current)
            _all_at_one_scale(window,preflight)
            geom=_Geometry(view.GetName2,call)
        if pairs and rule.get('leader')=='along_edge':
            _set_along(m,proof)
        for op,edges in pairs:
            m.ClearSelection2(True)
            if outer:
                _outline_pair(batch,view,op,edges[0],profile,geom)
            else:
                require(m.ActivateView(view.GetName2),'未能激活倒角所在剖面')
                for i,(e,point) in enumerate(zip(edges,op['picks'],strict=True)):
                    select(m,view,e,bool(i),point)
            x,y=[v*.001 for v in op['position_mm']]
            di=m.AddChamferDim(x,y,0.)
            m.ClearSelection2(True)
            require(di and di.Type2==10 and not di.GetOverride and not di.IsHoleCallout
                    and not di.GetText(1) and not di.GetText(2),'未能按真实斜边生成原生倒角')
            if op['prefix']:
                di.SetText(1,op['prefix'])
                require(di.GetText(1)==op['prefix'] and not di.GetText(2) and not di.GetOverride,
                        '倒角数量前缀写入失败或尺寸被覆盖')
            a=di.GetAnnotation
            fmt=a.GetTextFormat(0)
            fmt.CharHeight=plan['style']['height']*.001
            if typeface:
                fmt.TypeFaceName=typeface
            require(a.SetTextFormat(0,False,fmt),'新倒角字高不符')
            a.SetPosition2(x,y,0.)
            if outer:
                require(not a.IsDangling and a.Visible==1 and any(q.GetName==a.GetName
                        and q.GetType==4 for q in view.GetAnnotations or ()),
                        '外圆倒角原生标注不在目标视图')
            else:
                confirm(view,a,edges)
            _check_targets([geom.target(e) for e in a.GetAttachedEntities3 or ()],op,profile)
            bindings.append(dict(name=a.GetName,view=key,operation=op))
            batch.record('turning_chamfer',key,a.GetName,op)
    finally:
        try:
            m.ClearSelection2(True)
            if window is not None:
                window.restore()
        finally:
            batch.read()
    return dict(complete=False,plan=plan,bindings=bindings,written=len(bindings),needs_readback=True)
