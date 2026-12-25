"""An uninterrupted native axis across a turned blank, from opposed real flanks."""
from math import dist, isfinite
from pathlib import Path

from process_chain import require
from process_slot_layout import _pt
from process_turning_layout import _snap,_uv
from process_turning_native import _shape,_check_targets,_ends,_support
from process_turning_targets import prepare,_point


def _flanks(d,frame,section):
    if section:
        return d['choices']
    radius=d['value_mm']/2
    return [dict(kind='outline',face=d['face'],ends=[_point(frame,x,r) for x in d['straight']])
            for r in (radius,-radius)]


def _path(bands,ends,extension,minimum,maximum,*,single=False):
    """Shortest cover in increasing starting and ending order. No double backing."""
    paths={}
    for i,band in enumerate(bands):
        x,y=band['ends']
        over=ends[0]-(x-extension)
        choices=[]
        if minimum-1.e-6<=over<=maximum+1.e-6:
            choices.append((0,1,0.,(i,)))
        for j,(splits,count,overlap,nodes) in paths.items():
            p,q=bands[j]['ends']
            if p>=x or q>=y or x-q>2*extension+.0001:
                continue
            # Native face extensions that merely touch can create two independent axes.
            if single and x-q>=2*extension-.003:
                continue
            # At a shared end SOLIDWORKS may trim the two flanks to meet.
            common=0 if abs(x-q)<.0001 else q+2*extension-x
            # One projected extension reaching the other land exactly, or
            # a shared shoulder, can split a face-based centreline at that rim.
            split=single and (abs(x-q)<.003 or abs(x-q-extension)<.003)
            choices.append((splits+int(split),count+1,_snap(overlap+max(0,common)),nodes+(i,)))
        if choices:
            paths[i]=min(choices)
    results=[value for j,value in paths.items()
             if minimum-.0001<=bands[j]['ends'][1]+extension-ends[1]<=maximum+.0001]
    return min(results) if results else None


def coverage(bands,ends,low,high,extension_mm=None,*,single=False):
    """Use the same real spans in the paper study and the actual view."""
    if extension_mm is not None:
        require(type(extension_mm) in (float,int) and isfinite(extension_mm)
                and low<=extension_mm<=high,'给定轴线外伸量不符')
        candidates=[extension_mm]
        aim=extension_mm
    else:
        aim=min(max(3.,low),high)
        # Short intervals are joined by existing native extension strokes.
        candidates={aim,low,high}
        for i,current in enumerate(bands):
            a,b=current['ends']
            candidates.update([low+a-ends[0],low+ends[1]-b])
            for earlier in bands[:i]:
                gap=a-earlier['ends'][1]
                candidates.add(gap/2+.05)
                if single and low-.05<=gap<=high+.05:
                    candidates.update((gap-.05,gap+.05))
    paths=[]
    for size in sorted(candidates):
        if not low-.0001<=size<=high+.0001:
            continue
        answer=_path(bands,ends,size,low,high,single=single)
        if answer:
            splits,count,overlap,nodes=answer
            # Independent native dash trains can fill each other's gaps.
            # Keep one continuous axis with the fewest supports, then
            # minimize double-drawn length before favoring a normal overhang.
            paths.append((splits,count,_snap(overlap),_snap(abs(aim-size)),_snap(size),nodes))
    require(paths,'用现有圆柱母线和外伸量无法接通整件轴线')
    _,_,_,_,size,nodes=min(paths)
    return size,nodes


def axis_plan(request,*,extension_mm=None,limits=(2.,5.)):
    """Compare real supports, not just the largest diameter or the first visible edge."""
    plan,source=prepare({k:v for k,v in request.items() if k!='paper'})
    frame=source['frame']
    low,high=limits
    require(all(isfinite(x) for x in limits) and 0<low<=high,'轴线外伸量范围不符')
    ends=sorted(_uv(frame,v) for v in plan['axial'][0]['ends'])
    bands=[]
    for row in source['walls']:
        a,b=sorted(_uv(frame,x) for x in row['straight'])
        require(a<b,'没有可用的圆柱母线')
        bands.append(dict(face=row['face'],ends=[a,b],straight=row['straight'],
                          targets=_flanks(row,frame,plan['section'])))
    bands.sort(key=lambda o:(o['ends'],o['face']))
    single=not plan['section'] and any(v['code'][0]==4003 for v in request['profile']['faces'])
    size,nodes=coverage(bands,ends,low,high,extension_mm,single=single)
    return dict(section=plan['section'],view=source['view'],axis=frame['k'],baseline=_snap(frame['baseline']),
                ends=ends,extension_mm=size,limits=list(limits),segments=[bands[i] for i in nodes])


