"""Lift registered oblique straight runs without turning crossings into joints.

Only consider bends at input station triples. The planar ink is split at
all collinear stations, including points obscured by longer coincident
runs. A true 3D intersection away from a station still disqualifies a
simple centreline.
"""
from bisect import bisect_left
from collections import defaultdict
from functools import lru_cache
from itertools import combinations,product
from math import dist
from projection_frame import AXES

_TOL=1.e-8


def _main(a,b):
    return max(range(len(a)),key=lambda i:abs(b[i]-a[i]))


def on(a,b,p):
    i=_main(a,b)
    if a[i]==b[i]:return dist(p,a)<_TOL
    t=(p[i]-a[i])/(b[i]-a[i])
    if t<0. or t>1.:return False
    return all(abs((z-x)-t*(y-x))<=_TOL for x,y,z in zip(a,b,p))


def lattice(a,b,levels):
    """Return a sorted subdivision in true coordinates, not independent axes."""
    if a>b:a,b=b,a
    if a==b:return [a]
    i=_main(a,b)
    result=[a,b]
    for x in levels[i]:
        if not min(a[i],b[i])<x<max(a[i],b[i]):continue
        t=(x-a[i])/(b[i]-a[i])
        p=[]
        for j,grid in enumerate(levels):
            value=a[j]+t*(b[j]-a[j])
            idx=bisect_left(grid,value-_TOL)
            if idx==len(grid) or abs(grid[idx]-value)>_TOL:break
            p.append(grid[idx])
        else:result.append(tuple(p))
    return sorted(result)


def grids(levels,cameras):
    return {v:[levels[n-1] if n>0 else [-x for x in reversed(levels[-n-1])]
               for n in AXES[v][:2]] for v in cameras}


def graph(levels,ink,ids,avoid,via,camera):
    points=[p for p in product(*levels)
            if p not in avoid and all(camera(p,k) in visible for k,visible in ink.items())]
    if len(points)>320:return None,0
    views=grids(levels,ink)
    @lru_cache(maxsize=30000)
    def span(k,a,b):
        if a==b:return 0
        if a>b:a,b=b,a
        if (k,a,b) in ids:return 1<<ids[k,a,b]
        parts=lattice(a,b,views[k])
        seen=0
        for u,v in zip(parts,parts[1:]):
            idx=ids.get((k,u,v))
            if idx is None:return
            seen|=1<<idx
        return seen
    out=defaultdict(dict)
    covered=0
    for p,q in combinations(points,2):
        seen=0
        for k in views:
            bits=span(k,camera(p,k),camera(q,k))
            if bits is None:break
            seen|=bits
        else:
            # If a station falls inside a straight run, the two shorter
            # subruns cover the same ink. Never count both descriptions.
            if len(lattice(p,q,levels))>2 or any(on(p,q,t) for t in avoid):continue
            for i,t in enumerate(via):
                if on(p,q,t):seen|=1<<(len(ids)+i)
            out[p][q]=out[q][p]=seen
            covered|=seen
    return out,covered


def collision(a,b,c,d):
    """Reject internal junctions. A planar crossing can be a true skew pair."""
    if a in (c,d) or b in (c,d):return False
    if any(max(x,y)<min(u,v)-_TOL or max(u,v)<min(x,y)-_TOL
           for x,y,u,v in zip(a,b,c,d)):return False
    p,q,r=(tuple(y-x for x,y in zip(l,h)) for l,h in ((a,b),(c,d),(a,c)))
    def det(u,v,i,j):return u[i]*v[j]-u[j]*v[i]
    den,i,j=max(((det(p,q,i,j),i,j)for i,j in ((0,1),(0,2),(1,2))),key=lambda t:abs(t[0]))
    if abs(den)<=1.e-14*dist(a,b)*dist(c,d):
        return on(a,b,c) or on(a,b,d) or on(c,d,a) or on(c,d,b)
    t=det(r,q,i,j)/den
    s=det(r,p,i,j)/den
    return (0<=t<=1 and 0<=s<=1 and
            all(abs(t*x-s*y-z)<=_TOL for x,y,z in zip(p,q,r)))
