"""Second visibility calculation for straight, plane-bounded study solids.

Clip real creases analytically against exact planar triangles. Coincident
front/back edges remain separate until visibility has been decided. No HLR
data are used for this calculation. Internal triangulation lines never count.
"""
from collections import defaultdict
from math import dist,hypot
from projection_frame import AXES,dot
from section_planes import _objects
from view_envelope import discrepancy,segments


def _normal(a,b,c):
    u=tuple(x-y for x,y in zip(b,a))
    v=tuple(x-y for x,y in zip(c,a))
    w=tuple(u[i-2]*v[i-1]-u[i-1]*v[i-2] for i in range(3))
    size=hypot(*w)
    if size<1.e-10:raise ValueError('三角片退化')
    return tuple(x/size for x in w)


def _flat(s):
    from OCP.BRep import BRep_Tool
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Check
    from OCP.BRepAdaptor import BRepAdaptor_Surface,BRepAdaptor_Curve
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS
    from OCP.TopAbs import TopAbs_FACE,TopAbs_EDGE
    from OCP.GeomAbs import GeomAbs_Plane,GeomAbs_Line
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    if not BRepAlgoAPI_Check(s).IsValid():raise ValueError('存在自交或不相容的边界')
    if any(BRepAdaptor_Curve(TopoDS.Edge(e)).GetType()!=GeomAbs_Line for e in _objects(s,TopAbs_EDGE)):
        raise ValueError('此处仅处理直边')
    props=GProp_GProps()
    BRepGProp.VolumeProperties_s(s,props)
    if props.Mass()<=1.e-10:raise ValueError('非正体积')
    mesh=BRepMesh_IncrementalMesh(s,.005)
    if not mesh.IsDone():raise ValueError('无法分解平面')
    patches=[]
    adj=defaultdict(list)
    for f in _objects(s,TopAbs_FACE):
        face=TopoDS.Face(f)
        if BRepAdaptor_Surface(face).GetType()!=GeomAbs_Plane:raise ValueError('存在曲面')
        loc=TopLoc_Location()
        tri=BRep_Tool.Triangulation_s(face,loc)
        if tri is None or tri.NbTriangles()==0:raise ValueError('缺少面')
        def xyz(j):
            return tuple(round(x,7) for x in tri.Node(j).Transformed(loc.Transformation()).Coord())
        for k in range(1,tri.NbTriangles()+1):
            t=tuple(xyz(i)for i in tri.Triangle(k).Get())
            n=_normal(*t)
            for a,b in zip(t,t[1:]+t[:1]):adj[tuple(sorted((a,b)))].append(n)
            patches.append(t)
    edges=[]
    for pair,ns in adj.items():
        if len(ns)!=2:raise ValueError('棱线两侧未闭合')
        if abs(dot(*ns))<1.-1.e-12:edges.append(pair)
    if not edges:raise ValueError('没有可验证的棱线')
    return patches,edges,props.Mass()


def _area(a,b,p):
    return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])


def _occluded(a,b,tri):
    """Interval inside the projected triangle AND behind its plane."""
    d=_area(*tri)
    if abs(d)<=1.e-9:return
    def constraints(p):
        bary=tuple(_area(tri[i-2],tri[i-1],p)/d for i in range(3))
        delta=sum(t[2]*x for t,x in zip(tri,bary))-p[2]
        return (*bary,delta-1.e-7)
    start,stop=0.,1.
    for x,y in zip(constraints(a),constraints(b)):
        if x< -1.e-10:
            if y< -1.e-10:return
            start=max(start,x/(x-y))
        elif y< -1.e-10:
            stop=min(stop,x/(x-y))
        if start>=stop:return
    return start,stop


def _picture(patches,edges,v):
    def xyz(q):
        return tuple(q[i-1] if i>0 else -q[-1-i] for i in AXES[v])
    triangles=[tuple(xyz(t)for t in tri)for tri in patches]
    lines=[]
    for left,right in edges:
        a,b=xyz(left),xyz(right)
        if dist(a[:2],b[:2])<=1.e-7:continue
        def at(s):return tuple(x+(y-x)*s for x,y in zip(a[:2],b[:2]))
        def span(lo,hi,vis):
            if hi-lo>1.e-10:lines.append(dict(a=at(lo),b=at(hi),visible=vis))
        stops=[t for tri in triangles if (t:=_occluded(a,b,tri))]
        prev=0.
        for low,high in sorted(stops):
            span(prev,low,True)
            span(max(low,prev),high,False)
            prev=max(prev,high)
        span(prev,1.,True)
    return segments(lines)


def independent(shape,rows,eps):
    patches,edges,volume=_flat(shape)
    for v,row in rows.items():
        picture=_picture(patches,edges,v)
        if discrepancy(row['lines'],picture,eps)['length']>0:
            raise ValueError('平面遮挡与题面不符 '+v)
    return dict(volume_mm3=volume,creases=len(edges),verified_views=list(rows),
                boundary=sorted(edges))
