"""Find the external shoulder for a nominated flat bearing face.

Instances already have their working orientation. The assembly axis
points towards the free end. Only positive, opposed face contacts on the
*specified* part count. An internal capture, a swivel nut or a spring seat
requires its own design constraints. This is a read-only alignment trial.
"""
from math import fsum,isfinite
from axial_stack import _q,_value,_pair,_name
from section_scope import direction

EPS=1.e-6
CORE={'id','kind','external','thread'}


def _interval(x):
    a,b=map(_q,_pair(x))
    if b<=a:raise ValueError('实测区间需沿自由端方向递增')
    return a,b


def _thread(item,z,span,issues):
    if not isinstance(item,dict) or not {'male','female','tip'}<=set(item)<={
            'male','female','tip','min_engagement','min_projection'}:
        raise ValueError('给出轴端及内外有效牙段')
    a,b=_interval(item['male'])
    u,v=_interval(item['female'])
    end=_q(item['tip'])
    if u<0 or v>span or b>end:raise ValueError('有效牙段跨出相应端面')
    engagement=max(0,min(z+v,b)-max(z+u,a))
    extension=end-z-span
    r=dict(overlap_mm=_value(engagement),extension_mm=_value(extension),
           inner_thread_mm=[_value(z+u),_value(z+v)])
    if not engagement:issues.append('no_thread_engagement')
    if 'min_engagement' in item:
        required=_q(item['min_engagement'])
        if required<=0:raise ValueError('要求的有效旋合长度须为正')
        if 0<engagement<required:issues.append('thread_engagement_short')
    elif 0<engagement<v-u:
        issues.append('confirm_partial_thread')
    if 'min_projection' in item:
        lower=_q(item['min_projection'])
        if lower<0:raise ValueError('最小外露量不可为负')
        if extension<lower:issues.append('end_projection_short')
    elif extension<0:
        issues.append('confirm_recessed_end')
    return r


def evaluate(item):
    """contacts_mm contains proven seats, not the part's bounding box."""
    if set(item)-CORE-{'contacts_mm','span_mm'}:raise ValueError('未识别的端面定位参数')
    external=item.get('external')
    if 'external' in item and type(external)!=bool:raise ValueError('须明确外端压紧与否')
    x,y=_interval(item['span_mm'])
    contacts=item['contacts_mm']
    if not isinstance(contacts,list):raise ValueError('按支承面给接触位置')
    levels=sorted({_q(t) for t in contacts},reverse=True)
    r=dict(contacts_mm=list(map(_value,levels)),issues=[])
    if not external:r['issues'].append('confirm_seat_function')
    if not levels:r['issues'].append('no_bearing_contact')
    if r['issues']:
        if 'thread' in item:_thread(item['thread'],x,y-x,[])
        return r
    z=levels[0]
    r.update(target_mm=_value(z),shift_mm=_value(z-x),outer_end_mm=_value(z+y-x))
    if abs(z-x)>EPS:r['issues'].append('seat_displaced')
    if 'thread' in item:r['thread']=_thread(item['thread'],z,y-x,r['issues'])
    return r


def _extrema(body,axis):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Ax3,gp_Dir,gp_Pnt,gp_Trsf
    from axial_verify import _bbox
    tr=gp_Trsf()
    tr.SetTransformation(gp_Ax3(gp_Pnt(),gp_Dir(*axis)))
    a,b=_bbox(BRepBuilderAPI_Transform(body,tr,False).Shape())
    return a[2],b[2]


def _translate(body,axis,d):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Vec,gp_Trsf
    if not d:return body
    tr=gp_Trsf()
    tr.SetTranslation(gp_Vec(*(d*x for x in axis)))
    return BRepBuilderAPI_Transform(body,tr,False).Shape()


