"""Project a trimmed 3-D spline exactly onto its owning axial cylinder.

Intersecting cylinders often have a B-spline as their common edge. The
end view of that trace lies on an actual model circle. Recover the arc
only if the projected controls, original 3-D HLR interval, and cylindrical
face agree. Do not fit a circle, invert a few samples or lose a return.
"""
from math import atan2, comb, isfinite, pi, remainder, tau
from projection_frame import dot

_E = 1.e-6


def _split(points):
    left,right = [points[0]],[points[-1]]
    while len(points)>1:
        points = [(a+b)*.5 for a,b in zip(points,points[1:])]
        left.append(points[0])
        right.append(points[-1])
    return left, right[::-1]


def _angle(x):
    return atan2(x.imag,x.real)


def _within(points,r):
    # The squared distance is itself a Bernstein polynomial. Bound all
    # of it by its control hull, rather than sampling just knot points.
    n = len(points)-1
    lower,upper = (r-_E)**2,(r+_E)**2
    for k in range(2*n+1):
        v = sum((points[i]*points[k-i].conjugate()).real * comb(n,i)*comb(n,k-i)
                for i in range(max(0,k-n),min(n,k)+1)) / comb(2*n,k)
        if not lower<=v<=upper:
            return False
    return True


def _walk(points,r,level=0):
    """Unwrap a full interval, splitting at reversals to sub-micron accuracy."""
    if level > 27 or any(abs(abs(p)-r)>_E for p in (points[0],points[-1])):
        raise ValueError('曲线未落在对应的圆柱面上')
    base = _angle(points[0])
    turns = [remainder(_angle(p)-base,tau) for p in points]
    # A convex angular sector containing every control also contains the
    # curve. Continuity alone then covers every angle between the ends.
    if (max(turns)-min(turns)<pi*.75 and
            min(turns)>=min(0.,turns[-1])-_E/r and
            max(turns)<=max(0.,turns[-1])+_E/r and _within(points,r)):
        yield points[-1]
        return
    for half in _split(points):
        yield from _walk(half,r,level+1)


def _arc(curve,center,r,vis,*,transform=None,min_length=_E):
    from OCP.GeomConvert import GeomConvert_BSplineCurveToBezierCurve
    if not _E*100 < r < 1.e8:
        return
    a,b = curve.FirstParameter(),curve.LastParameter()
    if b-a < 1.e-11:
        return
    spans = GeomConvert_BSplineCurveToBezierCurve(curve.BSpline(),a,b,1.e-12)
    if not spans.NbArcs():
        return
    def offset(p):
        if transform is not None:return transform(p.X(),p.Y())
        return complex(p.X()-center[0],p.Y()-center[1])
    point = offset(curve.Value(a))
    theta = low = high = _angle(point)
    for j in range(1,spans.NbArcs()+1):
        bez = spans.Arc(j)
        controls = [offset(bez.Pole(i)) for i in range(1,bez.NbPoles()+1)]
        if abs(point-controls[0]) > 1.e-8:
            return
        for p in _walk(controls,r):
            theta += remainder(_angle(p)-theta,tau)
            point = p
            low,high = min(low,theta),max(high,theta)
    if (abs(point-offset(curve.Value(b))) > 1.e-8 or not isfinite(high-low)
            or (high-low)*r < min_length):
        return
    return dict(center=center,radius=r,start_rad=low%tau,sweep_rad=min(tau,high-low),visible=vis)


def _spline(curve):
    from OCP.GeomAbs import GeomAbs_BSplineCurve
    if curve.GetType()!=GeomAbs_BSplineCurve:
        return
    p = curve.BSpline()
    if p.IsPeriodic() or p.IsRational() or not 2 <= p.Degree() <= 20:
        return
    return p


def _signature(p,frame=None):
    def key(v):
        return tuple(round(dot(v,q),7) for q in frame) if frame else tuple(round(i,7) for i in v)
    return (p.Degree(),tuple((round(p.Knot(i),12),p.Multiplicity(i)) for i in range(1,p.NbKnots()+1)),
            tuple(key(p.Pole(i).Coord()) for i in range(1,p.NbPoles()+1)))


def _sources(solid,right,up):
    from OCP.BRepAdaptor import BRepAdaptor_Surface,BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Cylinder
    from OCP.TopAbs import TopAbs_FACE,TopAbs_EDGE
    from OCP.TopoDS import TopoDS
    from section_planes import _objects
    owners = {}
    for raw in _objects(solid, TopAbs_FACE):
        face = TopoDS.Face(raw)
        surface = BRepAdaptor_Surface(face)
        if surface.GetType()!=GeomAbs_Cylinder:
            continue
        cylinder = surface.Cylinder()
        u = cylinder.Axis().Direction().Coord()
        if max(abs(dot(u,d)) for d in (right,up)) > 1.e-10:
            continue
        p = cylinder.Location().Coord()
        center = tuple(dot(p,d) for d in (right,up))
        for e in _objects(face, TopAbs_EDGE):
            c = BRepAdaptor_Curve(TopoDS.Edge(e))
            s = _spline(c)
            if s is not None:
                bounds = c.FirstParameter(), c.LastParameter()
                owners.setdefault(_signature(s),[]).append((bounds,center,cylinder.Radius()))
    return owners


def recover(solid, projected, name, visible, unknown, right, up, cache, *, paper=None):
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.HLRBRep import HLRBRep_TypeOfResultingEdge as K
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopoDS import TopoDS
    from section_planes import _objects
    if name.startswith('OutLine'):
        return []
    def trimmed(c):
        return round(c.FirstParameter(),11), round(c.LastParameter(),11)
    sheet = {}
    for curve in unknown:
        spline = _spline(curve)
        if spline is not None:
            tag = trimmed(curve),_signature(spline,((1,0,0),(0,1,0)))
            sheet.setdefault(tag,[]).append(curve)
    if not sheet:
        return []
    if 'owners' not in cache:
        cache['owners'] = _sources(solid,right,up)
    shape = projected.CompoundOfEdges(K.HLRBRep_Sharp,visible,True)
    if shape.IsNull():
        return []
    actual = {}
    for raw in _objects(shape, TopAbs_EDGE):
        c = BRepAdaptor_Curve(TopoDS.Edge(raw))
        s = _spline(c)
        if s is not None:
            tag = trimmed(c),_signature(s,(right,up))
            if tag in sheet:
                actual.setdefault(tag,[]).append(_signature(s))
    result = []
    for tag,rows in sheet.items():
        if len(rows)!=1 or len(actual.get(tag,[]))!=1:
            continue
        a,b = tag[0]
        source = cache['owners'].get(actual[tag][0],[])
        owning = [(p,r) for (start,end),p,r in source if start-1.e-10<=a<b<=end+1.e-10]
        try:
            arc=None
            if len(owning)==1:
                # HLR splits a real rim into alternating sub-micron intervals.
                # Retain supported fragments for coalescing on paper only.
                arc=_arc(rows[0],*owning[0],visible,min_length=1.e-10 if paper is not None else _E)
            elif paper is not None and not owning:
                from projection_saddles import crossing
                arc=crossing(rows[0],actual[tag][0],solid,right,up,cache,visible)
        except (ValueError,RuntimeError,OverflowError):
            continue
        if arc:
            if 'difference_mm2' in arc:paper.append(arc)
            else:result.append(arc)
    return result