def _match_outline(value,ref,profile):
    return (value[:2]==['silhouette',3001] and _ends(ref['ends'],value[2:4]) and
            _support(profile['by_id'][ref['face']],value[5]))


def _outline_pairs(refs,profile,items):
    """No ray at a shared tangent. Match both ends and the supporting surface."""
    result=[]
    for ref in refs:
        hits=[edge for edge,value in items if _match_outline(value,ref,profile)]
        require(len(hits)==1,'未找到唯一的可见圆柱母线，请核对相切边显示及邻面')
        result.append(hits[0])
    return result


def _displayed(view,call,geom):
    components=call(view.GetVisibleComponents)
    require(components and len(components)==1,'回转视图的模型来源不唯一')
    rows=[]
    for edge in view.GetVisibleEntities2(components[0],4) or ():
        if edge is None or not hasattr(edge,'GetFace'):
            continue
        value=geom.target(edge)
        if value[:2]==['silhouette',3001]:
            rows.append((edge,value))
    return rows


def _check_one(actual,expected,profile,section):
    require(len(actual)==2,'中心线需关联一对实际母线')
    if section:
        _check_targets(actual,expected,profile)
        return
    pending=list(expected['targets'])
    for obj in actual:
        require(obj[:2]==['silhouette',3001],'缺少实际外轮廓直线')
        hits=[j for j,r in enumerate(pending) if _match_outline(obj,r,profile)]
        require(len(hits)==1,'外轮廓不属于预定圆柱或投影方向有误')
        pending.pop(hits[0])


def _axis_pairs(plan,profile):
    """Allow a pair of flanks from the two lands bordering a recess.

    A tangent fillet can be returned instead of the actual cylinder by both
    native pick paths. SOLIDWORKS bisects the two selected lines, including
    their axial limits. Only accept this alternative when the calculated
    dash train covers the original station, joins both neighbours and does
    not extend beyond them. The two actual supports are named separately.
    """
    from process_diameter_groups import groove_runs
    bands=plan['segments']
    choices={q['face']:[q] for q in bands}
    if plan['section'] or profile['has_internal'] or len(bands)<3:
        return choices
    physical=set()
    for lands,bases in groove_runs(profile):
        for left,base,right in zip(lands,bases,lands[1:]):
            physical.add((left,base['wall_face'],right))
    size=plan['extension_mm']
    for a,b,c in zip(bands,bands[1:],bands[2:]):
        triple=(a['face'],b['face'],c['face'])
        if triple not in physical and triple[::-1] not in physical:
            continue
        x,y=b['ends']
        u,v=[(p+q)/2 for p,q in zip(a['ends'],c['ends'])]
        # Do not borrow the flanks of a distant or unequal land. Neither
        # outer end of the shaft can ever be supported by a substitute.
        if not (a['ends'][1]<u<v<c['ends'][0] and
                u-size<=x+.0001 and y<=v+size+.0001 and
                u-a['ends'][1]<=2*size+.0001 and c['ends'][0]-v<=2*size+.0001):
            continue
        for i in (0,1):
            refs=[a['targets'][i],c['targets'][1-i]]
            choices[b['face']].append(dict(covered=b['face'],ends=[u,v],
                                             linked_faces=[a['face'],c['face']],targets=refs))
    return choices


def _preferred(options,select,displayed):
    """Keep direct picks and use an alternative only for a failed pair."""
    if len(options)==1:
        select(options[0],displayed)
        return options[0]
    for choice in options:
        try:
            select(choice,None)
            return choice
        except _Miss:
            pass
    if displayed is None:
        raise _Miss('当前窗口未能选到本段两侧的真实母线')
    select(options[0],displayed)
    return options[0]


def _binding(name,segment,source):
    if 'linked_faces' not in source:
        return dict(name=name,face=segment['face'])
    return dict(name=name,covered=segment['face'],linked_faces=source['linked_faces'])


