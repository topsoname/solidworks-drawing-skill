"""Nominal contact between two declared coaxial circular conical surfaces.

The assembly axis is directed. D is diameter, t = dD/dz is signed.
Neither an axial interference, a clamping load nor a seal is inferred.
"""
from itertools import product as pairs
from math import acos, degrees, dist, fsum, isfinite, tan
from axial_stack import _name, _pair, _q, _value
from taper_geometry import _rate
from section_scope import direction, product, vector

EPS=1.e-6


def _section(row):
    if not isinstance(row,dict) or set(row)-{'span_mm','diameters_mm','ratio','narrow_at'}:
        raise ValueError('每个圆锥给轴向区间和两端直径，缺一个直径时给锥度及小端位置')
    z,h=map(_q,_pair(row['span_mm']))
    p,q=(_q(x) if x is not None else None for x in _pair(row['diameters_mm']))
    if z>=h or p is None and q is None:raise ValueError('需要两站沿轴递增和至少一个已知直径')
    end=row.get('narrow_at')
    if end not in (None,'start','end'):raise ValueError('小端取 start 或 end')
    ratio=_rate(row['ratio']) if 'ratio' in row else None
    if p is None or q is None:
        if not end or not ratio:raise ValueError('缺少锥度或小端方向')
        slope=ratio if end=='start' else -ratio
        if p is None:p=_value(q)-slope*_value(h-z)
        else:q=_value(p)+slope*_value(h-z)
    else:
        slope=_value((q-p)/(h-z))
        if end and (slope>0)!=(end=='start'):raise ValueError('大小端与直径相反')
        if ratio and abs(ratio-abs(slope))>1.e-10:raise ValueError('直径、区间和锥度不相容')
    if min(p,q)<=0 or not 1.e-9<abs(slope)<1.e5:raise ValueError('请核对此处是否有限圆锥台')
    return dict(a=_value(z),b=_value(h),d=_value(p),t=slope)


def _seat(f,m):
    t=f['t']
    if abs(f['t']-m['t'])>min(abs(t),1.)*1.e-9:
        return dict(issues=['taper_reversed' if t*m['t']<0 else 'taper_mismatch'])
    # Df(z) becomes equal to Dm(z-shift) over the full shared span.
    shift=fsum((f['a'],-m['a'],(m['d']-f['d'])/t))
    if not isfinite(shift):raise ValueError('锥座位置超出可计算范围')
    if abs(shift)<1.e-9:shift=0.
    x=max(f['a'],m['a']+shift)
    y=min(f['b'],m['b']+shift)
    if y-x<EPS:return dict(issues=['no_finite_seat'])
    end_error=f['d']+t*(y-f['a'])-m['d']-m['t']*(y-shift-m['a'])
    if abs(end_error)>EPS:return dict(issues=['taper_mismatch'])
    return dict(issues=[],shift_mm=shift,contact_span_mm=[x,y],axial_overlap_mm=y-x,
                diameter_interval_mm=[f['d']+t*(a-f['a']) for a in (x,y)],
                signed_taper=t)


def _align(r,request):
    if not isinstance(request,list):raise ValueError('核对位置应逐项列出')
    rows={}
    for row in request:
        if not isinstance(row,dict) or set(row)!={'id','fixed_mm','moving_mm'}:
            raise ValueError('核对位置需给随动和固定特征的局部站位')
        uid=_name(row['id'])
        if uid in rows:raise ValueError('核对位置重名')
        offset=_value(_q(row['moving_mm'])-_q(row['fixed_mm']))
        residual=offset+r['shift_mm'] if 'shift_mm' in r else None
        rows[uid]=residual
        if residual is not None and abs(residual)>EPS:r['issues'].append('station_conflict:'+uid)
    if rows:r['alignment_error_mm']=rows


def evaluate(item):
    if set(item)-{'id','kind','female','male','align'}:raise ValueError('未识别的圆锥定位参数')
    result=_seat(_section(item['female']),_section(item['male']))
    _align(result,item.get('align',[]))
    result['nominal_unique']=not result['issues']
    return result


