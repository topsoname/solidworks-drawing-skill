"""Construct a candidate from the intersection of line-drawing silhouettes.

Coordinates are registered model mm in projection_frame. A consistent
envelope need not be the actual object. Explicit holes and material inside
a silhouette cannot be inferred from its outer loop alone.
"""
from collections import defaultdict
from itertools import combinations
from math import atan2,dist,fsum,hypot
from projection_frame import AXES,basis
from projection_intervals import number,xy


def edge(pair,eps):
    if not isinstance(pair,(tuple,list)) or len(pair)!=2:raise ValueError('须给线段的两个端点')
    a,b=map(xy,pair)
    if dist(a,b)<=2*eps:raise ValueError('线段太短，无法按指定误差判断')
    return a,b


def _snap(points,eps):
    """Use one coordinate for coincident stations, never chain-close a gap."""
    lookup=[]
    for d in (0,1):
        bins=[]
        for x in sorted(set(p[d] for p in points)):
            if not bins or x-bins[-1][0]>eps:bins.append([x])
            else:bins[-1].append(x)
        lookup.append({q:(v[0]+v[-1])/2 for v in bins for q in v})
    return {p:(lookup[0][p[0]],lookup[1][p[1]]) for p in points}


def _near(p,a,b,eps):
    dx,dy=b[0]-a[0],b[1]-a[1]
    span=hypot(dx,dy)
    s,t=p[0]-a[0],p[1]-a[1]
    return abs(s*dy-t*dx)<=eps*span and 0<s*dx+t*dy<span*span


def _area(loop):
    return .5*fsum(a[0]*b[1]-b[0]*a[1] for a,b in zip(loop,loop[1:]+loop[:1]))


def _reduce(loop,eps):
    while len(loop)>3:
        for i,q in enumerate(loop):
            if _near(q,loop[i-1],loop[(i+1)%len(loop)],eps):
                del loop[i]
                break
        else:break
    return loop


def outline(edges,eps,*,interior=False):
    """Trace the unbounded face or bounded cells. Include T junctions and split witness edges.

    Only visible object lines belong here. Never let a centreline or hidden
    edge close a gap. A disconnected internal contour is checked afterwards.
    """
    if len(edges)<3:raise ValueError('外轮廓不足三条实边')
    if len(edges)>180:raise ValueError('单视图超过 180 段，请分件处理并移除非轮廓标注')
    # Some exports keep both carriers unbroken across a real junction.
    # A planar intersection is only a candidate vertex in this projection.
    # It is never evidence of a common point in 3D.
    points={p for s in edges for p in s}
    for (a,b),(p,q) in combinations(edges,2):
        dx,dy=b[0]-a[0],b[1]-a[1]
        u,v=q[0]-p[0],q[1]-p[1]
        det=dx*v-dy*u
        if abs(det)<=1.e-10*hypot(dx,dy)*hypot(u,v):continue
        tx,ty=p[0]-a[0],p[1]-a[1]
        alpha=(tx*v-ty*u)/det
        beta=(tx*dy-ty*dx)/det
        if 0<alpha<1 and 0<beta<1:points.add((a[0]+alpha*dx,a[1]+alpha*dy))
        if len(points)>480:raise ValueError('同一视图交点过密，需分开处理')
    snap=_snap(points,eps)
    points=set(snap.values())
    graph=defaultdict(set)
    for a,b in edges:
        a,b=snap[a],snap[b]
        if a==b:raise ValueError('端点误差覆盖实际结构')
        ordered=[a]+sorted((p for p in points if p!=a and p!=b and _near(p,a,b,eps)),
                           key=lambda p:dist(a,p))+[b]
        for p,q in zip(ordered,ordered[1:]):
            graph[p].add(q);graph[q].add(p)
    # Prune dangling internal hints, but never fabricate an outside edge.
    queue=[p for p,r in graph.items() if len(r)<2]
    while queue:
        a=queue.pop()
        for b in graph.pop(a,()):
            graph[b].remove(a)
            if len(graph[b])<2:queue.append(b)
    stars={p:sorted(neighbours,key=lambda q:atan2(q[1]-p[1],q[0]-p[0]))
           for p,neighbours in graph.items()}
    seen=set()
    outer=[]
    inner=[]
    for p,ix in stars.items():
        for q in ix:
            if (p,q) in seen:continue
            loop=[]
            a,b=p,q
            while (a,b) not in seen:
                seen.add((a,b));loop.append(a)
                ns=stars[b]
                a,b=b,ns[ns.index(a)-1]
            area=_area(loop)
            if area<-eps*eps:outer.append(loop)
            if area>eps*eps and len(set(loop))==len(loop):inner.append(_reduce(loop,eps))
    if interior:return inner
    if not outer:raise ValueError('轮廓未闭合，不能由虚线代替')
    loop=max(outer,key=lambda r:-_area(r))
    if len(set(loop))!=len(loop):raise ValueError('外边界分叉或仅以点相接')
    if any(min(p[d] for p in loop)>min(p[d] for p in points)+eps or
           max(p[d] for p in loop)<max(p[d] for p in points)-eps for d in (0,1)):
        raise ValueError('外轮廓未闭合或另有分离的投影')
    return _reduce(loop[::-1],eps)