def verify_axis(request,proof,*,extension_mm=None,limits=(2.,5.)):
    plan=axis_plan(request,extension_mm=extension_mm,limits=limits)
    k=plan['axis']
    profile=_shape(request)
    view=proof['views'][plan['view']]
    mat=request['scene']['layout'][request['view']]['mat']
    require(proof['model']['sha256']==request['profile']['model_digest']
            and view['config']==request['profile']['config']
            and dist(view['transform'][:13],mat[:13])<.0000005,'轴线读取的模型或实际视图已变更')
    rows=[r for r in proof['auxiliary'] if r['view']==plan['view'] and r['kind']==15]
    if len(rows)==1 and len(rows[0]['targets'])==1:
        from process_turning_face_axis import checked
        return checked(rows[0],plan,profile)
    require(len(rows)==len(plan['segments'])==len({r['name']for r in rows}),'中心线重复或缺段')
    result=[]
    bottom,top=plan['ends']
    choices=_axis_pairs(plan,profile)
    for seg in plan['segments']:
        found=[]
        for i,row in enumerate(rows):
            for choice in choices[seg['face']]:
                try:
                    _check_one(row['targets'],choice,profile,plan['section'])
                except ValueError:
                    continue
                found.append((i,choice))
        require(len(found)==1,'未能从母线身份查回唯一的原生中心线')
        index,choice=found[0]
        row=rows.pop(index)
        points=row['native_center']['axis']
        require(row['visible']==1 and len(points)==2 and all(abs(p[1-k]-plan['baseline'])<.0003 for p in points),
                '中心线不在真实回转轴线上或被隐藏')
        a,b=sorted(p[k] for p in points)
        x,y=choice['ends']
        size=plan['extension_mm']
        require(-.001<=x-a<=size+.001 and -.001<=b-y<=size+.001,
                '轴线未覆盖真实母线或超出本次外伸要求')
        if 'linked_faces' in choice:
            require(abs(a-x+size)<.001 and abs(b-y-size)<.001 and
                    a<=seg['ends'][0]+.001 and b>=seg['ends'][1]-.001,
                    '两侧同轴外圆的中分线未按实测端点覆盖本段')
        if result:
            u,v=result[-1]['display']
            require(u<a and v<b and a-v<.003,'轴线断开、重叠整段或接点反序')
        result.append(dict(_binding(row['name'],seg,choice),display=[a,b],support=choice['ends']))
    lengths=[_snap(bottom-result[0]['display'][0]),_snap(result[-1]['display'][1]-top)]
    require(all(limits[0]-.001<=x<=limits[1]+.001 for x in lengths),'两端轮廓以外的轴线长度不符')
    return dict(complete=True,plan=plan,bindings=result,overhang_mm=lengths)


class _Miss(ValueError):
    """Ray hit a tangent or neighbouring contour, before any axis was inserted."""


def _preflight(draw,probe,section,*,pan=None,vertical=False,resolve=None):
    """Re-prove the entire set at one display scale before insertion begins."""
    if section:
        probe(None)
        return [1.]
    tested=[]
    # A display translation alone may change which silhouette the ray hits.
    # No single magnification resolves every paper position. Keep the sheet
    # and projection fixed, prove all pairs again after each viewport change.
    for ratio in (1.,.824,1.33,2.,1.16):
        tested.append(ratio)
        if ratio!=1.:
            draw(ratio)
        try:
            probe(None if ratio!=1.16 else [])
            return tested
        except _Miss:
            if ratio==1. and resolve is not None:
                # An existing drawing can have a correct transform but no
                # pickable outlines until the view has resolved its curves.
                resolve()
                try:
                    probe(None)
                except _Miss:
                    pass
                else:
                    return tested
            if ratio==1. and pan is not None:
                from process_outline_window import offsets
                for shift in offsets(vertical):
                    pan(shift)
                    try:
                        probe(None)
                    except _Miss:
                        continue
                    return tested
    raise ValueError('无法从当前视图查回两条指定母线')


def _proven_pair(sample,segment,profile):
    """Advance only the failed side. Every candidate must prove its own identity."""
    trials=(.5,.25,.75)
    offsets=[0,0]
    while max(offsets)<len(trials):
        for i,ref in enumerate(segment['targets']):
            value=sample(i,ref,trials[offsets[i]])
            if value is None or not _match_outline(value,ref,profile):
                offsets[i]+=1
                break
        else:
            return True
    return False


