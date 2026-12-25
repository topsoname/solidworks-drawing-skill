"""Separate a rooted assembly along several known extraction directions.

Translations are illustration offsets in millimetres. The order and
registered connection points are supplied, not inferred from proximity.
"""
from itertools import product, permutations
from math import dist,hypot
from exploded_study import _add,_scaled,_moved,_separate,_sheet
from isometric_study import _eye,_q,_project
from projection_intervals import number
from section_planes import _bounds
from section_scope import direction,vector
from turret_proximity import hull

ZERO=(0.,0.,0.)


def _box(loop):
    a,b=zip(*loop)
    return min(a),min(b),max(a),max(b)


def _distance(start,others,axis,minimum,clear):
    """Advance only past blockers at the current station.

    A separated part ahead on the ray need not push a small item all
    the way through to its far side. Each step permanently clears at
    least one obstacle in the direction of motion.
    """
    if hypot(*axis)<1.e-8:raise ValueError('分解轴正对观察者，需更改视向')
    reverse=_scaled(axis,-1.)
    remaining=[(a,_box(a)) for a in others]
    t=minimum
    for _ in range(len(remaining)+1):
        loop=_moved(start,_scaled(axis,t))
        x,y,u,v=_box(loop)
        step=0.
        for a,(left,top,right,bottom) in remaining:
            if left>=u+clear or top>=v+clear or right<=x-clear or bottom<=y-clear:continue
            f=_separate(a,loop,axis,clear)
            if f>1.e-7 and _separate(a,loop,reverse,clear)>1.e-7:step=max(step,f)
        if not step:return t
        t+=step
    raise ValueError('未能沿指定方向分开投影轮廓')


def _pack(loops,branches,base,project,clear):
    offset={base:ZERO}
    placed={base:loops[base]}
    moves={}
    links=[]
    for b in branches:
        if not isinstance(b,dict) or set(b)-{'part','parent','axis','min_mm','jogs','at','over','order'}:
            raise ValueError('核对分解分支的实例、父件、装配方向和系统线')
        parent,key=b['parent'],b['part']
        if parent not in offset or key in offset or key not in loops:
            raise ValueError('从基准件依次列出每一分支，父件须先定位，每件只放一次')
        jogs=b.get('jogs',[])
        if not isinstance(jogs,list) or len(jogs)>2:raise ValueError('每个分支可指定至多两个侧移量')
        jogs=[vector(p) for p in jogs]
        axis=direction(b['axis'])
        minimum=number(b.get('min_mm',0.))
        if minimum<0:raise ValueError('分离量须非负')
        start=offset[parent]
        for delta in jogs:
            if hypot(*project(delta))<.01:raise ValueError('侧移量在本视向不可辨')
            start=_add(start,delta)
        d=project(axis)
        polygon=_moved(loops[key],project(start))
        length=_distance(polygon,placed.values(),d,minimum,clear)
        offset[key]=_add(start,axis,length)
        moves[key]=length
        placed[key]=_moved(loops[key],project(offset[key]))
        steps=[_scaled(axis,length),*jogs] if length>1.e-7 else jogs
        at=b.get('at')
        over=b.get('over',False)
        if not isinstance(at,list) or not at or type(over)!=bool:
            raise ValueError('分支至少指定一个三维连接点，穿过零件的系统线须明确')
        pts=[vector(p) for p in at]
        if len(set(pts))!=len(pts):raise ValueError('同一分支不能重复连接点')
        order=b.get('order','auto')
        if order not in ('auto','given'):raise ValueError('指定按给定次序或自动避让')
        links.append((parent,key,pts,steps,over,order=='given'))
    if set(offset)!=set(loops):raise ValueError('检查分解清单，有实例未连接至基准件')
    return offset,placed,moves,links


