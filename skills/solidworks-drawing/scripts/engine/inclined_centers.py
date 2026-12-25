"""Centre traces from two actual, coaxial circular boundaries on a tilted wall."""
from math import atan2, cos, dist, hypot, pi, sin, tau

from projection_frame import basis, dot
from projected_ellipse import trace

EPS=1.e-5


def wall(face,cylinder):
    """Avoid fillets, slant cuts, split mouths and inferred circle centres."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Circle
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    axis=cylinder.Axis().Direction().Coord()
    r=cylinder.Radius()
    start=cylinder.Location().Coord()
    it=TopExp_Explorer(face,TopAbs_EDGE)
    ends=[]
    while it.More():
        c=BRepAdaptor_Curve(TopoDS.Edge(it.Current()))
        it.Next()
        if c.GetType()!=GeomAbs_Circle:continue
        circle=c.Circle()
        if abs(r-circle.Radius())>EPS or abs(dot(axis,circle.Axis().Direction().Coord()))<1-1.e-10:
            continue
        center=circle.Location().Coord()
        depth=dot(axis,[y-x for x,y in zip(start,center)])
        if dist(center,[v+depth*t for v,t in zip(start,axis)])>EPS:continue
        a,b=c.FirstParameter(),c.LastParameter()
        if b-a<pi-1.e-7:continue
        ends.append(dict(center=center,start=a,sweep=b-a,u=circle.XAxis().Direction().Coord(),
                         v=circle.YAxis().Direction().Coord()))
    if len(ends)==2 and dist(*[p['center'] for p in ends])>EPS:
        return dict(radius=r,ends=ends,axis=axis)


def carrier(a,b):
    """Support key and station limits in model mm, independent of sense."""
    dx,dy=b[0]-a[0],b[1]-a[1]
    length=hypot(dx,dy)
    if length<=EPS:raise ValueError('中心线过短')
    if abs(dx)<=EPS:return (1,round((a[0]+b[0])/2,6)),sorted([a[1],b[1]])
    if abs(dy)<=EPS:return (0,round((a[1]+b[1])/2,6)),sorted([a[0],b[0]])
    d=1 if dx>0 else -1
    u=(round(dx*d/length,10),round(dy*d/length,10))
    key=(2,round(dot(a,(-u[1],u[0])),6),*u)
    return key,sorted([dot(a,u),dot(b,u)])


def tilted_ends(key,ranges):
    _,off,x,y=key
    def p(t):return [t*x-off*y,t*y+off*x]
    return [[p(a),p(b)] for a,b in ranges]


def blocked(key,edges,hidden):
    _,off,x,y=key
    for e in edges:
        if 'a' not in e or (not e['visible'] and not hidden):continue
        if all(abs(dot(e[k],(-y,x))-off)<=EPS for k in ('a','b')):
            yield sorted(dot(e[k],(x,y)) for k in ('a','b'))


def _limits(end,r,vector):
    # A semicircular end may extend only to one side of the axis.
    a=dot(end['u'],vector)*r
    b=dot(end['v'],vector)*r
    t=end['start']
    w=end['sweep']
    q=atan2(b,a)
    yield 0.
    for angle in (t,t+w,q,q+pi):
        if (angle-t)%tau<=w+1.e-7:yield a*cos(angle)+b*sin(angle)


def projected(item,view,edges,hidden):
    """Return one projected axis and, for a wholly visible opening, its major diameter."""
    right,up,eye=basis(view)
    r=item['radius']
    axis=item['axis']
    p,q=dot(right,axis),dot(up,axis)
    n=hypot(p,q)
    if n<1.e-7:return
    unit=(p/n,q/n)
    major=(-unit[1],unit[0])
    vector=[x*unit[0]+y*unit[1] for x,y in zip(right,up)]
    ends=sorted(item['ends'],key=lambda e:-dot(e['center'],eye))
    rims=[(dot(e['center'],right),dot(e['center'],up)) for e in ends]
    minor=r*abs(dot(axis,eye))
    gathered=[]
    exposed=False
    if minor>EPS and r-minor>EPS:
        for i,e in enumerate(ends):
            runs=trace(dict(center=rims[i],semi_major=r,semi_minor=minor,
                            rotation_deg=atan2(*major[::-1])*180/pi),edges,EPS)
            exposed|=any(row['state']=='visible' for row in runs)
            if i==0 and e['sweep']>=tau-1.e-7 and runs and all(row['state']=='visible' for row in runs):
                key,(a,b)=carrier(*[[v+t*r*u for v,u in zip(rims[0],major)] for t in (-1,1)])
                yield key,(a,b,'inclined_rim')
    elif not hidden:
        # In an edge-on view both generators must be shown at the same stations.
        from projection_intervals import _trace_line
        if dist(*rims)<=2*EPS:return
        def spans(sign):
            a,b=[[x+sign*r*d for x,d in zip(c,major)] for c in rims]
            return [sorted([dot(p['a'],unit),dot(p['b'],unit)])
                    for p in _trace_line(dict(a=a,b=b),edges,EPS) if p['state']=='visible']
        exposed=any(min(b,d)-max(a,c)>EPS for a,b in spans(-1) for c,d in spans(1))
    if not hidden and not exposed:return
    fixed=dot(rims[0],major)
    for rim,e in zip(rims,ends):
        gathered.extend(dot(rim,unit)+x for x in _limits(e,r,vector))
    lo,hi=min(gathered),max(gathered)
    if hi-lo>EPS:
        key,(a,b)=carrier(*[[u*v+m*fixed for u,m in zip(unit,major)] for v in (lo,hi)])
        yield key,(a,b,'inclined_axis')
