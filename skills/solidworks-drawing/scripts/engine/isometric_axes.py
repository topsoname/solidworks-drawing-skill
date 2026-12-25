"""Locate additional visible rims of a bore interrupted by slots in an isometric study."""
from math import atan2, dist, hypot, tau
from step_preflight import _reversal


def _on_contour(project,curve,visible):
    """Match a projected, trimmed model arc, not a nearby chord or a tangent."""
    circle=curve.Circle()
    c=circle.Location().Coord()
    frame=circle.Position()
    origin=project(c)
    def axis(d):
        xy=project([u+circle.Radius()*v for u,v in zip(c,d.Coord())])
        return xy[0]-origin[0],xy[1]-origin[1]
    a,b=axis(frame.XDirection()),axis(frame.YDirection())
    det=a[0]*b[1]-a[1]*b[0]
    if abs(det)<1.e-10:return False
    first,last=curve.FirstParameter(),curve.LastParameter()
    def on_arc(p):
        x,y=p[0]-origin[0],p[1]-origin[1]
        u=(x*b[1]-y*b[0])/det
        v=(y*a[0]-x*a[1])/det
        t=(atan2(v,u)-first+1.e-6)%tau
        return abs(hypot(u,v)-1)<1.e-6 and t<=last-first+2.e-6
    for row in visible:
        if (len(row)>2 and all(on_arc(p) for p in row) and
                sum(dist(x,y) for x,y in zip(row,row[1:]))>.25):
            return True
    return False


def _bore_groups(solid,eye):
    from OCP.TopAbs import TopAbs_EDGE,TopAbs_FACE,TopAbs_REVERSED
    from OCP.TopoDS import TopoDS
    from OCP.BRepAdaptor import BRepAdaptor_Curve,BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Circle,GeomAbs_Cylinder,GeomAbs_Plane
    from section_planes import _objects
    planes=[[] for _ in range(3)]
    tubes=[]
    for raw in _objects(solid,TopAbs_FACE):
        f=TopoDS.Face(raw)
        s=BRepAdaptor_Surface(f,True)
        rev=_reversal(s,f.Orientation()==TopAbs_REVERSED)
        typ=s.GetType()
        if typ==GeomAbs_Plane:
            n=s.Plane().Axis().Direction().Coord()
            for k,component in enumerate(n):
                if eye[k]*component*(-1 if rev else 1)>1.-1.e-10:
                    planes[k].extend(_objects(f,TopAbs_EDGE))
        if typ==GeomAbs_Cylinder and rev:
            cyl=s.Cylinder()
            a=cyl.Axis().Direction().Coord()
            k=max(range(3),key=lambda j:abs(a[j]))
            if abs(a[k])<1.-1.e-10:continue
            rims=[]
            for edge in _objects(f,TopAbs_EDGE):
                curve=BRepAdaptor_Curve(TopoDS.Edge(edge))
                if curve.GetType()!=GeomAbs_Circle:continue
                circ=curve.Circle()
                if (abs(circ.Radius()-cyl.Radius())<1.e-5 and
                        abs(circ.Axis().Direction().Coord()[k])>1.-1.e-10):
                    rims.append((edge,circ.Location().Coord(),curve))
            if rims:tubes.append((k,cyl.Radius(),rims))
    return tubes,planes


def exposed(solid,requests,project,eye,visible,base_marks):
    """Copy the same diametral guides to another face of the *same* cylinder.

    An opposite face can be visible through a hole but does not own a second
    marker. Only a facing plane, common cylindrical wall and matching
    projected edge together identify a new opening in this view.
    """
    if not requests:return [],[]
    tubes,planes=_bore_groups(solid,eye)
    drawn=[(i,p) for i,p,_,_ in base_marks]
    extra=[]
    data=[]
    for k,center,radius in requests:
        rows=[rims for j,r,rims in tubes if j==k and abs(r-radius)<1.e-5 and
              any(dist(center,p)<1.e-5 for _,p,_ in rims)]
        if len(rows)!=1:raise ValueError('需能追溯到同一完整内圆柱面的入口圆边')
        source=[marks for i,p,r,marks in base_marks
                if i==k and dist(p,center)<1.e-5 and abs(r-radius)<1.e-5]
        if len(source)!=1:raise ValueError('指定一个明确的孔口中心')
        for edge,p,curve in rows[0]:
            if any(i==k and dist(q,p)<1.e-5 for i,q in drawn):continue
            if not any(edge.IsSame(e) for e in planes[k]):continue
            if not _on_contour(project,curve,visible):continue
            shift=[a-b for a,b in zip(project(p),project(center))]
            extra.extend([tuple(a+b for a,b in zip(pt,shift)) for pt in line] for line in source[0])
            drawn.append((k,p))
            data.append(dict(axis='XYZ'[k],center=list(p),radius=radius))
    return extra,data


