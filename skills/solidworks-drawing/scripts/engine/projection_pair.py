"""Transfer an isolated polygon or segment to the missing principal view.

Use the signed axes of the actual views, independent of where they sit on
the sheet. A key redrawn with a different given is withheld, even if it
happens to give the same numerical answer. This is not a visibility solver.
"""
from math import dist, hypot
from auxiliary_transfer import _point, _ring, _compare
from folded_projection import _face
from projection_frame import AXES,basis,dot
from projection_intervals import number,xy


def _project(view,p):
    return tuple(dot(p,d) for d in basis(view)[:2])


def _axis(v):
    if not isinstance(v,str) or v not in AXES:raise ValueError('须区分实际的六个基本视图方向')
    return abs(AXES[v][2])


def _parse(data,eps):
    if not isinstance(data,dict) or len(data)!=2 or len(set(map(_axis,data)))!=2:
        raise ValueError('须给两个不同轴向的已知视图')
    raw={}
    for view,r in data.items():
        if not isinstance(r,dict) or set(r) not in ({'vertices'},{'trace'}):
            raise ValueError('给同名顶点列或完整积聚线，不得塞入第三投影')
        field=next(iter(r))
        points=r[field]
        if not isinstance(points,list) or not 2<=len(points)<=100:
            raise ValueError('须给有序端点或轮廓顶点')
        if len(points)==2:
            pts=list(map(xy,points))
            if dist(*pts)<=2*eps:raise ValueError('线段方向无法确定')
        else:
            if field=='trace':raise ValueError('积聚线只给实际两端')
            pts=_ring(points,eps)
        raw[view]=(field,pts)
    sizes=[len(p) for k,p in raw.values() if k=='vertices']
    if not sizes or len(sizes)==1 and sizes[0]<3 or len(set(sizes))!=1:
        raise ValueError('两组同名点依次对应。积聚线必须配合一个完整平面轮廓')
    return raw


def _scaled(raw):
    """Normalise one uniform print scale. Preserve every signed direction."""
    offsets={k:tuple(map(min,zip(*pts))) for k,(_,pts) in raw.items()}
    local={k:[(x-offsets[k][0],y-offsets[k][1]) for x,y in pts]
           for k,(_,pts) in raw.items()}
    scale=number(max(max(p) for pts in local.values() for p in pts))
    return {k:[(x/scale,y/scale) for x,y in pts] for k,pts in local.items()},scale


def _cycles(groups):
    # A polygon may start anywhere and run either way, but corresponding
    # corners must change order TOGETHER. A trace has no prescribed start.
    ring=next(p for k,p in groups.values() if k=='vertices')
    n=len(ring)
    for j in range(n):
        for sign in ((1,-1) if n>2 else (1,)):
            yield {v:sorted(p) if f=='trace' else [p[(j+sign*i)%n] for i in range(n)]
                   for v,(f,p) in groups.items()}


def _input(spec):
    if (not isinstance(spec,dict) or set(spec)-{'given','target','resolution','divide'} or
            'given' not in spec or 'target' not in spec):
        raise ValueError('须在看答案前登记两投影、待求方向及可选分辨率和分点比')
    eps=number(spec.get('resolution',1.e-6))
    if eps<=0:raise ValueError('分辨率须为正')
    raw=_parse(spec['given'],eps)
    if _axis(spec['target']) in map(_axis,raw):raise ValueError('第三视图轴向与已给投影重复')
    if 'divide' in spec and (any(len(p)!=2 for _,p in raw.values()) or min(xy(spec['divide']))<=0):
        raise ValueError('只对指定线段按起点至分点、分点至终点的正数比内分')
    return raw,eps


def family(spec):
    """Tiny changes of scale or point order do not turn the exercise into a new one."""
    raw,_=_input(spec)
    scaled,_=_scaled(raw)
    groups={v:(f,scaled[v]) for v,(f,_) in raw.items()}
    def key(candidate):
        return [(v,raw[v][0],[(round(a,6),round(b,6)) for a,b in candidate[v]]) for v in sorted(raw)]
    return spec['target'],min(map(key,_cycles(groups)))


