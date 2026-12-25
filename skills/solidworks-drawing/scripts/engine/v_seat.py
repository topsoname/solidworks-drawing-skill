"""Place cylindrical stock on two finite V-block flanks, in mm.

The drawing-only check uses an actual symmetric V opening, not the slot
floor as the vertex. In the solid check the assembly axis and the stock's
rotation and station on that axis have already been agreed upon. Only
two transverse translations are solved. No clamp force is inferred.
"""
from itertools import product as pairs
from math import acos,cos,degrees,dist,fsum,hypot,radians,sin,tan
from axial_stack import _name
from projection_intervals import number,xy
from section_scope import direction,product,vector

EPS=1.e-6


def _positive(n):
    n=number(n)
    if n<=0:raise ValueError('直径和开口需要正值')
    return n


def _angle(n):
    if not 1.e-4<number(n)<179.9999:raise ValueError('两斜面的夹角应在零至平角之间')
    return radians(n/2)


def evaluate(item):
    if set(item)-{'id','kind','angle_deg','opening_mm','rim_mm','relief_mm','floor_mm',
                   'diameter_mm','diameter_limits_mm','stop_mm','compare'}:
        raise ValueError('给对称 V 形座的有效开口、夹角、槽顶位置和圆柱直径')
    a=_angle(item['angle_deg'])
    s,c=sin(a),cos(a)
    mouth=_positive(item['opening_mm'])/2
    rim=number(item['rim_mm'])
    vertex=number(rim-mouth/tan(a))
    inner=number(item.get('relief_mm',0))/2
    if not 0<=inner<mouth:raise ValueError('退刀槽宽须非负且小于开口')
    floor=number(item['floor_mm']) if 'floor_mm' in item else None
    if floor is not None and (not inner or floor>vertex+inner/tan(a)+EPS):
        raise ValueError('核对退刀槽宽及槽底是否高出斜面下端')
    stop=number(item['stop_mm']) if 'stop_mm' in item else None
    if ('diameter_mm' in item)==('diameter_limits_mm' in item):
        raise ValueError('给圆柱名义直径或一对偏差已换算的极限直径')
    def at(d):
        r=_positive(d)/2
        height=number(vertex+r/s)
        x=r*c
        values=dict(vertex=vertex,axis=height,top=height+r,bottom=height-r,
                    touch_height=height-r*s,half_contact_width=x)
        issues=[]
        if x<=inner+EPS:issues.append('at_or_inside_relief')
        if x>=mouth-EPS:issues.append('at_or_beyond_rim')
        if floor is not None:
            values['floor_gap']=height-r-floor
            if values['floor_gap']<=EPS:issues.append('floor_not_clear')
        if stop is not None:
            gap=stop-(height+r)
            values['stop_gap']=gap
            if gap<-EPS:issues.append('stop_overlap')
            elif gap>EPS:issues.append('stop_clearance')
        return {k:number(v) for k,v in values.items()},issues
    if 'diameter_mm' in item:
        expected,issues=at(item['diameter_mm'])
        out=dict(expected=expected,issues=issues)
        if 'compare' in item:
            compare=item['compare']
            if not isinstance(compare,dict) or not compare or set(compare)-set(expected):
                raise ValueError('核对轴心、切点、母线或间隙的比对项')
            bad=[k for k,v in compare.items() if abs(number(v)-expected[k])>EPS]
            if bad:
                out['mismatches']=bad
                issues.append('reference_conflict')
    else:
        if 'compare' in item:raise ValueError('极限直径须分别比对')
        lo,hi=xy(item['diameter_limits_mm'])
        if not lo<hi:raise ValueError('两极限直径须递增')
        lower,a0=at(lo)
        upper,a1=at(hi)
        results={k:sorted((lower[k],upper[k])) for k in lower}
        out=dict(ranges_mm=results,variation_mm={k:hi-lo for k,(lo,hi) in results.items()},
                 at_min_diameter=lower,at_max_diameter=upper,issues=sorted(set(a0+a1)))
    if stop is not None:
        # A diagnostic: never replace a specified diameter by one inferred
        # from a fixed jaw position. It might land off the support altogether.
        touch=2*(stop-vertex)*s/(1+s)
        if touch>0 and not at(touch)[1]:out['contact_diameter_mm']=touch
    out['nominal_consistent']=not out['issues']
    return out