def _lateral(pt,axis):
    z=product(pt,axis)
    return tuple(a-b*z for a,b in zip(pt,axis))


def _cones(body,axis,origin,rate,inside,station):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cone
    from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED
    from OCP.TopoDS import TopoDS
    from section_planes import _objects
    from terminal_seat import _extrema
    for raw in _objects(body,TopAbs_FACE):
        f=TopoDS.Face(raw)
        surf=BRepAdaptor_Surface(f)
        if surf.GetType()!=GeomAbs_Cone:continue
        cone=surf.Cone()
        if ((f.Orientation()==TopAbs_REVERSED)==cone.Direct())!=inside:continue
        cos_dir=product(cone.Axis().Direction().Coord(),axis)
        if abs(cos_dir)<1.-1.e-12:continue
        t=2*tan(cone.SemiAngle())*(1 if cos_dir>0 else -1)
        if not 1.e-9<abs(t)<1.e5 or (rate and abs(abs(t)-rate)>min(rate,1.)*1.e-9):continue
        point=cone.Location().Coord()
        center=_lateral(point,axis)
        if origin is not None and dist(center,origin)>EPS:continue
        a,b=_extrema(f,axis)
        if b-a<EPS or station is not None and not a-EPS<=station<=b+EPS:continue
        d=2*cone.RefRadius()+(a-product(point,axis))*t
        if min(d,d+(b-a)*t)<EPS:continue
        yield dict(a=a,b=b,d=d,t=t,face=f,center=center)