def longitudinal(solid, project, visible, scale, drawn):
    """Recognise long axes of exposed circular or half-round cylinders.

    Do not turn a corner blend or an edge on an occluded inner cavity into
    a bore axis. Both stations must belong to a single cylindrical face.
    """
    from math import pi
    from OCP.TopAbs import TopAbs_FACE,TopAbs_EDGE
    from OCP.TopoDS import TopoDS
    from OCP.BRepAdaptor import BRepAdaptor_Surface,BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Cylinder,GeomAbs_Circle
    from section_planes import _objects

    def overlaps(a,b):
        length=dist(a,b)
        if length<1.e-6:return True
        ux,uy=((q-p)/length for p,q in zip(a,b))
        for left,right in drawn+axes:
            if max(abs((p[0]-a[0])*uy-(p[1]-a[1])*ux) for p in (left,right))>.01:continue
            lo,hi=sorted((p[0]-a[0])*ux+(p[1]-a[1])*uy for p in (left,right))
            if min(hi,length)-max(lo,0.)>.01:return True
        return False

    candidates=[]
    for raw in _objects(solid,TopAbs_FACE):
        face=TopoDS.Face(raw)
        surface=BRepAdaptor_Surface(face,True)
        if surface.GetType()!=GeomAbs_Cylinder:continue
        cylinder=surface.Cylinder()
        vec=cylinder.Axis().Direction().Coord()
        k=max(range(3),key=lambda j:abs(vec[j]))
        if abs(vec[k])<1.-1.e-12:continue
        radius=cylinder.Radius()
        stations={}
        for edge in _objects(face,TopAbs_EDGE):
            curve=BRepAdaptor_Curve(TopoDS.Edge(edge))
            if curve.GetType()!=GeomAbs_Circle:continue
            circ=curve.Circle()
            if (abs(circ.Radius()-radius)>1.e-5 or
                    abs(circ.Axis().Direction().Coord()[k])<1.-1.e-12):
                continue
            p=circ.Location().Coord()
            stations.setdefault(p,[]).append(curve)
        if len(stations)!=2:continue
        a,b=sorted(stations,key=lambda p:p[k])
        if b[k]-a[k]<1.e-5:continue
        if any(sum(c.LastParameter()-c.FirstParameter() for c in edges)<pi-1.e-5
               for edges in stations.values()):continue
        if not any(_on_contour(project,c,visible) for edges in stations.values() for c in edges):
            continue
        candidates.append((k,a,b,radius))

    axes=[]
    evidence=[]
    # Coaxial sleeves and steps can appear end-to-end. Merge only
    # connected, physically coincident intervals before adding overrun.
    groups=[]
    for k,a,b,r in sorted(candidates,key=lambda row:(row[0],row[1][row[0]],row)):
        group=next((g for g in groups if g[0]==k and a[k]<=g[2][k]+1.e-6 and
                    max(abs(g[1][j]-a[j]) for j in range(3) if j!=k)<1.e-6),None)
        if group is None:
            groups.append([k,a,b,{r}])
        else:
            group[3].add(r)
            if group[2][k]<b[k]:group[2]=b
    for k,a,b,radii in sorted(groups,key=lambda row:(-dist(row[1],row[2]),row[1])):
        left,right=list(a),list(b)
        left[k]-=2./scale
        right[k]+=2./scale
        line=[project(left),project(right)]
        if overlaps(*line):continue
        axes.append(line)
        rec=dict(axis='XYZ'[k],start=list(a),end=list(b))
        if len(radii)==1:rec['radius_mm']=next(iter(radii))
        else:rec['radii_mm']=sorted(radii)
        evidence.append(rec)
    return axes,evidence
