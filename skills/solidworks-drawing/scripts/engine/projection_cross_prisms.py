"""A constructive witness for two transverse prisms sharing sloping surfaces.

The elevation gives a continuous lower height curve, some of which can be
hidden behind a raised prism. At the junction height the plan fixes that
prism's width. Map oblique creases back to their actual heights. Try a
common sloping end cut only on the flanks which show it. Never use a
proposed missing view to set the dimensions.
"""
from itertools import permutations
from math import dist
from projection_frame import AXES
from view_envelope import _extrude, _single, check


def _point(p,source,target):
    axes={abs(k):v if k>0 else -v for k,v in zip(source,p)}
    return tuple(axes[abs(k)]*(1 if k>0 else -1) for k in target)


def _lines(row,v,axes):
    return [tuple(_point(p,AXES[v][:2],axes) for p in e) for path in row['lines'].values() for e in path]


def _strip(edges,y0,y1,z0,z1,level,eps):
    # Discard the frame and the underside of the upper part. What remains
    # must be exactly one piecewise-linear graph, including hidden lengths.
    spans=[]
    for a,b in edges:
        (y,z),(t,u)=sorted((a,b))
        if abs(t-y)<=eps:
            if min(abs(y-y0),abs(y-y1))>eps:return
            continue
        if any(max(abs(z-q),abs(u-q))<=eps for q in (z0,level,z1)):continue
        spans.append(((y,z),(t,u)))
    spans.sort()
    if (not spans or abs(spans[0][0][0]-y0)>eps or abs(spans[-1][1][0]-y1)>eps or
            any(dist(b[0],a[1])>eps for a,b in zip(spans,spans[1:]))):return
    path=[spans[0][0]]+[b for a,b in spans]
    lo,hi=min(z for y,z in path),max(z for y,z in path)
    if z0+eps<lo<level-eps and level+eps<hi<z1-eps:return path


def _height(path,y,eps):
    for (a,u),(b,v) in zip(path,path[1:]):
        if a-eps<=y<=b+eps:return u+(y-a)*(v-u)/(b-a)
    raise ValueError('交线超出给定投影')


def _caps(plan,path,z0,z1,x0,x1,k,eps):
    cross=[]
    for (a,u),(b,v) in zip(path,path[1:]):
        if (u-k)*(v-k)<0:cross.append(a+(b-a)*(k-u)/(v-u))
        if abs(u-k)<=eps:cross.append(a)
    ends=[]
    for y in cross:
        spans=[sorted([x,t]) for (x,s),(t,h) in plan if max(abs(s-y),abs(h-y))<=eps]
        if not spans:continue
        end=min(a for a,b in spans)
        for a,b in sorted(spans):
            if a>end+eps:return
            end=max(b,end)
        ends.append((min(a for a,b in spans),end))
    if not ends or any(dist(edge,ends[0])>eps for edge in ends):return
    left,right=ends[0]
    if abs(left-x0)<=eps:left=x0
    if abs(right-x1)<=eps:right=x1
    if right-left<=eps or left<x0 or right>x1:return
    top=max(z for _,z in path)
    # The lower end planes run from the outside footprint to the two
    # edges of the landing. Further inward traces determine the upper flanks.
    base=[x0,x1]
    land=[left,right]
    lower=[(a-b)/(k-z0) for a,b in zip(land,base)]
    upper=[None,None]
    evidence=0
    for (x,y),(u,v) in plan:
        if min(abs(x-u),abs(y-v))<=eps:continue
        z,t=(_height(path,w,eps) for w in (y,v))
        if abs(t-z)<=eps:return
        slope=(u-x)/(t-z)
        root=x+(k-z)*slope
        i=0 if abs(root-left)<abs(root-right) else 1
        if abs(root-land[i])>eps or slope*(1-2*i)<0:return
        if min(z,t)<k-eps:
            if abs(slope-lower[i])*(k-z0)>eps:return
        if max(z,t)>k+eps:
            if upper[i] is not None and abs(slope-upper[i])*(z1-k)>eps:return
            upper[i]=slope
        evidence+=1
    if not evidence:return
    high=[x+(z1-k)*(s if s is not None else m) for x,s,m in zip(land,upper,lower)]
    clipped=[x+(top-k)*s for x,s in zip(land,lower)]
    if (high[1]<high[0]-eps or clipped[1]-clipped[0]<=eps or
            min(*high,*clipped)<x0-eps or max(*high,*clipped)>x1+eps):return
    # Do not turn a continuous end plane into two almost coincident
    # surfaces by averaging a through flank with a measured roof ridge.
    for i in range(2):
        run=land[i]+lower[i]*(z1-k)
        if abs(high[i]-run)<=eps:
            high[i]=run
            upper[i]=None
    apex=(high[0] if upper[0] is None else high[1] if upper[1] is None else sum(high)/2)
    upper=[(left,k),(right,k),(high[1],z1),(high[0],z1)]
    if abs(high[1]-high[0])<=eps:upper[2:]=[(apex,z1)]
    lower=[(x0,z0),(x1,z0),(clipped[1],top),(clipped[0],top)]
    return upper,lower


