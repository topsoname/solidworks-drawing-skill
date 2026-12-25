"""Reconcile complete pairs of hidden walls in perpendicular principal views.

Each view supplies dimensioned stations, never a scale read off a scan.
One trace can describe several different through openings. With an explicit
round/straight-slot family we solve an edge cover, not a one-to-one match.
All axes are parallel to z, and slots must be aligned with x or y.
"""
from collections import defaultdict
from axial_stack import _q, _value, _name


def _pair(x,ordered=False):
    if not isinstance(x,(tuple,list)) or len(x)!=2:raise ValueError('需两端坐标')
    a,b=map(_q,x)
    if ordered and a==b:raise ValueError('跨度须为正')
    return (min(a,b),max(a,b)) if ordered else (a,b)


def _read(rows):
    if not isinstance(rows,list) or not rows:raise ValueError('每个投影至少一组完整孔壁')
    grouped={}
    seen=set()
    for r in rows:
        if (not isinstance(r,dict) or set(r)-{'id','center','span','z','diameter'}
                or not {'id','center','span','z'}<=set(r) or type(r.get('diameter',False)) is not bool):
            raise ValueError('每条投影给编号、中心位置、总跨度和共同高度范围')
        label=_name(r['id'])
        if label in seen:raise ValueError('同视图内编号重复')
        seen.add(label)
        key=_q(r['center']),_q(r['span']),_pair(r['z'],True)
        if key[1]<=0:raise ValueError('孔壁间的总跨度须为正')
        item=grouped.setdefault(key,dict(ids=[],diameter=False))
        item['ids'].append(label)
        item['diameter']|=r.get('diameter',False)
    return [(c,d,z,r['diameter'],sorted(r['ids'])) for (c,d,z),r in sorted(grouped.items())]


def _bounds(n,m,edges,skip=None,must=None):
    # A prescribed edge already covers both vertices. Remaining unmatched
    # vertices can use any incident edge, including one to a covered vertex.
    adj=defaultdict(list)
    cols=set()
    for i,j in edges:
        if (i,j)==skip:continue
        adj[i].append(j)
        cols.add(j)
    if len(adj)<n or len(cols)<m:return None
    x,y=must or (-1,-1)
    match={}
    def augment(i,seen):
        for j in adj[i]:
            if j==y or j in seen:continue
            seen.add(j)
            if j not in match or augment(match[j],seen):
                match[j]=i
                return True
        return False
    for i in range(n):
        if i!=x:augment(i,set())
    return n+m-len(match)-int(must is not None),len(edges)-int(skip is not None)


def _feasible(count,bounds):
    return bounds is not None and (count is None or bounds[0]<=count<=bounds[1])


def _graph(rows,cols,families):
    for i,(x,a,z,u,_) in enumerate(rows):
        for j,(y,b,h,v,_) in enumerate(cols):
            if z!=h:continue
            if (a>b and u) or (b>a and v):continue  # diameter is not overall slot length
            if ('circle' if a==b else 'slot') not in families:continue
            yield (i,j)


def _candidate(rows,cols,e):
    i,j=e
    x,a,z,_,f=rows[i]
    y,b,_,_,s=cols[j]
    return (x,y,z,a,b),dict(front=f,side=s)


def _display(signature):
    x,y,z,a,b=signature
    dx,dy=max(a-b,0)/2,max(b-a,0)/2
    ends=[[_value(x-dx),_value(y-dy)]]
    if a!=b:ends.append([_value(x+dx),_value(y+dy)])
    return dict(center_mm=[_value(x),_value(y)],z_mm=list(map(_value,z)),
                profile='circle' if a==b else 'slot',axis=None if a==b else ('x' if a>b else 'y'),
                diameter_mm=_value(min(a,b)),overall_mm=_value(max(a,b)),
                end_pitch_mm=_value(abs(a-b)),centers_mm=ends)


def _observed(row):
    if (not isinstance(row,dict) or set(row)-{'id','center','z','diameter','axis','end_pitch'}
            or not {'id','center','z','diameter'}<=set(row)):
        raise ValueError('孔口需给编号、两向中心、轴向范围和实际圆径或端径')
    x,y=_pair(row['center'])
    z=_pair(row['z'],True)
    d=_q(row['diameter'])
    p=_q(row.get('end_pitch',0))
    axis=row.get('axis')
    if d<=0 or p<0 or (p>0 and axis not in ('x','y')) or (p==0 and axis is not None):
        raise ValueError('直槽需实际轴向和正端距，圆孔只给直径')
    return _name(row['id']),(x,y,z,d+(p if axis=='x' else 0),d+(p if axis=='y' else 0))


