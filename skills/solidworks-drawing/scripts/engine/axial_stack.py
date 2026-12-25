"""Infer axial stations from independent assembly constraints in millimetres.

All instances have their final orientation. Unknowns are translations along
one shared directed axis, not scales or rotations. Every edge u -> v of
weight d encodes x[v] - x[u] <= d. Keep the input relation responsible for
each bound so an infeasible chain can be traced back to actual features.
"""
from fractions import Fraction
import math


def _name(x):
    if not isinstance(x,str) or not x or x!=x.strip():
        raise ValueError('零件、特征和装配关系需要独立名称')
    return x


def _q(x):
    if type(x) not in (int,float) or not math.isfinite(x):
        raise ValueError('沿装配轴的坐标和距离须为有限数')
    return Fraction(str(x))


def _value(x):
    if x is None:return None
    y=float(x)
    if not math.isfinite(y) or (x and not y):raise ValueError('轴向尺寸超出计算范围')
    return y


def _pair(x):
    if not isinstance(x,list) or len(x)!=2:raise ValueError('须给两个端点或零件及其特征')
    return x


def _parts(data):
    if not isinstance(data,dict) or len(data)<2:raise ValueError('缺少配合件')
    table={}
    for name,items in data.items():
        if not isinstance(items,dict) or not items:raise ValueError('须列出各实例的端面或区间')
        refs=table[_name(name)]={}
        for tag,x in items.items():
            if isinstance(x,list):
                a,b=map(_q,_pair(x))
                if b<=a:raise ValueError('局部区间按共同轴正向排列')
                refs[_name(tag)]=(a,b)
            else:refs[_name(tag)]=_q(x)
    return table


def _edges(table,relations):
    if not isinstance(relations,list) or not relations:raise ValueError('缺少定位关系')
    seen=set()
    def feature(x):
        p,k=_pair(x)
        if _name(p) not in table or _name(k) not in table[p]:raise ValueError('实例或特征未定义')
        return p,table[p][k]
    for link in relations:
        if not isinstance(link,dict):raise ValueError('装配关系格式有误')
        tag=_name(link.get('id'))
        if tag in seen:raise ValueError('装配关系编号重复')
        seen.add(tag)
        i,a=feature(link.get('a'))
        j,b=feature(link.get('b'))
        if i==j:raise ValueError('装配关系须指向两个实例')
        kinds=set(link)-{'id','a','b'}
        if len(kinds)!=1:raise ValueError('一条装配关系只写一个要求')
        if 'gap' in kinds:
            if isinstance(a,tuple) or isinstance(b,tuple):raise ValueError('有向距离只用于端面或点')
            x=link['gap']
            if isinstance(x,list):
                lo,hi=[_q(u) if u is not None else None for u in _pair(x)]
                if (lo is None and hi is None) or (lo is not None and hi is not None and hi<lo):
                    raise ValueError('轴向距离范围无效')
            else:lo=hi=_q(x)
            if hi is not None:yield i,j,a-b+hi,tag
            if lo is not None:yield j,i,b-a-lo,tag
            continue
        if not isinstance(a,tuple) or not isinstance(b,tuple):
            raise ValueError('包含或搭接须指定两个有效区间')
        if 'inside' in kinds:
            v=link['inside']
            left,right=(0,0) if v is True else map(_q,_pair(v))
            if min(left,right)<0:raise ValueError('两端的最小留量须非负')
            yield i,j,a[0]-b[0]-left,tag
            yield j,i,b[1]-a[1]-right,tag
        elif 'overlap' in kinds:
            length=_q(link['overlap'])
            if length<=0:raise ValueError('最小有效搭接长度须为正')
            for u,span in ((i,a),(j,b)):
                if span[1]-span[0]<length:yield u,u,span[1]-span[0]-length,tag
            yield i,j,a[1]-b[0]-length,tag
            yield j,i,b[1]-a[0]-length,tag
        else:raise ValueError('未支持的装配要求')


def _cycle(nodes,edges):
    # Add a virtual source for *all* components. Even an unlocated subassembly
    # may be inconsistent. A path after |V| passes contains a negative cycle.
    dist=dict.fromkeys(nodes,0)
    previous={}
    for _ in nodes:
        last=None
        for u,v,w,tag in edges:
            if dist[u]+w<dist[v]:
                dist[v]=dist[u]+w
                previous[v]=(u,w,tag)
                last=v
        if last is None:return None
    for _ in nodes:last=previous[last][0]
    cur=last
    ids=[]
    total=0
    while True:
        cur,w,tag=previous[cur]
        ids.append(tag)
        total+=w
        if cur==last:break
    return dict(relations=list(dict.fromkeys(reversed(ids))),conflict_mm=_value(-total))