def _clip(a,b,poly):
    """Length inside a projected, counter-clockwise convex hull."""
    u,v=0.,1.
    dx,dy=b[0]-a[0],b[1]-a[1]
    for i,q in enumerate(poly):
        p=poly[i-1]
        x,y=q[0]-p[0],q[1]-p[1]
        n=hypot(x,y)
        if n<1.e-8:continue
        x,y=x/n,y/n
        position=x*(a[1]-p[1])-y*(a[0]-p[0])
        delta=x*dy-y*dx
        if abs(delta)<1.e-10:
            if position<-1.e-8:return 0.
        elif delta>0:u=max(u,-position/delta)
        else:v=min(v,-position/delta)
        if u>=v:return 0.
    return (v-u)*hypot(dx,dy)


def _cross(a,b,c,d):
    def side(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    return side(a,b,c)*side(a,b,d)<-1.e-7 and side(c,d,a)*side(c,d,b)<-1.e-7


def _ties(offset,rows):
    if not isinstance(rows,list):raise ValueError('补充连接须逐条列出')
    out=[]
    seen=set()
    for row in rows:
        if not isinstance(row,dict) or set(row)-{'a','b','at','order','over'}:
            raise ValueError('补充连接须给两端实例和装配坐标')
        a,b=row['a'],row['b']
        if a==b or a not in offset or b not in offset:raise ValueError('补充连接的端点未配准')
        p=vector(row['at'])
        key=(frozenset((a,b)),p)
        if key in seen:raise ValueError('补充连接重复')
        seen.add(key)
        delta=_add(offset[b],offset[a],-1.)
        order=row.get('order','XYZ')
        over=row.get('over',False)
        if not isinstance(order,str) or sorted(order)!=list('XYZ') or type(over)!=bool:
            raise ValueError('补充连接依次给 XYZ 三轴，须明确是否穿过轮廓')
        seq=[]
        for ch in order:
            i='XYZ'.index(ch)
            if abs(delta[i])>1.e-8:seq.append(tuple(d if j==i else 0. for j,d in enumerate(delta)))
        out.append((a,b,[p],seq,over,'order' in row))
    return out


def _routes(placed,offset,links,project):
    # A jog changes the layout of a subassembly, never the axis of its
    # mating features. Compare bend order without moving either endpoint.
    history=[]
    boxes={k:_box(p) for k,p in placed.items()}
    routes=[]
    blockers=[]
    issues=[]
    def penalty(path,source,target):
        blocked={}
        crosses=0
        for a,b in path:
            x,y,u,v=_box([a,b])
            for k,(i,j,l,m) in boxes.items():
                if k in (source,target) or i>=u or j>=v or l<=x or m<=y:continue
                loss=_clip(a,b,placed[k])
                if loss>.22:blocked[k]=blocked.get(k,0.)+loss
            crosses+=sum(_cross(a,b,c,d) for c,d in history)
        return sum(blocked.values())+len(blocked)*3.+crosses*1.75,blocked
    for source,target,stations,steps,over,fixed in links:
        paths=[]
        for index,order in enumerate([steps] if fixed else permutations(steps)):
            ink=[]
            for p in stations:
                start=_add(p,offset[source])
                for step in order:
                    end=_add(start,step)
                    ink.append((project(start),project(end)))
                    start=end
            cost,blocked=penalty(ink,source,target)
            paths.append((cost,index,ink,blocked))
        _,_,ink,blocked=min(paths)
        if not ink or any(dist(a,b)<.45 for a,b in ink):issues.append('short_guide:'+target)
        if blocked:
            blockers.append(dict(source=source,target=target,possible_cover_mm=blocked))
        routes.append((target,[dict(a=a,b=b,visible=True) for a,b in ink],over))
        history.extend(ink)
    return routes,blockers,issues


def _choices(plan):
    rows=plan['branches']
    yield rows,{}
    alternatives=plan.get('layout_options',[])
    if not isinstance(alternatives,list):raise ValueError('逐组列出允许的排布变体')
    parts={row['part'] for row in rows}
    for edits in alternatives:
        if not isinstance(edits,dict) or not edits or set(edits)-parts:
            raise ValueError('只允许调整已登记的分解实例')
        for change in edits.values():
            if (not isinstance(change,dict) or not change or
                    set(change)-{'jogs','order','min_mm'}):
                raise ValueError('排布搜索不得改动连接、轴向或实例')
        yield [dict(row,**edits.get(row['part'],{})) for row in rows],edits


def _choose(loops,plan,base,project,gap):
    from study_clearance import place,SpaceError
    best=reason=None
    total=0
    def score(rows,edits):
        nonlocal total,best,reason
        total+=1
        offset,placed,moves,links=_pack(loops,rows,base,project,gap+.38)
        links.extend(_ties(offset,plan.get('ties',[])))
        routes,blocked,issues=_routes(placed,offset,links,project)
        edges=[e for _,ink,_ in routes for e in ink]
        try:
            layout=place(placed.values(),edges,plan)
        except SpaceError as exc:
            if reason is None:reason=str(exc)
            return
        lost=sum(sum(b['possible_cover_mm'].values()) for b in blocked)
        length=sum(dist(e['a'],e['b']) for e in edges)
        crossings=sum(_cross(a['a'],a['b'],b['a'],b['b'])
                      for i,a in enumerate(edges) for b in edges[:i])
        width,height=layout[0]
        rank=(len(issues),len(blocked),lost,crossings,width*height,length)
        if best is None or rank<best[0]:
            best=(rank,dict(offset=offset,moves=moves,routes=routes,blocked=blocked,issues=issues,
                            layout=layout,edits=edits,crossings=crossings))
    auto=plan.get('auto_jogs',False)
    if type(auto)!=bool:raise ValueError('自动调整侧移须用布尔值')
    for rows,edits in _choices(plan):
        score(rows,edits)
    if auto and (best is None or any(best[0][:4])):
        # Try small one-branch edits first. Mating axes, minimum extraction
        # distances, parent-child order and registered points are immutable.
        rows=plan['branches']
        for i,row in enumerate(rows):
            if not row.get('jogs'):continue
            for f in (.9,1.1,.75,1.25):
                changed=dict(jogs=[list(_scaled(p,f)) for p in row['jogs']])
                copy=list(rows)
                copy[i]=dict(row,**changed)
                score(copy,{row['part']:changed})
    if not best:raise SpaceError(reason or '检查当前图幅')
    return best[1],total


def render(bodies,plan):
    from axial_verify import _geometry
    if not isinstance(plan,dict) or set(plan)-{'base','eye','scale','branches','paper','margins',
            'resolution','gap_mm','shade_only','ties','layout_options','keep_clear','auto_jogs'}:
        raise ValueError('未识别的多轴分解字段')
    scale=number(plan['scale'])
    gap=number(plan.get('gap_mm',3.))
    if not .0001<=scale<=1000 or gap<.5:raise ValueError('检查图面比例和相邻轮廓净距')
    eye=_eye(plan['eye'])
    def project(p):return _scaled(_q(eye,p),scale)
    base=plan['base']
    if (len(bodies)<2 or base not in bodies or not isinstance(plan['branches'],list)
            or not all(isinstance(k,str) and k.strip() for k in bodies)):
        raise ValueError('指定装配基准件，按分支顺序列出其余实例')
    shade=plan.get('shade_only',[])
    if (not isinstance(shade,list) or not all(isinstance(k,str) and k in bodies for k in shade)
            or len(set(shade))!=len(shade) or shade and not plan.get('resolution',6)):
        raise ValueError('只用明暗表达的实例需要指定采样精度')
    curves={}
    loops={}
    for k,part in bodies.items():
        _geometry(part)
        if k in shade:
            # For flexible items whose path is represented by a spline,
            # the bounding box safely encloses even a missing HLR curve.
            curves[k]=[]
            loops[k]=hull(project(p) for p in product(*zip(*_bounds(part))))
        else:
            curves[k]=list(_project(part,eye,scale))
            loops[k]=hull(p for line in curves[k] for p in line)
        if len(loops[k])<3:raise ValueError('缺少分解轮廓 '+k)
    best,count=_choose(loops,plan,base,project,gap)
    svg,r=_sheet(bodies,plan,curves,loops,best['offset'],best['routes'],best['issues'],
                 eye,scale,project,placement=best['layout'])
    r.update(travel_mm=best['moves'],inspect_guides=best['blocked'],shade_only=shade,
             options_checked=count,layout_edits=best['edits'],guide_crossings=best['crossings'])
    return svg,r
