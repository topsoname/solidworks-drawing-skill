"""Infer principal-view centre traces from 3D geometry, in model mm.

Only rotational faces and proved reflection planes are sources. A line in
another view is not proof of a plane. This is a 2D exercise / STEP planning
tool. Do not turn traces into loose sketch entities on a native drawing.
"""
from collections import Counter, defaultdict
from math import dist, pi
from projection_intervals import number, xy
from projection_frame import AXES

EPS=1.e-5


def _extent(body):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    b=Bnd_Box()
    BRepBndLib.AddOptimal_s(body,b,False,False)
    return (*b.CornerMin().Coord(),*b.CornerMax().Coord())


def _iter(body,kind):
    from OCP.TopExp import TopExp_Explorer
    seq=TopExp_Explorer(body,kind)
    while seq.More():
        yield seq.Current()
        seq.Next()


def _planar_boundary(face):
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Line
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopoDS import TopoDS
    edges=[]
    for raw in _iter(face,TopAbs_EDGE):
        c=BRepAdaptor_Curve(TopoDS.Edge(raw))
        if c.GetType()!=GeomAbs_Line:return
        edges.append((c.Value(c.FirstParameter()).Coord(),c.Value(c.LastParameter()).Coord()))
    return edges or None


def _mirror_planes(faces,box):
    # Complete polygonal boundaries, not moments or equal silhouettes.
    def signature(dim):
        def point(p):
            return tuple(round(box[i]+box[i+3]-x if i==dim else x,6) for i,x in enumerate(p))
        return Counter(tuple(sorted(tuple(sorted((point(a),point(b)))) for a,b in edges))
                       for edges in faces)
    if not faces:return []
    original=signature(None)
    return [i for i in range(3) if signature(i)==original]


def _round_reflections(faces,box):
    """Certify opposed reliefs by all trimmed face boundaries.

    A circle centre, equal projected radii or equal outer bounds alone
    cannot establish a mirror plane. This branch is deliberately limited
    to planes and straight cylinders trimmed by lines and circular arcs.
    The arc midpoint distinguishes the two sweeps between the same ends.
    """
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Line,GeomAbs_Circle
    from OCP.TopAbs import TopAbs_EDGE,TopAbs_WIRE
    from OCP.TopoDS import TopoDS
    coded=[]
    possible=set()
    for face,surface in faces:
        wires=[]
        for wire in _iter(face,TopAbs_WIRE):
            edges=[]
            for raw in _iter(wire,TopAbs_EDGE):
                edge=TopoDS.Edge(raw)
                if BRep_Tool.IsClosed_s(edge,face):continue
                c=BRepAdaptor_Curve(edge)
                kind=c.GetType()
                if kind not in (GeomAbs_Line,GeomAbs_Circle):return []
                a,b=c.FirstParameter(),c.LastParameter()
                p,q=(c.Value(t).Coord() for t in (a,b))
                if dist(p,q)<1.e-8:
                    if kind!=GeomAbs_Circle or abs(b-a-2*pi)>1.e-7:return []
                    circle=c.Circle()
                    center=circle.Location().Coord()
                    vec=circle.Axis().Direction().Coord()
                    def tip(sign):
                        return tuple(v+sign*circle.Radius()*d for v,d in zip(center,vec))
                    # Four points encode a circle, independent of its seam.
                    edges.append((tip(-1),center,center,tip(1)))
                    continue
                if kind==GeomAbs_Circle:
                    edges.append((p,c.Value((a+b)*.5).Coord(),q))
                else:edges.append((p,q))
            if not edges:return []
            wires.append(edges)
        if not wires:return []
        if surface is not None:
            axis=surface.Cylinder().Axis().Direction().Coord()
            possible.update(i for i,x in enumerate(axis) if abs(x)<1.e-8 or
                            surface.LastUParameter()-surface.FirstUParameter()<=pi+1.e-7)
            # A projected outline cannot tell the minor cylindrical patch
            # from its complement across the same generator lines.
            sweep=round(surface.LastUParameter()-surface.FirstUParameter(),8)
            marker=surface.Value(.5*(surface.FirstUParameter()+surface.LastUParameter()),
                                 .5*(surface.FirstVParameter()+surface.LastVParameter())).Coord()
            if abs(sweep-2*pi)<1.e-7:
                cylinder=surface.Cylinder()
                mid=.5*(surface.FirstVParameter()+surface.LastVParameter())
                marker=tuple(t+mid*u for t,u in zip(cylinder.Location().Coord(),axis))
        else:sweep,marker=0.,None
        coded.append((wires,sweep,marker))
    def signature(dim):
        def point(p):
            return tuple(round(box[i]+box[i+3]-x if i==dim else x,6) for i,x in enumerate(p))
        def shape(edge):
            pts=tuple(map(point,edge))
            return min(pts,pts[::-1])
        def face(wires,sweep,marker):
            rows=tuple(sorted(tuple(sorted(map(shape,w))) for w in wires))
            return rows,sweep,point(marker) if marker else None
        return Counter(face(*f) for f in coded)
    original=signature(None)
    return [d for d in sorted(possible) if signature(d)==original]


