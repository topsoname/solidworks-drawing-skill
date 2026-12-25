"""Inverse parallel projection of a true-size planar profile about a known hinge.

The first profile coordinate is across the hinge, the second along it.
The first projection retains a factor cos(theta) across; the perpendicular
one retains sin(theta). Only the unsigned 0..90 degree tilt is recovered.
An answer to compare is not a geometric input to the inverse problem.
"""
from math import pi,cos,sin,hypot,atan2,degrees,radians,sqrt
from projection_intervals import xy,number

EPS=1.e-12


def _profile(item):
    if ('vertices' in item)==('regular' in item):
        raise ValueError('给出平面实形顶点或一边沿铰线的正多边形')
    if 'vertices' in item:
        v=item['vertices']
        if not isinstance(v,list) or not 3<=len(v)<=512:
            raise ValueError('按边界顺序列出实形顶点，首点无需重复')
        p=list(map(xy,v))
    else:
        spec=item['regular']
        if not isinstance(spec,dict) or set(spec)!={'sides','side_mm'}:
            raise ValueError('首边与铰线平行的正多边形须有边数和实长')
        n,d=spec['sides'],number(spec['side_mm'])
        if type(n)!=int or not 3<=n<=512 or d<=0:raise ValueError('核对边数及边长')
        a=pi/n
        r=number(d/(2*sin(a)))
        p=[(r*cos((2*i-1)*a),r*sin((2*i-1)*a)) for i in range(n)]
    edges=[]
    for (x,y),(u,v) in zip(p,p[1:]+p[:1]):
        a,b=abs(x-u),abs(y-v)
        d=number(hypot(a,b))
        if d<=1.e-9:raise ValueError('实形边长为零或过短')
        edges.append((0. if a<EPS*d else a,0. if b<EPS*d else b))
    return p,edges


def _coverage(spans,count):
    """Closed intervals. Endpoints shared by separate edges count together."""
    events=sorted((x,k) for a,b in spans for x,k in ((a,0),(b,1)))
    n=0
    result=[]
    for x,k in events:
        if not k:
            n+=1
            if n==count:start=x
        else:
            if n==count:
                if result and x>=result[-1][0] and start<=result[-1][1]+EPS:
                    result[-1]=(result[-1][0],x)
                else:result.append((start,x))
            n-=1
    return result


def _intersect(left,right):
    result=[]
    i=j=0
    while i<len(left) and j<len(right):
        a,b=left[i]
        c,d=right[j]
        u=max(a,c)
        v=min(b,d)
        if u<=v+EPS:
            if u>v:u=v=(u+v)/2
            result.append((u,v))
        if b<d:i+=1
        else:j+=1
    return result


def _constraint(m,edges):
    if (not isinstance(m,dict) or set(m)-{'mm','step_mm','projection','edges','count'}
            or ('edges' in m)==('count' in m)):
        raise ValueError('给出被量边号，或至少有几条边同时满足该投影长度')
    indices=m.get('edges',list(range(len(edges))))
    if (not isinstance(indices,list) or not indices or
            any(type(i)!=int or not 0<=i<len(edges) for i in indices)
            or len(indices)!=len(set(indices))):
        raise ValueError('每条投影边用起点的序号标识，从 0 开始')
    n=m.get('count',len(indices))
    if type(n)!=int or not 1<=n<=len(indices):raise ValueError('边数超出范围')
    p=m.get('projection','primary')
    if p not in ('primary','cross'):raise ValueError('投影选择 primary 或 cross')
    length=number(m['mm'])
    half=number(m.get('step_mm',0))/2
    if length<0 or half<0:raise ValueError('核对投影长度和显示步长')
    lo,hi=max(0.,length-half),number(length+half)
    spans={}
    # Work in cos²(theta), monotonic over the entire interval. A hinge-
    # parallel edge has invariant length including at exactly 90 degrees.
    for idx in indices:
        x,y=edges[idx]
        d=hypot(x,y)
        e=EPS*d
        if hi<y-e or lo>d+e:continue
        if x==0:a,b=0.,1.
        else:
            def fraction(h):
                if h<=y+e:return 0.
                if h>=d-e:return 1.
                return min(1.,max(0.,(h-y)/x*((h+y)/x)))
            a,b=map(fraction,(lo,hi))
        if p=='cross':a,b=1-b,1-a
        spans[idx]=(a,b)
    # Collapse equal algebraic roots before counting ties. For example,
    # the two mirror edges of a regular polygon may differ by a few ulps.
    ties={}
    anchor=None
    for x in sorted(x for v in spans.values() for x in v):
        if anchor is None or x>anchor+EPS:anchor=x
        ties[x]=anchor
    return _coverage([(ties[a],ties[b]) for a,b in spans.values()],n),spans


def _angle(t):
    return degrees(atan2(sqrt(1-t),sqrt(t)))


def _lengths(edges,t):
    return [hypot(dx*sqrt(t),dy) for dx,dy in edges]


def evaluate(item):
    if set(item)-{'id','kind','vertices','regular','measure','compare_deg','angle_step_deg'}:
        raise ValueError('检查平面实形、投影量和独立比对角')
    vertices,edges=_profile(item)
    groups=item['measure']
    if not isinstance(groups,list) or not 1<=len(groups)<=128:
        raise ValueError('需要一组或多组投影量')
    if 'angle_step_deg' in item and 'compare_deg' not in item:
        raise ValueError('显示精度需对应比对角')
    ranges=[(0.,1.)]
    supports=[]
    for m in groups:
        feasible,ids=_constraint(m,edges)
        ranges=_intersect(ranges,feasible)
        supports.append(ids)
    issues=[]
    if not ranges:issues.append('inclination_impossible')
    if len(ranges)>1:issues.append('inclination_branches')
    rows=[]
    for a,b in reversed(ranges):
        row=dict(range_deg=[_angle(b),_angle(a)])
        if a==b:
            t=a
            row.update(angle_deg=_angle(t),
                       match=[[i for i,(l,h) in part.items() if l-EPS<=t<=h+EPS]
                              for part in supports],
                       primary_mm=_lengths(edges,t),cross_mm=_lengths(edges,1-t),
                       points_mm=[[x*sqrt(t),y,x*sqrt(1-t)] for x,y in vertices])
        rows.append(row)
    result=dict(issues=issues,solutions=rows)
    if any('angle_deg' not in row for row in rows):
        issues.append('inclination_interval')
    elif len(rows)>1:
        # Ask for the edge with the greatest difference, preserving all poses.
        choices=[]
        for i,v in enumerate(zip(*(r['primary_mm'] for r in rows))):
            choices.append((max(v)-min(v),i,v))
        spread,i,values=max(choices,key=lambda x:round(x[0],10))
        if spread>1.e-8:result['distinguish']=dict(edge=i,primary_mm=values)
    if 'compare_deg' in item:
        v=number(item['compare_deg'])
        half=number(item.get('angle_step_deg',0))/2
        if not 0<=v<=90 or half<0:raise ValueError('比对角应在 0 至 90 度之间')
        if not any(a-half-1.e-8<=v<=b+half+1.e-8 for a,b in (r['range_deg'] for r in rows)):
            issues.append('inclination_conflict')
        result['compare']=dict(angle_deg=v,primary_mm=_lengths(edges,cos(radians(v))**2),
                               cross_mm=_lengths(edges,sin(radians(v))**2))
    return result
