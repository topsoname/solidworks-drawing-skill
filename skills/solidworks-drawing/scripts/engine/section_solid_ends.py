"""Local lining where a solid projecting pin or rod is integral to a cut body.

Select a journal by purpose and an interior witness. Follow the actual external
surface up to a flat free end. A shoulder, thread relief, cavity or cross-drill
must never be concealed by extending the conventional break over it.
"""
from projection_intervals import xy
from section_planes import AXES, Unclear, _bounds, _interval, _objects, _uv
from section_ribs import _faces, _op, _property, _inside, _uv_point

_T=2.e-6


def _lands(solid,view,at,axis,seed):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane
    from OCP.TopAbs import TopAbs_REVERSED, TopAbs_WIRE
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.TopAbs import TopAbs_IN, TopAbs_OUT
    from OCP.gp import gp_Pnt
    dim='XYZ'.index(axis)
    axes=AXES[view]
    k=abs(axes[2])-1
    if dim==k:raise Unclear('横剖轴端须保留剖面线')
    i=int(abs(axes[1])==dim+1)
    u,v=axes[i],axes[1-i]
    candidates={}
    caps=[]
    for f in _faces(solid):
        s=BRepAdaptor_Surface(f)
        if s.GetType()==GeomAbs_Plane:
            if abs(s.Plane().Axis().Direction().Coord()[dim])>1.-1.e-12:
                caps.append(f)
            continue
        if s.GetType()!=GeomAbs_Cylinder:continue
        cyl=s.Cylinder()
        if (f.Orientation()==TopAbs_REVERSED)==cyl.Position().Direct():continue
        origin=cyl.Location().Coord()
        if abs(origin[k]-at)>_T or abs(cyl.Axis().Direction().Coord()[dim])<1.-1.e-12:
            continue
        r=cyl.Radius()
        c=_uv(origin,view)[1-i]
        l,h=_interval(_bounds(f),u)
        if l+_T<seed[i]<h-_T and abs(seed[1-i]-c)<r-_T:
            candidates.setdefault(tuple(round(a,7) for a in (l,h,c,r)),(l,h,c,r))
    if len(candidates)!=1:raise Unclear('轴端外圆不唯一或剖切面未通过轴线')
    l,h,c,r=next(iter(candidates.values()))
    def uv(x,y):return [x,y] if not i else [y,x]
    def point(x,y):
        p=_uv_point(view,uv(x,y));p[k]=at
        return p
    ends=[]
    judge=BRepClass3d_SolidClassifier(solid)
    for sign,tip,root in ((-1,l,h),(1,h,l)):
        gap=min(h-l,r)*.01
        if gap<50*_T:raise Unclear('端部过小，核对模型单位')
        judge.Perform(gp_Pnt(*point(tip+sign*gap,c)),_T)
        if judge.State()!=TopAbs_OUT:continue
        judge.Perform(gp_Pnt(*point(root-sign*gap,c)),_T)
        if judge.State()!=TopAbs_IN:continue
        for face in caps:
            a,b=_interval(_bounds(face),u)
            if max(abs(a-tip),abs(b-tip))>_T or not _inside(face,point(tip,c)):continue
            t,w=_interval(_bounds(face),v)
            p,q=_interval(_bounds(face),k+1)
            if (max(abs(t-c+r),abs(w-c-r),abs(p+q-2*at))>_T or
                    q-p>2*r+_T or len(list(_objects(face,TopAbs_WIRE)))!=1):continue
            ends.append((sign,tip,root,face))
    if len(ends)!=1:raise Unclear('未确认一体轴端的实心端面与根部')
    sign,tip,root,face=ends[0]
    return uv,point,c,r,sign,tip,root,face


