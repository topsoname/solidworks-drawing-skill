"""Compare analytical straight lines, circular and elliptic arcs in a model-space view.

All distances are mm. Angles increase counterclockwise from screen right.
The view basis points right and up, with their cross product toward the eye.
Visibility is compared on intervals, never just at a line's midpoint.
"""
from math import tau, degrees, radians, dist, isfinite, ulp


def number(x):
    if type(x) not in (int,float) or not isfinite(x):raise ValueError('无效的视图坐标')
    return float(x)


def xy(pt):
    if not isinstance(pt,(tuple,list)) or len(pt)!=2:raise ValueError('须提供二维坐标')
    return tuple(map(number,pt))


def _partition(length,spans,eps,scale):
    events={0.:[0,0],length:[0,0]}
    for l,h,visible in spans:
        l=max(0.,l);h=min(length,h)
        if h<=l:continue
        events.setdefault(l,[0,0])[int(visible)]+=1
        events.setdefault(h,[0,0])[int(visible)]-=1
    # The two ends of an edge-on curve may differ from the neighbouring
    # vertices by a few ulps. If a longer hidden edge runs behind this one,
    # such noise must not produce a visible/hidden/visible sequence. Keep
    # real, short changes of visibility even well below the matching epsilon.
    jitter=min(eps*.001,16*ulp(max(length,scale)))
    stops=[]
    for x,delta in sorted(events.items()):
        if stops and x-stops[-1][0]<=jitter:
            stops[-1][1][0]+=delta[0]
            stops[-1][1][1]+=delta[1]
            if x==length:stops[-1][0]=x
        else:stops.append([x,delta])
    out=[]
    counts=[0,0]
    prev=0.
    for x,delta in stops:
        if x>prev:
            mode='visible' if counts[1] else ('hidden' if counts[0] else 'missing')
            if out and out[-1][2]==mode:out[-1][1]=x
            else:out.append([prev,x,mode])
        counts[0]+=delta[0];counts[1]+=delta[1]
        prev=x
    # A short uncovered endpoint may come from roundoff of a trim. Never fill
    # across an intervening line that has a different visibility.
    merged=[]
    for a,b,mode in out:
        if mode=='missing' and b-a<=eps:continue
        if merged and merged[-1][2]==mode and a-merged[-1][1]<=eps:
            merged[-1][1]=b
        else:merged.append([a,b,mode])
    return merged


def _trace_line(row,shapes,eps):
    a,b=xy(row['a']),xy(row['b'])
    length=dist(a,b)
    if not isfinite(length) or length<=2*eps:raise ValueError('待查线段过短')
    dx,dy=((b[i]-a[i])/length for i in range(2))
    def point(t):return [a[0]+t*dx,a[1]+t*dy]
    def coord(p):return (p[0]-a[0])*dx+(p[1]-a[1])*dy
    def offset(p):return (p[0]-a[0])*dy-(p[1]-a[1])*dx
    spans=[]
    for seg in shapes:
        if 'a' not in seg:continue
        u,v=seg['a'],seg['b']
        s,t=coord(u),coord(v)
        if s==t:continue
        start,stop=max(0.,min(s,t)),min(length,max(s,t))
        if stop<=start:continue
        off=offset(u);slope=(offset(v)-off)/(t-s)
        if max(abs(off+(x-s)*slope) for x in (start,stop))<=eps and abs(slope)*length<=2*eps:
            spans.append((start,stop,seg['visible']))
    return [dict(a=point(l),b=point(h),state=mode) for l,h,mode in _partition(length,spans,eps,max(map(abs,a+b)))]


def _trace_arc(row,shapes,eps):
    center=xy(row['center']);r=number(row['radius'])
    start=radians(number(row.get('start_deg',0)))%tau
    sweep=radians(number(row.get('sweep_deg',360)))
    if r<=eps or not 0<sweep<=tau or r*sweep<=2*eps:raise ValueError('圆弧半径或角度错误')
    spans=[]
    for seg in shapes:
        if 'radius' not in seg:continue
        if dist(seg['center'],center)+abs(r-seg['radius'])>eps:continue
        delta=(seg['start_rad']-start)%tau
        for l in (delta-tau,delta):
            spans.append((l,l+seg['sweep_rad'],seg['visible']))
    return [dict(start_deg=degrees(start+l)%360.,sweep_deg=degrees(h-l),state=mode)
            for l,h,mode in _partition(sweep,spans,eps/r,tau)]


def compare(checks,shapes,*,epsilon=1e-5,other_curves=0):
    """Check nominated elements only. Edges are not manufacturing decisions."""
    eps=number(epsilon)
    if eps<=0:raise ValueError('须指定几何比较分辨率')
    result=[];used=set()
    if not isinstance(checks,list):raise ValueError('须给检查项列表')
    for row in checks:
        key=row['id']
        if not isinstance(key,str) or not key.strip() or key in used:raise ValueError('对象键缺失或重复')
        used.add(key)
        expected=row.get('expect','visible')
        if expected not in ('visible','hidden','absent'):raise ValueError('线型不明')
        if 'semi_major' in row or 'semi_minor' in row:
            from projected_ellipse import trace
            form='ellipse'
            fields={'center','semi_major','semi_minor','rotation_deg','start_deg','sweep_deg'}
        elif 'center' in row:
            form,trace,fields='arc',_trace_arc,{'center','radius','start_deg','sweep_deg'}
        else:
            form,trace,fields='line',_trace_line,{'a','b'}
        if set(row)-{'id','expect'}-fields:raise ValueError('未知的检查项属性')
        if not ({'a','b'} if form=='line' else
                {'center','radius'} if form=='arc' else {'center','semi_major','semi_minor'})<=set(row):
            raise ValueError('缺少投影边或轮廓弧的几何参数')
        runs=trace(row,shapes,eps)
        states={v['state'] for v in runs}
        state=next(iter(states)) if len(states)==1 else 'mixed'
        # An unrepresented curve may fill part of a gap. A definite
        # visible span still disproves a fully hidden or absent interval.
        if other_curves and (state=='missing' or
                state=='mixed' and 'missing' in states and
                (expected=='visible' or expected=='hidden' and 'visible' not in states)):
            state='unresolved'
        ok=state==('missing' if expected=='absent' else expected)
        status='agrees' if ok else ('unresolved' if state=='unresolved' else 'disagrees')
        result.append(dict(id=key,kind=form,expect=expected,actual=state,
                           status=status,runs=runs))
    return result
