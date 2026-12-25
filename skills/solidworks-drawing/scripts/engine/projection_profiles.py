"""Identify constant-depth strips carrying through-slopes in a drawing.

Each strip has a full linear top profile over one common flat base. In
the side view the high end is on the silhouette. The lower horizontal
edge is hidden exactly when the taller end is nearer the viewer. Do not
switch profiles at a crossing or treat a hidden continuation as a gap.
"""
from itertools import product
from math import fsum,prod
from projection_frame import AXES
from projection_intervals import _trace_line
from view_envelope import _extrude,_single,check


def _traces(rows,v):
    return [dict(a=a,b=b,visible=kind=='visible')
            for kind,items in rows[v]['lines'].items() for a,b in items]


def _full(rows,v,box,eps):
    """Find straight lines supported over their whole span, not extensions."""
    axis=AXES[v][0]
    sign=1 if axis>0 else -1
    x,X=box[abs(axis)-1]
    z,Z=box[2]
    ink=_traces(rows,v)
    slopes=[]
    for t in ink:
        x0,y=t['a']
        x1,Y=t['b']
        if abs(x1-x0)<max((X-x)/6,2*eps):continue
        def at(q):return y+(Y-y)*(q*sign-x0)/(x1-x0)
        low,high=at(x),at(X)
        if min(low,high)<z-eps or max(low,high)>Z+eps or max(low,high)<=z+2*eps:continue
        line=dict(a=(sign*x,low),b=(sign*X,high))
        if any(q['state']=='missing' for q in _trace_line(line,ink,eps)):continue
        if any(abs(a-low)<=eps and abs(b-high)<=eps for a,b in slopes):continue
        slopes.append((low,high))
    return slopes


def _bands(rows,view,side,box,eps):
    """Resolve the near/remote end of a slope by the side-view line type."""
    depth=abs(AXES[view][2])-1
    step=1 if AXES[side][0]>0 else -1
    slopes=_full(rows,view,box,eps)
    if len(slopes)<2 or not any(abs(a-b)>eps for a,b in slopes):return []
    spans=set(box[depth])
    ink=_traces(rows,side)
    for t in ink:
        for p in (t['a'],t['b']):spans.add(step*p[0])
    for name in rows:
        if name not in ('U','D'):continue
        orient=1 if AXES[name][depth]>0 else -1
        for q in _traces(rows,name):
            if abs(q['a'][depth]-q['b'][depth])<=eps:
                spans.add(orient*q['a'][depth])
    levels=[]
    for at in sorted(spans):
        if not levels or at-levels[-1]>eps:levels.append(at)
    if not 3<=len(levels)<=13:return []
    result=[]
    for a,b in zip(levels,levels[1:]):
        if b-a<=2*eps:return []
        def covered(z,state):
            span=dict(a=(step*a,z),b=(step*b,z))
            return all(q['state']==state for q in _trace_line(span,ink,eps))
        choices=[]
        for p,q in slopes:
            near,far=(p,q) if AXES[side][2]<0 else (q,p)
            if not covered(max(p,q),'visible'):continue
            if abs(p-q)>eps:
                expected=('visible' if near<far or min(p,q)<=box[2][0]+eps else
                          'hidden' if 'hidden' in rows[side]['lines'] else 'missing')
                if not covered(min(p,q),expected):continue
            choices.append((a,b,p,q))
        if not choices:return []
        result.append(choices)
    return result


def _build(view,box,bands,eps):
    from study_union import fused
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    u=AXES[view][0]
    x,X=box[abs(u)-1]
    z=box[2][0]
    if u<0:x,X=-x,-X
    stock=None
    for a,b,h,H in bands:
        loop=[(x,z),(X,z)]
        if H>z+eps:loop.append((X,H))
        if h>z+eps:loop.append((x,h))
        if u<0:loop.reverse()
        piece=_extrude(view,loop,box,limits=(a,b))
        if stock is None:stock=piece
        else:
            stock=fused(stock,piece,disjoint=True)
    cleaner=ShapeUpgrade_UnifySameDomain(stock,True,True,True)
    cleaner.Build()
    return _single(cleaner.Shape())


def ranked(rows,box,eps,limit=24):
    from step_sight import _encode_edges
    for view in rows:
        if view in ('U','D'):continue
        for side in rows:
            if side in ('U','D') or abs(AXES[view][2])==abs(AXES[side][2]):continue
            options=_bands(rows,view,side,box,eps)
            if not options or prod(map(len,options))>limit:continue
            answers=[]
            for bands in product(*options):
                try:
                    model=_build(view,box,bands,eps)
                    body=_encode_edges(model)
                    checks=check(body,rows,eps)
                except (ValueError,RuntimeError):continue
                if fsum(t['length'] for t in checks.values())!=0.:continue
                answers.append(dict(from_views=[view,side],strips=bands,shape=model,
                                    body=body,checks=checks,discrepancy_mm=0.))
            if answers:return answers
    return []
