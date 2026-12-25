"""Recover small convex polyhedra from complete registered line views.

A convex vertex has at least three independent incident edge directions.
Even end-on, at least two non-parallel projected strokes meet there.
Crossings are possibilities, not evidence of a vertex. A candidate must
also reproduce every visible and hidden interval by native reprojection.
Solids with omitted hidden edges, recesses or curved edges are out of scope.
"""
from functools import lru_cache
from itertools import combinations
from math import dist,hypot
from projection_frame import AXES,dot
from projection_intervals import _trace_line
from view_envelope import _snap,check,segments

_LIMIT=16


def _project(p,v):
    return tuple(p[k-1] if k>0 else -p[-k-1] for k in AXES[v][:2])


def _junctions(edges,eps):
    points=set()
    for s,t in combinations(edges,2):
        a,b=s['a'],s['b']
        p,q=t['a'],t['b']
        x,y=b[0]-a[0],b[1]-a[1]
        u,v=q[0]-p[0],q[1]-p[1]
        det=x*v-y*u
        if abs(det)<=1.e-9*hypot(x,y)*hypot(u,v):continue
        dx,dy=p[0]-a[0],p[1]-a[1]
        f,g=(dx*v-dy*u)/det,(dx*y-dy*x)/det
        if (max(0,-f,f-1)*hypot(x,y)<=eps and max(0,-g,g-1)*hypot(u,v)<=eps):
            points.add((a[0]+f*x,a[1]+f*y))
        if len(points)>200:return set()
    return set(_snap(points,eps).values())


def _lift(views,ink,eps):
    """Intersect two vertex rays. All other projections must have a junction too."""
    uv={v:_junctions(ink[v],eps) for v in views}
    if any(len(s)<3 or len(s)>_LIMIT for s in uv.values()):return []
    a,b=min((x for x in combinations(views,2) if abs(AXES[x[0]][2])!=abs(AXES[x[1]][2])),
            key=lambda x:len(uv[x[0]])*len(uv[x[1]]))
    result=set()
    for p in uv[a]:
        for q in uv[b]:
            r=[[] for _ in range(3)]
            for view,point in ((a,p),(b,q)):
                for k,x in zip(AXES[view],point):
                    r[abs(k)-1].append(x if k>0 else -x)
            if any(max(s)-min(s)>eps for s in r):continue
            node=tuple(sum(s)/len(s) for s in r)
            if all(any(dist(_project(node,v),j)<=eps for j in uv[v])for v in views):
                result.add(node)
    return sorted(result)


def _bits(mask):
    while mask:
        bit=mask & -mask
        yield bit.bit_length()-1
        mask-=bit


def _sub(a,b):
    return tuple(x-y for x,y in zip(a,b))


def _planes(nodes,eps):
    """On-plane, above and below masks allow reuse across convex hulls."""
    result={}
    for i,j,k in combinations(range(len(nodes)),3):
        a,b,c=(nodes[n] for n in (i,j,k))
        s,t=_sub(b,a),_sub(c,a)
        w=tuple(s[d-2]*t[d-1]-s[d-1]*t[d-2] for d in range(3))
        h=hypot(*w)
        if h<=eps*max(dist(a,b),dist(b,c),dist(a,c)):continue
        u=tuple(x/h for x in w)
        same=above=below=0
        for t,p in enumerate(nodes):
            d=dot(_sub(p,a),u)
            if d>eps:above|=1<<t
            elif d< -eps:below|=1<<t
            else:same|=1<<t
        if above or below:result.setdefault(same,(above,below,u))
    return tuple((on,*pair) for on,pair in result.items())


def _limit_face(nodes,mask,u,eps):
    """Project to the strongest coordinate plane, keep only extreme corners."""
    k=max(range(3),key=lambda i:abs(u[i]))
    pts=sorted((nodes[n][(k+1)%3],nodes[n][(k+2)%3],n) for n in _bits(mask))
    def half(seq):
        out=[]
        for p in seq:
            while len(out)>1:
                a,b=out[-2:]
                d=(b[0]-a[0])*(p[1]-b[1])-(b[1]-a[1])*(p[0]-b[0])
                if d>eps*dist(a[:2],p[:2]):break
                out.pop()
            out.append(p)
        return [t[2] for t in out[:-1]]
    face=half(pts)+half(reversed(pts))
    return tuple(face if u[k]>0 else face[::-1])


def _shape(nodes,faces):
    from OCP.BRepBuilderAPI import (BRepBuilderAPI_MakeFace,BRepBuilderAPI_MakePolygon,
                                   BRepBuilderAPI_MakeSolid,BRepBuilderAPI_Sewing)
    from OCP.BRepLib import BRepLib
    from OCP.TopoDS import TopoDS
    from OCP.TopAbs import TopAbs_SHELL
    from OCP.gp import gp_Pnt
    from view_envelope import _single
    sew=BRepBuilderAPI_Sewing()
    for face in faces:
        ring=BRepBuilderAPI_MakePolygon()
        for i in face:ring.Add(gp_Pnt(*nodes[i]))
        ring.Close()
        patch=BRepBuilderAPI_MakeFace(ring.Wire(),True)
        if not patch.IsDone():raise ValueError('棱面不共面')
        sew.Add(patch.Face())
    sew.Perform()
    shell=sew.SewedShape()
    if shell.IsNull() or shell.ShapeType()!=TopAbs_SHELL or sew.NbFreeEdges():
        raise ValueError('棱面未闭合')
    result=BRepBuilderAPI_MakeSolid(TopoDS.Shell(shell)).Solid()
    if not BRepLib.OrientClosedSolid_s(result):raise ValueError('候选实体朝向冲突')
    return _single(result)


