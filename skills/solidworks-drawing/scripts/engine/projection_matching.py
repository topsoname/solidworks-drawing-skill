"""Match three banks of complete orthographic sketches, preserving ambiguity.

A candidate supplies one valid solid and two independent visibility checks.
The assignment pass counts all one-to-one covers of these witnesses. The
construction search is bounded, so absence of a witness never proves a
combination impossible.
"""
from functools import lru_cache
from itertools import product
from projection_frame import AXES
from projection_intervals import number
from view_envelope import prepare, edge


def _assign(sizes,triples):
    """Exact covers, including alternatives beyond the two examples shown."""
    n,m,l=sizes
    if n!=m or m!=l:raise ValueError("三个方向的选项数需相同")
    by=[[] for _ in range(n)]
    for a,b,c in sorted(set(triples)):by[a].append((b,c))
    order=sorted(range(n),key=lambda i:len(by[i]))
    live=set()
    @lru_cache(None)
    def count(i,mask,other):
        if i==n:return 1
        total=0
        a=order[i]
        for b,c in by[a]:
            if mask>>b&1 or other>>c&1:continue
            k=count(i+1,mask|1<<b,other|1<<c)
            if k:live.add((a,b,c))
            total+=k
        return total
    def examples(i,mask,other):
        if i==n:
            yield ()
            return
        a=order[i]
        for b,c in by[a]:
            if mask>>b&1 or other>>c&1:continue
            nxt=i+1,mask|1<<b,other|1<<c
            if count(*nxt):
                for suffix in examples(*nxt):yield ((a,b,c),)+suffix
    from itertools import islice
    total=count(0,0,0)
    return total,sorted(live),[sorted(ids) for ids in islice(examples(0,0,0),2)]


def _shared_cover(sizes,triples,anchor):
    """A shared view is not consumed. Give it one slot per anchor.

    This is a bijection to the ordinary cover problem, not a permutation
    of identical copies. The latter would inflate the ambiguity count.
    """
    n=sizes[anchor]
    if any(x not in (1,n) for x in sizes):raise ValueError('只有明确共用的方向可复用')
    def lift(t):return tuple(t[i] if x==n else t[anchor]for i,x in enumerate(sizes))
    remap={lift(t):t for t in triples}
    count,live,examples=_assign([n]*3,remap)
    return count,sorted(map(remap.get,live)),[sorted(map(remap.get,ex))for ex in examples]


def _line_key(row,eps):
    if not isinstance(row,dict) or set(row)!={'visible','hidden'}:
        raise ValueError('每个投影须有实线与虚线，确认没有虚线时传空列表')
    if any(not isinstance(ls,(list,tuple)) for ls in row.values()) or not 3<=sum(map(len,row.values()))<=32:
        raise ValueError('单个投影给三到三十二段直线')
    return tuple(tuple(sorted(tuple(sorted(edge(pair,eps))) for pair in row[k]))
                 for k in ('visible','hidden'))


def _transversals(rows,eps):
    """Every stroke of a complete polyhedral view must have a possible
    depth in both other views. Allow whole intervals for edge-on strokes.
    Probe between junctions too, where equal station lists can mislead.
    Success is never evidence of a shared vertex or of correct visibility.
    """
    def depths(v,axis,coord):
        i=int(abs(AXES[v][0])!=axis)
        j=1-i
        value=coord if AXES[v][i]>0 else -coord
        sign=1 if AXES[v][j]>0 else -1
        for lines in rows[v]['lines'].values():
            for a,b in lines:
                if a[i]>b[i]:a,b=b,a
                if a[i]>value+pad or b[i]<value-pad:continue
                lo,hi=a[j]*sign,b[j]*sign
                if b[i]-a[i]>pad:
                    slope=(hi-lo)/(b[i]-a[i])
                    lo,hi=(lo+slope*(x-a[i])for x in (max(a[i],value-pad),min(b[i],value+pad)))
                yield min(lo,hi)-pad,max(lo,hi)+pad
    pad=4*eps
    at=lru_cache(None)(lambda *a:list(depths(*a)))
    for v,row in rows.items():
        x,y=AXES[v][:2]
        first,second=(next(w for w in rows if w!=v and abs(k)!=abs(AXES[w][2])) for k in (x,y))
        def possible(p,q):
            l=at(first,abs(x),p if x>0 else -p)
            r=at(second,abs(y),q if y>0 else -q)
            return any(a<=d and c<=b for a,b in l for c,d in r)
        for k in ('hidden','visible'):
            for a,b in row['lines'][k]:
                for t in (.5,.25,.75,0.,1.):
                    if not possible(a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])):return False
    return True