def _limits(nodes,edges,origin):
    bounds={origin:0}
    for _ in nodes:
        changed=False
        for u,v,w,_ in edges:
            if u in bounds and (v not in bounds or bounds[u]+w<bounds[v]):
                bounds[v]=bounds[u]+w
                changed=True
        if not changed:break
    return bounds


def _requirements(item,table):
    """A check may observe an assembly, never be used to position it."""
    if 'checks' not in item:return []
    checks=item['checks']
    if not isinstance(checks,list) or not checks:raise ValueError('请给出独立核对项')
    used={row['id'] for row in item['relations']}
    items=[]
    for link in checks:
        if not isinstance(link,dict) or set(link)-{'id','a','b','gap','free_mm'}:
            raise ValueError('核对项只接受两端面、有向间隙或自由厚度')
        tag=_name(link['id'])
        if tag in used:raise ValueError('核对项须和定位关系使用不同的名称')
        used.add(tag)
        refs=[]
        for field in ('a','b'):
            part,key=_pair(link[field])
            if (_name(part) not in table or _name(key) not in table[part] or
                    isinstance(table[part][key],tuple)):
                raise ValueError('待查间距须给出两个真实端面')
            refs.append((part,table[part][key]))
        if refs[0][0]==refs[1][0]:raise ValueError('间距须跨越两个装配实例')
        free=None
        if 'free_mm' in link:
            free=_q(link['free_mm'])
            if free<=0:raise ValueError('密封件或弹性件自由厚度须为正')
        bounds=[]
        if 'gap' in link:
            rule={k:v for k,v in link.items() if k!='free_mm'}
            bounds=list(_edges(table,[rule]))
        elif free is None:raise ValueError('缺少独立间隙要求或自由厚度')
        items.append((tag,refs,bounds,free))
    return items


def _inspect(table,edges,exact,checks,out):
    result=[]
    cache={}
    combined=list(edges)
    def upper(i,j):
        if i in exact and j in exact:return exact[j]-exact[i]
        if i not in cache:cache[i]=_limits(table,edges,i)
        return cache[i].get(j)

    unresolved=False
    for tag,((i,a),(j,b)),bounds,free in checks:
        d=upper(j,i)
        lo=None if d is None else b-a-d
        e=upper(i,j)
        hi=None if e is None else b-a+e
        row=dict(id=tag,gap_mm=[_value(lo),_value(hi)],status='verified')
        if free is not None:
            # A positive value is shortening, not an admissible strain.
            row['free_mm']=_value(free)
            row['compression_mm']=[_value(None if x is None else free-x) for x in (hi,lo)]
        if not bounds:
            row['status']='require_clearance_rule'
        else:
            target=[None,None]
            for u,v,w,_ in bounds:
                if u==i:target[1]=_value(b-a+w)
                else:target[0]=_value(b-a-w)
                high=upper(u,v)
                if high is None or high>w:row['status']='depends_on_position'
            row['required_gap_mm']=target
            if row['status']!='verified':
                conflict=_cycle(table,edges+bounds)
                if conflict:
                    row.update(status='conflict',conflict=conflict)
                else:
                    combined.extend(bounds)
                    unresolved=True
        if row['status']!='verified':
            out['issues'].append('stack_check:'+tag+':'+row['status'])
        result.append(row)
    if unresolved:
        simultaneous=_cycle(table,combined)
        if simultaneous:
            out['issues'].append('stack_checks_incompatible')
            out['joint_conflict']=simultaneous
    out['checks']=result