def _add(a,b,k=1.):
    return tuple(i+k*j for i,j in zip(a,b))


def _cross(a,b):
    return tuple(a[i-2]*b[i-1]-b[i-2]*a[i-1] for i in range(3))


def _planes_and_stock(body,axis,up,side,stock,diameter=None,origin=None):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane,GeomAbs_Cylinder
    from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED
    from OCP.TopoDS import TopoDS
    from section_planes import _objects
    grouped=[]
    for raw in _objects(body,TopAbs_FACE):
        f=TopoDS.Face(raw)
        surf=BRepAdaptor_Surface(f)
        rev=f.Orientation()==TopAbs_REVERSED
        if stock:
            if surf.GetType()!=GeomAbs_Cylinder:continue
            cyl=surf.Cylinder()
            if rev==cyl.Direct():continue
            if hypot(*_cross(axis,cyl.Axis().Direction().Coord()))>1.e-8:continue
            rad=cyl.Radius()
            if diameter is not None and abs(2*rad-diameter)>EPS:continue
            o=cyl.Location().Coord()
            p=_add(o,axis,-product(o,axis))
            if origin is not None and dist(p,origin)>EPS:continue
            key=(*p,rad)
        else:
            if surf.GetType()!=GeomAbs_Plane:continue
            pl=surf.Plane()
            n=pl.Axis().Direction().Coord()
            if rev==pl.Direct():n=tuple(-x for x in n)
            u,v=product(n,side),product(n,up)
            if abs(product(n,axis))>1.e-9 or abs(u)<EPS or v<EPS:continue
            key=(u,v,product(pl.Location().Coord(),n))
        row=next((g for g in grouped if dist(g[0],key)<1.e-7),None)
        if row is None:
            row=(key,[])
            grouped.append(row)
        row[1].append(f)
    return grouped

def _merge(spans):
    result=[]
    for a,b in sorted(spans):
        if b-a<=EPS:continue
        if result and result[-1][1]>=a-EPS:result[-1][1]=max(result[-1][1],b)
        else:result.append([a,b])
    return result


