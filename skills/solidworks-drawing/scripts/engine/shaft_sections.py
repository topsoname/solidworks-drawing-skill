"""Longitudinal assembly sections of an explicitly identified solid shaft.

Compute local lining from the component alone. A hole need not contain a pin,
and a curved seat need not contain a key. Do not infer either mating part.
"""
from math import dist
from section_planes import AXES,Unclear,_SIDE,_basis,_bounds,_interval,_objects,_uv

_T=2.e-5


def _collect(solid,view,spec):
    from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.TopoDS import TopoDS
    from OCP.GeomAbs import GeomAbs_Cylinder
    axis='XYZ'.index(spec['shaft_axis'])+1
    axes=AXES[view]
    eye=abs(axes[2])
    if eye==axis:raise Unclear('横剖不能按装配图的实心轴纵剖处理')
    i=0 if axis==abs(axes[0]) else 1
    u,v=axes[i],axes[1-i]
    if spec['kind']=='half' and _SIDE[spec['side']][0]!=1-i:
        raise Unclear('半剖分界与实心轴轴线方向不符')
    lands=[]
    holes=set()
    other=[]
    for f in _objects(solid,TopAbs_FACE):
        face=TopoDS.Face(f)
        surf=BRepAdaptor_Surface(face)
        if surf.GetType()!=GeomAbs_Cylinder:continue
        cyl=surf.Cylinder()
        origin=cyl.Location().Coord()
        normal=cyl.Axis().Direction().Coord()
        b=max(range(3),key=lambda j:abs(normal[j]))
        close=max(abs(q) for j,q in enumerate(normal) if j!=b)<1.e-8
        # A reflected parameter frame changes the sense of the radial normal.
        inside=(f.Orientation()==TopAbs_REVERSED)==cyl.Position().Direct()
        p,q=(_uv(origin,view)[t] for t in (i,1-i))
        r=cyl.Radius()
        bounds=_bounds(f)
        low,high=_interval(bounds,eye)
        pos=spec['at']
        if low>=pos-_T or high<=pos+_T:continue
        lo,hi=_interval(bounds,u)
        bot,top=_interval(bounds,v)
        if not inside:
            if (close and b+1==axis and abs(origin[eye-1]-pos)<_T
                    and top-bot>r and hi-lo>_T):
                lands.append((lo,hi,q,r))
        elif close and b+1==abs(v) and abs(origin[eye-1]-pos)<_T:
            holes.add(('transverse',round(p,7),0.,round(r,7)))
        elif close and b+1==eye:
            holes.add(('arc_seat',round(p,7),round(q,7),round(r,7)))
        else:
            other.append((bot,top))
    if not lands:raise Unclear('未找到与纵剖面共轴的轴颈')
    c=lands[0][2]
    if any(abs(h[2]-c)>_T for h in lands):raise Unclear('候选外圆轴线不唯一')
    a,b=-1,1
    if spec['kind']=='half':
        if abs(spec['divider']-c)>_T:raise Unclear('半剖分界未通过实心轴中心')
        side=_SIDE[spec['side']][1]
        a,b=min(side,0),max(side,0)
    if any(hi>c+_T and b>0 or lo<c-_T and a<0 for lo,hi in other):
        raise Unclear('纵剖遇轴向孔、偏心孔或复杂槽，核实是否仍按实心轴表达')
    return i,c,a,b,lands,sorted(holes,key=lambda t:t[1])


