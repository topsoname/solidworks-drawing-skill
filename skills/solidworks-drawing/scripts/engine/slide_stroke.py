"""Independent opening and travel of a rigid translating group, in mm.

The positive axis increases the nominated working gap. Opposed flat seats
can supply stop coordinates. The sweep checks for intervening obstacles.
Only the supplied pairs are addressed, not any omitted drive or a change
of orientation. A snapshot gap is never evidence of the full travel.
"""
from math import dist
from itertools import product as pairs
from projection_intervals import number, xy
from section_scope import product, direction, vector
from axial_verify import _geometry, _bbox, _common, _planes

_E=1.e-6


def _name(x):
    if not isinstance(x,str) or not x or x!=x.strip():
        raise ValueError('给出唯一的实例名或约束名')
    return x


def _span(x):
    a,b=xy(x)
    if b-a<=_E:raise ValueError('按正轴给出两个有效端点')
    return a,b


def _engagement(q):
    """Two axial intervals must share at least the specified length."""
    if not isinstance(q,dict) or set(q)!={'id','moving_mm','fixed_mm','minimum_mm'}:
        raise ValueError('给定当前两个有效段及所需的最小搭接')
    a,b=_span(q['moving_mm'])
    c,d=_span(q['fixed_mm'])
    k=number(q['minimum_mm'])
    if k<=_E:raise ValueError('最小有效啮合或导向长度须大于零')
    if k>min(b-a,d-c)+_E:raise ValueError('最小有效长度超出了可用长度')
    return dict(id=_name(q['id']),constraint='overlap',low=c+k-b,high=d-k-a)


def _row(out,contacts,reqs):
    delta=out['current_mm']
    lower=[(x['shift_mm'],x) for x in contacts if x['side']=='close']
    upper=[(x['shift_mm'],x) for x in contacts if x['side']=='open']
    for q in reqs:
        lower.append((q['low'],q))
        upper.append((q['high'],q))
    if not lower or not upper:
        out['issues'].append('open_stop_unresolved' if not upper else 'close_stop_unresolved')
        return
    a=max(x[0] for x in lower)
    b=min(x[0] for x in upper)
    if a>_E or b<-_E:
        out['issues'].append('current_outside_limits')
        return
    if b-a<_E:
        out['issues'].append('no_opening_travel')
        return
    out['limits']={k:[v for t,v in items if abs(t-u)<=_E]
                   for k,u,items in [('close',a,lower),('open',b,upper)]}
    out['candidate_shift_mm']=[min(0.,a),max(0.,b)]
    if delta+a<-_E:out['issues'].append('check_gap_reference')


def _translate(shape,n,t):
    if not t:return shape
    from OCP.gp import gp_Trsf,gp_Vec
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    tr=gp_Trsf()
    tr.SetTranslation(gp_Vec(*(x*t for x in n)))
    return BRepBuilderAPI_Transform(shape,tr,False).Shape()


def _swept(bb,u):
    return [[s+min(0.,t) for s,t in zip(bb[0],u)],
            [s+max(0.,t) for s,t in zip(bb[1],u)]]


def _apart(bb,ff,eps=0.):
    return any(a>=d-eps or c>=b-eps for a,b,c,d in zip(*bb,*ff))


def _faces(body,n):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.gp import gp_Vec
    for orientation,f in _planes(body,n,None):
        plane=BRepAdaptor_Surface(f).Plane()
        if gp_Vec(*n).Crossed(gp_Vec(plane.Axis().Direction())).Magnitude()>1.e-10:continue
        yield (1 if orientation>0 else -1),product(n,plane.Location().Coord()),f,_bbox(f)


def _gap(spec,groups,faces,n):
    from OCP.BRepClass import BRepClass_FaceClassifier
    from OCP.TopAbs import TopAbs_IN
    from OCP.gp import gp_Pnt
    if not isinstance(spec,dict) or set(spec)!={'moving','fixed'}:
        raise ValueError('分别给出工作面上的一个材料内点')
    found=[]
    for side,group,sign in zip(('moving','fixed'),groups,(-1,1)):
        ref=spec[side]
        if not isinstance(ref,list) or len(ref)!=2 or _name(ref[0]) not in group:
            raise ValueError('核实移动组、静止组和工作面的实例')
        point=vector(ref[1])
        choices=[(t,f) for o,t,f,_ in faces[ref[0]]
                 if o==sign and abs(product(point,n)-t)<_E and
                 BRepClass_FaceClassifier(f,gp_Pnt(*point),_E).State()==TopAbs_IN]
        if len(choices)!=1:raise ValueError('核实开口增大方向及实际工作面的内点')
        found.append(choices[0])
    (x,a),(y,b)=found
    d=x-y
    if d<-_E or _common(_translate(a,n,-d),b,True)<=1.e-8:
        raise ValueError('工作面方向、先后次序或相对覆盖范围不符')
    return max(0.,d)


def _stops(groups,faces,n):
    options={-1:[],1:[]}
    for i,j in pairs(*groups):
        for (o,a,f,u),(p,b,g,v) in pairs(faces[i],faces[j]):
            if o==p or (b-a)*o<-_E:continue
            shift=b-a if abs(b-a)>_E else 0.
            moved=[[s+q*shift for s,q in zip(line,n)] for line in u]
            if _apart(moved,v,-_E):continue
            options[o].append((abs(shift),i,j,a,b,f,g))
    contacts=[]
    for sign,rows in options.items():
        limit=None
        for d,i,j,a,b,f,g in sorted(rows,key=lambda e:e[:5]):
            if limit is not None and d>limit+_E:break
            area=_common(_translate(f,n,sign*d),g,True)
            if area<=1.e-8:continue
            if limit is None:limit=d
            contacts.append(dict(side='open' if sign>0 else 'close',
                moving=i,fixed=j,shift_mm=sign*d,moving_at_mm=a,
                fixed_at_mm=b,area_mm2=area,constraint='stop'))
    return contacts


