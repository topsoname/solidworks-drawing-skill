"""Restore six unlabeled elevation drawings from complete visible lines.

Missing edges are inferred first from the opposite camera. Creases hidden
in both opposing views are outside this construction. Every positive
result requires one closed witness and two full visibility calculations.
Neither registration nor an exact witness proves uniqueness.
"""
from functools import lru_cache
from itertools import permutations
from projection_frame import AXES
from projection_intervals import number
from view_envelope import edge,segments,prepare
from projection_matching import _witness

_ORDER='FBLRUD'


def _compatible_nodes(stations,eps):
    """All ends of an unbroken projected carrier need a vertex ray.

    At a true vertex, noncoplanar incident creases project to at least two
    directions. A simple cross need not be a vertex. Ignore visibility
    changes along one carrier and never require a crossing to be a vertex.
    """
    if any(t is None for t in stations.values()):return True
    for v,(ends,_) in stations.items():
        x,y=AXES[v][:2]
        i,j=(next(w for w in stations if w!=v and abs(k)!=abs(AXES[w][2]))for k in (x,y))
        a,b=stations[i][1],stations[j][1]
        for p,q in ends:
            left=a[abs(x)]
            right=b[abs(y)]
            if not any(abs(u-w)<=eps for h,u in left if abs(h-(p if x>0 else -p))<=eps
                       for k,w in right if abs(k-(q if y>0 else -q))<=eps):
                return False
    return True


def _stations(v,ink,eps):
    from projection_hulls import _junctions
    full=segments([dict(a=t['a'],b=t['b'],visible=True)for t in ink])
    pts=_junctions(full,eps)
    if not pts or len(pts)>48:return
    x,y=AXES[v][:2]
    uv=[(a if x>0 else -a,b if y>0 else -b)for a,b in pts]
    return ({t[k] for t in full for k in ('a','b')},
            {abs(x):uv,abs(y):[(b,a)for a,b in uv]})


def _normalize(drawing,eps):
    if not isinstance(drawing,list) or not 3<=len(drawing)<=32:
        raise ValueError('每幅投影给三至三十二条完整可见线段')
    lines=[edge(e,eps)for e in drawing]
    pts=[p for e in lines for p in e]
    lo=tuple(map(min,zip(*pts)))
    hi=tuple(map(max,zip(*pts)))
    def pt(p):return tuple(round(x-y,9)for x,y in zip(p,lo))
    spans=pt(hi)
    if min(spans)<=2*eps:raise ValueError('投影范围或读数误差无效')
    return spans,tuple(sorted(tuple(sorted(map(pt,e)))for e in lines))


def _pair(v,front,back,eps):
    span,own=front
    other,opposite=back
    if any(abs(x-y)>eps for x,y in zip(span,other)):return
    mirror=1 if v in 'UD' else 0
    axes=AXES[v][:2]
    def point(p,flip):
        t=list(p)
        if flip:t[mirror]=other[mirror]-t[mirror]
        return tuple(x if d>0 else x-h for d,x,h in zip(axes,t,span))
    seen=[tuple(point(p,False)for p in e)for e in own]
    ink=[dict(a=a,b=b,visible=True)for a,b in seen]
    ink.extend(dict(a=point(a,True),b=point(b,True),visible=False)for a,b in opposite)
    frame=segments(ink)
    hidden=[(t['a'],t['b'])for t in frame if not t['visible']]
    return dict(visible=seen,hidden=hidden),_stations(v,frame,eps*4)


def solve(job,*,sheet=False):
    if not isinstance(job,dict) or set(job)-{'options','fixed','method','epsilon'}:
        raise ValueError('仅给六幅题面投影、已知方向、投影法和读数误差')
    choices=job.get('options')
    fixed=job.get('fixed',{})
    method=job.get('method')
    eps=number(job.get('epsilon',.001))
    if eps<1.e-6:raise ValueError('核对配准误差')
    if (sheet or 'method'in job) and method not in ('first','third'):
        raise ValueError('图纸须有明确的投影法')
    if (not isinstance(choices,dict) or len(choices)!=6 or
            any(type(n)!=str or not 1<=len(n)<=12 or n.strip()!=n or not n.isprintable()for n in choices)):
        raise ValueError('给出六个不同短标识的可见线图')
    if (not isinstance(fixed,dict) or set(fixed)-AXES.keys() or
            any(not isinstance(s,str) or s not in choices for s in fixed.values())
            or len(set(fixed.values()))!=len(fixed)):
        raise ValueError('每个已知方向只配一幅题图')
    data={k:_normalize(row,eps)for k,row in choices.items()}
    match=lru_cache(None)(lambda v,a,b:_pair(v,a,b,eps))
    stats=dict(assignments=0,evaluated=0,constructed=0)
    found=[]
    examples=[]
    @lru_cache(None)
    def witness(sequence):
        stats['evaluated']+=1
        pairs={}
        probes={}
        for i,v in enumerate(_ORDER):
            pair=match(v,sequence[i],sequence[i^1])
            if pair is None:return
            pairs[v],probes[v]=pair
        if not _compatible_nodes({v:probes[v] for v in 'FLU'},eps*4):return
        try:
            rows,box=prepare(pairs,eps)
            stats['constructed']+=1
            candidate=_witness(rows,eps,set())
        except (ValueError,RuntimeError,OverflowError):return
        if not candidate:return
        return candidate,pairs,max(b-a for a,b in box)

    for perm in permutations(choices):
        labels=dict(zip(_ORDER,perm))
        if any(labels[v]!=k for v,k in fixed.items()):continue
        stats['assignments']+=1
        result=witness(tuple(data[k]for k in perm))
        if not result:continue
        candidate,pairs,span=result
        proof=candidate['proof']
        found.append(dict(labels=labels,volume_mm3=proof['volume_mm3'],creases=proof['creases'],
                          hidden={v:pairs[v]['hidden'] for v in _ORDER}))
        if sheet and len(examples)<2:
            title='    '.join(v+' '+k for v,k in labels.items())
            examples.append((title,pairs,[candidate['shape']],span,{}))
    state='ambiguous' if len(found)>1 else 'conditional' if found else 'review'
    out=dict(state=state,complete=False,scope='opposite_visible_union',stats=stats,solutions=found,
             alternatives=[v for v in _ORDER if len({r['labels'][v]for r in found})>1])
    svg=None
    if examples:
        from projection_sets import _sheet
        svg=_sheet(examples,method,heading='六面视图复核')
    return out,svg