def _hypotheses(side,plan,rows,eps):
    z=AXES[plan][2]
    x=abs(AXES[side][2])
    if x==abs(z):return
    y=6-x-abs(z)
    xp=(x,y)
    side_axes=(y,z)
    pl=_lines(rows[plan],plan,xp)
    el=_lines(rows[side],side,side_axes)
    if not all(any(min(abs(t-u) for t,u in zip(a,b))>eps for a,b in g) for g in (pl,el)):return
    xy=[_point(p,AXES[plan][:2],xp) for p in rows[plan]['outline']]
    yz=[_point(p,AXES[side][:2],side_axes) for p in rows[side]['outline']]
    x0,x1=min(a for a,b in xy),max(a for a,b in xy)
    y0,y1=min(b for a,b in xy),max(b for a,b in xy)
    z0,z1=min(b for a,b in yz),max(b for a,b in yz)
    if len(xy)!=4 or any(min(abs(a-x0),abs(a-x1))>eps or
                         min(abs(b-y0),abs(b-y1))>eps for a,b in xy):return
    box=[None]*3
    box[x-1]=(x0,x1)
    box[y-1]=(y0,y1)
    box[abs(z)-1]=(z0,z1) if z>0 else (-z1,-z0)
    normal=next(name for name,v in AXES.items() if abs(v[2])==y)
    for k in sorted({a[1] for a,b in el if abs(a[1]-b[1])<=eps and z0+eps<a[1]<z1-eps}):
        chain=_strip(el,y0,y1,z0,z1,k,eps)
        if not chain:continue
        chain[0]=(y0,chain[0][1])
        chain[-1]=(y1,chain[-1][1])
        chain=[(t,k if abs(s-k)<=eps else s) for t,s in chain]
        caps=_caps(pl,chain,z0,z1,x0,x1,k,eps)
        if not caps:continue
        def local(points,axes,name):
            return [_point(q,axes,AXES[name][:2]) for q in points]
        section=local([(y0,z0),(y1,z0)]+chain[::-1],side_axes,side)
        a,b=[local(q,(x,z),normal) for q in caps]
        yield (side,normal,section,a,b,box,k)


def _assemble(side,normal,section,top,end,box,k):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common,BRepAlgoAPI_Fuse
    y=abs(AXES[normal][2])-1
    lower=_extrude(side,section,box)
    stop=_extrude(normal,end,box)
    roof=_extrude(normal,top,box,limits=box[y])
    cut=BRepAlgoAPI_Common(lower,stop)
    if not cut.IsDone():raise ValueError('侧向裁切失败')
    add=BRepAlgoAPI_Fuse(_single(cut.Shape()),roof)
    if not add.IsDone():raise ValueError('交叠体无法合并')
    add.SimplifyResult()
    return _single(add.Shape())


def find(rows,eps,cap=6):
    from projection_shadow import independent
    from step_sight import _encode_edges
    if any('hidden' not in r['lines'] for r in rows.values()):return
    seen=set()
    for side,plan in permutations(rows,2):
        try:
            for spec in _hypotheses(side,plan,rows,eps):
                shape=_assemble(*spec)
                body=_encode_edges(shape)
                residuals=check(body,rows,eps)
                if any(t['length'] for t in residuals.values()):continue
                proof=independent(shape,rows,eps)
                key=tuple(proof['boundary'])
                if key in seen:continue
                seen.add(key)
                yield dict(shape=shape,body=body,proof=proof,checks=residuals,discrepancy_mm=0.,
                           crossing=dict(profile=side,plan=plan,level=spec[-1]))
                if len(seen)>=cap:return
        except (ValueError,RuntimeError,OverflowError):
            continue