def _touch(a,b):
    # Distance between two axis-aligned centre segments of capsules.
    x,y,z,u,v=a
    X,Y,Z,U,V=b
    if max(z[0],Z[0])>=min(z[1],Z[1]):return False
    dx=max(2*abs(x-X)-max(u-v,0)-max(U-V,0),0)
    dy=max(2*abs(y-Y)-max(v-u,0)-max(V-U,0),0)
    return dx*dx+dy*dy<=(min(u,v)+min(U,V))**2


def evaluate(item):
    if (not isinstance(item,dict) or set(item)-{'id','kind','front','side','profiles','complete',
                                                'count','observed'} or not {'front','side'}<=set(item)):
        raise ValueError('给出两个相互垂直、已统一方向的投影')
    complete=item.get('complete',False)
    count=item.get('count')
    if type(complete) is not bool or ('count' in item and (type(count) is not int or count<=0)):
        raise ValueError('须给完整性标志或有独立依据的正孔数')
    family=item.get('profiles',['circle','slot'])
    if (not isinstance(family,list) or not family or any(f not in ('circle','slot') for f in family)
            or len(set(family))!=len(family)):
        raise ValueError('仅支持正圆和轴向对齐的等半圆直槽')
    rows,cols=_read(item['front']),_read(item['side'])
    n,m=len(rows),len(cols)
    issues=[]
    out=dict(issues=issues,trace_counts=[n,m],required=[],possible=[])
    if not complete:issues.append('confirm_complete_projections')
    if 'profiles' not in item:issues.append('confirm_opening_profiles')
    actual={}
    if 'observed' in item:
        if not isinstance(item['observed'],list):raise ValueError('实测孔口需给数组')
        for r in item['observed']:
            label,sig=_observed(r)
            if label in actual:raise ValueError('实测孔口编号重复')
            actual[label]=sig
    if n*m>65536 or n+m>512:
        issues.append('split_opening_planes')
        return out
    edges=list(_graph(rows,cols,family))
    bounds=_bounds(n,m,edges)
    if not bounds:
        for k,which,group in [(0,'front',rows),(1,'side',cols)]:
            connected={e[k] for e in edges}
            out['unpaired_'+which]=[t[-1] for i,t in enumerate(group) if i not in connected]
        issues.append('unpaired_projected_walls')
        return out
    out['cover_count_bounds']=list(bounds)
    if not _feasible(count,bounds):
        issues.append('projection_count_conflict')
        return out
    if len(edges)>512:
        issues.append('split_opening_planes')
        return out
    needed={}
    left=defaultdict(int)
    right=defaultdict(int)
    for i,j in edges:
        left[i]+=1
        right[j]+=1
    resolved=complete and 'profiles' in item
    for e in edges:
        i,j=e
        forced=(count==len(edges) or left[i]==1 or right[j]==1)
        if not forced and count is not None:
            if not _feasible(count,_bounds(n,m,edges,must=e)):continue
            forced=not _feasible(count,_bounds(n,m,edges,skip=e))
        signature,source=_candidate(rows,cols,e)
        row=dict(_display(signature),**source)
        if forced and resolved:
            needed[signature]=row
            out['required'].append(row)
        else:out['possible'].append(row)
    if out['possible'] and resolved:issues.append('ambiguous_opening_pairing')
    checked=[]
    for key in needed:
        if any(_touch(key,other) for other in checked):
            issues.append('intersecting_opening_profiles')
            out['possible'].extend(out['required'])
            out['required']=[]
            return out
        checked.append(key)
    if 'observed' in item and not issues:
        left_over=dict(needed)
        extra=[]
        for label,sig in actual.items():
            if sig in left_over:left_over.pop(sig)
            else:extra.append(label)
        out['missing']=list(left_over.values())
        out['unexpected']=extra
        if extra or left_over:issues.append('opening_inventory_mismatch')
    return out
