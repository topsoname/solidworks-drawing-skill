"""Inverse projection of an axis-aligned, single solid on observed stations.

A ray records the ordered run of material from the observer. Across an
elementary line segment, unequal first hits make a visible stroke. Equal
first hits with different runs behind them require a hidden stroke. When
hidden lines are suppressed only the first hit is constrained.

The result is conditional on the supplied grid. Neither silent internal
features nor intermediate, unobserved stations are ruled out.
"""
from collections import Counter,defaultdict
from itertools import product
from math import prod
from projection_frame import AXES


def _stations(rows,epsilon):
    """Coalesce collinear strokes before constructing a finite grid."""
    raw=defaultdict(list)
    observed=[set() for _ in range(3)]
    for v,t in rows.items():
        r,u,eye=AXES[v]
        for key,lines in t['lines'].items():
            for a,b in lines:
                pair=[(tuple(x if w>0 else -x for x in dim),abs(w)-1)
                      for dim,w in zip(zip(a,b),(r,u))]
                pair.sort(key=lambda q:abs(q[0][0]-q[0][1]))
                (s,d),(p,j)=pair
                if abs(s[1]-s[0])>epsilon:
                    raise ValueError('斜边不适用正交网格')
                c=sum(s)/2
                raw[v,d,j,key].append((c,*sorted(p)))
                observed[d].add(c)
                observed[j].update(p)
    def cluster(values):
        groups=[]
        for p in sorted(values):
            if not groups or p-groups[-1][0]>epsilon:groups.append([p])
            else:groups[-1].append(p)
        return {x:(t[0]+t[-1])*.5 for t in groups for x in t}
    snap=[cluster(t) for t in observed]
    combined=defaultdict(list)
    for (v,d,j,key),runs in raw.items():
        for c,a,b in runs:
            combined[v,d,j,snap[d][c],key].append((snap[j][a],snap[j][b]))
    grid=[set() for _ in range(3)]
    merged=[]
    for (v,d,j,c,key),spans in combined.items():
        grid[d].add(c)
        out=[]
        for a,b in sorted(spans):
            if out and a<=out[-1][1]:out[-1][1]=max(b,out[-1][1])
            else:out.append([a,b])
        for a,b in out:
            grid[j].update((a,b))
            merged.append((v,d,j,c,a,b,key))
    grid=list(map(sorted,grid))
    if any(len(vals)<2 or min(q-p for p,q in zip(vals,vals[1:]))<=2*epsilon
           for vals in grid):
        raise ValueError('网格站位过近，须核实精度')
    if prod(len(x)-1 for x in grid)>512:
        raise ValueError('正交格数量过多，请缩小到可辨识的局部结构')
    indices=[{x:k for k,x in enumerate(t)} for t in grid]
    strokes={}
    for v,d,j,c,a,b,key in merged:
        for k in range(indices[j][a],indices[j][b]):
            index=(v,d,indices[d][c],k)
            if strokes.setdefault(index,key)!=key:
                raise ValueError('同一投影区段同时给出实线和虚线')
    return grid,strokes


def _reduce(rows,grid,strokes):
    """Adjacent identical rays can share all their unknown cells."""
    sizes=[len(g)-1 for g in grid]
    cells={c:k+1 for k,c in enumerate(product(*(range(n) for n in sizes)))}
    group=list(range(1+len(cells)))
    def find(i):
        while group[i]!=i:
            group[i]=group[group[i]]
            i=group[i]
        return i
    def link(i,j):
        a,b=find(i),find(j)
        if a!=b:group[max(a,b)]=min(a,b)
    rules=[]
    for v,t in rows.items():
        right,up,eye=AXES[v]
        e=abs(eye)-1
        depth=range(sizes[e]-1,-1,-1) if eye>0 else range(sizes[e])
        for d,j in ((abs(right)-1,abs(up)-1),(abs(up)-1,abs(right)-1)):
            for i,k in product(range(sizes[d]+1),range(sizes[j])):
                p=[0]*3
                p[j]=k
                pairs=[]
                for layer in depth:
                    p[e]=layer
                    p[d]=i-1
                    a=cells.get(tuple(p),0)
                    p[d]=i
                    b=cells.get(tuple(p),0)
                    if a!=b:pairs.append((a,b))
                key=strokes.get((v,d,i,k))
                if key is None and ('hidden' in t['lines'] or i in (0,sizes[d])):
                    for a,b in pairs:link(a,b)
                else:
                    rules.append((key,pairs))
    groups={c:find(q) for c,q in cells.items()}
    limits=[{q for c,q in groups.items() if c[d]==pos}-{0}
            for d in range(3) for pos in (0,sizes[d]-1)]
    checks=[]
    for key,pairs in rules:
        row=tuple((find(a),find(b)) for a,b in pairs)
        checks.append((key,row,frozenset(q for p in row for q in p if q)))
    return groups,limits,checks


def _allows(row,want,x):
    """Existence with relaxed repeated unknowns. Exact for assigned cells.

    Before a difference they must have a common prefix. Track whether
    that prefix can be all air or already include solid material.
    """
    air=True
    solid=False
    for i,j in row:
        a,b=x[i],x[j]
        if i!=j and (a!=b or a<0):
            if air and want=='visible':return True
            if solid and want!='visible':return True
        same_empty=a!=1 and b!=1
        same_full=a!=0 and b!=0
        solid=solid and same_empty or (air or solid) and same_full
        air=air and same_empty
        if not (air or solid):return False
    return want is None