def _sweep_faces(moving,v,bound,fixed):
    """Certify no material crossed a target between poses.

    A first entry into a previously empty open volume passes a forward
    boundary. Sweep each leading plane exactly, including holes. For other
    curved patches use conservative enclosing boxes. Coaxial cylindrical
    sides and planes tangent to travel do not sweep volume. If the boxes
    do not separate, try sweeping the other part in reverse.
    """
    from section_planes import _objects
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism,BRepPrimAPI_MakeBox
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.TopoDS import TopoDS
    from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED
    from OCP.GeomAbs import GeomAbs_Plane,GeomAbs_Cylinder
    from OCP.gp import gp_Pnt,gp_Vec
    for s in _objects(moving,TopAbs_FACE):
        f=TopoDS.Face(s)
        surf=BRepAdaptor_Surface(f)
        typ=surf.GetType()
        if typ==GeomAbs_Plane:
            p=surf.Plane()
            signed=product(v,p.Axis().Direction().Coord())
            if (f.Orientation()==TopAbs_REVERSED)==p.Direct():signed=-signed
            if signed<=1.e-10:continue
        elif typ==GeomAbs_Cylinder:
            if gp_Vec(*v).Crossed(gp_Vec(surf.Cylinder().Axis().Direction())).Magnitude()<=1.e-10:
                continue
        bb=_swept(_bbox(f),v)
        if _apart(bb,bound,1.e-8):continue
        if typ==GeomAbs_Plane:
            prism=BRepPrimAPI_MakePrism(f,gp_Vec(*v),True).Shape()
            _geometry(prism)
        else:
            if any(b-a<=_E for a,b in zip(*bb)):return False
            prism=BRepPrimAPI_MakeBox(*(gp_Pnt(*r) for r in bb)).Shape()
        if _common(prism,fixed)>1.e-9:return False
    return True


def _path(a,b,ba,bb,n,t):
    if abs(t)<=_E:return True
    v=[t*x for x in n]
    if _apart(_swept(ba,v),bb,1.e-8):return True
    return (_sweep_faces(a,v,bb,b) or
            _sweep_faces(b,[-x for x in v],ba,a))


def _check_pairs(out,bodies,groups,n):
    boxes={i:_bbox(bodies[i]) for g in groups for i in g}
    for i,j in pairs(*groups):
        a,b=bodies[i],bodies[j]
        ba,bb=boxes[i],boxes[j]
        if not _apart(ba,bb,1.e-8) and _common(a,b)>1.e-9:
            out['issues'].append(i+'/'+j+':initial_interference')
            continue
        for side,t in zip(('close','open'),out['candidate_shift_mm']):
            if not _path(a,b,ba,bb,n,t):
                out['issues'].append(i+'/'+j+':'+side+':check_swept_path')


def _shown(q):
    if not isinstance(q,dict) or set(q)-{'range_mm','travel_mm','minimum_mm','maximum_mm','current_mm'}:
        raise ValueError('分别指明图上开度范围、行程、极限或当前尺寸')
    return {k:list(_span(v)) if k=='range_mm' else number(v) for k,v in q.items()}


def _finish(out,spec):
    if out['issues']:return
    d=out['current_mm']
    a,b=out['candidate_shift_mm']
    x,y=max(0.,d+a),d+b
    expected=dict(range_mm=[x,y],travel_mm=y-x,minimum_mm=x,maximum_mm=y,current_mm=d)
    out.update(expected=expected,scope='rigid_translation',swept=True)
    if 'shown' not in spec:return
    shown=_shown(spec['shown'])
    if not set(shown)&{'range_mm','travel_mm','maximum_mm'}:
        out['issues'].append('working_range_missing')
    for k,v in shown.items():
        delta=dist(v,expected[k]) if k=='range_mm' else abs(v-expected[k])
        if delta>_E:out['issues'].append('check_'+k)
    if out['issues']:out['proposal']=dict(range_mm=[x,y])


def inspect_solids(spec,bodies):
    if (not isinstance(spec,dict) or spec.get('kind')!='slide_stroke' or
            set(spec)-{'id','kind','moving','fixed','gap','axis','engagement','shown'}):
        raise ValueError('按开口增大的方向核对单轴直移的两组实例')
    out=dict(id=_name(spec.get('id')),kind='slide_stroke',issues=[],swept=False)
    groups=[spec.get(k) for k in ('moving','fixed')]
    if any(not isinstance(g,list) or not g for g in groups):
        raise ValueError('按装配实例列全移动与静止两组')
    names=[_name(i) for g in groups for i in g]
    if len(set(names))!=len(names) or not isinstance(bodies,dict) or set(bodies)!=set(names):
        raise ValueError('每个实例须且只能归入一组')
    s=spec.get('engagement',[])
    if not isinstance(s,list):raise ValueError('逐项列出独立搭接约束')
    reqs=list(map(_engagement,s))
    if len({q['id'] for q in reqs})!=len(reqs):raise ValueError('约束名称重复')
    if 'shown' in spec:_shown(spec['shown'])
    n=direction(spec.get('axis'))
    for b in bodies.values():_geometry(b)
    faces={i:list(_faces(bodies[i],n)) for i in names}
    out['axis']=list(n)
    out['current_mm']=_gap(spec.get('gap'),groups,faces,n)
    _row(out,_stops(groups,faces,n),reqs)
    if not out['issues']:_check_pairs(out,bodies,groups,n)
    _finish(out,spec)
    return out