def _intervals(faces,p,axis,centre=None):
    """Clip a generator against the trimmed faces, including slots and holes."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepClass import BRepClass_FaceClassifier
    from OCP.TopAbs import TopAbs_EDGE,TopAbs_IN,TopAbs_ON
    from OCP.gp import gp_Pnt
    from section_planes import _objects
    from terminal_seat import _extrema
    spans=[]
    def point(t):return gp_Pnt(*_add(p,axis,t))
    for f in faces:
        lo,hi=_extrema(f,axis)
        line=BRepBuilderAPI_MakeEdge(point(lo-1),point(hi+1)).Edge()
        cut=BRepAlgoAPI_Common()
        cut.SetNonDestructive(True)
        a,b=type(cut.Arguments())(),type(cut.Arguments())()
        a.Append(line)
        b.Append(f)
        cut.SetArguments(a)
        cut.SetTools(b)
        cut.Build()
        if not cut.IsDone() or cut.Shape().IsNull():raise RuntimeError('支承接触线求交未完成')
        for e in _objects(cut.Shape(),TopAbs_EDGE):
            x,y=_extrema(e,axis)
            if y-x<EPS:continue
            q=point((x+y)/2)
            state=BRepClass_FaceClassifier(f,q,EPS).State()
            if state==TopAbs_IN:
                spans.append((x,y))
            elif centre is not None and state==TopAbs_ON:
                # Both angular neighbours must exist at a cylindrical seam.
                radial=_add(p,centre,-1.)
                tangent=_cross(axis,radial)
                t=min(1.e-3,20*EPS/hypot(*radial))
                def exists(delta):
                    off=_add(_add(q.Coord(),radial,cos(delta)-1),tangent,sin(delta))
                    return any(BRepClass_FaceClassifier(face,gp_Pnt(*off),EPS).State()==TopAbs_IN
                               for face in faces)
                if exists(t) and exists(-t):spans.append((x,y))
    return _merge(spans)


def _supports(stocks,planes,axis,up,side,angle,transverse):
    left=[p for p in planes if p[0][0]>0]
    right=[p for p in planes if p[0][0]<0]
    for ((a,b,c),fa),((d,e,f),fb) in pairs(left,right):
        det=a*e-b*d
        if det<EPS:continue
        included=degrees(acos(max(-1.,min(1.,-a*d-b*e))))
        if angle is not None and abs(included-angle)>1.e-5:continue
        # Each outward face normal gives one distance-to-plane equation.
        for ((*p,r),cylinders) in stocks:
            x=(e*(c+r)-b*(f+r))/det
            z=(a*(f+r)-d*(c+r))/det
            if transverse is not None and abs(transverse-x)>EPS:continue
            target=tuple(x*i+z*j for i,j in zip(side,up))
            shift=_add(target,p,-1)
            contacts=[]
            for i,j,faces in [(a,b,fa),(d,e,fb)]:
                n=tuple(i*u+j*v for u,v in zip(side,up))
                t=_add(target,n,-r)
                station=_intervals(faces,t,axis)
                if not station:break
                length=_intervals(cylinders,_add(t,shift,-1),axis,p)
                shared=_merge((max(g,h),min(l,m)) for (g,l),(h,m) in pairs(station,length))
                if not shared:break
                contacts.append(dict(point=t,normal=n,spans_mm=shared,length_mm=fsum(v-u for u,v in shared)))
            if len(contacts)==2:
                yield dict(contacts=contacts,translation_mm=shift,axis_point=target,
                           transverse_mm=x,axis_height_mm=z,diameter_mm=2*r,angle_deg=included,
                           top_mm=z+r,bottom_mm=z-r)


def inspect_solids(item,models):
    """Only a unique finite contact may set a trial. Retain rotation and axial station."""
    from axial_verify import _common,_geometry
    from terminal_seat import _translate
    if (not isinstance(item,dict) or item.get('kind')!='v_seat' or
            set(item)-{'id','kind','block','stock','axis','up','diameter_mm','angle_deg',
                       'origin','transverse_mm'}):
        raise ValueError('给 V 形座、圆柱、轴向和支承方向')
    fixed,moving=_name(item['block']),_name(item['stock'])
    if fixed==moving or not {fixed,moving}<=set(models):
        raise ValueError('须给出独立的支承座和圆柱外表面所属实例')
    axis,up=direction(item['axis']),direction(item['up'])
    if abs(product(axis,up))>1.e-9:raise ValueError('支承方向须垂直圆柱轴线')
    side=direction(_cross(up,axis))
    r=dict(id=_name(item['id']),kind='v_seat',axis=axis,up=up,transverse=side,
           trial_available=False,issues=[])
    diameter=_positive(item['diameter_mm']) if 'diameter_mm' in item else None
    angle=item.get('angle_deg')
    if 'angle_deg' in item:_angle(angle)
    transverse=number(item['transverse_mm']) if 'transverse_mm' in item else None
    origin=None
    if 'origin' in item:
        p=vector(item['origin'])
        origin=_add(p,axis,-product(p,axis))
    for name,m in models.items():
        _name(name)
        _geometry(m)
    flanks=_planes_and_stock(models[fixed],axis,up,side,False)
    cylinders=_planes_and_stock(models[moving],axis,up,side,True,diameter,origin)
    choices=list(_supports(cylinders,flanks,axis,up,side,angle,transverse))
    r.update(flank_count=len(flanks),cylinder_count=len(cylinders))
    if len(choices)!=1:
        r['candidates']=choices
        r['issues'].append('select_v_seat' if choices else 'no_two_flank_contact')
        return r
    r.update(choices[0])
    trial=_translate(models[moving],r['translation_mm'],1.)
    overlaps={k:_common(s,trial) for k,s in models.items() if k!=moving}
    r['trial_overlap_mm3']=overlaps
    r['issues'].extend('solid_overlap:'+k for k,v in overlaps.items() if v>EPS)
    r['trial_available']=not r['issues']
    if r['trial_available']:
        from fixture_constraints import vee
        r['line_support']=vee(r['contacts'],axis,r['axis_point'])
    return r
