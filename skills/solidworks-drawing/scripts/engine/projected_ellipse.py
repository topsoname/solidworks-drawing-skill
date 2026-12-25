"""Analytic projected ellipses. Distances in mm, ellipse parameters in radians.

X(t) = C + a cos(t) U + b sin(t) V, where V is U rotated 90° counterclockwise.
The parameter is not the polar angle of the point about C. It is also not
arc length. Reversing both local axes shifts the parameter by half a turn.
"""
from math import acos,atan2,cos,degrees,dist,hypot,isfinite,pi,radians,sin,tau


def canonical(phi,start):
    angle=phi%pi
    if pi-angle<1.e-13 or angle<1.e-13:angle=0.
    return angle,(start+phi-angle)%tau


def conic(curve,low,high,visible):
    """Recover an OCCT elliptic arc in the drawing plane, including reversed axes."""
    if not 0<high-low<=tau+1.e-6:return
    e=curve.Ellipse()
    a,b=e.MajorRadius(),e.MinorRadius()
    x,y,z=e.Location().Coord()
    dx,dy,dz=e.XAxis().Direction().Coord()
    n=e.Axis().Direction().Z()
    if (not all(map(isfinite,(x,y,z,dx,dy,dz,n,a,b,low,high))) or abs(n)<1-1.e-9
            or abs(dz)>1.e-7 or b<=1.e-5 or a<b):return
    start=low if n>0 else -high
    phi,t=canonical(atan2(dy,dx),start)
    sweep=min(high-low,tau)
    if a-b<=1.e-9:
        return dict(center=(x,y),radius=a,start_rad=(phi+t)%tau,sweep_rad=sweep,visible=visible)
    edge=dict(center=(x,y),semi_major=a,semi_minor=b,rotation_rad=phi,
              start_rad=t,sweep_rad=sweep,visible=visible)
    for u in (0.,.25,.5,.75,1.):
        p=curve.Value(low+u*(high-low)).Coord()[:2]
        if dist(p,point(edge,t+sweep*(u if n>0 else 1-u)))>1.e-5:return
    return edge


def parse(row,eps=1.e-5):
    from projection_intervals import number,xy
    if not {'center','semi_major','semi_minor'}<=set(row):
        raise ValueError('给出椭圆中心、长半轴和短半轴')
    a,b=number(row['semi_major']),number(row['semi_minor'])
    t=radians(number(row.get('start_deg',0)))
    phi=radians(number(row.get('rotation_deg',0)))
    w=radians(number(row.get('sweep_deg',360)))
    if not eps<b<a or not 0<w<=tau or w*a<=2*eps:
        raise ValueError('椭圆半轴或参数区间无效，整圆用 radius，积聚投影用线段')
    phi,t=canonical(phi,t%tau)
    return dict(center=xy(row['center']),semi_major=a,semi_minor=b,rotation_rad=phi,
                start_rad=t,sweep_rad=w,visible=True)


def record(e):
    return dict(center=list(e['center']),semi_major=e['semi_major'],semi_minor=e['semi_minor'],
                rotation_deg=degrees(e['rotation_rad']),start_deg=degrees(e['start_rad'])%360.,
                sweep_deg=min(360.,degrees(e['sweep_rad'])))


def _axes(e,i):
    a,b=e['semi_major'],e['semi_minor']
    c,s=cos(e['rotation_rad']),sin(e['rotation_rad'])
    return (a*s,b*c) if i else (a*c,-b*s)


def point(e,t):
    u,v=cos(t),sin(t)
    return tuple(x+p*u+q*v for x,(p,q) in zip(e['center'],(_axes(e,0),_axes(e,1))))


def _roots(e,i,x):
    p,q=_axes(e,i)
    u=(x-e['center'][i])/hypot(p,q)
    if not -1.<=u<=1.:return
    t=atan2(q,p)
    d=acos(u)
    yield t-d
    if d!=0 and d!=pi:yield t+d


def clip(e,band,eps):
    """Clip by solving the true intersections, before cutting hidden intervals."""
    i,low,high=band
    t,w=e['start_rad'],e['sweep_rad']
    ends={0.,w}
    for v in (low,high):
        for angle in _roots(e,i,v):
            k=(angle-t)%tau
            if k<w:ends.add(k)
    stops=sorted(ends)
    for a,b in zip(stops,stops[1:]):
        if (b-a)*e['semi_major']<=eps:continue
        x=point(e,t+(a+b)*.5)[i]
        if low-eps<=x<=high+eps:yield dict(e,start_rad=(t+a)%tau,sweep_rad=b-a)


def range_x(e):
    p,q=_axes(e,0)
    h=atan2(q,p)
    t,w=e['start_rad'],e['sweep_rad']
    yield point(e,t)[0]
    yield point(e,t+w)[0]
    for u in (h,h+pi):
        if (u-t)%tau<=w+1.e-10:yield point(e,u)[0]


def ordinates(e,x):
    for t in _roots(e,0,x):
        if (t-e['start_rad'])%tau<=e['sweep_rad']+1.e-10:yield point(e,t)[1]


def trace(row,shapes,eps):
    from projection_intervals import _partition
    e=parse(row,eps)
    a,b=e['semi_major'],e['semi_minor']
    t,w=e['start_rad'],e['sweep_rad']
    spans=[]
    for s in shapes:
        if 'semi_major' not in s:continue
        error=dist(s['center'],e['center'])+max(abs(s['semi_major']-a),abs(s['semi_minor']-b))
        delta=s['rotation_rad']-e['rotation_rad']
        shift=round(delta/pi)*pi
        if error+2*a*abs(sin((delta-shift)/2))>eps:continue
        start=(s['start_rad']+shift-t)%tau
        for u in (start-tau,start):
            spans.append((u,u+s['sweep_rad'],s['visible']))
    # a bounds the maximum arc speed, even close to the end of the minor axis.
    # Report parameters in the caller's own frame, not a flipped canonical axis.
    anchor=row.get('start_deg',0.)%360.
    return [dict(start_deg=(anchor+degrees(u))%360.,sweep_deg=degrees(v-u),state=k)
            for u,v,k in _partition(w,spans,eps/a,tau)]


def span_length(a,b,t,w):
    """A chord sum lower bound for choosing a legible probe, never a dimension."""
    n=1+int(128*w/tau)
    step=w/n
    return sum(2*sin(.5*step)*hypot(a*sin(x),b*cos(x))
               for x in (t+(i+.5)*step for i in range(n)))
