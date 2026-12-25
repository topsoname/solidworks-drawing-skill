"""Clip local projection to the two generators of an axial conical opening.

Axis-aligned box clipping alone leaks remote edges through a countersink.
Keep linear, circular, elliptic and saddle segments analytic throughout.
"""
from math import acos,atan2,cos,dist,hypot,sin,sqrt,tau
from section_planes import Unclear


def taper(surface,axis,segment):
    """Radii at the trimmed axial ends. A drill tip may have zero radius."""
    obj=surface.Cone()
    angle=obj.SemiAngle()
    start=obj.Location().Coord()
    lengths=[sum((x-y)*d for x,y,d in zip(pt,start,axis)) for pt in segment]
    radii=[obj.RefRadius()+z*sin(angle)/cos(angle) for z in lengths]
    if min(radii)<-1.e-6 or abs(radii[1]-radii[0])<1.e-6:
        raise Unclear('锥孔跨过锥顶或半径变化过小，另核剖切位置')
    return [max(0.,q) for q in radii]


def limits(axis,center,a,b,radii):
    """Half-planes n·point ≤ c, with unit normals."""
    m=(radii[1]-radii[0])/(b-a)
    k=radii[0]-m*a
    size=hypot(1,m)
    for sign in (-1,1):
        normal=[-m/size,sign/size]
        if axis:
            normal.reverse()
        yield [*normal,(k+sign*center)/size]


def _linear(edge,A,B,C,eps):
    p,q=edge['a'],edge['b']
    a=A*p[0]+B*p[1]-C
    b=A*q[0]+B*q[1]-C
    if max(a,b)<=eps:
        yield edge
    elif min(a,b)<-eps:
        v=a/(a-b)
        cross=[x+v*(y-x) for x,y in zip(p,q)]
        u,w=(p,cross) if a<b else (cross,q)
        if dist(u,w)>eps:
            yield dict(edge,a=u,b=w)


def _arc(edge,A,B,C,eps):
    x,y=edge['center']
    s,w=edge['start_rad'],edge['sweep_rad']
    if 'radius' in edge:
        r=edge['radius']
        p,q=r*A,r*B
    else:
        f=edge['rotation_rad']
        r=edge['semi_major']
        p=r*(A*cos(f)+B*sin(f))
        q=edge['semi_minor']*(-A*sin(f)+B*cos(f))
    size=hypot(p,q)
    offset=C-A*x-B*y
    if offset>=size-eps:
        yield edge
        return
    if offset<=-size:
        return
    mid=atan2(q,p)
    d=acos(offset/size)
    cuts=[0.,w]
    cuts.extend(v for f in (mid-d,mid+d) if 0.<(v:=(f-s)%tau)<w)
    cuts.sort()
    for a,b in zip(cuts,cuts[1:]):
        t=s+.5*(a+b)
        if (b-a)*r>eps and p*cos(t)+q*sin(t)<=offset+eps:
            yield dict(edge,start_rad=(s+a)%tau,sweep_rad=b-a)


def _saddle(edge,A,B,C,eps):
    i=edge['axis']
    a,b=edge['span']
    x,y=edge['center']
    ctr=edge['center'][i]
    d=edge['difference_mm2']
    factor=edge.get('factor',1.)
    p,q=(B,A) if i else (A,B)
    q*=edge['sign']
    def value(u):
        return A*x+B*y-C+p*(u-ctr)+q*sqrt(d+factor*(u-ctr)**2)
    # At most one stationary point. Split there before finding both roots.
    knots=[a,b]
    if abs(p)<abs(q)*sqrt(factor):
        t=-p/(q*sqrt(factor))
        z=ctr+t*sqrt(d/(factor*(1-t*t)))
        if a<z<b:
            knots.insert(1,z)
    for l,h in zip(knots,knots[1:]):
        u,v=value(l),value(h)
        if min(u,v)>eps:
            continue
        if max(u,v)>eps:
            if min(u,v)>=0.:
                continue
            left,right=l,h
            for _ in range(50):
                m=(left+right)/2
                if (value(m)<0)==(u<0):
                    left=m
                else:
                    right=m
            if u<0:
                h=(left+right)/2
            else:
                l=(left+right)/2
        if h-l>eps:
            yield dict(edge,span=[l,h])


def clip(edge,plane,eps):
    f=_linear if 'a' in edge else _saddle if 'difference_mm2' in edge else _arc
    yield from f(edge,*plane,eps)