def _graph(nodes,rows,ink,eps):
    """A real edge cannot cast a missing interval when hidden lines are included."""
    used=[]
    proj={v:[_project(p,v) for p in nodes] for v in rows}
    for v,t in rows.items():
        for p in t['outline']:
            used.append(sum(1<<i for i,q in enumerate(proj[v]) if dist(q,p)<=eps))
    links=[0]*len(nodes)
    for i,j in combinations(range(len(nodes)),2):
        for v in rows:
            a,b=proj[v][i],proj[v][j]
            if dist(a,b)<=2*eps:continue
            if any(t['state']=='missing' for t in _trace_line(dict(a=a,b=b),ink[v],eps)):
                break
        else:
            links[i]|=1<<j
            links[j]|=1<<i
    return links,sorted(set(used),key=int.bit_count)


def _masks(links,need):
    """Require each selected vertex to have at least three possible real edges."""
    def search(chosen,possible):
        mask=chosen|possible
        while True:
            weak=sum(1<<i for i in _bits(mask) if (links[i]&mask).bit_count()<3)
            if not weak:break
            if weak&chosen:return
            possible&=~weak
            mask&=~weak
        if mask.bit_count()<4:return
        for group in need:
            if not mask&group:return
            if not group&chosen and (group&mask).bit_count()==1:
                chosen|=group&mask
                possible&=~group
        if not possible:
            yield mask
            return
        bit=possible & -possible
        yield from search(chosen,possible^bit)
        yield from search(chosen|bit,possible^bit)
    yield from search(0,(1<<len(links))-1)


def _facets(nodes,rows,ink,eps):
    links,need=_graph(nodes,rows,ink,eps)
    tol=min(eps*.01,1.e-7)
    planes=_planes(nodes,tol)
    @lru_cache(maxsize=4096)
    def face(ids,u):
        return _limit_face(nodes,ids,u,tol)

    for trial,mask in enumerate(_masks(links,need)):
        if trial>=6000:return
        facets=[]
        sides={}
        for on,above,below,n in planes:
            group=on&mask
            if group.bit_count()<3 or bool(above&mask)==bool(below&mask):continue
            u=tuple(-t for t in n) if above&mask else n
            bound=face(group,u)
            if len(bound)<3:continue
            if len(bound)<group.bit_count():break
            if any(not links[i]&(1<<j) for i,j in zip(bound,bound[1:]+bound[:1])):break
            facets.append(bound)
            for i,j in zip(bound,bound[1:]+bound[:1]):
                sides.setdefault((min(i,j),max(i,j)),[]).append(u)
        else:
            if len(facets)<4 or any(len(t)!=2 for t in sides.values()):continue
            if mask.bit_count()-len(sides)+len(facets)!=2:continue
            if len(set(i for f in facets for i in f))!=mask.bit_count():continue
            if _matches(nodes,rows,sides,eps):yield mask,facets


def _matches(nodes,rows,sides,eps):
    from view_envelope import discrepancy
    for v in rows:
        k=AXES[v][2]
        lines=[]
        for (i,j),normals in sides.items():
            visible=any(n[abs(k)-1]*(1 if k>0 else -1)>=-1.e-10 for n in normals)
            lines.append(dict(a=_project(nodes[i],v),b=_project(nodes[j],v),visible=visible))
        if discrepancy(rows[v]['lines'],segments(lines),eps)['length']>0:return False
    return True


def find(rows,eps,cap=12):
    """No solution here means no witness found, not a contradiction."""
    if any('hidden' not in t['lines'] for t in rows.values()):return []
    ink={v:[dict(a=a,b=b,visible=k=='visible')
                     for k,ls in t['lines'].items() for a,b in ls] for v,t in rows.items()}
    nodes=_lift(rows,ink,eps)
    if not 4<=len(nodes)<=_LIMIT:return []
    from step_sight import _encode_edges
    from projection_shadow import independent
    results=[]
    for mask,faces in _facets(nodes,rows,ink,eps):
        try:
            shape=_shape(nodes,faces)
            body=_encode_edges(shape)
            checks=check(body,rows,eps)
            if any(t['length'] for t in checks.values()):continue
            proof=independent(shape,rows,eps)
        except (ValueError,RuntimeError):
            continue
        selected=list(_bits(mask))
        results.append(dict(shape=shape,body=body,checks=checks,discrepancy_mm=0.,proof=proof,
                            vertices=[nodes[i] for i in selected],
                            facets=[[selected.index(i) for i in face] for face in faces]))
        if len(results)>=cap:break
    return results