def _witness(rows,eps,axes):
    principal={abs(AXES[v][2]):v for v in reversed(rows)}
    obs={v:rows[v]for v in principal.values()}
    if not _transversals(obs,eps):return
    from projection_panels import find
    # Prefer a single-run, possibly stepped, relief. If the directions
    # require independent steps, try a cell decomposition as well.
    panels=find(rows,eps,cap=1,mirror=axes)
    if panels:return panels[0]
    from orthogonal_cells import reconstruct,solid
    from projection_centers import inventory
    from projection_shadow import independent
    from view_envelope import check
    from step_sight import _encode_edges
    if any(abs(a[0]-b[0])>eps and abs(a[1]-b[1])>eps
           for t in rows.values() for strokes in t['lines'].values() for a,b in strokes):
        if all(not t['lines']['hidden'] and len(t['lines']['visible'])==len(t['outline'])
               for t in rows.values()):
            from view_envelope import candidates
            proposals,_=candidates({v:t['lines']for v,t in obs.items()},eps,first=True)
            for obj in proposals:
                if obj['discrepancy_mm']:continue
                if axes and not axes.issubset(inventory(obj['shape'])['planes']):continue
                if any(q['length']for q in check(obj['body'],rows,eps).values()):continue
                return dict(shape=obj['shape'],proof=independent(obj['shape'],rows,eps))
        return
    choices=reconstruct(rows,eps,budget=1200,limit=8 if axes else 2,diagnose=0)
    for cells in choices['options']:
        try:
            obj=solid(cells)
            if axes and not axes.issubset(inventory(obj)['planes']):continue
            if any(q['length'] for q in check(_encode_edges(obj),rows,eps).values()):continue
            return dict(shape=obj,proof=independent(obj,rows,eps))
        except (RuntimeError,ValueError,OverflowError):continue


def solve(job,*,sheet=False):
    if (not isinstance(job,dict) or set(job)-{'banks','mirror','method','epsilon','shared','styles'} or
            not isinstance(job.get('banks'),dict)):
        raise ValueError('请提供三组已配准的基本投影选项')
    banks=job['banks']
    order=sorted(banks,key=lambda k:'FBLRUD'.find(k) if isinstance(k,str) else -1)
    if ('F' not in banks or len(order)!=3 or set(order)-AXES.keys() or
            len({abs(AXES[v][2]) for v in order})!=3):
        raise ValueError('给出主视图、一个侧视方向和俯视或仰视方向')
    eps=number(job.get('epsilon',.001))
    if not 1.e-6<=eps:raise ValueError('核对读图误差')
    method=job.get('method')
    if (sheet or 'method' in job) and method not in ('first','third'):
        raise ValueError('绘图前先给投影法')
    mirror=job.get('mirror',[])
    if not isinstance(mirror,list) or any(v not in ('X','Y','Z')for v in mirror):
        raise ValueError('镜面对称须明确法向 X、Y 或 Z，仅在已知结构对称时指定')
    axes={'XYZ'.index(name) for name in mirror}
    names=[]
    keys=[]
    for view in order:
        bank=banks[view]
        if (not isinstance(bank,dict) or not 1<=len(bank)<=7 or
                any(not isinstance(label,str) or not 1<=len(label)<=12 or
                    not label.isprintable() or label.strip()!=label for label in bank)):
            raise ValueError('每一方向给一至七个有简短名称的投影')
        names.append(list(bank))
        keys.append([_line_key(row,eps) for row in bank.values()])
    sizes=list(map(len,names))
    shared=job.get('shared',[])
    if (not isinstance(shared,list) or len(shared)>2 or any(v not in order for v in shared)
            or len(set(shared))!=len(shared)):
        raise ValueError('明确共用的一至两个投影方向')
    anchor=next(i for i,v in enumerate(order)if v not in shared)
    if any(n!=(1 if v in shared else sizes[anchor])for n,v in zip(sizes,order)):
        raise ValueError('共用方向只给一张，其余方向选项数应相同')
    styles=job.get('styles',{})
    if ('styles' in job and (not isinstance(styles,dict) or set(styles)!=set(names[anchor])
            or any(s not in ('isometric','cabinet')for s in styles.values()))):
        raise ValueError('各题按首个非共用方向的标签逐项给轴测方式')
    def labels(idx):return {v:group[i]for v,group,i in zip(order,names,idx)}
    def given(idx):return {v:banks[v][key]for v,key in labels(idx).items()}
    cache={}
    found={}
    unresolved=[]
    for idx in product(*map(range,sizes)):
        key=tuple(items[k]for items,k in zip(keys,idx))
        if key not in cache:
            try:
                rows,box=prepare(given(idx),eps)
                m=_witness(rows,eps,axes)
                cache[key]=(m,max(b-a for a,b in box)) if m else None
            except (ValueError,RuntimeError,OverflowError):cache[key]=None
        if cache[key]:found[idx]=cache[key]
        else:unresolved.append(labels(idx))
    count,all_hits,examples=_shared_cover(sizes,found,anchor)
    def record(idx):
        proof=found[idx][0]['proof']
        return dict(labels=labels(idx),volume_mm3=proof['volume_mm3'],creases=proof['creases'])
    active=all_hits if count else sorted(found)
    choices={a:[labels(idx)for idx in active if idx[anchor]==i] for i,a in enumerate(names[anchor])}
    state='ambiguous' if count>1 else 'conditional' if count else 'review'
    result=dict(state=state,complete=False,cover_count=count,choices=choices,mirror=mirror,
                examples=[[labels(idx)for idx in cover]for cover in examples],
                alternatives=[a for a,group in choices.items()if len(group)>1],
                witnessed=[record(idx)for idx in sorted(found)],unresolved=unresolved,
                evaluated=len(cache),shared=shared,group_by=order[anchor])
    if styles:result['styles']=dict(styles)
    drawing=None
    if sheet and active:
        from projection_sets import _sheet
        selected=sorted(set(i for case in examples for i in case)) if count else active[:12]
        panels=[]
        for idx in selected:
            model,span=found[idx]
            label='   '.join(v+' '+t for v,t in labels(idx).items())
            spec=dict(axon_style=styles[names[anchor][idx[anchor]]]) if styles else {}
            panels.append((label,given(idx),[model['shape']],span,spec))
        drawing=_sheet(panels,method)
        result['illustrated']=list(map(labels,selected))
    return result,drawing
