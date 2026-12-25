"""Place required connection dimensions from nominated assembly interfaces.

Each station is a material point of a real flat face. A circular port uses
its end plane along the port and its bore axis across it. An envelope is
reported independently and never discharges a port requirement.
"""
from math import tau, fsum, dist
from section_scope import vector, product
from section_planes import _objects, _internal_trace
from terminal_seat import _extrema
from surface_view import _surface
from axial_verify import _geometry
from projection_intervals import number

_E=1.e-6


def _id(x):
    if not isinstance(x,str) or not x or x!=x.strip():
        raise ValueError('按装配位置赋予独立名称')
    return x


def _face(q,bodies):
    if not isinstance(q,list) or len(q)!=2 or _id(q[0]) not in bodies:
        raise ValueError('给出已放好实例的名称和端面上的内部点')
    p=vector(q[1])
    choices=list(_surface(bodies[q[0]],p))
    if len(choices)!=1:return None,None
    f,n=choices[0]
    return dict(part=q[0],point=list(p),normal=n),f


def _circle(w):
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Circle
    from OCP.TopAbs import TopAbs_EDGE,TopAbs_REVERSED
    from OCP.TopoDS import TopoDS
    sweeps=[]
    for raw in _objects(w,TopAbs_EDGE):
        c=BRepAdaptor_Curve(TopoDS.Edge(raw))
        if c.GetType()!=GeomAbs_Circle:return
        curve=c.Circle()
        p=curve.Location().Coord()
        n=curve.Axis().Direction().Coord()
        if not sweeps:
            axis=n
            center=p
            radius=curve.Radius()
        if dist(p,center)>_E or abs(curve.Radius()-radius)>_E:return
        sweep=(c.LastParameter()-c.FirstParameter())*product(n,axis)
        sweeps.append(-sweep if raw.Orientation()==TopAbs_REVERSED else sweep)
    if abs(abs(fsum(sweeps))-tau)>1.e-7:return
    return center,radius


def _axis(f):
    from OCP.TopAbs import TopAbs_WIRE
    from OCP.BRepTools import BRepTools
    rim=BRepTools.OuterWire_s(f)
    if rim.IsNull():return
    rings=[]
    for w in _objects(f,TopAbs_WIRE):
        if w.IsSame(rim) or _internal_trace(w):continue
        hole=_circle(w)
        if hole is None:return
        rings.append(hole)
    # Do not consider a bolt hole, a fillet or an eccentric opening to be
    # the connection axis. Non-annular ends need independent registration.
    ring=_circle(rim)
    if not ring or len(rings)!=1:return
    center,r=rings[0]
    if r<=_E or r>=ring[1]-_E or dist(center,ring[0])>_E:return
    return dict(center=list(center),outer_diameter_mm=ring[1]*2,
                rim_diameter_mm=r*2)


def _envelope(bodies,n):
    low=[];high=[]
    for k,b in bodies.items():
        a,c=_extrema(b,n)
        low.append((number(a),k))
        high.append((number(c),k))
    a=min(low)[0]
    b=max(high)[0]
    return dict(value_mm=b-a,low_mm=a,high_mm=b,
        low_parts=sorted(k for x,k in low if abs(x-a)<=_E),
        high_parts=sorted(k for x,k in high if abs(x-b)<=_E))


def _links(spec):
    for name in ('ports','bases'):
        group=spec.get(name)
        if not isinstance(group,dict) or not group:
            raise ValueError('分别列出功能接口与定位基面')
        for k in group:_id(k)
    keys=[(a,b) for a in spec['bases'] for b in spec['ports']]
    if 'locate' not in spec:return keys
    refs=spec['locate']
    if (not isinstance(refs,list) or not refs or any(not isinstance(t,list)
            or tuple(t) not in keys for t in refs)
            or len(set(map(tuple,refs)))!=len(refs)):
        raise ValueError('每一项指定一个明确的基面和接口')
    return list(map(tuple,refs))


def _check(spec,out,links):
    used=set()
    shown=spec.get('shown')
    if not isinstance(shown,list):raise ValueError('原图数据须逐条提供起点与目标')
    want={(r['base'],r['port']):r for r in out['dimensions']}
    for row in shown:
        if not isinstance(row,dict) or 'base' not in row or 'value_mm' not in row:
            raise ValueError('给出测量基面与实测值')
        base=_id(row['base'])
        size=number(row['value_mm'])
        if base not in spec['bases'] or size<=0:raise ValueError('核实基面或读回尺寸')
        if row.get('target')=='overall':
            if set(row)!={'base','value_mm','target'}:raise ValueError('外形尺寸独立核对')
            if base not in out['overall']:continue
            if abs(size-out['overall'][base]['value_mm'])>_E:
                out['issues'].append(base+':check_overall')
            continue
        if set(row)!={'base','port','value_mm','target'} or row['target'] not in ('axis','end','edge'):
            raise ValueError('分别指定端面、轴线或实际孔边')
        key=base,_id(row['port'])
        if key not in links:raise ValueError('图上项目不在已确认的定位清单内')
        if key not in want:continue
        label='/'.join(key)
        if key in used:
            out['issues'].append(label+':duplicate')
            continue
        used.add(key)
        r=want[key]
        if r['target']!=row['target']:
            out['issues'].append(label+':wrong_target')
        elif abs(r['value_mm']-size)>_E:
            out['issues'].append(label+':check_distance')
        else:continue
        out['proposal'].append(r.copy())
    for key,r in want.items():
        if key not in used:
            out['issues'].append('/'.join(key)+':missing')
            out['proposal'].append(r.copy())


def inspect_solids(spec,bodies):
    if (not isinstance(spec,dict) or spec.get('kind')!='port_dimensions'
            or set(spec)-{'kind','id','bases','ports','locate','shown'}
            or not isinstance(bodies,dict) or not bodies):
        raise ValueError('核对同一装配位置的接口、安装面和外形')
    for k,b in bodies.items():
        _id(k)
        _geometry(b)
    out=dict(id=_id(spec.get('id')),kind=spec['kind'],issues=[],ports={},bases={},
             overall={},dimensions=[],coincident=[],proposal=[])
    links=_links(spec)
    for group in ('bases','ports'):
        for k,ref in spec[group].items():
            info,f=_face(ref,bodies)
            if not info:
                out['issues'].append(group+'/'+k+':confirm_plane')
                continue
            if group=='ports':
                evidence=_axis(f)
                if not evidence:
                    out['issues'].append(group+'/'+k+':confirm_annular_port')
                    continue
                info.update(evidence)
            else:
                out['overall'][k]=_envelope(bodies,info['normal'])
            out[group][k]=info
    for a,b in links:
        if a not in out['bases'] or b not in out['ports']:continue
        ref=out['bases'][a]
        tip=out['ports'][b]
        n=ref['normal']
        sign=product(n,tip['normal'])
        if abs(sign)<1.e-9:target='axis'
        elif dist(n,[v*(1 if sign>0 else -1) for v in tip['normal']])<1.e-9:
            target='end'
        else:
            out['issues'].append(a+'/'+b+':oblique')
            continue
        delta=product(tip['center'],n)-product(ref['point'],n)
        if abs(delta)<_E:
            out['coincident'].append([a,b])
            continue
        out['dimensions'].append(dict(base=a,port=b,target=target,value_mm=abs(delta)))
    if 'shown' in spec:_check(spec,out,links)
    return out