def _select(batch,key,vw,segment,profile,section,geom,displayed):
    from association_guard import project,select
    from process_turning_native import _edge
    m=batch.m
    m.ClearSelection2(True)
    require(m.ActivateView(vw.GetName2),'不能激活中心线目标视图')
    sm=m.SelectionManager

    def selected(i,kind):
        require(sm.GetSelectedObjectCount2(-1)==i+1 and sm.GetSelectedObjectType3(i+1,-1)==kind
                and sm.GetSelectedObjectsDrawingView2(i+1,-1).GetName2==vw.GetName2,
                '选中了其他视图或其他对象')
        return geom.target(sm.GetSelectedObject6(i+1,-1))

    if section:
        picked=[]
        for i,ref in enumerate(segment['targets']):
            edge=_edge(batch,key,(),ref)
            select(m,vw,edge,bool(i))
            picked.append(selected(i,1))
        _check_one(picked,segment,profile,True)
        return

    def sample(i,ref,fraction):
        if i==0:
            m.ClearSelection2(True)
        p=[((1-fraction)*a+fraction*b)*.001 for a,b in zip(*ref['ends'])]
        x,y,_=project(vw,p)
        tol=min(.085,.1*dist(*ref['ends'])*vw.ScaleDecimal)
        if m.Extension.SelectByRay(x*.001,y*.001,1.,0.,0.,-1.,tol*.001,46,bool(i),0,0):
            return selected(i,46)
        return None

    if _proven_pair(sample,segment,profile):
        return
    if displayed is None:
        raise _Miss('显示位置未能唯一指定所需直线轮廓')
    # Some versions omit visible silhouettes or return duplicates. Only use
    # the per-view API if it supplies exactly one match for each generator.
    m.ClearSelection2(True)
    if not displayed:
        displayed.extend(_displayed(vw,batch.api['call'],geom))
    picked=[]
    for i,edge in enumerate(_outline_pairs(segment['targets'],profile,displayed)):
        data=sm.CreateSelectData
        data.View=vw
        require(edge.Select2(bool(i),data),'未能选到本段已核实的原生母线')
        picked.append(selected(i,46))
    _check_one(picked,segment,profile,False)


def apply_axis(batch,request,*,extension_mm=None,limits=(2.,5.)):
    """Apply in a managed scratch document and recheck the rebuilt native axis."""
    from turret_proof import _Geometry,take
    from process_turning_native import _live
    plan=axis_plan(request,extension_mm=extension_mm,limits=limits)
    profile=_shape(request)
    vw,model,_=_live(batch,request,plan)
    m,key,call=batch.m,request['view'],batch.api['call']
    if any(a.GetType==15 for a in vw.GetAnnotations or ()):
        p=take(m,Path(model.GetPathName),call)
        return dict(verify_axis(request,p,extension_mm=extension_mm,limits=limits),written=0)
    bindings=[]
    from process_turning_face_axis import applicable,apply as face_axis
    use_face=applicable(profile,plan)
    from process_outline_window import Window
    display=Window(m,vw,call)

    choices=_axis_pairs(plan,profile)
    resolved=[]

    def probe(displayed):
        current=_Geometry(vw.GetName2,call)
        def pick(choice,items):
            _select(batch,key,vw,choice,profile,plan['section'],current,items)
        resolved.clear()
        for op in plan['segments']:
            chosen=_preferred(choices[op['face']],pick,displayed)
            resolved.append((op,chosen))

    def resolve():
        from process_turning_projection import _load_outlines
        m.ClearSelection2(True)
        _load_outlines(vw,call)
        display.zoom(1.)

    try:
        scales=([1.] if use_face else _preflight(display.zoom,probe,plan['section'],
                    pan=display.pan,vertical=plan['axis']==1,resolve=resolve))
        geom=_Geometry(vw.GetName2,call)
        displayed=[]
        # Native overshoot is a drawing preference, never a system option.
        size=plan['extension_mm']
        require(m.Extension.SetUserPreferenceDouble(10,0,.001*size)
                and abs(m.Extension.GetUserPreferenceDouble(10,0)*1000-size)<.001,
                '本图中心线外伸距离未生效')
        if use_face:
            bindings=face_axis(batch,plan,profile,vw,model,geom)
        for segment,op in resolved:
            _select(batch,key,vw,op,profile,plan['section'],geom,displayed)
            obj=call(m.InsertCenterLine2)
            m.ClearSelection2(True)
            require(obj is not None,'未能建立原生中心线')
            ann=obj.GetAnnotation
            require(ann.GetType==15 and ann.Visible==1 and not ann.IsDangling
                    and ann.GetAttachedEntityCount3==2,'原生中心线未关联两条母线')
            _check_one([geom.target(v) for v in ann.GetAttachedEntities3 or ()],op,profile,plan['section'])
            bindings.append(_binding(ann.GetName,segment,op))
            batch.record('turning_axis',key,ann.GetName,op)
    finally:
        try:
            display.restore()
        finally:
            batch.read()
    return dict(written=len(bindings),bindings=bindings,plan=plan,complete=False,
                needs_readback=True,display_scales=scales,display_offsets_mm=display.offsets)