def _radial_axes(solid,diam,axis,center):
    """Join arcs of a cross-bore only when they share a true line."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopoDS import TopoDS
    from section_planes import _objects
    axes=[]
    for raw in _objects(solid,TopAbs_FACE):
        f=TopoDS.Face(raw)
        surf=BRepAdaptor_Surface(f)
        if surf.GetType()!=GeomAbs_Cylinder:continue
        cyl=surf.Cylinder()
        if (f.Orientation()==TopAbs_REVERSED)!=cyl.Direct() or abs(2*cyl.Radius()-diam)>EPS:continue
        d=cyl.Axis().Direction().Coord()
        if abs(product(d,axis))>1.e-9:continue
        pt=cyl.Location().Coord()
        z=product(pt,axis)
        delta=[x-y for x,y in zip(_lateral(pt,axis),center)]
        if dist(_lateral(delta,d),(0,0,0))>EPS:continue
        if all(abs(z-s)>EPS or abs(product(d,v))<1.-1.e-12 for s,v in axes):
            axes.append((z,d))
    return axes


def _cross_bore(r,spec,a,b,axis,center):
    if not isinstance(spec,dict) or set(spec)!={'diameters_mm','angle_deg'}:
        raise ValueError('径向孔给固定和移动件各自直径及两轴线目标锐角或直角、零角')
    p,q=map(_q,_pair(spec['diameters_mm']))
    angle=_q(spec['angle_deg'])
    if min(p,q)<=0 or not 0<=angle<=90:raise ValueError('核对交叉孔直径及两轴线夹角')
    f,m=(_radial_axes(s,_value(d),axis,center) for s,d in ((a,p),(b,q)))
    result=dict(axis_counts=[len(f),len(m)])
    r['cross_bore']=result
    if len(f)!=1 or len(m)!=1:
        r['issues'].append('select_cross_bore')
        return
    (x,u),=f
    (y,v),=m
    theta=degrees(acos(min(1.,abs(product(u,v)))))
    delta=y+r['shift_mm']-x
    result.update(angle_deg=theta,fixed_mm=x,moving_mm=y,axial_error_mm=delta)
    if abs(delta)>EPS:r['issues'].append('cross_bore_station')
    if abs(theta-_value(angle))>1.e-5:r['issues'].append('cross_bore_angle')


def _same(row,x):
    a,b=row['solution'],x['solution']
    i=a['contact_span_mm'][0]
    j=b['contact_span_mm'][0]
    same_d=abs(a['diameter_interval_mm'][0]+(j-i)*a['signed_taper']-b['diameter_interval_mm'][0])<=EPS
    return (dist(row['axis_point'],x['axis_point'])<=EPS and same_d and
            abs(a['signed_taper']-b['signed_taper'])<1.e-9 and
            abs(a['shift_mm']-b['shift_mm'])<=EPS)


def inspect_solids(item,models):
    """Only a paired, supported surface patch can establish a trial."""
    from terminal_seat import _extrema,_supported,_translate
    from axial_verify import _common,_geometry
    if not isinstance(item,dict) or item.get('kind')!='taper_seat' or set(item)-{
        'kind','id','female','male','axis','origin','ratio','cross_bore','female_at','male_at','align'}:
        raise ValueError('须指定锥座实例与轴线，给出必要的选面条件')
    r=dict(id=_name(item['id']),kind='taper_seat',issues=[],trial_available=False)
    fixed,moving=_name(item['female']),_name(item['male'])
    if fixed==moving or not {fixed,moving}<=set(models):raise ValueError('给出内锥、外锥两个独立实例')
    axis=direction(item['axis'])
    origin=_lateral(vector(item['origin']),axis) if 'origin' in item else None
    ratio=_rate(item['ratio']) if 'ratio' in item else None
    for k,m in models.items():
        _name(k)
        _geometry(m)
    base,part=models[fixed],models[moving]
    def eligible(s,inward,key):
        z=_value(_q(item[key])) if key in item else None
        return list(_cones(s,axis,origin,ratio,inward,z))
    left,right=eligible(base,True,'female_at'),eligible(part,False,'male_at')
    r['cone_counts']=[len(left),len(right)]
    groups=[]
    rejected=set()
    for f,m in pairs(left,right):
        if dist(f['center'],m['center'])>EPS:
            rejected.add('offset_axes')
            continue
        plan=_seat(f,m)
        if plan['issues']:
            rejected.update(plan['issues'])
            continue
        face=_translate(m['face'],axis,plan['shift_mm'])
        patches=[]
        area=_common(f['face'],face,True,patches=patches)
        if area<=EPS:
            rejected.add('no_real_contact')
            continue
        entry=dict(solution=plan,axis_point=f['center'])
        group=next((row for row in groups if _same(row,entry)),None)
        if group is None:
            group=dict(entry,patches=[],area=0.)
            groups.append(group)
        group['patches'].extend(patches)
        group['area']+=area
    r['candidates']=[dict(shift_mm=g['solution']['shift_mm'],axis_point=g['axis_point'],
                            area_mm2=g['area']) for g in groups]
    if len(groups)!=1:
        r['issues']=['select_cone_pair'] if groups else sorted(rejected or {'no_cone_pair'})
        return r
    group=groups[0]
    center=group['axis_point']
    shift=group['solution']['shift_mm']
    spans=[]
    for a,b in sorted(_extrema(p,axis) for p in group['patches']):
        if spans and spans[-1][1]+EPS>=a:spans[-1][1]=max(b,spans[-1][1])
        else:spans.append([a,b])
    r.update(shift_mm=shift,translation_mm=[shift*d for d in axis],patch_spans_mm=spans,
             signed_taper=group['solution']['signed_taper'],contact_area_mm2=group['area'])
    if not _supported(group['patches'],axis,center):r['issues'].append('one_sided_contact')
    _align(r,item.get('align',[]))
    if 'cross_bore' in item:_cross_bore(r,item['cross_bore'],base,part,axis,center)
    trial=_translate(part,axis,shift)
    overlaps={k:_common(s,trial) for k,s in models.items() if k!=moving}
    r['trial_overlap_mm3']=overlaps
    r['issues'].extend('solid_overlap:'+k for k,v in overlaps.items() if v>EPS)
    r['trial_available']=not r['issues']
    return r
