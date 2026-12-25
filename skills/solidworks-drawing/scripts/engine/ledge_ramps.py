"""Test whether offset ledges in two straight views admit a curved ramp.

A common cut at a known height meets the uncut ramp at a known depth.
Its two ends plus that intersection can determine a trial circle only
under the circular hypothesis. Check an alternative curvature as well.
No radius, aspect ratio or measurement here is a design instruction.
"""
import math
from orthogonal_cells import _stations
from projection_frame import AXES
from view_envelope import _single,check,segments


def _sets(rows,eps):
    grid,marks=_stations(rows,eps)
    if any(len(a)<3 for a in grid):return
    v,w=rows
    k=6-abs(AXES[v][2])-abs(AXES[w][2])
    if len(grid[k-1])>12:return
    for v,w in ((v,w),(w,v)):
        a,b=AXES[v][2],AXES[w][2]
        for direction in (a,-a):
            axes=(direction,b)
            strips=[]
            for i in range(len(grid[k-1])-1):
                offsets=[]
                for sight,d in zip((w,v),axes):
                    dim=abs(d)-1
                    u=sorted((x if d>0 else -x) for j,x in enumerate(grid[dim])
                             if marks.get((sight,dim,j,i))=='visible')
                    if len(u)!=3:break
                    offsets.append(u)
                if len(offsets)!=2:break
                (x0,x1,x2),(z0,z1,z2)=offsets
                strips.append(((x0,x2,z0,z1),(x1,z2)))
            else:
                if len(set(edge for edge,_ in strips))!=1:continue
                x0,x2,z0,z1=strips[0][0]
                hits=sorted({p for _,p in strips})
                if len(hits)<2:continue
                hits.append((x2,z1))
                if any(q[1]>=p[1] or q[0]<=p[0] for p,q in zip(hits,hits[1:])):continue
                yield dict(axes=axes,along=k,stations=grid[k-1],floor=(x0,z0),
                           contacts=hits,levels=[p[1] for _,p in strips])


def _curve(points,ratio,eps):
    """Circle in scaled coordinates. Require a single monotone quadrant."""
    a,z=points[0]
    b,y=points[len(points)//2]
    c,h=points[-1]
    x1,z1=(b-a)/ratio,y-z
    x2,z2=(c-a)/ratio,h-z
    s1,s2=x1*x1+z1*z1,x2*x2+z2*z2
    den=2*(x1*z2-x2*z1)
    if abs(den)<2*eps*math.sqrt(s2):return
    u,v=(s1*z2-s2*z1)/den,(x1*s2-x2*s1)/den
    r=math.hypot(u,v)
    cx,cz=u*ratio+a,v+z
    if not ((cx>=c-1.e-8 and cz>=z-1.e-8) or (cx<=a+1.e-8 and cz<=h+1.e-8)):return
    if r>100*math.sqrt(s2):return
    for x,t in points[1:-1]:
        q=r*r-(t-cz)**2
        if q<0:return
        depth=cx+math.copysign(math.sqrt(q)*ratio,a-cx)
        if abs(depth-x)>eps:return
    return dict(center=(cx,cz),radii=(r*ratio,r),aspect=ratio)


def _shape(info,curve,box):
    from OCP.gp import gp_Dir,gp_Pnt,gp_Vec,gp_Ax2,gp_Elips,gp_Circ
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeWire,BRepBuilderAPI_MakeEdge,BRepBuilderAPI_MakeFace
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from study_union import fused
    from OCP.GC import GC_MakeArcOfCircle,GC_MakeArcOfEllipse
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    a,b=info['axes']
    k=info['along']
    stations=info['stations']
    def piece(lo,hi,level):
        def xyz(x,z):
            directions=[0.]*3
            directions[k-1]=lo
            for value,axis in ((x,a),(z,b)):
                directions[abs(axis)-1]=value if axis>0 else -value
            return gp_Pnt(*directions)
        x0,z0=info['floor']
        z1=level
        x2,z2=info['contacts'][-1]
        cx,cz=curve['center']
        rx,rz=curve['radii']
        center=xyz(cx,cz)
        x1=cx+math.copysign(rx*math.sqrt(max(0.,1.-((level-cz)/rz)**2)),info['contacts'][0][0]-cx)
        u=gp_Vec(center,xyz(cx+1,cz))
        v=gp_Vec(center,xyz(cx,cz+1))
        axis=u.Crossed(v)
        if cx<x1:axis.Reverse()
        orient=gp_Ax2(center,gp_Dir(axis),gp_Dir(u if rx>=rz else v))
        start,end=xyz(x1,z1),xyz(x2,z2)
        if curve['aspect']==1:
            arc=GC_MakeArcOfCircle(gp_Circ(orient,rx),start,end,True)
        else:
            arc=GC_MakeArcOfEllipse(gp_Elips(orient,max(rx,rz),min(rx,rz)),start,end,True)
        if not arc.IsDone():raise ValueError('无法构造斜面交点处的弧线')
        wire=BRepBuilderAPI_MakeWire()
        wire.Add(BRepBuilderAPI_MakeEdge(arc.Value()).Edge())
        pts=[end,xyz(x2,z0),xyz(x0,z0),xyz(x0,z1),start]
        for p,q in zip(pts,pts[1:]):wire.Add(BRepBuilderAPI_MakeEdge(p,q).Edge())
        face=BRepBuilderAPI_MakeFace(wire.Wire()).Face()
        step=gp_Vec(*(hi-lo if i==k else 0. for i in (1,2,3)))
        return _single(BRepPrimAPI_MakePrism(face,step).Shape())
    body=None
    for lo,hi,level in zip(stations,stations[1:],info['levels']):
        item=piece(lo,hi,level)
        if body is None:body=item
        else:
            body=fused(body,item,disjoint=True)
    fix=ShapeUpgrade_UnifySameDomain(body,True,True,True)
    fix.Build()
    return _single(fix.Shape()),{1:'L',2:'F',3:'U'}[k]


def ink(body,view):
    """Merge coincident arcs and straight strokes with visible precedence."""
    from step_sight import _project
    from projection_choices import _groups,_intervals
    raw,other=_project(body,view,prepared=True)
    if other:raise ValueError('存在不支持的曲线')
    out=segments([p for p in raw if 'a'in p])
    groups=_groups({'part':([p for p in raw if 'center'in p],0)})
    for (kind,u,v,r,*rest),rows in sorted(groups.items()):
        for a,b,(state,) in _intervals(('part',),rows,True):
            if state=='absent' or b-a<1.e-8:continue
            mark=dict(visible=state=='visible',center=(u,v),
                      start_rad=a%math.tau,sweep_rad=min(math.tau,b-a))
            if kind=='arc':mark.update(radius=r)
            else:mark.update(semi_major=r,semi_minor=rest[0],rotation_rad=rest[1])
            out.append(mark)
    return out


def suggest(rows,box,eps):
    from step_sight import _encode_edges
    out=[]
    for info in _sets(rows,eps):
        for r in (1.,.6,1.6,.83,1.2):
            trial=_curve(info['contacts'],r,eps)
            if not trial:continue
            try:
                shape,view=_shape(info,trial,box)
                body=_encode_edges(shape)
                tests=check(body,rows,eps)
                if any(row['length'] for row in tests.values()):continue
                left=ink(body,view)
                if not any('center' in q for q in left):continue
            except (RuntimeError,ValueError):continue
            out.append(dict(shape=shape,body=body,checks=tests,discrepancy_mm=0.,
                            profile_view=view,curved_ramp=dict(info,**trial)))
            if len(out)>=3:return out
    return out