def _verify(solid,regions,data):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism,BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Vec,gp_Dir,gp_Ax2,gp_Pnt
    from section_linework import _rims,_minus
    uv,point,c,r,sign,tip,root,cap=data
    # A probe in the axial plane misses an off-plane drilling. Compare the
    # entire end extrusion with the actual stock over the selected length.
    a,b=gp_Pnt(*point(tip,c)),gp_Pnt(*point(root,c))
    d=gp_Vec(a,b)
    swept=BRepPrimAPI_MakePrism(cap,d).Shape()
    barrel=BRepPrimAPI_MakeCylinder(gp_Ax2(a,gp_Dir(d)),r,d.Magnitude()).Shape()
    v=_property(swept,True)
    delta=max(_T,v*1.e-8)
    if v<=delta or not all(abs(_property(_op(swept,m),True)-v)<delta for m in (solid,barrel)):
        raise Unclear('轴端非等截面实心段，核对偏孔、槽及退刀结构')
    seams=[dict(a=uv(tip,t),b=uv(root,t),visible=True) for t in (c-r,c+r)]
    seams.append(dict(a=uv(tip,c-r),b=uv(tip,c+r),visible=True))
    if _minus(seams,list(_rims(regions)),_T):
        raise Unclear('轴端母线或端面与局部材料不符')


def _mask(data):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge,BRepBuilderAPI_MakeWire,BRepBuilderAPI_MakeFace
    from OCP.GC import GC_MakeArcOfCircle
    from OCP.gp import gp_Pnt
    uv,point,c,r,sign,tip,root,_=data
    gap=min(abs(tip-root)*.26,r*.36)
    pos=root+sign*gap
    h=.38*gap
    A=(pos,c-r)
    B=(pos,c+r)
    M=(pos,c)
    curves=[[A,(pos-h,c-r*.5),M],[M,(pos+h,c+r*.5),B]]
    end=tip+sign*gap
    chain=curves+[[B,(end,c+r)],[(end,c+r),(end,c-r)],[(end,c-r),A]]
    wire=BRepBuilderAPI_MakeWire()
    for seg in chain:
        pts=[gp_Pnt(*point(*q)) for q in seg]
        if len(pts)==3:pts=[GC_MakeArcOfCircle(*pts).Value()]
        wire.Add(BRepBuilderAPI_MakeEdge(*pts).Edge())
    face=BRepBuilderAPI_MakeFace(wire.Wire(),True)
    if not face.IsDone():raise Unclear('轴端分界线不闭合')
    return face.Face(),dict(free_end=uv(tip,c),root=uv(root,c),radius_mm=r,
                            limits=[[uv(*q) for q in arc] for arc in curves],
                            clear_area_mm2=abs(pos-tip)*2*r)


def resolve(solid,section,view,spec,result):
    reqs=spec['solid_ends']
    if not isinstance(reqs,list) or not reqs:raise ValueError('列出纵剖中按实心处理的一体轴端')
    rest=section
    details=[]
    k=abs(AXES[view][2])-1
    for req in reqs:
        if (not isinstance(req,dict) or set(req)!={'id','axis','xy','role'} or
                not isinstance(req['id'],str) or not req['id'].strip() or
                any(q['id']==req['id'] for q in details) or req['axis'] not in ('X','Y','Z') or
                req['role'] not in ('pin','solid_rod','solid_shaft')):
            raise ValueError('给出独立的轴端编号、用途、轴向及剖面内实料点')
        seed=xy(req['xy'])
        p=_uv_point(view,seed);p[k]=spec['at']
        if not any(_inside(f,p) for f in _faces(rest)):
            raise Unclear('选点未落在剩余的剖切实料内')
        data=_lands(solid,view,spec['at'],req['axis'],seed)
        _verify(solid,result['regions'],data)
        mask,detail=_mask(data)
        out=_op(rest,mask,cut=True)
        area=_property(rest)-_property(out)
        if abs(area-detail['clear_area_mm2'])>max(_T,1.e-8*area):
            raise Unclear('轴端局部剖界遇相邻材料或内部开口')
        rest=out
        details.append(dict(req,**detail))
    if not _faces(rest):raise Unclear('按完整零件判断剖切范围')
    result.update(solid_ends=details,material_area_mm2=result['area_mm2'],
                  material_regions=result['regions'],lining='except_solid_ends')
    return _faces(rest)