def _axis_on_part(part,spec,axis):
    """Return the registered centre, or the only parallel bore if unique."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED
    from OCP.GeomAbs import GeomAbs_Cylinder
    from OCP.TopoDS import TopoDS
    from section_planes import _objects
    from section_scope import product,vector
    from math import dist
    def normal(p):
        t=product(p,axis)
        return tuple(x-t*y for x,y in zip(p,axis))
    centers=[]
    for row in _objects(part,TopAbs_FACE):
        f=TopoDS.Face(row)
        c=BRepAdaptor_Surface(f)
        if c.GetType()!=GeomAbs_Cylinder:continue
        cyl=c.Cylinder()
        if ((f.Orientation()==TopAbs_REVERSED)!=cyl.Direct()
                or abs(product(axis,cyl.Axis().Direction().Coord()))<1.-1.e-12):continue
        q=normal(cyl.Location().Coord())
        if not any(dist(q,p)<=EPS for p in centers):centers.append(q)
    if 'origin' in spec:
        p=normal(vector(spec['origin']))
        return p if not centers or any(dist(p,v)<=EPS for v in centers) else None
    return centers[0] if len(centers)==1 else None


def _supported(patches,axis,point):
    """Only accept if actual patch points straddle the load line.

    A split support may span the axis. The nearest lip on one side alone
    cannot carry a centred axial reaction. Sampled chords give a conservative
    proof, not a load or bearing pressure calculation.
    """
    if point is None:return False
    from math import atan2,tau,hypot
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Line
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopoDS import TopoDS
    from section_planes import _objects
    from plate_register import _frame
    loc,_=_frame(dict(origin=point,axis=axis))
    angles=[]
    for f in patches:
        for edge in _objects(f,TopAbs_EDGE):
            curve=BRepAdaptor_Curve(TopoDS.Edge(edge))
            n=1 if curve.GetType()==GeomAbs_Line else 24
            a,b=curve.FirstParameter(),curve.LastParameter()
            for i in range(n+1):
                p=curve.Value(a+(b-a)*(i/n))
                x,y,_=loc(p.Coord())
                if hypot(x,y)>EPS:angles.append(atan2(y,x))
    if len(angles)<3:return False
    angles.sort()
    return all(b-a<tau/2-1.e-6 for a,b in zip(angles,angles[1:]+[angles[0]+tau]))


def inspect_solids(spec,models):
    """Signed station is dot(model point, axis). No source body is modified."""
    from axial_verify import _geometry,_common,_planes
    from section_scope import product
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    if (not isinstance(spec,dict) or spec.get('kind')!='terminal_seat'
            or set(spec)-CORE-{'axis','origin','support','moving','setback_mm'}):
        raise ValueError('指定端面接触的实例、装配轴及座面回退量')
    uid=_name(spec['id'])
    support,moving=_name(spec['support']),_name(spec['moving'])
    if support==moving or not {support,moving}<=set(models):raise ValueError('需要两个独立实例')
    axis=direction(spec['axis'])
    for k,s in models.items():
        _name(k)
        _geometry(s)
    base=models[support]
    part=models[moving]
    a,b=_extrema(part,axis)
    d=_value(_q(spec.get('setback_mm',0)))
    if not all(map(isfinite,(a,b))) or not 0<=d<b-a:
        raise ValueError('回退量需从靠近支承一端向自由端量取')
    request={k:v for k,v in spec.items() if k in CORE}
    # Recover the station from a real plane, not from the precision of a bounding box.
    def station(f):
        return product(BRepAdaptor_Surface(f).Plane().Location().Coord(),axis)
    faces=[f for sign,f in _planes(part,axis,a+d) if sign<0]
    z=station(faces[0]) if faces else a+d
    point=_axis_on_part(part,spec,axis)
    # Opposed planes on distant bosses are common on castings. Their
    # span normal to the axis is a cheap rejection before a face boolean.
    def projected(shape):
        from axial_verify import _bbox
        from plate_register import _frame
        from itertools import product as corners
        local,_=_frame(dict(origin=[0,0,0],axis=axis))
        pts=[local(p) for p in corners(*zip(*_bbox(shape)))]
        return [(min(t),max(t)) for t in list(zip(*pts))[:2]]
    windows=[(g,projected(g)) for g in faces]
    contact={}
    patches={}
    for sign,f in _planes(base,axis,None):
        if sign<0:continue
        t=station(f)
        pieces=[]
        ext=projected(f)
        def overlaps(w):
            return all(min(v,y)>=max(u,x)-EPS for (u,v),(x,y) in zip(w,ext))
        area=fsum(_common(f,_translate(g,axis,t-z),True,patches=pieces)
                  for g,w in windows if overlaps(w))
        if area>1.e-8:
            contact.setdefault(round(t,8),[]).append(area)
            patches.setdefault(round(t,8),[]).extend(pieces)
    # Never round a fractional mm thread requirement up to a manufacturing allowance.
    possible=sorted(contact,reverse=True)
    levels=[t for t in possible if _supported(patches[t],axis,point)]
    out=evaluate(dict(request,contacts_mm=levels,span_mm=[round(z,8),round(b,8)]))
    out.update(id=uid,kind='terminal_seat',
               contacts=[dict(at_mm=t,area_mm2=fsum(contact[t]),straddles_axis=t in levels) for t in possible])
    if point is None:out['issues'].append('confirm_bearing_axis')
    if levels and possible[0]>levels[0]+EPS:out['issues'].append('check_entry_obstruction')
    if not faces:out['issues'].append('confirm_moving_face')
    def clashes(s):
        v={k:_common(shape,s) for k,shape in models.items() if k!=moving}
        return {k:w for k,w in v.items() if w>1.e-8}
    out['current_overlap_mm3']=clashes(part)
    if 'target_mm' in out:
        delta=out['target_mm']-z
        out['trial_overlap_mm3']=clashes(_translate(part,axis,delta)) if abs(delta)>EPS else out['current_overlap_mm3']
        if out['trial_overlap_mm3']:out['issues'].append('material_overlap')
        out['translation_mm']=[delta*x for x in axis]
    elif out['current_overlap_mm3']:
        out['issues'].append('material_overlap')
    out['trial_available']='target_mm' in out and set(out['issues'])<={'seat_displaced'}
    return out
