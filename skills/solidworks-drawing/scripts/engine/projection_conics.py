"""Analytic orthographic image of a circular or elliptic space curve.

OCCT sometimes exports an ellipse as a degree-one polyline in 2D HLR.
Recover the exact curve only from uniquely matched 3D HLR fragments.
"""
from collections import defaultdict
from math import atan2,cos,dist,hypot,isfinite,pi,sin,sqrt,tau
from projection_frame import dot


def image(center,cosine,sine,lo,hi,right,up,visible=True):
    """Project C + U cos(t) + V sin(t) and retain the physical arc and orientation."""
    def cast(p):
        return dot(p,right),dot(p,up)
    if not 0<hi-lo<=tau+1.e-7:return
    c=cast(center)
    x,y=cast(cosine)
    p,q=cast(sine)
    # Eigenvalues of the screen-space covariance. Use the determinant
    # for the smaller radius to avoid cancellation at grazing angles.
    d=x*q-y*p
    f=x*x+p*p
    g=y*y+q*q
    h=x*y+p*q
    a=sqrt((f+g+hypot(f-g,2*h))*.5)
    if not all(map(isfinite,(*c,a,d,lo,hi))) or a<=1.e-5:return
    b=abs(d)/a
    phi=(atan2(2*h,f-g)*.5)%pi
    if pi-phi<1.e-12 or phi<1.e-12:phi=0.
    if b<=1.e-5:
        if b>1.e-9:return
        u,v=cos(phi),sin(phi)
        # An edge-on fragment may turn back before its other endpoint.
        t=atan2(p*u+q*v,x*u+y*v)
        ends=[a*cos(i-t) for i in (lo,hi)]
        if (t-lo)%tau<=hi-lo:ends.append(a)
        if (t+pi-lo)%tau<=hi-lo:ends.append(-a)
        def pt(s):return c[0]+s*u,c[1]+s*v
        if max(ends)-min(ends)<=1.e-6:return
        return dict(a=pt(min(ends)),b=pt(max(ends)),visible=visible)
    sign=1 if d>0 else -1
    if a-b<=1.e-9:phi=0.
    u,v=cos(phi),sin(phi)
    phase=atan2(-sign*(p*u+q*v),x*u+y*v)
    t=(phase+sign*(lo if sign>0 else hi))%tau
    out=dict(center=c,start_rad=t,sweep_rad=min(hi-lo,tau),visible=visible)
    if a-b<=1.e-9:out['radius']=a
    else:out.update(semi_major=a,semi_minor=b,rotation_rad=phi)
    return out


def space(curve,right,up,visible):
    from OCP.GeomAbs import GeomAbs_Ellipse,GeomAbs_Circle
    if curve.GetType()==GeomAbs_Ellipse:
        e=curve.Ellipse()
        a,b=e.MajorRadius(),e.MinorRadius()
    elif curve.GetType()==GeomAbs_Circle:
        e=curve.Circle()
        a=b=e.Radius()
    else:return
    return image(e.Location().Coord(),
                 tuple(a*t for t in e.XAxis().Direction().Coord()),
                 tuple(b*t for t in e.YAxis().Direction().Coord()),
                 curve.FirstParameter(),curve.LastParameter(),right,up,visible)


def _witness(c):
    """Only linear HLR exports with all vertices available for corroboration."""
    from OCP.GeomAbs import GeomAbs_BSplineCurve
    if c.GetType()!=GeomAbs_BSplineCurve:return
    p=c.BSpline()
    if p.Degree()!=1 or p.IsRational() or p.IsPeriodic() or p.NbKnots()<5:return
    a,b=c.FirstParameter(),c.LastParameter()
    if not 0<b-a<=tau+1.e-7:return
    ts=[a]+[p.Knot(i) for i in range(1,p.NbKnots()+1) if a<p.Knot(i)<b]+[b]
    if len(ts)>=5:return [(t,c.Value(t).Coord()[:2]) for t in ts]


def _source(projected,name,visible,right,up):
    from OCP.HLRBRep import HLRBRep_TypeOfResultingEdge as K
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    typ=K.HLRBRep_OutLine if name.startswith('OutLine') else K.HLRBRep_Sharp
    body=projected.CompoundOfEdges(typ,visible,True)
    if body.IsNull():return
    it=TopExp_Explorer(body,TopAbs_EDGE)
    while it.More():
        c=BRepAdaptor_Curve(TopoDS.Edge(it.Current()))
        it.Next()
        if 0<c.LastParameter()-c.FirstParameter()<=tau+1.e-7:yield c


def recover(projected,name,visible,unknown,right,up,*,ink_only=False):
    """Pair by HLR family, visibility, trim and every knot. Never fit vertices.

    Any ambiguity, including a genuine polyline with identical samples,
    leaves the original 2D fragment unresolved. Avoid a second HLR run.
    """
    work=[w for item in unknown if (w:=_witness(item))]
    if not work:return []
    def key(t,p):
        return round(t,6),round(p[0],5),round(p[1],5)
    def cast(curve,t):
        p=curve.Value(t).Coord()
        return dot(p,right),dot(p,up)
    src=defaultdict(list)
    for c in _source(projected,name,visible,right,up):
        t=c.FirstParameter()
        src[key(t,cast(c,t))].append(c)
    same=[]
    matched=defaultdict(list)
    for knots in work:
        a,p=knots[0]
        b=knots[-1][0]
        choices=[c for c in src.get(key(a,p),())
                 if abs(a-c.FirstParameter())<1.e-8 and abs(b-c.LastParameter())<1.e-8
                 and all(dist(z,cast(c,t))<=5.e-7 for t,z in knots)]
        if len(choices)==1:matched[id(choices[0])].append(choices[0])
        elif choices and ink_only:
            # At different depths, two separate sharp edges can
            # produce *exactly* the same conic. No binding may use this.
            arcs=[space(c,right,up,visible) for c in choices]
            ref=arcs[0]
            if ref and 'radius' in ref and all(
                    q and 'radius' in q and dist(ref['center'],q['center'])<1.e-8 and
                    abs(q['radius']-ref['radius'])<1.e-8 and
                    all(abs(q[t]-ref[t])*ref['radius']<1.e-8 for t in ('start_rad','sweep_rad'))
                    for q in arcs[1:]):same.append(ref)
    return same+[edge for rows in matched.values() if len(rows)==1
            and (edge:=space(rows[0],right,up,visible)) is not None]
