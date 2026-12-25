"""Remove verified longitudinal web sections from lining, never from visibility.

A named web is seeded by an interior point in the cut and its confirmed
thickness axis. Do not infer a feature's function from its aspect ratio.
The two sides must be equal parallel patches with solid material between.
"""
from math import isfinite
from projection_intervals import xy
from section_planes import AXES,Unclear,_objects,_basis,_region

_E=1.e-6


def _property(shape,volume=False):
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    props=GProp_GProps()
    calc=BRepGProp.VolumeProperties_s if volume else BRepGProp.SurfaceProperties_s
    calc(shape,props)
    v=props.Mass()
    if not isfinite(v) or v<0:raise Unclear('局部剖切面积或体积异常')
    return v


def _op(a,b,*,cut=False):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common,BRepAlgoAPI_Cut
    from OCP.BRepCheck import BRepCheck_Analyzer
    op=BRepAlgoAPI_Cut() if cut else BRepAlgoAPI_Common()
    args,tools=type(op.Arguments())(),type(op.Arguments())()
    args.Append(a);tools.Append(b)
    op.SetArguments(args);op.SetTools(tools)
    op.SetNonDestructive(True)
    op.Build()
    if not op.IsDone() or op.Shape().IsNull() or not BRepCheck_Analyzer(op.Shape()).IsValid():
        raise Unclear('未能可靠提取局部剖切区域')
    return op.Shape()


def _faces(shape):
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopoDS import TopoDS
    return [TopoDS.Face(f) for f in _objects(shape,TopAbs_FACE)]


def _uv_point(view,position):
    u,v=map(_basis,AXES[view][:2])
    x,y=xy(position)
    return [a*x+b*y for a,b in zip(u,v)]


def _inside(face,p):
    from OCP.TopAbs import TopAbs_IN
    from OCP.BRepClass import BRepClass_FaceClassifier
    from OCP.gp import gp_Pnt
    return BRepClass_FaceClassifier(face,gp_Pnt(*p),_E).State()==TopAbs_IN


def _skin(solid,k,at,p):
    from OCP.gp import gp_Trsf,gp_Vec
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.TopAbs import TopAbs_REVERSED
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from step_preflight import _reversal
    candidates=[]
    def shift(t):return gp_Vec(*(t if j==k else 0. for j in range(3)))
    for face in _faces(solid):
        surf=BRepAdaptor_Surface(face)
        if surf.GetType()!=GeomAbs_Plane:continue
        plane=surf.Plane()
        n=plane.Axis().Direction().Coord()
        if max(abs(d) for i,d in enumerate(n) if i!=k)>1.e-10:continue
        pos=plane.Location().Coord()[k]
        probe=p.copy()
        probe[k]=pos
        if not _inside(face,probe):continue
        sign=n[k]*(-1 if _reversal(surf,face.Orientation()==TopAbs_REVERSED) else 1)
        candidates.append((pos,sign,face))
    low=max((t for t in candidates if t[0]<at-_E),key=lambda t:t[0],default=None)
    high=min((t for t in candidates if t[0]>at+_E),key=lambda t:t[0],default=None)
    if not low or not high or low[1]>0 or high[1]<0:
        raise Unclear('肋厚方向和两侧平面不匹配')
    def moved(row):
        tr=gp_Trsf()
        tr.SetTranslation(shift(at-row[0]))
        return BRepBuilderAPI_Transform(row[2],tr,True).Shape()
    a,b=moved(low),moved(high)
    area=_property(a)
    eps=max(1.e-6,area*1.e-8)
    if area<=eps or abs(_property(b)-area)>eps or abs(_property(_op(a,b))-area)>eps:
        raise Unclear('两侧肋板轮廓不一致，检查拔模、圆角及开口')
    width=high[0]-low[0]
    prism=BRepPrimAPI_MakePrism(low[2],shift(width)).Shape()
    vol=area*width
    if abs(_property(_op(prism,solid),True)-vol)>vol*1.e-8:
        raise Unclear('肋板投影之间有缺口或孔，核对实际厚度')
    return a,(low[0],high[0]),(low[2],high[2])


