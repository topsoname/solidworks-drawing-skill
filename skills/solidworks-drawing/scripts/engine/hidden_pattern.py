"""Phase hidden strokes on local study sheets without changing HLR geometry.

All gaps are measured on paper. Only the SVG stroke style changes. This
code never draws replacement lines or centre marks into a native document.
"""
from bisect import bisect_left
from itertools import combinations
from math import atan2,ceil,cos,dist,hypot,sin,tau

_E=2.e-5


def _unit(x,y):
    size=hypot(x,y)
    return x/size,y/size


def _cross(u,v):
    return u[0]*v[1]-u[1]*v[0]


def _minus(p,q):
    return p[0]-q[0],p[1]-q[1]


def _axes(e):
    if 'radius' in e:return e['radius'],e['radius'],0.
    return e['semi_major'],e['semi_minor'],e['rotation_rad']


def _length(e,width=None):
    if 'a' in e:return dist(e['a'],e['b'])
    if width is None:width=e['sweep_rad']
    if 'radius' in e:return e['radius']*width
    # Parameter angle is not proportional to elliptic arc length.
    a,b,_=_axes(e)
    n=2*max(1,ceil(width*30))
    dt=width/n
    def speed(i):
        t=e['start_rad']+dt*i
        return hypot(a*sin(t),b*cos(t))
    return (dt/3)*(speed(0)+speed(n)+sum((2+2*(i%2))*speed(i) for i in range(1,n)))


def _point(e,t):
    a,b,phi=_axes(e)
    x,y=a*cos(t),b*sin(t)
    p,q=e['center']
    return p+x*cos(phi)-y*sin(phi),q+x*sin(phi)+y*cos(phi)


def _ends(e):
    if 'a' in e:return e['a'],e['b']
    t=e['start_rad']
    return _point(e,t),_point(e,t+e['sweep_rad'])


def _place(e,p):
    """Return distance from the edge start and the true unit tangent."""
    if 'a' in e:
        x,y=u=_unit(*_minus(e['b'],e['a']))
        r,s=d=_minus(p,e['a'])
        z=r*x+s*y
        if abs(_cross(u,d))<=_E and -_E<=z<=_length(e)+_E:return z,u
        return
    a,b,phi=_axes(e)
    x,y=_minus(p,e['center'])
    c,s=cos(phi),sin(phi)
    t=atan2((c*y-s*x)/b,(c*x+s*y)/a)
    if dist(_point(e,t),p)>_E:return
    delta=(t-e['start_rad'])%tau
    if delta>e['sweep_rad']:
        if dist(p,_ends(e)[0])<=_E:delta=0.
        elif dist(p,_ends(e)[1])<=_E:delta=e['sweep_rad']
        else:return
    u,v=-a*sin(t),b*cos(t)
    return _length(e,delta),_unit(c*u-s*v,s*u+c*v)


def _conic(e):
    from OCP.Geom2d import Geom2d_Ellipse,Geom2d_Circle
    from OCP.gp import gp_Ax2d,gp_Dir2d,gp_Pnt2d
    a,b,phi=_axes(e)
    axes=gp_Ax2d(gp_Pnt2d(*e['center']),gp_Dir2d(cos(phi),sin(phi)))
    return Geom2d_Circle(axes,a) if a==b else Geom2d_Ellipse(axes,a,b)


def _junctions(e,f):
    # Explicit endpoints handle collinear continuations and tangencies
    # that curve intersectors can return as tiny overlap intervals.
    yield from _ends(e)
    yield from _ends(f)
    if 'a' in f:e,f=f,e
    if 'a' in e:
        from center_pattern import _crossings
        a=e['a']
        u=_unit(*_minus(e['b'],a))
        for d in _crossings(a,u,[f]):yield a[0]+u[0]*d,a[1]+u[1]*d
    else:
        if e['center']==f['center'] and _axes(e)==_axes(f):return
        from OCP.Geom2dAPI import Geom2dAPI_InterCurveCurve
        inter=Geom2dAPI_InterCurveCurve(_conic(e),_conic(f),1.e-8)
        for i in range(inter.NbPoints()):yield inter.Point(i+1).Coord()


def _bounds(e):
    if 'a' in e:
        return [(min(x,y),max(x,y))for x,y in zip(e['a'],e['b'])]
    a,b,phi=_axes(e)
    return [(x-r,x+r) for x,r in zip(e['center'],(hypot(a*cos(phi),b*sin(phi)),
                                               hypot(a*sin(phi),b*cos(phi))))]