def _forks(solid,section,view,spec,data):
    """Detect a slot open at a shaft end by both cheeks and its root wall.

    Along the centre plane a fork looks like a short solid bar. A pin hole
    through the two cheeks may not cut this section at all. Confirm the
    missing axial length on the actual solid, including both side walls.
    """
    from OCP.TopAbs import TopAbs_FACE
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.TopoDS import TopoDS
    from OCP.GeomAbs import GeomAbs_Plane
    i,c,a,b,lands,_=data
    axes=AXES[view]
    u,v,w=axes[i],axes[1-i],abs(axes[2])
    pos=spec['at']
    tips=_interval(_bounds(solid),u)
    ends=_interval(_bounds(section),u)
    cuts=[(s,root,tip) for s,root,tip in zip((-1,1),ends,tips) if abs(root-tip)>_T]
    if not cuts:return []
    planes=[]
    for f in _objects(solid,TopAbs_FACE):
        surf=BRepAdaptor_Surface(TopoDS.Face(f))
        if surf.GetType()!=GeomAbs_Plane:continue
        box=_bounds(f)
        planes.append(tuple(_interval(box,k) for k in (u,v,w)))
    out=[]
    for side,root,tip in cuts:
        candidates=set()
        l,h=sorted([root,tip])
        for lo,hi,_,r in lands:
            if (not lo+_T<root<hi-_T or abs((lo if side<0 else hi)-tip)>_T):
                continue
            walls=[]
            for (x,X),(y,Y),(z,Z) in planes:
                dz=(z+Z)*.5-pos
                if (max(abs(x-l),abs(X-h),Z-z)>_T or not _T<abs(dz)<r-_T):
                    continue
                half=(r*r-dz*dz)**.5
                if max(abs(y-c+half),abs(Y-c-half))<_T:
                    walls.append(dz)
            if len(walls)!=2 or abs(sum(walls))>_T:continue
            right=max(walls)
            if not any(max(abs(x-root),abs(X-root),abs(y-c+r),abs(Y-c-r),
                           abs(z-pos+right),abs(Z-pos-right))<_T
                       for (x,X),(y,Y),(z,Z) in planes):continue
            candidates.add((lo,hi,r,right))
        if len(candidates)!=1:
            raise Unclear('轴端轮廓超出中心截面，核对叉口两壁、槽底或单侧缺口')
        lo,hi,r,half=candidates.pop()
        out.append(dict(kind='fork',station=root,open_side=side,span=[l,h],
                        extent=[c+a*r,c+b*r],journal=[lo,hi],width=2*half,
                        origin=[root,c] if not i else [c,root]))
    return out


def _windows(data,regions,ends=()):
    i,c,a,b,lands,holes=data
    if any(g['openings'] for g in regions):
        raise Unclear('截面内有封闭开口，需核对装配剖法')
    edges=[e for g in regions for e in g['outer'].get('edges',[])]
    def uv(p,q):return [p,q] if not i else [q,p]
    def matches(e,x,y):
        return min(max(dist(e[s],x),dist(e[t],y)) for s,t in (('a','b'),('b','a')))<_T
    def wall(p,x,y):
        spans=sorted(sorted((e['a'][1-i],e['b'][1-i])) for e in edges
                     if 'radius' not in e and max(abs(e[t][i]-p) for t in ('a','b'))<_T)
        for m,n in spans:
            if m<=x+_T:x=max(x,n)
        return x>=y-_T
    intervals=list(ends)
    through=0
    for kind,p,q,r in holes:
        if kind=='arc_seat' and ((not b and q-r>=c-_T) or (not a and q+r<=c+_T)):continue
        candidates=set()
        for lo,hi,_,R in lands:
            if not lo<p<hi:continue
            if kind=='transverse':
                x,y=c+a*R,c+b*R
                if r>=R-_T or not all(wall(t,x,y) for t in (p-r,p+r)):continue
                d=r
            else:
                h=abs(q-c)-R
                if not -_T<h<r or abs(q-c)<=r+_T:continue
                d=(r*r-h*h)**.5
                side=1 if q>c else -1
                y=c+side*R
                x=q-side*r
                if not any('radius' in e and dist(e['center'],uv(p,q))<_T and
                           abs(e['radius']-r)<_T and matches(e,uv(p-d,y),uv(p+d,y))
                           and abs(e['sweep_rad'])<=3.141593 for e in edges):continue
            if lo+_T<p-d and p+d<hi-_T:candidates.add((lo,hi,R,d,x,y))
        if len(candidates)!=1:raise Unclear('开口与对应轴颈或实测剖切边不唯一，核对局部剖范围')
        lo,hi,R,d,x,y=candidates.pop()
        if kind=='transverse':through+=1
        intervals.append(dict(kind=kind,radius=r,station=p,span=[p-d,p+d],extent=[x,y],
                              journal=[lo,hi],origin=uv(p,c if kind=='transverse' else q)))
    if len(regions)!=1+through:raise Unclear('纵剖材料的分段数量与横孔不符')
    yield from boundaries(i,c,sorted(intervals,key=lambda r:r['span'][0]))


