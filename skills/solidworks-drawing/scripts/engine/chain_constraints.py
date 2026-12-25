"""Signed linear dimension chains. Units are millimetres throughout.

Nodes must identify real model features on a common measurement axis.
Equal numbers, nearby witness lines and coincident pixels do not join nodes.
"""
from collections import defaultdict, deque
from decimal import Decimal, InvalidOperation


def _d(x):
    try:
        v=Decimal(str(x))
    except (ValueError,InvalidOperation):
        raise ValueError('线性尺寸和偏差须为有限数') from None
    if not v.is_finite():
        raise ValueError('线性尺寸和偏差须为有限数')
    return v


def _span(row):
    size=_d(row['value'])
    sign=row.get('sign',1)
    if size<=0 or type(sign)!=int or sign not in (-1,1):
        raise ValueError('尺寸值应为正，方向应为 +1 或 -1')
    low=high=None
    if row.get('limits') is not None:
        a,b=map(_d,row['limits'])
        if a>b or size+a<0 or row.get('reference'):
            raise ValueError('上下偏差顺序、下限或参考尺寸有误')
        low,high=sorted((sign*(size+a),sign*(size+b)))
    return sign*size,low,high


def _sum(a,b):
    return tuple(None if p is None or q is None else p+q for p,q in zip(a,b))


def _route(graph,start,end):
    """The accepted links are a forest. References never define another station."""
    if start not in graph or end not in graph:
        return
    queue=deque([(start,(Decimal(0),)*3,[])])
    visited={start}
    while queue:
        u,span,keys=queue.popleft()
        for v,leg,key in graph[u]:
            if v in visited:continue
            new=_sum(span,leg)
            if v==end:
                return new,keys+[key]
            visited.add(v)
            queue.append((v,new,keys+[key]))


def audit(rows, *, epsilon_mm=0):
    """Compare nominal closures and explicitly supplied worst-case intervals.

    Use start/end IDs, axis, key, positive value and sign for each row.
    limits is [lower deviation, upper deviation]. An absent limit is unknown.
    """
    return _network(rows,epsilon_mm)[1]


def _sequence(graph,axis,order):
    """Image spacing may differ, but an unbroken directed chain must be monotone."""
    seen=set()
    for name in order:
        seed=axis,name
        if seed in seen or seed not in graph:continue
        offsets={seed:Decimal(0)}
        visit=[seed]
        while visit:
            p=visit.pop()
            seen.add(p)
            for q,span,key in graph[p]:
                if q not in offsets:
                    offsets[q]=offsets[p]+span[0]
                    visit.append(q)
        keys=sorted((p for p in offsets if p[1] in order),key=lambda p:order[p[1]])
        for a,b in zip(keys,keys[1:]):
            if offsets[b]<=offsets[a]:
                yield dict(status='contradictory_order',stations=[a[1],b[1]],via=_route(graph,a,b)[1])


def resolve(rows,axis,start,end,*,order=None):
    """Resolve a query along controlled links only. Keep checks independent."""
    if start==end:raise ValueError('两端指向同一站位')
    rows=list(rows)
    graph,checks=_network(rows,0)
    result=dict(checks=checks)
    reviewed={check['key'] for check in checks if check['status']!='model_mismatch'}
    for row in rows:
        if row.get('reference') and row['key'] not in reviewed:
            checks.append(dict(key=row['key'],status='unconnected_reference'))
    if order:checks.extend(_sequence(graph,axis,order))
    path=_route(graph,(axis,start),(axis,end))
    if path and not any(r['status'] in ('conflict','model_mismatch','contradictory_order') for r in checks):
        (val,lo,hi),via=path
        result.update(expected=float(val),via=via)
        if lo is not None:result['path_mm']=[float(lo),float(hi)]
    return result


def _network(rows,epsilon_mm):
    eps=_d(epsilon_mm)
    if eps<0:raise ValueError('比较容差不能为负')
    graph=defaultdict(list)
    keys=set()
    reports=[]
    for row in sorted(rows,key=lambda r:bool(r.get('reference'))):
        key=row['key']
        a,b=(row['axis'],row['start']),(row['axis'],row['end'])
        if key in keys or a==b or None in (*a,*b,key):
            raise ValueError('尺寸代号重复、测量方向或端点有误')
        keys.add(key)
        val,low,high=_span(row)
        ref=bool(row.get('reference'))
        found=_route(graph,a,b)
        if found:
            (sum_,lo,hi),path=found
            difference=val-sum_
            item=dict(key=key,via=path,expected=float(sum_),actual=float(val),gap_mm=float(difference))
            if lo is not None:
                item['path_mm']=[float(lo),float(hi)]
                if low is not None:
                    item['overlap']=max(lo,low)<=min(hi,high)+eps
                    item['within_limits']=low-eps<=lo and hi<=high+eps
            if abs(difference)>eps:
                item['status']='conflict'
            elif ref:
                item['status']='reference'
            elif len(path)==1:
                item['status']='duplicate'
            else:
                item['status']='closed'
            reports.append(item)
        elif not ref:
            graph[a].append((b,(val,low,high),key))
            inverse=(-val,None if high is None else -high,None if low is None else -low)
            graph[b].append((a,inverse,key))
        if row.get('measured') is not None:
            measured=_d(row['measured'])
            if measured<=0:raise ValueError('实测跨距无效')
            if abs(abs(val)-measured)>eps:
                reports.append(dict(key=key,status='model_mismatch',actual=float(abs(val)),
                                    expected=float(measured),gap_mm=float(abs(val)-measured)))
    return graph,reports


def reconcile(tasks, review):
    """Only the fresh geometry plan may lose a redundant auto-generated control.

    A confirmed or toleranced leg is never silently removed or downgraded.
    Display a needed overall or second-view locator as an auxiliary dimension.
    """
    network=[]
    for i,t in enumerate(tasks):
        link=t.pop('_link',None)
        if not link:continue
        network.append(dict(link,key=i,value=t['value'],reference=t.get('reference',False)))
    protected=lambda r:any(k in tasks[r['key']] for k in ('spec','fit','tol','limits','locked','basic'))
    network.sort(key=lambda r:(not protected(r), tasks[r['key']].get('role')=='overall'))
    findings=audit(network,epsilon_mm=.00021)
    rejected=set()
    for row in findings:
        i=row['key']
        task=tasks[i]
        what=row['status']
        if what=='reference':continue
        if what in ('duplicate','closed') and not protected(row):
            if what=='duplicate' and tasks[row['via'][0]]['view']==task['view']:
                rejected.add(i)
            else:
                task['reference']=True
            continue
        issue=[task['view'],'尺寸链与独立控制要求冲突',task['axis'],task['edges'],row]
        if review is None:raise ValueError(str(issue))
        review.append(issue)
    return [t for i,t in enumerate(tasks) if i not in rejected]