def _connected(points):
    if not points:return True
    seen=set()
    stack=[next(iter(points))]
    while stack:
        p=stack.pop()
        if p in seen:continue
        seen.add(p)
        for i in range(3):
            for s in (-1,1):
                q=p[:i]+(p[i]+s,)+p[i+1:]
                if q in points and q not in seen:stack.append(q)
    return len(seen)==len(points)


def _valid(occupied):
    """Reject disconnected volumes and point/edge-only singular contacts."""
    if not occupied or not _connected(occupied):return False
    local=defaultdict(set)
    offsets=set(product((0,1),repeat=3))
    for x,y,z in occupied:
        for i,j,k in offsets:
            local[x+i,y+j,z+k].add((i,j,k))
    for group in local.values():
        if not _connected(group) or not _connected(offsets-group):return False
        for d in range(3):
            for side in (0,1):
                face={c for c in group if c[d]==side}
                if len(face)==2 and not _connected(face):return False
    return True

def _search(groups,limits,checks,budget,max_answers,miss):
    # A relaxed pass is purely diagnostic. It may question supplied
    # strokes but cannot silently fill in missing geometry.
    counts=Counter(q for _,_,keys in checks for q in keys)
    pending=set(groups.values())-{0}
    order=sorted(pending,key=lambda q:(-counts[q],q))
    answers=[]
    queue=[[-1]*(len(groups)+1)]
    queue[0][0]=0
    used=0
    while queue and used<budget and len(answers)<max_answers:
        x=queue.pop()
        used+=1
        def propagate():
            while True:
                forced=set()
                for layer in limits:
                    if any(x[k]==1 for k in layer):continue
                    remaining=[k for k in layer if x[k]<0]
                    if not remaining:return False
                    if len(remaining)==1:forced.add((remaining[0],1))
                bad=set()
                for j,(kind,row,keys) in enumerate(checks):
                    if not _allows(row,kind,x):
                        if kind is None:return False
                        bad.add(j)
                        if len(bad)>miss:return False
                # Probe one variable within one rule at a time. Any successful
                # branch still has to satisfy every rule with fixed values.
                for j,(kind,row,keys) in enumerate(checks):
                    if j in bad or (kind and len(bad)<miss):continue
                    for i in keys:
                        if x[i]!=-1:continue
                        x[i]=0
                        lo=_allows(row,kind,x)
                        x[i]=1
                        hi=_allows(row,kind,x)
                        x[i]=-1
                        if not lo and not hi:return False
                        if not (lo and hi):forced.add((i,int(hi)))
                if not forced:return True
                for i,t in forced:
                    if x[i]>=0 and x[i]!=t:return False
                    x[i]=t
        if not propagate():continue
        i=next((q for q in order if x[q]<0),None)
        if i is not None:
            light=x.copy()
            light[i],x[i]=0,1
            queue.extend((light,x))
        else:
            full=frozenset(p for p,q in groups.items() if x[q])
            if _valid(full):answers.append(full)
    return answers,used,not queue


def _boxes(grid,cells):
    pool=set(cells)
    result=[]
    while pool:
        anchor=min(pool)
        upper=list(anchor)
        for d in range(3):
            while True:
                face=product(*[(t+1,) if i==d else range(anchor[i],t+1)
                               for i,t in enumerate(upper)])
                if not all(point in pool for point in face):break
                upper[d]+=1
        pool.difference_update(product(*(range(a,b+1) for a,b in zip(anchor,upper))))
        result.append([[grid[i][v] for i,v in enumerate(anchor)],
                       [grid[i][v+1] for i,v in enumerate(upper)]])
    return result


def reconstruct(rows,epsilon,*,budget=30000,limit=3,diagnose=2):
    """Solve complete orthogonal views, bounded by nodes, not time.

    A diagnostic candidate still requires independent evidence. Never
    promote a partial enumeration to a unique solution.
    """
    if (any(type(k)!=int for k in (budget,limit,diagnose)) or not 1<=budget<=1000000
            or not 2<=limit<=12 or not 0<=diagnose<=3):
        raise ValueError('网格求解预算、候选数或诊断上限无效')
    grid,marks=_stations(rows,epsilon)
    groups,limits,checks=_reduce(rows,grid,marks)
    consumed=0
    for miss in range(diagnose+1):
        results,count,complete=_search(groups,limits,checks,budget-consumed,limit,miss)
        consumed+=count
        if results or not complete:break
    if not results:state='conflict' if complete else 'budget'
    elif miss:state='conflict'
    elif len(results)>1:state='ambiguous'
    else:state='unique_on_grid' if complete else 'budget'
    return dict(state=state,complete=complete,nodes=consumed,
                grid=grid,unknowns=len(set(groups.values())-{0}),
                questioned_spans=miss if results else None,
                options=[_boxes(grid,solution) for solution in results])


def solid(boxes):
    """Build only the final candidates, with all coplanar seams removed."""
    from OCP.gp import gp_Pnt
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from study_union import fused
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    from view_envelope import _single
    current=None
    for a,b in boxes:
        piece=BRepPrimAPI_MakeBox(gp_Pnt(*a),gp_Pnt(*b)).Shape()
        if current is None:current=piece
        else:
            current=fused(current,piece,disjoint=True)
    if current is None:raise ValueError('没有可投影的实体')
    same=ShapeUpgrade_UnifySameDomain(current,True,True,True)
    same.Build()
    return _single(same.Shape())