def _range(view,path):
    out={}
    for d,w in enumerate(AXES[view][:2]):
        values=[p[d] if w>0 else -p[d] for p in path]
        out[abs(w)-1]=(min(values),max(values))
    return out


def prepare(given,epsilon):
    """'hidden' absent = omitted, [] = expected to be empty."""
    eps=number(epsilon)
    if eps<1.e-6 or not isinstance(given,dict) or not 2<=len(given)<=6:raise ValueError('至少两投影并给误差')
    ranges=defaultdict(list)
    rows={}
    for v,t in given.items():
        if (v not in AXES or not isinstance(t,dict) or not {'visible'}<=set(t)<={'visible','hidden'}
                or any(not isinstance(x,(list,tuple)) for x in t.values())):
            raise ValueError('给出基本视图的完整实线，虚线省略时请移除此字段')
        if sum(map(len,t.values()))>180:raise ValueError('单视图超过 180 段，须先确认轮廓')
        lines={name:[edge(e,eps)for e in paths] for name,paths in t.items()}
        path=outline(lines['visible'],eps)
        rows[v]=dict(lines=lines,outline=path)
        for k,r in _range(v,path).items():ranges[k].append(r)
    if len(ranges)!=3:raise ValueError('投影方向不足，无法确定垂直于图面的范围')
    box=[]
    for k in range(3):
        ext=ranges[k]
        if any(max(t)-min(t)>eps for t in zip(*ext)):
            raise ValueError('视图未配准或同向外形尺寸不符 '+'XYZ'[k])
        box.append(tuple(fsum(t)/len(t) for t in zip(*ext)))
    # Tiny drafting offsets at one shared elevation must not create a real
    # sliver when two prisms meet. Never move the observations used to
    # score a candidate, and never collapse distinct levels of one profile.
    stations=defaultdict(list)
    for v,row in rows.items():
        for d,k in enumerate(AXES[v][:2]):
            sign=1 if k>0 else -1
            for x in {p[d] for p in row['outline']}:
                stations[abs(k)-1].append((x*sign,v,d,sign))
    new={}
    for coords in stations.values():
        levels=[]
        for rec in sorted(coords):
            if not levels or rec[0]-levels[-1][0][0]>eps:levels.append([rec])
            else:levels[-1].append(rec)
        for level in levels:
            if len(level)<2:continue
            if len({q[1] for q in level})!=len(level):
                raise ValueError('本视图含过近的不同台阶，须缩小误差或明确对应')
            mean=fsum(q[0] for q in level)/len(level)
            for x,v,d,sign in level:new[v,d,x*sign]=mean*sign
    for v,row in rows.items():
        row['raw_outline']=row['outline']
        row['outline']=[tuple(new.get((v,d,x),x) for d,x in enumerate(p))
                        for p in row['raw_outline']]
    return rows,box


def _extrude(view,loop,box,*,limits=None):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon,BRepBuilderAPI_MakeFace
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.gp import gp_Pnt,gp_Vec
    right,up,eye=basis(view)
    eye_axis=AXES[view][2]
    a,b=box[abs(eye_axis)-1]
    lo,hi=(a,b) if eye_axis>0 else (-b,-a)
    pad=1.+(hi-lo)*.03
    if limits is not None:
        start,end=limits
        if start is not None:a=start
        else:a-=pad
        if end is not None:b=end
        else:b+=pad
        lo,hi=(a,b) if eye_axis>0 else (-b,-a)
        pad=0.
    w=BRepBuilderAPI_MakePolygon()
    for x,y in loop:
        w.Add(gp_Pnt(*(x*p+y*q+(lo-pad)*z for p,q,z in zip(right,up,eye))))
    w.Close()
    if not w.IsDone():raise ValueError('投影边未闭合')
    f=BRepBuilderAPI_MakeFace(w.Wire())
    if not f.IsDone():raise ValueError('投影边界不能构成平面')
    from OCP.BRepCheck import BRepCheck_Analyzer
    if not BRepCheck_Analyzer(f.Face()).IsValid():raise ValueError('轮廓自交或出现重边')
    v=gp_Vec(*(x*(hi-lo+2*pad) for x in eye))
    return BRepPrimAPI_MakePrism(f.Face(),v).Shape()


def _single(s):
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_SOLID
    it=TopExp_Explorer(s,TopAbs_SOLID)
    if not it.More() or not BRepCheck_Analyzer(s).IsValid():
        raise ValueError('相交后未得到有效实体')
    result=it.Current();it.Next()
    if it.More():raise ValueError('投影只以点线相接或得到多个独立体')
    return result


def intersect(tools,keys):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    s=tools[keys[0]]
    for name in keys[1:]:
        f=BRepAlgoAPI_Common(s,tools[name])
        if not f.IsDone():raise ValueError('投影交集计算未完成')
        s=f.Shape()
    return _single(s)

