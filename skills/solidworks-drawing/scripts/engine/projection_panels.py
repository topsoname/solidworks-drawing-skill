"""Construct faceted candidates with steps or re-entrant edges on a registered projection.

Each bounded cell carries two affine depths for a single run of material.
They may hinge, end or step across an observed line. A change of back plane
alone must project as hidden. The other views constrain each physical edge;
a closed B-rep and full hidden-line reprojection are required for acceptance.
"""
from collections import defaultdict
from functools import lru_cache
from itertools import combinations,product
from math import dist,fsum
from projection_frame import AXES
from projection_intervals import _trace_line
from projection_hulls import _project,_shape
from view_envelope import _near,_area,_single,outline,check,segments,discrepancy


def _point(v,p,d):
    out=[0.]*3
    for k,x in zip(AXES[v],(*p,d)):
        out[abs(k)-1]=x if k>0 else -x
    return tuple(round(x,8) for x in out)


def _elevations(v,p,ink,eps):
    """Possible depths from actual adjacent views. Include intermediate edge crossings."""
    values=[]
    origin=_point(v,p,0.)
    for key,lines in ink.items():
        axes=AXES[key][:2]
        k=abs(AXES[v][2])
        if all(abs(a)!=k for a in axes):continue
        j=int(abs(axes[1])==k)
        base=_project(origin,key)[1-j]
        sign=1 if axes[j]==AXES[v][2] else -1
        for t in lines:
            a,b=t['a'],t['b']
            lo,hi=a[1-j],b[1-j]
            if base<min(lo,hi)-eps or base>max(lo,hi)+eps:continue
            if abs(hi-lo)<=eps:values.extend((sign*a[j],sign*b[j]))
            else:values.append(sign*(a[j]+(base-lo)/(hi-lo)*(b[j]-a[j])))
    grid=[]
    for h in sorted(values):
        if not grid or h-grid[-1]>eps:grid.append(round(h,8))
    return grid


def _model_space(loops,eps):
    """Subdivide long edges at neighbouring T junctions before matching the two depths."""
    points={p for loop in loops for p in loop}
    uses=defaultdict(list)
    for i,loop in enumerate(loops):
        for a,b in zip(loop,loop[1:]+loop[:1]):
            sub=[a]+sorted((p for p in points if p not in (a,b) and _near(p,a,b,eps)),
                           key=lambda p:dist(p,a))+[b]
            for x,y in zip(sub,sub[1:]):
                uses[tuple(sorted((x,y)))].append(i)
    return uses


def _at(z,p):
    return round(z[0]*p[0]+z[1]*p[1]+z[2],8)


def _depths(loop,stations,eps,accept=None):
    """All affine sheets interpolating the given corner elevations."""
    a,b,c=max(combinations(loop,3),key=lambda h:abs(_area(h)))
    den=2*_area((a,b,c))
    if abs(den)<eps*eps:return []
    choices=[]
    for i,j,k in product(stations[a],stations[b],stations[c]):
        s=((j-i)*(c[1]-a[1])-(k-i)*(b[1]-a[1]))/den
        t=((k-i)*(b[0]-a[0])-(j-i)*(c[0]-a[0]))/den
        z=round(s,12),round(t,12),round(i-s*a[0]-t*a[1],9)
        heights=[_at(z,p)for p in loop]
        if all(any(abs(d-h)<=eps for d in stations[p])for h,p in zip(heights,loop)):
            choices.append((z,heights))
    # A visible crease constrains only the near plane, a hidden one only
    # the far plane. Test individual planes before forming their product.
    back=[pair for pair in choices if not accept or accept(pair[0],False)]
    front=[pair for pair in choices if not accept or accept(pair[0],True)]
    for (a,low),(b,high) in product(back,front):
        gap=[x-y for x,y in zip(high,low)]
        if min(gap)>=-1.e-7 and max(gap)>2*eps:yield a,b


def _path(a,b):
    return tuple(x for i,x in enumerate(a+b) if x!=(a+b)[i-1])


