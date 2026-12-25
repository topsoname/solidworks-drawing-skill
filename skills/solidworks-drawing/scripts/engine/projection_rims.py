"""Occupied paper space of a circular edge viewed from the side or obliquely.

Keep the actual model circle for axial references. Only the layout geometry
uses the projected ellipse. No second geometry scan or display tessellation.
"""
from math import atan2,ceil,cos,dist,hypot,isfinite,pi,sin,sqrt,tau


def trim(edge,params,a,b,angle,direction):
    """Use the projected normal even if both trim ends are on the major axis."""
    if direction is None or len(params)!=7:return
    o,n,r=params[:3],params[3:6],params[6]
    if r<=0 or not 0<angle<=tau+1.e-6 or not all(map(isfinite,params)):return
    if abs(hypot(*n)-1)>1.e-6:return
    normal=direction(n)
    if hypot(*normal[:2])<1.e-7:return
    # A real projected circle can have coincident or antipodal endpoints
    # at full paper radius even when the projected rim is just a line.
    u=tuple((x-y)/r for x,y in zip(a,o))
    if abs(hypot(*u)-1.)>1.e-5 or abs(sum(x*y for x,y in zip(u,n)))>1.e-5:
        j=min(range(3),key=lambda i:abs(n[i]))
        p=tuple(int(k==j)-n[j]*v for k,v in enumerate(n))
        u=tuple(x/hypot(*p) for x in p)
        angle=tau
    v=tuple(n[i-2]*u[i-1]-n[i-1]*u[i-2] for i in range(3))
    def locate(t):
        return tuple(z+r*(x*cos(t)+y*sin(t)) for z,x,y in zip(o,u,v))
    if angle<tau-1.e-6:
        signs=[s for s in (1,-1) if dist(locate(angle*s),b)<1.e-7]
        if len(signs)==2:
            # Diametrically opposite paper ends of a side-on semicircle
            # already determine the complete projected span.
            if abs(normal[2])<1.e-8 and abs(direction(u)[2])<1.e-8:
                signs=[1]
            else:
                from trimmed_arc import middle
                mid=middle(edge,params,a,b,angle)
                signs=[s for s in signs if mid and dist(locate(angle*s*.5),mid)<1.e-7]
        if len(signs)==1:
            v=tuple(y*signs[0] for y in v)
        else:
            angle=tau  # conservative ellipse if trim ownership is uncertain
    return [direction(u)[:2],direction(v)[:2],min(angle,tau)]


def segments(center,r,frame):
    """Exact extent for straight projections. Use 0.025 mm chord error otherwise."""
    u,v,sweep=frame
    def at(t):
        return tuple(c+r*(x*cos(t)+y*sin(t)) for c,x,y in zip(center,u,v))
    if abs(u[0]*v[1]-u[1]*v[0])*r<1.e-5:
        i=max((0,1),key=lambda k:hypot(u[k],v[k]))
        alpha=atan2(v[i],u[i])%pi
        pts=[at(t) for t in (0.,sweep,alpha,alpha+pi) if t<=sweep]
        ordered=sorted(pts,key=lambda pt:pt[i])
        yield ordered[0]+ordered[-1]
        return
    steps=max(3,ceil(sweep*sqrt(r/.2)))
    pts={sweep*i/steps for i in range(steps+1)}
    for a,b in zip(u,v):
        alpha=atan2(b,a)%pi
        pts.update(t for t in (alpha,alpha+pi) if t<sweep)
    start=None
    for t in sorted(pts):
        stop=at(t)
        if start is not None:yield start+stop
        start=stop
