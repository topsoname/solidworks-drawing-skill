"""Pack a declared axial disassembly order in an isometric study.

All instances enter in a common assembly frame. Only translations in
nominated directions are permitted. This arranges illustration space,
not a physical motion plan or an inference of which mates may be broken.
"""
from math import dist, hypot, sqrt

from isometric_study import _eye, _path, _project, _q
from projection_intervals import number, xy
from section_scope import direction, product, vector
from turret_proximity import hull
from view_envelope import segments


def _add(p,q,k=1.):
    return tuple(a+k*b for a,b in zip(p,q))


def _scaled(p,k):
    return tuple(x*k for x in p)


def _moved(points,offset):
    return [_add(p,offset) for p in points]


def _separate(a,b,d,gap):
    """How far to move B along projected d to clear A in that direction.

    For every convex-hull edge normal n with positive n.d the linear
    separation inequality supplies one sufficient upper threshold. The
    first separating direction suffices, including the travel direction.
    All larger moves are safe for this pair.
    """
    import numpy as np
    length=hypot(*d)
    if length<1.e-8:raise ValueError('分解方向正对视线，换观察方向')
    u,v=d[0]/length,d[1]/length
    normal=(-v,u)
    if (max(map(lambda p:product(p,normal),a))+gap<=min(map(lambda p:product(p,normal),b))
        or max(map(lambda p:product(p,normal),b))+gap<=min(map(lambda p:product(p,normal),a))):
        return 0.
    a,b=np.asarray(a),np.asarray(b)
    edges=np.vstack([np.roll(p,1,axis=0)-p for p in (a,b)])
    axes=np.column_stack((-edges[:,1],edges[:,0]))
    axes=np.vstack([axes,[u,v]])
    lengths=np.hypot(*axes.T)
    axes=axes[lengths>1.e-10]/lengths[lengths>1.e-10,None]
    den=axes@d
    axes[den<0]*=-1
    den=np.abs(den)
    ids=den>1.e-9*length
    active=axes[ids]
    # Avoid one BLAS operation per support point for small contours.
    def support(points,sign):
        values=[]
        step=max(1,180000//len(points))
        for i in range(0,len(active),step):
            section=active[i:i+step]
            products=points[:,0,None]*section[:,0]+points[:,1,None]*section[:,1]
            values.append((products*sign).max(axis=0))
        return np.hstack(values)*sign
    sa=support(a,1)
    sb=support(b,-1)
    return max(0.,number(float(((sa+gap-sb)/den[ids]).min())))


def _plan(names,plan):
    if not isinstance(plan,dict) or set(plan)-{'layers','axis','base','eye','gap_mm','scale',
            'lift','links','paper','margins','resolution','keep_clear'}:
        raise ValueError('未识别的分解图字段')
    if len(names)<2 or not all(isinstance(n,str) and n.strip() for n in names):
        raise ValueError('用独立的实例名列出至少两个零件')
    if not isinstance(plan.get('layers'),list) or not plan['layers']:
        raise ValueError('须按装配轴列出实例顺序')
    groups=[]
    for layer in plan['layers']:
        g=[layer] if isinstance(layer,str) else layer
        if not isinstance(g,list) or not g or any(not isinstance(i,str) for i in g):
            raise ValueError('同一层可列出并排的实例')
        groups.append(g)
    flat=sum(groups,[])
    if set(flat)!=set(names) or len(flat)!=len(names):
        raise ValueError('每个零件实例须且仅须出现一次')
    lift=plan.get('lift',{})
    if not isinstance(lift,dict) or set(lift)-set(names):raise ValueError('侧向分解实例缺失')
    if plan.get('base') not in names or plan['base'] in lift:
        raise ValueError('须指定一个不作侧移的基准件')
    return groups,{k:direction(d) for k,d in lift.items()}


def _pack(loops,plan):
    groups,lift=_plan(loops,plan)
    scale=number(plan['scale'])
    gap=number(plan.get('gap_mm',3.))
    if scale<=0 or gap<.5:raise ValueError('比例须为正，分解净距至少为图面 0.5 mm')
    # HLR curve approximation is 0.008 mm per side. Allow for line width too.
    gap+=.38
    axis=direction(plan['axis'])
    eye=_eye(plan['eye'])
    if not isinstance(plan.get('links'),list) or not all(isinstance(e,dict) for e in plan['links']):
        raise ValueError('须提供各条真实连接')
    def project(v):return _scaled(_q(eye,v),scale)
    primary=project(axis)
    if hypot(*primary)<1.e-8:raise ValueError('主分解方向正对视线')
    index={k:i for i,g in enumerate(groups) for k in g}
    elbows={k:[] for k in lift}
    for e in plan['links']:
        a,b=e['a'],e['b']
        if index[a]==index[b]:continue
        if a in lift:elbows[a].append(project(vector(e['at'])))
        if b in lift:elbows[b].append(project(vector(e.get('to',e['at']))))
    tracks={}
    stations={}
    offsets={}
    for group in groups:
        fixed=[k for k in group if k not in lift]
        if not fixed:raise ValueError('有侧向分解的层至少保留一件作为基准')
        staged={k:loops[k] for k in fixed}
        for k in group:
            if k not in lift:
                offsets[k]=(0.,0.,0.)
                continue
            d=project(lift[k])
            length=max(_separate(a,loops[k],d,gap) for a in staged.values())
            # A branch may now sit on the projected axis of a different
            # fastener that runs from an earlier to a later layer. Advance
            # the branch until all such paths can be followed independently.
            n=_scaled((-primary[1],primary[0]),1/hypot(*primary))
            if product(n,d)<0:n=(-n[0],-n[1])
            rise=product(n,d)
            if rise>1.e-7:
                levels=[]
                for e in plan['links']:
                    lo,hi=sorted([index[e['a']],index[e['b']]])
                    if lo<index[k]<hi:levels.append(product(project(vector(e['at'])),n))
                edge=[product(p,n) for p in loops[k]]
                low,high=min(edge),max(edge)
                for h in sorted(levels):
                    if low+rise*length-gap<h<high+rise*length+gap:
                        length=max(length,(h+gap-low)/rise)
            offsets[k]=_scaled(lift[k],length)
            staged[k]=hull(_moved(loops[k],project(offsets[k]))+elbows[k])
        # Keep fasteners on the same station if possible. Stagger those
        # that would hide one another in the selected projection.
        def order(k):
            p=[product(q,primary) for q in loops[k]]
            return min(p)+max(p)
        local={}
        for k in sorted(fixed,key=order):
            local[k]=max((_separate(loops[i],loops[k],primary,gap)+t
                          for i,t in local.items()),default=0.)
        if len(fixed)>1 and len(fixed)!=len(group) and max(local.values())>1.e-8:
            raise ValueError('同层需错开且有侧移，按配对关系拆成相邻层')
        for k in group:
            local.setdefault(k,0.)
            if local[k]:staged[k]=_moved(staged[k],_scaled(primary,local[k]))
        shift=max(stations.values(),default=0.)
        for k in group:
            for i,a in tracks.items():
                shift=max(shift,stations[i]+_separate(a,staged[k],primary,gap))
        for k in group:
            tracks[k]=staged[k] if k in lift else loops[k]
            stations[k]=shift+local[k]
    base=stations[plan['base']]
    axial={k:_scaled(axis,t-base) for k,t in stations.items()}
    return axial,offsets


def _links(links,axial,offsets,project,axis):
    if not isinstance(links,list) or not links:raise ValueError('须指定实际连接点')
    routes=[]
    used=set()
    groups={i:{i} for i in axial}
    problems=[]
    for e in links:
        if not isinstance(e,dict) or set(e)-{'a','b','at','to','id','over'}:
            raise ValueError('须给出连接的两个实例及共同装配坐标')
        i,j=e['a'],e['b']
        if i==j or i not in axial or j not in axial:raise ValueError('连接必须跨两个已列实例')
        key=e['id']
        if not isinstance(key,str) or not key.strip() or key in used:raise ValueError('每条连接须有独立标识')
        used.add(key)
        merged=groups[i]|groups[j]
        for k in merged:groups[k]=merged
        a=vector(e['at'])
        b=vector(e.get('to',a))
        if type(e.get('over',False))!=bool:raise ValueError('穿过轮廓的连接须单独指定')
        diff=_add(a,b,-1)
        if dist(diff,_scaled(axis,product(diff,axis)))>1.e-6:
            raise ValueError('同一轴向连接的两端未在一条轴线上')
        start,end=_add(a,axial[i]),_add(b,axial[j])
        pts=[_add(start,offsets[i]),start,end,_add(end,offsets[j])]
        ink=[]
        for p,q in zip(pts,pts[1:]):
            if dist(p,q)<1.e-7:continue
            c,d=project(p),project(q)
            if dist(c,d)<.45:problems.append('short_guide:'+key)
            ink.append(dict(a=c,b=d,visible=True))
        if not ink:problems.append('collapsed_guide:'+key)
        routes.append((key,ink,e.get('over',False)))
    if len(next(iter(groups.values())))!=len(axial):raise ValueError('尚有零件未通过系统线连接到主体')
    return routes,problems

def _combine(bodies,move):
    from OCP.BRep import BRep_Builder
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.TopoDS import TopoDS_Compound
    from OCP.gp import gp_Trsf,gp_Vec
    tool=BRep_Builder()
    joined=TopoDS_Compound()
    tool.MakeCompound(joined)
    for k,m in bodies.items():
        if not any(move[k]):
            tool.Add(joined,m)
            continue
        t=gp_Trsf()
        t.SetTranslation(gp_Vec(*move[k]))
        tool.Add(joined,BRepBuilderAPI_Transform(m,t,False).Shape())
    return joined


def _fit(points,plan):
    from study_clearance import SpaceError
    margins=plan.get('margins',[10]*4)
    if not isinstance(margins,list) or len(margins)!=4 or min(map(number,margins))<1:
        raise ValueError('依次给出左、上、右、下的留边')
    left,top,right,bottom=margins
    points=list(points)
    x,y=map(min,zip(*points))
    u,v=map(max,zip(*points))
    needed=(u-x+left+right,v-y+top+bottom)
    w,h=xy(plan.get('paper',needed))
    if min(w-needed[0],h-needed[1])<-.00001:
        raise SpaceError('当前视向及比例至少需要 %.2f × %.2f mm，检查分层、方向和图幅'%needed)
    return (w,h),(left+(w-needed[0])/2-x,top+(h-needed[1])/2-y)


def render(bodies,plan):
    """Return an SVG sheet with vector linework and an optional tonal layer."""
    from axial_verify import _geometry
    if isinstance(plan,dict) and 'branches' in plan:
        from exploded_branches import render as multi
        return multi(bodies,plan)
    _plan(bodies,plan)
    eye=_eye(plan['eye'])
    axis=direction(plan['axis'])
    scale=number(plan['scale'])
    if not .0001<=scale<=1000:raise ValueError('比例超出绘图范围')
    def project(p):return _scaled(_q(eye,p),scale)
    _links(plan.get('links'),dict.fromkeys(bodies,(0,0,0)),dict.fromkeys(bodies,(0,0,0)),project,axis)
    curves={}
    loops={}
    for k,shape in bodies.items():
        _geometry(shape)
        curves[k]=list(_project(shape,eye,scale))
        loops[k]=hull(p for line in curves[k] for p in line)
        if len(loops[k])<3:raise ValueError('存在无有效轮廓的装配件')
    axial,offsets=_pack(loops,plan)
    move={k:_add(v,offsets[k]) for k,v in axial.items()}
    routes,issues=_links(plan.get('links'),axial,offsets,project,axis)
    return _sheet(bodies,plan,curves,loops,move,routes,issues,eye,scale,project,offsets)


def _sheet(bodies,plan,curves,loops,move,routes,issues,eye,scale,project,offsets=None,placement=None):
    from cad_tone import underlay
    planes=[[],[]]
    for key,ink,over in routes:planes[int(over)].extend(ink)
    guides=[segments(ink) for ink in planes]
    if placement is None:
        from study_clearance import place
        parts=[_moved(loop,project(move[k])) for k,loop in loops.items()]
        placement=place(parts,[p for runs in guides for p in runs],plan)
    (w,h),(x,y)=placement
    paths={k:[_moved(line,project(move[k])) for line in lines] for k,lines in curves.items()}
    res=plan.get('resolution',6)
    if type(res)!=int or res<0:raise ValueError('灰度采样密度应为非负整数，零表示只画线')
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.6f}mm" height="{h:.6f}mm" '
         f'viewBox="0 0 {w:.6f} {h:.6f}">']
    trans=f'transform="translate({x:.6f} {y:.6f})" fill="none"'
    def guide(lines):
        if not lines:return
        out.append(f'<g {trans} stroke="#292929" stroke-width=".18" stroke-dasharray="7 1.2 1.2 1.2">')
        out.extend(f'<path d="{_path((s["a"],s["b"]))}"/>' for s in lines)
        out.append('</g>')
    guide(guides[0])
    if res:
        body=_combine(bodies,move)
        out.append(underlay(body,eye,(-eye[1],eye[0],0),(x,y),sqrt(1.5)*scale,(w,h),res))
    out.append(f'<g {trans} stroke="#161616" stroke-width=".27" stroke-linejoin="round">')
    for i,lines in enumerate(paths.values()):
        out.append(f'<g id="part-{i+1}">')
        out.extend(f'<path d="{_path(l)}"/>' for l in lines)
        out.append('</g>')
    out.append('</g>')
    guide(guides[1])
    out.append('</svg>')
    return '\n'.join(out),dict(issues=issues,eye=eye,scale=scale,paper=[w,h],origin=[x,y],
        movement_mm=move,lift_mm=offsets,instances=list(paths),connections=len(routes),
        segments=sum(map(len,guides)))
