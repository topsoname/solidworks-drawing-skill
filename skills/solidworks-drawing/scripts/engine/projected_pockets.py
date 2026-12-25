"""Search a bounded family of straight pocket and bevel hypotheses.

Only a bounded projected cell can be a tool profile. Stop planes must come
from another view. Treat every cut as a hypothesis until independent HLR
comparison with the entire drawing, including the depth of each recess.
"""
from math import dist,fsum
from projection_frame import AXES
from projection_intervals import _trace_line
from view_envelope import outline,_extrude,_single,check,_area


def _axes(rows,epsilon):
    """Prefer registered silhouette stations over raw internal endpoints."""
    fixed=[set() for _ in range(3)]
    other=[set() for _ in range(3)]
    for v,q in rows.items():
        for j,a in enumerate(AXES[v][:2]):
            i=abs(a)-1
            s=1 if a>0 else -1
            fixed[i].update(s*p[j] for p in q['outline'])
            other[i].update(s*p[j] for lines in q['lines'].values() for pair in lines for p in pair)
    def add(main,rest):
        target=sorted(main)
        bins=[]
        for val in sorted(rest):
            if any(abs(val-x)<=epsilon for x in target):continue
            if not bins or val-bins[-1][0]>epsilon:bins.append([val])
            else:bins[-1].append(val)
        return sorted(target+[(t[0]+t[-1])/2 for t in bins])
    return [add(a,b) for a,b in zip(fixed,other)]


def _cells(t,eps):
    # Hidden strokes can close a recessed profile, never the silhouette.
    ink=t['lines']['visible']
    wire=t['lines'].get('hidden')
    seen=set()
    for lines in ([ink,ink+wire] if wire else [ink]):
        for contour in outline(lines,eps,interior=True):
            key=frozenset(contour)
            if key not in seen:
                seen.add(key)
                yield contour


def _missing(result):
    return {v:[dict(a=q['a'],b=q['b'],visible=q['expected']=='visible')
               for q in t['missing_or_changed']] for v,t in result['checks'].items()}


def _score(lines,marks,eps,front=None):
    total=0.
    for a,b in lines:
        if dist(a,b)<=2*eps:continue
        for q in _trace_line(dict(a=a,b=b),marks,eps):
            if q['state']=='missing':continue
            slope=min(abs(x-y) for x,y in zip(a,b))>eps
            weight=1.6 if slope else 1.
            if front is not None and (q['state']=='visible')!=front:weight*=.3
            total+=weight*dist(q['a'],q['b'])
    return total


def _support(v,loop,lim,box,missing,eps):
    # At a proposed stop, side and top projections can substantiate not
    # just its coordinate but how far it runs across the material.
    normal=abs(AXES[v][2])-1
    intervals={abs(w)-1:sorted(p[j]*(1 if w>0 else -1) for p in loop)
               for j,w in enumerate(AXES[v][:2])}
    d,D=(p if x is None else x for x,p in zip(lim,box[normal]))
    score=0.
    for side,marks in missing.items():
        if not marks or abs(AXES[side][2])==normal+1:continue
        a,b=AXES[side][:2]
        if abs(a)-1!=normal:a,b=b,a
        shift=intervals[abs(b)-1]
        s,t=shift[0],shift[-1]
        def point(r,h):
            x,y=(r if a>0 else -r),(h if b>0 else -h)
            return (x,y) if a==AXES[side][0] else (y,x)
        stops=[(point(r,s),point(r,t)) for r in lim if r is not None]
        flanks=[(point(d,h),point(D,h)) for h in (s,t)]
        score+=_score(stops+flanks,marks,eps)
    return score


