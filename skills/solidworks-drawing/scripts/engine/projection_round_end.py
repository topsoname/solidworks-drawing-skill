"""Recover a missing outer circle on a rounded end, without showing blend lines.

HLR can label the full apparent contour as a tangent join after rounding a
fillet definition. Only consider a complete visible analytic circle. Require
all four supports AND contain the full solid in its projected circular disk.
A square bounding box or a few radial samples alone cannot prove this.
"""
from math import dist, isfinite, tau
from projection_intervals import _trace_arc


def _rings(projected,eps):
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from OCP.BRepLib import BRepLib
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Circle
    obj=projected.Rg1LineVCompound()
    if obj.IsNull():return
    BRepLib.BuildCurves3d_s(obj)
    it=TopExp_Explorer(obj,TopAbs_EDGE)
    while it.More():
        c=BRepAdaptor_Curve(TopoDS.Edge(it.Current()))
        it.Next()
        if c.GetType()!=GeomAbs_Circle:continue
        circle=c.Circle()
        r=circle.Radius()
        sweep=c.LastParameter()-c.FirstParameter()
        if r>eps*100 and isfinite(r) and abs(sweep-tau)*r<eps*.01:
            yield r,tuple(circle.Location().Coord()[:2])


def _inside_disk(solid,view,center,r,eps):
    from OCP.gp import gp_Pnt,gp_Dir,gp_Ax2,gp_Ax3,gp_Trsf
    from OCP.TopAbs import TopAbs_SOLID,TopAbs_COMPOUND
    from OCP.TopExp import TopExp_Explorer
    from OCP.BRep import BRep_Tool
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepCheck import BRepCheck_Analyzer
    from axial_verify import _bbox
    if solid.ShapeType() not in (TopAbs_SOLID,TopAbs_COMPOUND):return False
    if not TopExp_Explorer(solid,TopAbs_SOLID).More():return False
    right,up,eye=view
    x,y=center
    origin=gp_Pnt(*(x*u+y*v for u,v in zip(right,up)))
    tr=gp_Trsf()
    tr.SetTransformation(gp_Ax3(origin,gp_Dir(*eye),gp_Dir(*right)))
    local=BRepBuilderAPI_Transform(solid,tr,False).Shape()
    a,b=_bbox(local)
    if any(abs(h-r)>eps for h in (-a[0],-a[1],b[0],b[1])) or b[2]-a[2]<eps:return False
    if not BRepCheck_Analyzer(local).IsValid():return False
    from OCP.TopAbs import TopAbs_FACE,TopAbs_EDGE,TopAbs_VERTEX
    from OCP.TopoDS import TopoDS
    for k,cast in [(TopAbs_FACE,TopoDS.Face),(TopAbs_EDGE,TopoDS.Edge),(TopAbs_VERTEX,TopoDS.Vertex)]:
        it=TopExp_Explorer(local,k)
        while it.More():
            if BRep_Tool.Tolerance_s(cast(it.Current()))>eps/2:return False
            it.Next()
    tool=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0,0,a[2]-1),gp_Dir(0,0,1)),
                                 r+eps/2,b[2]-a[2]+2).Shape()
    op=BRepAlgoAPI_Cut()
    op.SetNonDestructive(True)
    args,tools=type(op.Arguments())(),type(op.Arguments())()
    args.Append(local)
    tools.Append(tool)
    op.SetArguments(args)
    op.SetTools(tools)
    op.Build()
    return (op.IsDone() and not op.Shape().IsNull() and op.Shape().NbChildren()==0
            and op.Shape().ShapeType()==TopAbs_COMPOUND)


def recover(solid,projected,view,segments,eps=1.e-5):
    for r,center in sorted(set(_rings(projected,eps)),reverse=True):
        # Interior smooth circumferences cannot enclose the other geometry.
        if any(('a' in t and max(dist(center,t[p]) for p in ('a','b'))>r+eps) or
               ('radius' in t and t['sweep_rad']>=tau-1.e-12 and
                dist(center,t['center'])+t['radius']>r+eps) for t in segments):continue
        ring=dict(center=center,radius=r)
        if all(t['state']=='visible' for t in _trace_arc(ring,segments,eps)):continue
        if _inside_disk(solid,view,center,r,eps):
            return [dict(ring,start_rad=0.,sweep_rad=tau,visible=True)]
    return []