def _events(edges,scale,axes):
    all_edges=list(edges)+[dict(a=a,b=b,visible=True,axis=True)for a,b in axes if dist(a,b)>_E]
    boxes=list(map(_bounds,all_edges))
    data={i:dict(length=_length(e)*scale,hits=set(),clear=set(),parallel=[])
          for i,e in enumerate(edges) if not e['visible']}
    def point(i,j,line,other):
        if i not in data:return
        row=data[i]
        e,f=all_edges[i],all_edges[j]
        d,u=line
        d*=scale
        end=0 if abs(d)<_E*scale else 1 if abs(d-row['length'])<_E*scale else None
        if end is not None:
            if (not f.get('axis') and abs(_cross(u,other[1]))<1.e-6 and
                    (f['visible'] or ('a' in e and 'center' in f))):
                row['clear'].add(end)
        else:row['hits'].add(d)
    for i,j in combinations(range(len(all_edges)),2):
        if i not in data and j not in data:continue
        e,f=all_edges[i],all_edges[j]
        if i in data and j in data and 'a' in e and 'a' in f:
            u=_unit(*_minus(e['b'],e['a']))
            v=_unit(*_minus(f['b'],f['a']))
            off=_minus(e['a'],f['a'])
            if abs(_cross(u,v))<1.e-7 and _E<scale*abs(_cross(off,u))<3.5:
                start=scale*sum(x*y for x,y in zip(off,v))
                sign=1 if u[0]*v[0]+u[1]*v[1]>0 else -1
                data[j]['parallel'].append((i,start,sign))
        if any(b+_E<x or y+_E<a for (a,b),(x,y)in zip(boxes[i],boxes[j])):continue
        for p in _junctions(e,f):
            a,b=_place(e,p),_place(f,p)
            if a and b:
                point(i,j,a,b)
                point(j,i,b,a)
    return data

def _nearest(xs,p):
    j=bisect_left(xs,p)
    return min((abs(p-q) for q in xs[max(j-1,0):j+1]),default=1.e9)


def _gaps(length,hits,clear,near,closed):
    """Protect actual crossings; stagger parallel neighbours where space permits."""
    left,right=0.,length
    if not closed:
        if 0 in clear:left=min(.82,length*.2,min(hits,default=length)*.55)
        if 1 in clear:right-=min(.82,length*.2,(length-max(hits,default=0.))*.55)
    if left>1.e-6:yield 0.,left
    span=right-left
    if span>=1.35:
        count=max(2,round(span/4.3)) if closed else max(2,round((span+.82)/4.3))
        gap=min(.82,span/(2*count))
        advance=(span if closed else span+gap)/count
        n=count if closed else count-1
        prev=left
        for i in range(n):
            goal=left+advance*(i+.5 if closed else i+1)-(0 if closed else gap/2)
            options=[]
            for k in range(-7,8):
                center=goal+k*.20
                if center-gap/2<prev+gap*.65 or center+gap/2>right-gap*.65:continue
                if _nearest(hits,center)<gap*.5+.23:continue
                price=abs(center-goal)+max(0.,1.4-_nearest(near,center))*1.55
                if i:price+=.45*abs(center-gap*.5-prev-(advance-gap))
                options.append((price,center))
            if not options:continue
            _,center=min(options)
            prev=center+gap*.5
            yield center-gap*.5,prev
    if right<length-1.e-6:yield right,length


def plan(edges,scale,axes=()):
    """Return only hidden-line paper styling, keyed by original segment index."""
    if not any(not e['visible'] for e in edges):return {}
    events=_events(edges,scale,axes)
    plans={}
    for i,r in events.items():
        length=r['length']
        closed=edges[i].get('sweep_rad',0.)>=tau-1.e-7
        near=sorted(d+sign*(a+b)*.5 for j,d,sign in r['parallel']
                    for a,b in plans[j]['gaps'] if a>0 and b<plans[j]['length'])
        hits=sorted(r['hits'])
        gaps=list(_gaps(length,hits,r['clear'],near,closed))
        plans[i]=dict(length=length,gaps=gaps,hits=hits)
    return plans


def style(row):
    """Use one exact source path; reset phase at genuine visibility changes."""
    if not row['gaps']:return ''
    pos=0.
    pattern=[]
    for a,b in row['gaps']:
        pattern.extend((a-pos,b-a))
        pos=b
    if pos<row['length']:pattern.extend((row['length']-pos,.82))
    array=' '.join(f'{max(0.,n):.6f}'for n in pattern)
    return f' pathLength="{row["length"]:.7f}" stroke-dasharray="{array}"'