def _continue_slopes(t,loop,eps):
    """Rejoin a measured straight edge through a projected junction.

    If a continuous ramp also bounds a pocket, independent rounding of
    two heights would leave a spurious crease. Intersect the other side
    of the cell with the *actual* ramp. Never extrapolate beyond the
    original observation or move a second outer vertex.
    """
    path=t['outline']
    if not set(path).intersection(loop):return loop
    from view_envelope import _near
    proposals={}
    for i,p in enumerate(loop):
        if p not in path:continue
        h=path.index(p)
        for q in (path[h-1],path[(h+1)%len(path)]):
            dx,dy=q[0]-p[0],q[1]-p[1]
            if min(abs(dx),abs(dy))<=eps:continue
            for j in (-1,1):
                k=(i+j)%len(loop)
                r=loop[k]
                if r in path or not _near(p,q,r,eps):continue
                # The incline has to be present, not just plausible.
                if not any(_near(p,a,b,eps) and (_near(r,a,b,eps) or
                        min(dist(r,a),dist(r,b))<=eps)
                        for a,b in t['lines']['visible']):continue
                x,y=loop[(k+j)%len(loop)]
                u,v=x-r[0],y-r[1]
                det=dx*v-dy*u
                if abs(det)<.1*dist(p,q)*dist(r,(x,y)):continue
                a=((p[0]-r[0])*v-(p[1]-r[1])*u)/det
                pivot=(p[0]-a*dx,p[1]-a*dy)
                if a>0 and dist(pivot,r)<eps:proposals.setdefault(k,set()).add(pivot)
    return [next(iter(proposals[i])) if len(proposals.get(i,()))==1 else p
            for i,p in enumerate(loop)]


def _tools(rows,box,baseline,eps):
    axes=_axes(rows,eps)
    missing=_missing(baseline)
    for v,t in rows.items():
        marks=missing[v]
        if not marks:continue
        normal=abs(AXES[v][2])-1
        lo,hi=box[normal]
        levels=[h for h in axes[normal] if lo+2*eps<h<hi-2*eps]
        if len(levels)>20:continue
        stops=[(None,None)]
        for h in levels:stops.extend([(None,h),(h,None)])
        stops.extend((x,y) for i,x in enumerate(levels) for y in levels[i+1:] if y-x>2*eps)
        def point(p):
            coords=[]
            for q,w in zip(p,AXES[v][:2]):
                sign=1 if w>0 else -1
                target=min(axes[abs(w)-1],key=lambda x:abs(x-sign*q))
                coords.append(target*sign if abs(target-sign*q)<=eps else q)
            return tuple(coords)
        full=abs(_area(t['outline']))
        for raw in _cells(t,eps):
            loop=_continue_slopes(t,list(map(point,raw)),eps)
            area=abs(_area(loop))
            if area<=eps*eps or area>=full-eps*eps:continue
            pairs=list(zip(loop,loop[1:]+loop[:1]))
            if any(dist(a,b)<=2*eps for a,b in pairs):continue
            terms={f:_score(pairs,marks,eps,f) for f in (False,True)}
            if max(terms.values())<=eps:continue
            for lim in stops:
                near=lim[int(AXES[v][2]>0)] is None
                gain=_support(v,loop,lim,box,missing,eps)
                if None not in lim and gain<=eps:continue
                yield terms[near]+gain,area,v,loop,lim


def _try(shape,tool):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    op=BRepAlgoAPI_Cut(shape,tool)
    if not op.IsDone():raise ValueError('切除失败')
    swept=ShapeUpgrade_UnifySameDomain(op.Shape(),True,True,True)
    swept.Build()
    return _single(swept.Shape())


def _opposite(first,second):
    """Cut both sides of the same profile to retain an interior rib."""
    if first[2:4]!=second[2:4]:return False
    for left,right in ((first[4],second[4]),(second[4],first[4])):
        low,stop=left
        start,high=right
        if (low is None and high is None and start is not None
                and stop is not None and stop<start):return True
    return False