def _envelope(table,edges,spans,ref,base,reported=None):
    """Tight axial lengths for translating intervals under the same relations.

    d[i][j] bounds x[j]-x[i]. Translate the leftmost point to zero, so
    x[j] >= -left[j]. Thus x[i] >= max_j(-left[j]-d[i][j]). These lower
    bounds themselves satisfy every edge by triangle inequality, including
    mixed one-sided limits. The longest span uses one extremal pair. No
    independent combination of marginals or search over trial placements.
    """
    d={i:_limits(table,edges,i) for i in table}
    start={i:max(-spans[j][0]-w for j,w in row.items()) for i,row in d.items()}
    shortest=max(start[i]+s[1] for i,s in spans.items())
    def certificate(x):
        low=min(x[i]+s[0] for i,s in spans.items())
        high=max(x[i]+s[1] for i,s in spans.items())
        return dict(left=[i for i,s in spans.items() if x[i]+s[0]==low],
                    right=[i for i,s in spans.items() if x[i]+s[1]==high],
                    origins_mm={i:_value(x[i]-x[ref]+base) for i in spans})
    measure=dict(minimum=certificate(start))
    missing=next(((i,j) for i,row in d.items() for j in table if j not in row),None)
    longest=None
    if missing:
        measure['unbounded_pair']=list(missing)
    else:
        longest,first,last=max((spans[j][1]-spans[i][0]+w,i,j)
                               for i,row in d.items() for j,w in row.items())
        if shortest!=longest:
            measure['maximum']=certificate(d[first])
            measure['variable_pair']=[first,last]
    measure['length_mm']=[_value(shortest),_value(longest)]
    measure['status']='fixed' if shortest==longest else 'depends_on_position'
    if reported is not None:
        if reported<=0:raise ValueError('总长须为正数')
        measure['reported_mm']=_value(reported)
        if reported<shortest or (longest is not None and reported>longest):
            measure.update(status='conflict',outside_mm=_value(
                shortest-reported if reported<shortest else reported-longest))
    return measure


def _span_input(item,table):
    if 'overall' not in item:return None,None
    spec=item['overall']
    if not isinstance(spec,dict) or set(spec)-{'spans','reported_mm'}:
        raise ValueError('总长按各实例实物区间核对')
    names=spec.get('spans')
    if not isinstance(names,dict) or set(names)!=set(table):
        raise ValueError('总长须包含每个装配实例')
    spans={}
    for k,name in names.items():
        t=table[k].get(_name(name))
        if not isinstance(t,tuple):raise ValueError('外形须引用每件的完整区间')
        spans[k]=t
    return spans,(_q(spec['reported_mm']) if 'reported_mm' in spec else None)


def solve(item):
    if set(item)-{'id','kind','anchor','parts','relations','compare','checks','overall'}:
        raise ValueError('多余的轴向定位字段')
    table=_parts(item.get('parts'))
    ref,off=_pair(item.get('anchor'))
    if _name(ref) not in table:raise ValueError('指定基准实例及原点位置')
    base=_q(off)
    edges=list(_edges(table,item.get('relations')))
    spans,reported=_span_input(item,table)
    checks=_requirements(item,table)
    actual=item.get('compare',{})
    if not isinstance(actual,dict) or set(actual)-set(table) or ('compare' in item and not actual):
        raise ValueError('比对位置须按已列实例给出')
    actual={k:_q(x) for k,x in actual.items()}
    conflict=_cycle(table,edges)
    if conflict:
        return dict(issues=['stack_inconsistent'],conflict=conflict,unique={}),{}
    up=_limits(table,edges,ref)
    rev=_limits(table,[(v,u,w,t) for u,v,w,t in edges],ref)
    exact={}
    bounds={}
    for k in table:
        lo=base-rev[k] if k in rev else None
        hi=base+up[k] if k in up else None
        if lo is not None and lo==hi:exact[k]=lo
        else:bounds[k]=[_value(lo),_value(hi)]
    out=dict(issues=[],unique={k:_value(v) for k,v in exact.items()},unresolved=bounds)
    if bounds:out['issues'].append('stack_not_located')
    if spans:
        measure=_envelope(table,edges,spans,ref,base,reported)
        out['overall']=measure
        if measure['status']!='fixed':out['issues'].append('stack_overall:'+measure['status'])
    if checks:_inspect(table,edges,exact,checks,out)
    if actual:
        # Compare simultaneously, including partially measured instances.
        # Never tighten the original bounds with the proposed solution.
        trials=edges[:]
        for k,x in actual.items():
            trials.extend([(ref,k,x-base,('compare',k)),(k,ref,base-x,('compare',k))])
        failed=_cycle(table,trials)
        if failed:
            out['issues'].append('stack_position_conflict')
            failed['relations']=[x if isinstance(x,str) else {'compare':x[1]} for x in failed['relations']]
            out['discrepancy']=failed
            out['corrections']={k:_value(exact[k]) for k,x in actual.items() if k in exact and exact[k]!=x}
        out['compatible']=not failed
    return out,exact


def evaluate(item):
    return solve(item)[0]