def _step(edge,first,second,kind,eps):
    """Return true edges and wall panels, rejecting disconnected or crossing runs."""
    a,b=edge
    def ends(z):return _at(z,a),_at(z,b)
    def link(i,j):
        return _path(((a,i[0]),(b,i[1])),((b,j[1]),(a,j[0])))
    if not second:
        x,y=map(ends,first)
        return (x,y),[link(x,y)]
    if (first[1]==second[1])!=(kind=='hidden'):return
    if first==second:return
    # Require a positive overlap along the join. It may taper to a single endpoint.
    gap=[min(_at(f[1],p) for f in (first,second))-max(_at(f[0],p) for f in (first,second))
         for p in edge]
    if max(gap)<=eps or min(gap)<-eps:return
    strokes=[];walls=[]
    for u,v in zip(first,second):
        if u==v:continue
        l,r=ends(u),ends(v)
        strokes.append(l)
        delta=[y-x for x,y in zip(l,r)]
        if max(map(abs,delta))>eps:
            if min(delta)<-eps and max(delta)>eps:return
            strokes.append(r);walls.append(link(l,r))
    return strokes,walls


def _projected(v,ink,eps):
    """Reject absent line intervals before any CAD construction."""
    @lru_cache(maxsize=15000)
    def allowed(a,b):
        for key,items in ink.items():
            if key==v:continue
            u,w=_project(a,key),_project(b,key)
            if dist(u,w)<=2*eps:continue
            if any(q['state']=='missing' for q in _trace_line(dict(a=u,b=w),items,eps)):
                return False
        return True
    @lru_cache(maxsize=30000)
    def panel(edge,first,second,kind):
        info=_step(edge,first,second,kind,eps)
        if info is None:return
        cuts,walls=info
        links=set()
        for ds in cuts:
            a,b=sorted(_point(v,p,d) for p,d in zip(edge,ds))
            if not allowed(a,b):return
            links.add((a,b))
        return links,walls
    return panel,allowed


def _skin(loops,selected,walls,v):
    nodes=[];faces=[]
    def index(p,d):
        node=_point(v,p,d)
        if node not in nodes:nodes.append(node)
        return nodes.index(node)
    for i,loop in enumerate(loops):
        for z in selected[i]:faces.append([index(p,_at(z,p)) for p in loop])
    for wall in walls:
        if len(wall)>=3:faces.append([index(p,d)for p,d in wall])
    s=_shape(nodes,faces)
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    unify=ShapeUpgrade_UnifySameDomain(s,True,True,False)
    unify.Build()
    return _single(unify.Shape())


def _rim(v,walls,links,allowed,eps):
    """A shared depth interval on two noncoplanar walls is itself a real edge."""
    fans=defaultdict(list)
    for wall in walls:
        ends=defaultdict(list)
        for p,d in wall:ends[p].append(d)
        for p,ds in ends.items():
            if len(ds)==2:
                r=next(q for q in ends if q!=p)
                fans[p].append((r,min(ds),max(ds)))
    for p,fan in fans.items():
        # More than two split wall intervals on one vertical edge
        # would leave touching volumes without a manifold neighbourhood.
        if len(fan)>2:
            for _,a,_ in fan:
                if sum(lo<=a and hi>a+eps for _,lo,hi in fan)>2:return False
        for (q,a,b),(r,c,d) in combinations(fan,2):
            x,y=max(a,c),min(b,d)
            if y<=x+eps:continue
            if abs(2*_area((p,q,r)))<=eps*max(dist(p,q),dist(p,r)):continue
            u,w=_point(v,p,x),_point(v,p,y)
            if not allowed(u,w):return False
            links.add(tuple(sorted((u,w))))
    return True


def _spans(v,links,ink,eps):
    """Check completeness without deciding visibility until the B-rep is made."""
    for key,paths in ink.items():
        if key==v:continue
        got=segments([dict(a=_project(a,key),b=_project(b,key),visible=True)for a,b in links])
        if discrepancy({'visible':[(t['a'],t['b'])for t in paths]},got,eps)['length']:return False
    return True