def _landings(links,flanks,k,at):
    """Follow a longitudinal rib into the actual cross-section of a round boss.

    The two side faces stop on secants of the boss. Projecting these
    secants without correction would remove part of the hub from lining.
    A matched pair must adjoin one convex cylinder, not a nearby bore.
    """
    from math import dist,sqrt
    from OCP.TopAbs import TopAbs_EDGE,TopAbs_REVERSED
    from OCP.TopoDS import TopoDS
    from OCP.GeomAbs import GeomAbs_Cylinder,GeomAbs_Line
    from OCP.BRepAdaptor import BRepAdaptor_Surface,BRepAdaptor_Curve
    from step_preflight import _reversal
    def joints(flank):
        for e in _objects(flank,TopAbs_EDGE):
            curve=BRepAdaptor_Curve(TopoDS.Edge(e))
            if curve.GetType()!=GeomAbs_Line:continue
            adj=[TopoDS.Face(f) for f in links.FindFromKey(e) if not f.IsSame(flank)]
            if len(adj)!=1:continue
            f=adj[0]
            surf=BRepAdaptor_Surface(f)
            if surf.GetType()!=GeomAbs_Cylinder or _reversal(surf,f.Orientation()==TopAbs_REVERSED):
                continue
            c=surf.Cylinder()
            axis=c.Axis().Direction().Coord()
            if abs(axis[k])>1.e-9:continue
            ends=[list(curve.Value(t).Coord()) for t in (curve.FirstParameter(),curve.LastParameter())]
            for p in ends:p[k]=at
            yield f,c,ends
    peers=list(joints(flanks[1]))
    for f,c,ends in joints(flanks[0]):
        matches=[p for g,_,p in peers if f.IsSame(g) and
                 min(sum(dist(u,v) for u,v in zip(ends,o)) for o in (p,p[::-1]))<_E]
        if len(matches)!=1:continue
        u=c.Axis().Direction().Coord()
        center=c.Location().Coord()
        r=c.Radius()
        reach=sqrt(max(0.,r*r-(at-center[k])**2))
        def land(p):
            t=sum((x-z)*w for x,z,w in zip(p,center,u))
            ax=[z+t*w for z,w in zip(center,u)]
            ax[k]=at
            h=dist(ax,p)
            if h<_E or reach<=h+_E:raise Unclear('肋板到轴座的交界未唯一确定')
            return [z+(x-z)*reach/h for z,x in zip(ax,p)]
        a,b=ends
        v,w=land(a),land(b)
        delta=dist(a,v)
        if abs(delta-dist(b,w))>_E or abs(dist(a,b)-dist(v,w))>_E:
            raise Unclear('两条母线与轴座方向不一致')
        yield a,b,v,w,delta


def _retain_boss(mask,joint):
    from math import dist
    from OCP.gp import gp_Pnt
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon,BRepBuilderAPI_MakeFace
    a,b,v,w,depth=joint
    p=BRepBuilderAPI_MakePolygon()
    for xyz in (a,b,w,v):p.Add(gp_Pnt(*xyz))
    p.Close()
    strip=BRepBuilderAPI_MakeFace(p.Wire()).Face()
    area=depth*dist(a,b)
    part=_op(mask,strip)
    if abs(_property(part)-area)>max(_E,area*1.e-8):
        raise Unclear('圆柱支座与纵肋的交界有缺口')
    return _op(mask,strip,cut=True)


def _allowance(a,b,joints):
    from math import dist
    def on(p,v,w):
        u=[b-a for a,b in zip(v,w)]
        span=dist(v,w)
        if span<_E:return False
        t=sum((b-a)*d for a,b,d in zip(v,p,u))/(span*span)
        return (-_E<=t*span<=span+_E and
                dist(p,[x+t*y for x,y in zip(v,u)])<_E)
    for _,_,v,w,depth in joints:
        if on(a,v,w) and on(b,v,w):return depth
    return 0.