def segments(edges):
    """Collapse model-coincident straight strokes, retaining visible priority."""
    groups=defaultdict(lambda:defaultdict(lambda:[0,0]))
    for edge in edges:
        if 'a' not in edge:raise ValueError('直棱形体不应有未确认弧线')
        a,b=edge['a'],edge['b']
        length=dist(a,b)
        if length<1.e-7:continue
        dx,dy=((v-u)/length for u,v in zip(a,b))
        if dx< -1.e-9 or (abs(dx)<=1.e-9 and dy<0):dx,dy=-dx,-dy
        key=round(dx,11),round(dy,11),round(a[1]*dx-a[0]*dy,7)
        left,right=sorted(round(x*dx+y*dy,7) for x,y in (a,b))
        group=groups[key]
        i=int(edge['visible'])
        group[left][i]+=1;group[right][i]-=1
    out=[]
    for (dx,dy,c),group in sorted(groups.items()):
        def point(x):return (dx*x-dy*c,dy*x+dx*c)
        h=v=0
        current=start=None
        for stop,(dh,dv) in sorted(group.items()):
            h+=dh;v+=dv
            nxt=True if v else False if h else None
            if current!=nxt:
                if current is not None:out.append(dict(a=point(start),b=point(stop),visible=current))
                start,current=stop,nxt
    return out


def projection(body,view):
    from step_sight import _project
    linework,other=_project(body,view,prepared=True)
    if other:raise ValueError('投影含有待复核的曲线')
    return segments(linework)


def _differences(a,b,eps):
    from projection_intervals import _trace_line
    for e in a:
        span=dist(e['a'],e['b'])
        if span<=eps:continue
        want='visible' if e['visible'] else 'hidden'
        for q in _trace_line(e,b,min(eps,.45*span)):
            if q['state']!=want and dist(q['a'],q['b'])>eps:
                yield dict(a=q['a'],b=q['b'],expected=want,observed=q['state'])


def _shifted(missing,extra,eps):
    """Match only unambiguous parallel displacements, never change a reading."""
    pairs=[]
    for i,p in enumerate(missing):
        if p['observed']!='missing':continue
        a,b=p['a'],p['b']
        length=dist(a,b)
        dx,dy=((q-h)/length for h,q in zip(a,b))
        for j,q in enumerate(extra):
            if p['expected']!=q['expected']:continue
            c,d=q['a'],q['b']
            if dx*(d[0]-c[0])+dy*(d[1]-c[1])<0:c,d=d,c
            shifts=[]
            for u,v in ((a,c),(b,d)):
                x,y=v[0]-u[0],v[1]-u[1]
                if abs(x*dx+y*dy)>eps:break
                shifts.append(y*dx-x*dy)
            if len(shifts)!=2 or abs(shifts[0]-shifts[1])>eps:continue
            offset=abs(sum(shifts)*.5)
            if offset>eps:pairs.append((i,j,offset))
    return [dict(source=i,model=j,distance=off) for i,j,off in pairs
            if sum(1 for a,b,_ in pairs if i==a or b==j)==1]


def discrepancy(lines,rendered,eps):
    """Compare the whole input in both directions, not just the stated edges."""
    src=segments([dict(a=a,b=b,visible=k=='visible') for k,r in lines.items()for a,b in r])
    got=[x for x in rendered if x['visible'] or 'hidden' in lines]
    supplement=list(_differences(src,got,eps))
    unmatched=list(_differences(got,src,eps))
    # A change from hidden to visible is already reported by the forward pass.
    extra=[q for q in unmatched if q['observed']=='missing']
    report=dict(missing_or_changed=supplement,extra=extra,
                length=fsum(dist(q['a'],q['b']) for q in supplement+extra))
    if supplement and extra:
        shifts=_shifted(supplement,extra,eps)
        if shifts:report['parallel_offsets']=shifts
    return report


def check(body,rows,eps):
    return {v:discrepancy(row['lines'],projection(body,v),eps)
            for v,row in rows.items()}


def candidates(given,epsilon=.001,*,first=False):
    """Try all silhouette pairs before trimming additional material.

    A third sketch may have rounding at an intersection. Use it as a
    check even when only two sketches generated the envelope.
    """
    from step_sight import _encode_edges
    rows,box=prepare(given,epsilon)
    tools={v:_extrude(v,t['outline'],box) for v,t in rows.items()}
    opts=[seq for seq in combinations(rows,2) if abs(AXES[seq[0]][2])!=abs(AXES[seq[1]][2])]
    if len(rows)>2:opts.append(tuple(rows))
    result=[]
    errors=[]
    for seq in opts:
        try:
            shape=intersect(tools,seq)
            body=_encode_edges(shape)
            residuals=check(body,rows,epsilon)
            residual=fsum(q['length'] for q in residuals.values())
        except (ValueError,RuntimeError) as exc:
            errors.append(dict(from_views=seq,reason=str(exc)))
            continue
        result.append(dict(from_views=seq,body=body,shape=shape,checks=residuals,
                           discrepancy_mm=residual))
        if first and residual==0:break
    if not result:raise ValueError('不能建立单实体投影交集 '+str(errors))
    result.sort(key=lambda x:x['discrepancy_mm'])
    return result,errors