def _hypotheses(v,loops,ink,eps,seen):
    uses=_model_space(loops,eps)
    if any(len(ids)>2 for ids in uses.values()):return
    stations={p:_elevations(v,p,ink,eps) for p in {q for e in uses for q in e}}
    if any(not h or len(h)>6 for h in stations.values()):return
    around=defaultdict(list)
    for e,ids in uses.items():
        if len(ids)==2:
            stroke=_trace_line(dict(a=e[0],b=e[1]),ink[v],eps)
            if len(stroke)!=1:return
            for i,j in (ids,ids[::-1]):around[i].append((e,j,stroke[0]['state']))
        else:around[ids[0]].append((e,None,'visible'))
    from projection_rays import filter_for
    consistent=filter_for(v,loops,ink,eps,_point,_at)
    panel,allowed=_projected(v,ink,eps)
    options={}

    @lru_cache(8192)
    def lift(z,p):
        return _point(v,p,_at(z,p))

    base=min(min(ds) for ds in stations.values())
    for i,lp in enumerate(loops):
        tests={near:[e for e,j,k in around[i] if j is None or (k=='visible')==near]
               for near in (True,False)}
        def accept(z,near):
            for a,b in tests[near]:
                u,w=lift(z,a),lift(z,b)
                if not (allowed(u,w) if u<w else allowed(w,u)):return False
            return True
        opts=list(_depths(lp,stations,eps,accept))
        if not opts:return
        options[i]=opts
    order=[]
    while len(order)<len(loops):
        order.append(min((i for i in options if i not in order),
                         key=lambda i:(-sum(j in order for e,j,k in around[i]),len(options[i]),i)))
    joins={i:[(e,j,k)for e,j,k in around[i] if j is None or order.index(j)<order.index(i)]
           for i in order}
    chosen={}
    steps=0
    def assign(edges,walls,choices):
        nonlocal steps
        if len(chosen)==len(order):
            if not _rim(v,walls,edges,allowed,eps):return
            key=frozenset(edges)
            if key in seen:return
            if not consistent(chosen,walls,edges):return
            if not _spans(v,edges,ink,eps):return
            seen.add(key)
            yield dict(chosen),walls
            return
        i=order[len(chosen)]
        for d in choices[i]:
            steps+=1
            if steps>32000:return
            extra=set();parts=[]
            for e,j,k in joins[i]:
                info=panel(e,d,chosen.get(j),k)
                if not info:break
                extra.update(info[0]);parts.extend(info[1])
            else:
                chosen[i]=d
                yield from assign(edges|extra,walls+parts,choices)
                del chosen[i]
    # Prioritize a single continuous base before allowing back relief.
    # The second pass remains unconstrained and shares only a set of edges.
    simple={i:[d for d in choices if all(abs(_at(d[0],p)-base)<=eps for p in loops[i])]
            for i,choices in options.items()}
    raised={i:[d for d in choices if min(_at(d[1],p)-base for p in loops[i])>eps]
            for i,choices in simple.items()}
    if all(raised.values()) and raised!=simple:
        yield from assign(set(),[],raised)
        steps=0
    if all(simple.values()) and any(len(simple[i])!=len(options[i]) for i in options):
        yield from assign(set(),[],simple)
        steps=0
    yield from assign(set(),[],options)


def find(rows,eps,cap=12,*,mirror=()):
    if any('hidden' not in t['lines'] for t in rows.values()):return []
    ink={v:[dict(a=a,b=b,visible=k=='visible')
                     for k,ls in t['lines'].items() for a,b in ls] for v,t in rows.items()}
    from step_sight import _encode_edges
    from projection_shadow import independent
    seen=set();results=[]
    for v,row in rows.items():
        lines=row['lines']
        loops=outline(lines['visible']+lines['hidden'],eps,interior=True)
        if not 2<=len(loops)<=9:continue
        if abs(fsum(_area(loop)for loop in loops)-_area(row['outline']))>eps**2:continue
        for selected,walls in _hypotheses(v,loops,ink,eps,seen):
            if len(seen)>140:return results
            try:
                shape=_skin(loops,selected,walls,v)
                if mirror:
                    from projection_centers import inventory
                    if not set(mirror).issubset(inventory(shape)['planes']):continue
                body=_encode_edges(shape)
                checks=check(body,rows,eps)
                if any(t['length'] for t in checks.values()):continue
                proof=independent(shape,rows,eps)
            except (ValueError,RuntimeError):
                continue
            results.append(dict(shape=shape,body=body,checks=checks,discrepancy_mm=0.,proof=proof,
                                partition_view=v,relief=[dict(loop=lp,depth=selected[i])
                                                       for i,lp in enumerate(loops)]))
            if len(results)>=cap:return results
    return results