def improve(rows,box,baseline,epsilon,*,budget=72,steps=3):
    """Revisit alternatives when an attractive first cut leaves a mismatch."""
    from heapq import heappush,heappop
    from step_sight import _encode_edges
    if baseline['discrepancy_mm']<=0:return baseline
    # One view disagrees only in the location of otherwise matching
    # strokes. Removing more material cannot resolve the source scale.
    exceptions=[t for t in baseline['checks'].values() if t['length']]
    if (len(exceptions)==1 and len(exceptions[0]['missing_or_changed'])==
            len(exceptions[0].get('parallel_offsets',[]))==len(exceptions[0]['extra'])):
        return baseline
    pool=sorted(_tools(rows,box,baseline,epsilon),key=lambda t:(-t[0],t[1],t[2]))
    best=baseline
    attempts=0
    seq=0
    prepared={}
    tried=set()
    queue=[]
    def branch(stock,used):
        nonlocal seq
        if len(used)>=steps:return
        gaps=_missing(stock)
        rank=[]
        for i,(_,_,v,loop,lim) in enumerate(pool):
            if i in used:continue
            paired=any(_opposite(pool[q],pool[i]) for q in used)
            if not paired and not gaps[v]:continue
            pairs=list(zip(loop,loop[1:]+loop[:1]))
            gain=_score(pairs,gaps[v],epsilon,lim[int(AXES[v][2]>0)] is None)
            if gain<=epsilon and not paired:continue
            gain+=_support(v,loop,lim,box,gaps,epsilon)
            rank.append((gain,-i))
        length=stock['discrepancy_mm']
        for gain,neg in sorted(rank,reverse=True)[:4 if used else budget]:
            seq+=1
            priority=.6*length-.4*min(length,gain)
            heappush(queue,(priority,seq,stock,used,-neg))
    branch(baseline,frozenset())
    while queue and attempts<budget:
        _,_,stock,used,i=heappop(queue)
        signature=used|{i}
        if signature in tried:continue
        tried.add(signature)
        _,_,v,loop,lim=pool[i]
        attempts+=1
        try:
            if i not in prepared:prepared[i]=_extrude(v,loop,box,limits=lim)
            candidate=_try(stock['shape'],prepared[i])
            coded=_encode_edges(candidate)
            result=check(coded,rows,epsilon)
        except (ValueError,RuntimeError):continue
        length=fsum(q['length'] for q in result.values())
        if length+epsilon>=stock['discrepancy_mm']:continue
        if any(r['length']>stock['checks'][name]['length']+epsilon for name,r in result.items()):
            continue
        action=dict(view=v,loop=loop,axis='XYZ'[abs(AXES[v][2])-1],span=lim)
        current=dict(from_views=baseline['from_views'],shape=candidate,body=coded,
                     discrepancy_mm=length,checks=result,cuts=stock.get('cuts',[])+[action])
        if length<best['discrepancy_mm']:best=current
        if length==0:break
        branch(current,signature)
    return dict(best,cut_trials=attempts)


def omitted(rows,epsilon):
    """Look for a single view with incomplete or superfluous strokes.

    Retain every original line as a final check. An inconsistent candidate
    here can only be a diagnostic, even if the other directions determine
    it uniquely.
    """
    from orthogonal_cells import reconstruct,solid
    from step_sight import _encode_edges
    if len(rows)<3:return []
    seen=set()
    options=[]
    for name in rows:
        rest={v:q for v,q in rows.items() if v!=name}
        if len({abs(AXES[v][2]) for v in rest})<2:continue
        try:
            out=reconstruct(rest,epsilon,budget=2500,limit=3,diagnose=0)
        except ValueError:continue
        if out['state']!='unique_on_grid':continue
        boxes=out['options'][0]
        signature=tuple(tuple(a+b) for a,b in boxes)
        if signature in seen:continue
        seen.add(signature)
        try:
            shape=solid(boxes)
            body=_encode_edges(shape)
            residuals=check(body,rows,epsilon)
        except (ValueError,RuntimeError):continue
        if any(q['length'] for v,q in residuals.items() if v!=name):continue
        changes=residuals[name]
        if changes['length']<=0:continue
        options.append(dict(from_views=list(rest),recheck_view=name,boxes=boxes,shape=shape,
                            body=body,checks=residuals,discrepancy_mm=changes['length']))
    return sorted(options,key=lambda x:x['discrepancy_mm'])