def boundaries(i,c,intervals,*,overhang=0.):
    """Share a closed profile with native sketches. Extend caps outside the stock."""
    def uv(p,q):return [p,q] if not i else [q,p]
    for j,rec in enumerate(intervals):
        l,h=rec['span']
        lo,hi=rec['journal']
        side=rec.get('open_side',0)
        gap=(l-lo if side>0 else hi-h if side<0 else min(l-lo,hi-h))
        if j:gap=min(gap,(l-intervals[j-1]['span'][1])*.5)
        if j+1<len(intervals):gap=min(gap,(intervals[j+1]['span'][0]-h)*.5)
        m=min(.46*(h-l),gap*.65)
        x,y=rec['extent']
        if side:m=min(m,.43*(y-x))
        if rec['kind']=='arc_seat':m=min(m,abs(x-c)*.52,abs(x-y)*.72)
        if m<=50*_T:raise Unclear('局部剖边界与台肩或邻孔过近')
        # Each wave is constrained entirely within the available journal.
        left,right=l-m,h+m
        def wave(A,B,w):
            p,q=A
            u,v=B
            mid=((p+u)*.5,(q+v)*.5)
            def seg(s,t,j):
                e,g=s
                f,k=t
                return [uv(e,g),uv((e+f)*.5+j*(k-g),(g+k)*.5-j*(f-e)),uv(f,k)]
            j=min(.19,.28*w/max(dist(A,B),_T))
            return [seg(A,mid,j),seg(mid,B,-j)]
        if side:
            # Close the mask beyond the empty slot. Only the inner wave
            # intersects material. Never add a second break in the air.
            x,y=x-overhang,y+overhang
            root=rec['station']
            inner=root-side*m
            end=(h if side>0 else l)+side*overhang
            path=wave((inner,x),(inner,y),m)
            path.extend([[uv(inner,y),uv(end,y)],[uv(end,y),uv(end,x)],
                         [uv(end,x),uv(inner,x)]])
        elif rec['kind']=='transverse':
            x,y=x-overhang,y+overhang
            path=wave((left,x),(left,y),m)+[[uv(left,y),uv(right,y)]]
            path+=wave((right,y),(right,x),m)+[[uv(right,x),uv(left,x)]]
        else:
            z=x-m*(1 if y>x else -1)
            path=wave((left,y),(left,z),m)+wave((left,z),(right,z),m)
            path+=wave((right,z),(right,y),m)+[[uv(right,y),uv(left,y)]]
        rec['margin']=m
        rec['limits']=[seg for seg in path if len(seg)==3]
        yield rec,path


def resolve(solid,section,view,spec,result):
    """Return actual material inside each local break and expose the wavy limits."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge,BRepBuilderAPI_MakeWire,BRepBuilderAPI_MakeFace
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.GC import GC_MakeArcOfCircle
    from OCP.gp import gp_Pnt
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopoDS import TopoDS
    r,u,n=map(_basis,AXES[view])
    def point(p):
        return gp_Pnt(*(a*p[0]+b*p[1]+abs(d)*spec['at'] for a,b,d in zip(r,u,n)))
    data=_collect(solid,view,spec)
    masks=[]
    patches=[]
    ends=_forks(solid,section,view,spec,data)
    for rec,path in _windows(data,result['regions'],ends):
        wire=BRepBuilderAPI_MakeWire()
        for seg in path:
            pts=list(map(point,seg))
            if len(pts)==3:pts=[GC_MakeArcOfCircle(*pts).Value()]
            wire.Add(BRepBuilderAPI_MakeEdge(*pts).Edge())
        boundary=BRepBuilderAPI_MakeFace(wire.Wire(),True)
        if not boundary.IsDone() or not BRepCheck_Analyzer(boundary.Face()).IsValid():
            raise Unclear('局部剖界不闭合')
        clip=BRepAlgoAPI_Common(section,boundary.Face())
        if not clip.IsDone() or clip.Shape().IsNull() or not BRepCheck_Analyzer(clip.Shape()).IsValid():
            raise Unclear('局部剖材料求交失败')
        faces=[TopoDS.Face(f) for f in _objects(clip.Shape(),TopAbs_FACE)]
        if len(faces)!=(2 if rec['kind']=='transverse' else 1):
            raise Unclear('局部剖与其他开口相交，需另定剖界')
        rec['patches']=list(range(len(patches),len(patches)+len(faces)))
        masks.append(rec)
        patches.extend(faces)
    result.update(shaft_axis=spec['shaft_axis'],local_sections=masks,
                  material_area_mm2=result['area_mm2'],lining='local_only')
    return patches
