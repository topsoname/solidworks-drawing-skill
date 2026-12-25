"""Reject hidden-line contradictions in a panel hypothesis before building a B-rep.

Samples are only a filter. Survivors still require complete projections, solid
validity and an independent visibility check for every supplied line interval.
"""
from functools import lru_cache
from math import dist,inf
from projection_frame import AXES
from projection_shadow import _area


def _xyz(view,p):
    return tuple(p[k-1] if k>0 else -p[-k-1] for k in AXES[view])


def _convex(loop):
    signs=[_area(loop[i-2],loop[i-1],p) for i,p in enumerate(loop)]
    return min(signs)>=-1.e-9 or max(signs)<=1.e-9


def _probes(partition,ink,eps):
    for key,paths in ink.items():
        if abs(AXES[key][2])==abs(AXES[partition][2]):continue
        probes=[]
        for s in paths:
            a,b=s['a'],s['b']
            if dist(a,b)<20*eps:continue
            for t in (.319,.681):
                p=tuple(x+t*(y-x) for x,y in zip(a,b))
                # At a crossing, coincident ink can belong to the
                # other segment. Leave that station for the full check.
                for other in paths:
                    if other is s:continue
                    u,w=other['a'],other['b']
                    if (abs(_area(u,w,p))<=eps*dist(u,w) and
                            all(min(x,y)-eps<=z<=max(x,y)+eps for x,y,z in zip(u,w,p))):
                        break
                else:probes.append((p,s['visible']))
        if probes:yield key,probes


def filter_for(partition,loops,ink,eps,point,at):
    views=dict(_probes(partition,ink,eps))
    if not views or not all(map(_convex,loops)):return lambda *args:True
    items=[(v,p,vis) for v,probe in views.items() for p,vis in probe]
    indices={v:[i for i,(w,p,vis) in enumerate(items) if w==v] for v in views}

    @lru_cache(maxsize=8000)
    def surface(face):
        # A convex polygon covers the union of the triangles in its fan.
        out={}
        for v in views:
            pts=[_xyz(v,p) for p in face]
            a=pts[0]
            for b,c in zip(pts[1:],pts[2:]):
                d=_area(a,b,c)
                if abs(d)<1.e-8:continue
                for i in indices[v]:
                    p=items[i][1]
                    r=_area(b,c,p)/d
                    if r< -1.e-9:continue
                    s=_area(c,a,p)/d
                    if s< -1.e-9 or r+s>1.000000001:continue
                    depth=r*a[2]+s*b[2]+(1-r-s)*c[2]
                    out[i]=max(depth,out.get(i,-inf))
        return tuple(out.items())

    @lru_cache(maxsize=8000)
    def edge(link):
        result=[]
        for v in views:
            a,b=(_xyz(v,p) for p in link)
            size=dist(a[:2],b[:2])
            if size<=eps:continue
            x,y=b[0]-a[0],b[1]-a[1]
            for i in indices[v]:
                p=items[i][1]
                if abs(_area(a,b,p))>size*eps:continue
                t=((p[0]-a[0])*x+(p[1]-a[1])*y)/(size*size)
                if -1.e-9<=t<=1.000000001:
                    result.append((i,a[2]+t*(b[2]-a[2])))
        return result

    @lru_cache(maxsize=8000)
    def plane(i,z):
        return surface(tuple(point(partition,p,at(z,p)) for p in loops[i]))

    @lru_cache(maxsize=8000)
    def wall(points):
        return surface(tuple(point(partition,p,h)for p,h in points))

    def consistent(assigned,walls,links):
        skin=[-inf]*len(items)
        line=skin.copy()
        for pair in links:
            for i,d in edge(pair):
                if d>line[i]:line[i]=d
        for j,planes in assigned.items():
            for z in planes:
                for i,d in plane(j,z):
                    if d>skin[i]:skin[i]=d
        for w in walls:
            for i,d in wall(w):
                if d>skin[i]:skin[i]=d
        for i,(_,p,visible) in enumerate(items):
            if line[i]==-inf or skin[i]==-inf:continue
            if visible and line[i]<skin[i]-eps:return False
            if not visible and line[i]>=skin[i]-1.e-7:return False
        return True
    return consistent