def _support(solid,rest,view,at,stations,line,joints):
    # A mirrored pair of *base* faces can also enclose a solid prism.
    # Check material on the parent side past each flank of the web.
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.TopAbs import TopAbs_IN
    from OCP.gp import gp_Pnt
    from math import hypot
    k=abs(AXES[view][2])-1
    a,b=line['a'],line['b']
    dx,dy=b[0]-a[0],b[1]-a[1]
    d=min(.001,(stations[1]-stations[0])/100,hypot(dx,dy)/100)
    if d<=10*_E:return False
    step=d/hypot(dx,dy)
    ends=[_uv_point(view,q) for q in (a,b)]
    for q in ends:q[k]=at
    setback=_allowance(*ends,joints)
    classifier=BRepClass3d_SolidClassifier(solid)
    faces=_faces(rest)
    for t in (.2,.5,.8):
        probes=[]
        for s in (-step,step):
            p=_uv_point(view,[a[0]+dx*t-dy*s,a[1]+dy*t+dx*s])
            p[k]=at
            if any(_inside(f,p) for f in faces):probes.append((s,p))
        if len(probes)!=1:return False
        s,p=probes[0]
        if setback:
            # Cross the measured chord before probing the material on both
            # sides. A probe just inside the silhouette would be in air.
            shift=s*setback/d
            p=_uv_point(view,[a[0]+dx*t-dy*(2*s+shift),a[1]+dy*t+dx*(2*s+shift)])
            p[k]=at
            if not any(_inside(f,p) for f in faces):return False
        for z in (stations[0]-d,stations[1]+d):
            p[k]=z
            classifier.Perform(gp_Pnt(*p),_E)
            if classifier.State()!=TopAbs_IN:return False
    return True


def resolve(solid,section,view,spec,result):
    from section_linework import _rims,_minus
    k=abs(AXES[view][2])-1
    ribs=spec['ribs']
    if not isinstance(ribs,list) or not ribs:raise ValueError('指定已确认的纵剖肋板')
    from OCP.TopAbs import TopAbs_EDGE,TopAbs_FACE
    from OCP.TopExp import TopExp
    from OCP.OCP.collections import (
        IndexedDataMap_TopoDS_Shape_List_TopoDS_Shape_TopTools_ShapeMapHasher as EdgeUses)
    links=EdgeUses()
    TopExp.MapShapesAndAncestors_s(solid,TopAbs_EDGE,TopAbs_FACE,links)
    report=[]
    roots=[]
    remaining=section
    for req in ribs:
        if (not isinstance(req,dict) or set(req)!={'id','axis','xy'}
                or not isinstance(req['id'],str) or not req['id'].strip()
                or req['axis'] not in ('X','Y','Z') or any(q['id']==req['id'] for q in report)):
            raise ValueError('每条纵向肋给出唯一编号、厚度方向与截面内部点')
        if 'XYZ'[k]!=req['axis']:raise Unclear('非纵向剖切，横剖肋板应保留剖面线')
        p=_uv_point(view,req['xy'])
        p[k]=spec['at']
        if not any(_inside(f,p) for f in _faces(remaining)):
            raise Unclear('指定点不在本次剖开的材料内部，检查重叠、孔槽和剖切范围')
        mask,stations,flanks=_skin(solid,k,spec['at'],p)
        joints=list(_landings(links,flanks,k,spec['at']))
        for joint in joints:mask=_retain_boss(mask,joint)
        if not any(_inside(f,p) for f in _faces(mask)):
            raise Unclear('剖面指定点落在圆柱支座，不能作为纵肋内部点')
        patch=_op(remaining,mask)
        area=_property(patch)
        if area<_E:raise Unclear('未截到肋板')
        rest=_op(remaining,mask,cut=True)
        if abs(_property(remaining)-area-_property(rest))>max(_E,area*1.e-8):
            raise Unclear('纵剖肋板与相邻实料面积不符')
        def outline(body):
            return list(_rims([_region(f,view) for f in _faces(body)]))
        borders=_minus(outline(rest),outline(remaining),_E)
        if not borders or any('radius' in line for line in borders):
            raise Unclear('待确认肋根边界，当前仅支持直线接合面')
        if not all(_support(solid,rest,view,spec['at'],stations,e,joints) for e in borders):
            raise Unclear('肋根两侧未确认到更宽的支承实料，检查是否误选底板')
        roots.extend(dict(a=e['a'],b=e['b']) for e in borders)
        report.append(dict(id=req['id'],area_mm2=area,stations_mm=list(stations),
                           thickness_mm=stations[1]-stations[0]))
        if joints:
            report[-1]['boss_offsets_mm']=[q[-1] for q in joints]
        remaining=rest
    result.update(lining='longitudinal_ribs',material_area_mm2=result['area_mm2'],
                  ribs=report,rib_interfaces=roots)
    return _faces(remaining)