def inventory(body):
    """Read each face just once for all six views. No new triangulation."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane, GeomAbs_Cylinder, GeomAbs_Sphere, GeomAbs_Cone
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopoDS import TopoDS
    bounds=_extent(body)
    poly=[]
    analytic=[]
    partial=False
    features=[]
    inclined=[]
    for raw in _iter(body,TopAbs_FACE):
        face=TopoDS.Face(raw)
        s=BRepAdaptor_Surface(face,True)
        kind=s.GetType()
        if analytic is not None:
            if kind not in (GeomAbs_Plane,GeomAbs_Cylinder) or len(analytic)>=128:
                analytic=None
            else:
                curved=kind==GeomAbs_Cylinder
                if curved and s.LastUParameter()-s.FirstUParameter()<=pi+1.e-7:partial=True
                analytic.append((face,s if curved else None))
        if poly is not None:
            edges=_planar_boundary(face) if kind==GeomAbs_Plane else None
            if not edges:poly=None
            else:poly.append(edges)
        if kind==GeomAbs_Sphere:
            q=s.Sphere()
            features.append(dict(kind='sphere',box=_extent(face),center=q.Location().Coord(),
                                 radius=q.Radius()))
        elif kind in (GeomAbs_Cylinder,GeomAbs_Cone):
            # A quarter-round is not a hole. A channel can be a half cylinder.
            if s.LastUParameter()-s.FirstUParameter()<pi-1.e-7:continue
            cylinder=kind==GeomAbs_Cylinder
            q=s.Cylinder() if cylinder else s.Cone()
            direction=q.Axis().Direction().Coord()
            i=max(range(3),key=lambda j:abs(direction[j]))
            if any(abs(x)>1.e-8 for j,x in enumerate(direction) if j!=i):
                if cylinder:
                    from inclined_centers import wall
                    info=wall(face,q)
                    if info:inclined.append(info)
                continue
            features.append(dict(kind='cylinder' if cylinder else 'cone',box=_extent(face),
                       axis=i,center=q.Location().Coord(),radius=q.Radius() if cylinder else None))
    rounded=_round_reflections(analytic,bounds) if analytic and partial else []
    return dict(box=bounds,features=features,inclined=inclined,planes=_mirror_planes(poly,bounds),
                round_planes=rounded,polyhedral=bool(poly))


def _key(d,y):
    return d,round(y,6)


def _span(box,a):
    k=abs(a)-1
    return (box[k],box[k+3]) if a>0 else (-box[k+3],-box[k])


def _project(c,a):
    return c[abs(a)-1]*(1 if a>0 else -1)


def _potential(inv,axes,shapes,opts):
    def trace(d,off,extent,kind):
        if extent[1]-extent[0]>EPS:
            yield _key(d,off),(*extent,kind)
    def exposed(center,r):
        return any(e.get('visible') and 'radius' in e and dist(center,e['center'])<EPS
                   and (r is None or abs(e['radius']-r)<EPS) for e in shapes)

    if opts.get('symmetry',True):
        for d in range(2):
            n=axes[1-d]
            if abs(n)-1 in inv['planes'] or abs(n)-1 in inv.get('round_planes',()):
                yield from trace(d,sum(_span(inv['box'],n))/2,_span(inv['box'],axes[d]),'plane')
    for row in inv['features']:
        kind=row['kind']
        if not opts.get(kind,True):continue
        c=[_project(row['center'],i) for i in axes[:2]]
        box=row['box']
        if kind=='sphere' or row['axis']==abs(axes[2])-1:
            if not exposed(c,row['radius']):continue
            for d in (0,1):
                a,b=_span(box,axes[d])
                # Ignore exposed slivers remote from the actual centre. For
                # a hemisphere joined to a shaft the centre is at the end.
                if a<=c[d]+EPS and b>=c[d]-EPS:
                    yield from trace(d,c[1-d],(a,b),kind)
        else:
            d=int(row['axis']==abs(axes[1])-1)
            a,b=_span(box,axes[d])
            if not opts.get('hidden',True):
                # No blind guesses from fully hidden faces in an exterior
                # view. Require two visible generators with common support.
                if kind!='cylinder':continue
                walls=[]
                for sign in (-1,1):
                    y=c[1-d]+sign*row['radius']
                    walls.append(_intervals(shapes,d,y,False))
                if not any(min(p[1],q[1],b)>max(p[0],q[0],a)+EPS for p in walls[0] for q in walls[1]):continue
            yield from trace(d,c[1-d],(a,b),kind)


def _intervals(shapes,d,y,hidden):
    vals=[]
    for e in shapes:
        if 'a' not in e or (not hidden and not e['visible']):continue
        if max(abs(e[p][1-d]-y) for p in ('a','b'))>EPS:continue
        vals.append(sorted([e['a'][d],e['b'][d]]))
    return vals


def _merge(seq):
    out=[]
    for a,b in sorted(seq):
        if b-a<=EPS:continue
        if out and a<=out[-1][1]+EPS:
            out[-1][1]=max(out[-1][1],b)
        else:out.append([a,b])
    return out


def _subtract(seq,cut):
    pieces=_merge(seq)
    for lo,hi in _merge(cut):
        pieces=[q for a,b in pieces for q in ((a,min(b,lo)),(max(a,hi),b)) if q[1]-q[0]>EPS]
    return pieces


def _ends(key,runs):
    if key[0]==2:
        from inclined_centers import tilted_ends
        return tilted_ends(key,runs)
    d,y=key
    def p(x):return [y,x] if d else [x,y]
    return [[p(a),p(b)] for a,b in runs]


def _known(rows,inclined=False):
    if not isinstance(rows,list):raise ValueError('已画轴线须为二维端点对列表')
    values=defaultdict(list)
    for row in rows:
        if not isinstance(row,(tuple,list)) or len(row)!=2:raise ValueError('缺少轴线端点对')
        a,b=map(xy,row)
        if inclined:
            from inclined_centers import carrier
            key,span=carrier(a,b)
            values[key].append(span)
            continue
        d=int(abs(a[0]-b[0])<=EPS)
        if abs(a[1-d]-b[1-d])>EPS or abs(a[d]-b[d])<=EPS:
            raise ValueError('本项只比较基本视图中水平、竖直的中心线')
        values[_key(d,(a[1-d]+b[1-d])/2)].append(sorted((a[d],b[d])))
    return values


def plan(inv,view,shapes,opts,*,other=0):
    """Return ink after precedence, and differences vs full centre extents.

    Known lines belong only to the requested feature classes. Never erase
    an unmatched axis: it may belong to a fixture, bolt circle or local cut.
    """
    flags={'hidden','cone','cylinder','sphere','symmetry','inclined'}
    if (view not in AXES or not isinstance(opts,dict) or set(opts)-flags-{'scale','known'}
            or any(type(opts[x])!=bool for x in flags & set(opts))):
        raise ValueError('中心线规划须给基本视图与明确的显示选项')
    scale=number(opts.get('scale',1.))
    if scale<=0:raise ValueError('中心线图纸比例须为正')
    intentions=defaultdict(list)
    for k,t in _potential(inv,AXES[view],shapes,opts):
        intentions[k].append(t)
    inclined=opts.get('inclined',False)
    if inclined and opts.get('cylinder',True):
        from inclined_centers import projected
        for item in inv.get('inclined',[]):
            for k,t in projected(item,view,shapes,opts.get('hidden',True)):
                intentions[k].append(t)
    known=_known(opts.get('known',[]),inclined)
    traces=[]
    add=[]
    review=[]
    for key in sorted(set(intentions)|set(known)):
        sources=intentions[key]
        if key[0]==2:
            from inclined_centers import blocked as along
            blocked=list(along(key,shapes,opts.get('hidden',True)))
        else:
            blocked=_intervals(shapes,*key,opts.get('hidden',True))
        def clear(margin):
            # Do not leave an isolated extension beyond a fully masked end.
            pieces=_subtract([(a-margin/scale,b+margin/scale) for a,b,k in sources],blocked)
            return [[a,b] for a,b in pieces
                    if any(min(b,q)-max(a,p)>EPS for p,q,_ in sources)]
        visible=clear(3.)
        if visible:
            traces.append(dict(sources=sorted(set(k for _,_,k in sources)),strokes=_ends(key,visible)))
        if 'known' not in opts:continue
        actual=_subtract(known[key],blocked)
        if _subtract(clear(2.),actual):add.extend(_ends(key,_subtract(visible,actual)))
        review.extend(_ends(key,_subtract(actual,clear(5.))))
    status='review' if other or add or review else 'agrees' if 'known' in opts else 'planned'
    return dict(kind='center_traces',status=status,traces=traces,add=add,recheck=review,
                unsupported_curves=other,polygon_reflections=inv['planes'],
                round_reflections=inv.get('round_planes',[]))