def compare_source(spec,key_given):
    """Compare the KNOWN geometry only. Input registration is not an answer."""
    raw,eps=_input(spec)
    key=_parse(key_given,0.)
    if raw.keys()!=key.keys() or any(raw[v][0]!=key[v][0] or
            len(raw[v][1])!=len(key[v][1]) for v in raw):
        return {'matches':False,'reason':'different_input_geometry'}
    a,scale=_scaled(raw)
    b,_=_scaled(key)
    tol=max(1.e-8,eps/scale)
    mismatch=[]
    for v,(f,r) in raw.items():
        if f!='trace':continue
        # Reversing the endpoints is harmless. Changing the slope is not.
        def tilt(pts):
            (x,y),(u,w)=pts
            return (u-x)*(w-y) if min(abs(u-x),abs(w-y))>2*tol else 0
        if tilt(a[v])*tilt(b[v])<0:mismatch.append(v)
    if mismatch:return dict(matches=False,reason='opposite_trace_slope',views=mismatch)
    groups={v:(f,b[v]) for v,(f,_) in key.items()}
    def errors(order):
        result={}
        for v,(f,_) in raw.items():
            if f=='trace':
                err=min(max(dist(p,q) for p,q in zip(a[v],seq)) for seq in (b[v],b[v][::-1]))
            else:err=max(dist(p,q) for p,q in zip(a[v],order[v]))
            result[v]=err
        return result
    chosen=min(map(errors,_cycles(groups)),key=lambda e:max(e.values()))
    bad=sorted(v for v,gap in chosen.items() if gap>tol)
    return dict(matches=not bad,views=bad,max_delta=max(chosen.values())*scale,
                reason='different_input_geometry' if bad else None)


def _lift(raw,eps):
    first,second=sorted(raw,key=lambda v:(raw[v][0]!='vertices',v))
    a=raw[first][1]
    f,b=raw[second]
    ray=basis(first)[2]
    starts=[_point(first,p) for p in a]
    if f=='vertices':
        depths=[dot(_point(second,p),ray) for p in b]
        result=[tuple(x+y*d for x,y in zip(p,ray)) for p,d in zip(starts,depths)]
        errors=[dist(_project(second,p),q) for p,q in zip(result,b)]
        if max(errors)>eps:return [],dict(issues=['unregistered_projectors'],max_error=max(errors))
        return result,dict(issues=[],max_error=max(errors))
    # Project rays from the known polygon into the edge view and intersect
    # each one with the same FINITE trace. No extrapolation from a fragment.
    q0,q1=b
    u,v=q1[0]-q0[0],q1[1]-q0[1]
    normal=(-v,u)
    den=dot(normal,_project(second,ray))
    if abs(den)<=2*eps:return [],dict(issues=['unresolved_trace'])
    result=[]
    for start in starts:
        projected=_project(second,start)
        depth=dot(normal,tuple(x-y for x,y in zip(q0,projected)))/den
        result.append(tuple(number(x+y*depth) for x,y in zip(start,ray)))
    length=hypot(u,v)
    stations=[dot((u,v),tuple(x-y for x,y in zip(_project(second,p),q0)))/length for p in result]
    error=max(abs(min(stations)),abs(max(stations)-length))
    report=dict(issues=[],trace_span_error=error,transfer_factor=length/abs(den))
    if error>eps:
        report['issues'].append('trace_span_conflict')
        return [],report
    return result,report


def evaluate(item):
    spec={k:v for k,v in item.items() if k not in ('id','kind','shown','key_given')}
    raw,eps=_input(spec)
    vertices,out=_lift(raw,eps)
    if 'key_given' in item:
        out['key_source']=compare_source(spec,item['key_given'])
        if not out['key_source']['matches']:out['issues'].append('changed_given')
    if not vertices:return out
    view=item['target']
    shape=[_project(view,p) for p in vertices]
    out['target']=view
    if len(vertices)>2:
        face,problem=_face(vertices,eps)
        if problem:
            out['issues'].append(problem)
            return out
        out['normal_unsigned']=face['normal_unsigned']
        if abs(dot(face['normal_unsigned'],basis(view)[2]))*max(dist(vertices[0],p) for p in vertices)<=eps:
            out['edge_on']=True
    elif 'divide' in item:
        a,b=map(number,item['divide'])
        t=a/number(a+b)
        p=[number(x+(y-x)*t) for x,y in zip(*vertices)]
        out['division']=dict(fraction=t,model=p,points={k:_project(k,p) for k in (*raw,view)})
    out.update(model_vertices=vertices,projection=shape)
    if 'shown' in item:
        if len(vertices)==2 or out.get('edge_on'):
            pts=item['shown']
            if not isinstance(pts,list) or len(pts)!=2:raise ValueError('积聚投影或线段给两个外端点')
            a,b=max(((p,q) for p in shape for q in shape),key=lambda e:dist(*e))
            u,v=map(xy,pts)
            error=min(max(dist(a,p),dist(b,q)) for p,q in ((u,v),(v,u)))
            result=dict(matches=error<=eps,max_corner_error=error)
        else:
            result=_compare(dict(outline=shape,marks={}),dict(outline=_ring(item['shown'],eps),marks={}),eps)
            if result['matches'] and hypot(*result['add_to_option'])>eps:
                result.update(matches=False,reason='unregistered_answer')
        out['comparison']=result
        if not result['matches']:out['issues'].append('changed_projection')
    return out
