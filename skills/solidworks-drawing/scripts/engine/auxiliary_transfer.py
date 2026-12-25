"""Recover an isolated plane's aligned true shape from a trace and a footprint.

All views are registered at the same scale, X right and Y up. Transfer
depth with the *signed* camera. A silhouette and equal lengths cannot
distinguish two mirrored recesses. Nothing here infers which side of a
physical part is visible through other material.
"""
from math import dist,hypot
from projection_frame import AXES,aligned_basis,basis,dot,_cross
from projection_intervals import number,xy
from view_envelope import _reduce,_area


def _sub(a,b):
    return tuple(x-y for x,y in zip(a,b))


def _unit(a):
    size=hypot(*a)
    if size<1.e-10:raise ValueError('投影方向不能为零')
    return tuple(x/size for x in a)


def _point(view,p):
    x,y=basis(view)[:2]
    return tuple(p[0]*a+p[1]*b for a,b in zip(x,y))


def _ring(pts,eps):
    if not isinstance(pts,list) or not 3<=len(pts)<=100:
        raise ValueError('沿同一斜面顺序给三至一百个顶点，不重复起点')
    shape=list(map(xy,pts))
    if any(dist(a,b)<=2*eps for i,a in enumerate(shape) for b in shape[:i]):
        raise ValueError('有重合顶点或位置差小于分辨率')
    def side(a,b,p):
        x,y=_sub(b,a)
        h,k=_sub(p,a)
        return (x*k-h*y)/dist(a,b)
    def between(a,b,c):
        return dot(_sub(a,c),_sub(b,c))<=0
    edges=list(zip(shape,shape[1:]+shape[:1]))
    for i,(a,b) in enumerate(edges):
        c=shape[i-1]
        if abs(side(a,b,c))<=eps and not between(c,b,a):raise ValueError('轮廓沿原边折返')
        for j,(c,d) in enumerate(edges[:i]):
            if i-j in (1,len(edges)-1):continue
            cuts=side(a,b,c)*side(a,b,d)<0 and side(c,d,a)*side(c,d,b)<0
            if cuts or any(abs(side(p,q,r))<=eps and between(p,q,r)
                           for p,q,r in ((a,b,c),(a,b,d),(c,d,a),(c,d,b))):
                raise ValueError('斜面轮廓自交或台阶难以区分')
    if abs(_area(shape))<=eps*eps:raise ValueError('轮廓面积不确定')
    return shape


def _marks(points):
    if (not isinstance(points,dict) or len(points)>96 or
            not all(isinstance(k,str) and k.strip() for k in points)):
        raise ValueError('用一致的要素名称配对孔心或其他已确认点')
    return {k:xy(v) for k,v in points.items()}


def _compare(target,option,eps):
    """Allow translation, cyclic shifts and traversal reversal, never reflection."""
    a,b=[_reduce(list(r['outline']),eps) for r in (target,option)]
    if len(a)!=len(b):return dict(matches=False,reason='different_corners')
    if target['marks'].keys()!=option['marks'].keys():
        return dict(matches=False,reason='unpaired_landmarks')
    best=None
    for ring in (b,b[::-1]):
        for i in range(len(a)):
            pairs=list(zip(a,ring[i:]+ring[:i]))
            offsets=[_sub(p,q) for p,q in pairs]
            delta=tuple((min(v)+max(v))/2 for v in zip(*offsets))
            error=max(dist(r,delta) for r in offsets)
            if best is None or error<best[0]:best=error,delta
    error,delta=best
    bad=[k for k,p in target['marks'].items() if dist(_sub(p,option['marks'][k]),delta)>eps]
    return dict(matches=error<=eps and not bad,max_corner_error=error,add_to_option=delta,
                offset_landmarks=bad)


def _projected(parent,eye,points,marks):
    camera,_=aligned_basis(parent,eye)
    def read(p):return tuple(dot(p,k) for k in camera[:2])
    frame=dict(zip(('right','up','eye'),camera))
    frame['arrow_in_parent']=[-dot(camera[2],v) for v in basis(parent)[:2]]
    return (dict(outline=list(map(read,points)),
                 marks={n:read(p) for n,p in marks.items()}),frame,camera)


def _secondary(item,method,eps,issues):
    """Use two registered principal projections to obtain the edge view first."""
    from folded_projection import _face
    if {'trace','aligned_at','arrow'}&set(item):raise ValueError('两次换面时分别给两次方向')
    parent,source=item['parent'],item['source']
    directions=item.get('passes')
    if not isinstance(directions,list) or len(directions)!=2:
        raise ValueError('需要两次换面的投射依据')
    a,b=(_ring(item[k],eps) for k in ('parent_outline','outline'))
    aa,bb=(_marks(item.get(k,{})) for k in ('parent_marks','marks'))
    if len(a)!=len(b) or aa.keys()!=bb.keys():raise ValueError('两视图须配对同一组角点和孔心')
    errors=[]
    pn=basis(parent)[2]
    def pair(left,right):
        # Retain the first view unchanged. The second contributes depth only.
        p=_point(parent,left)
        q=_point(source,right)
        pt=tuple(x+dot(q,pn)*u for x,u in zip(p,pn))
        errors.append(dist(right,[dot(pt,r) for r in basis(source)[:2]]))
        return pt
    xyz=list(map(pair,a,b))
    marks={k:pair(aa[k],bb[k]) for k in aa}
    if max(errors)>eps:return dict(issues=['paired_points_conflict'],max_error=max(errors))
    plane,problem=_face(xyz,eps)
    if problem:return dict(issues=[problem])
    n=plane['normal_unsigned']
    if any(abs(dot(n,_sub(p,xyz[0])))>eps for p in marks.values()):
        return dict(issues=['off_plane_landmark'])
    span=max(dist(x,y) for i,x in enumerate(xyz) for y in xyz[:i])
    if min(abs(dot(n,pn)),hypot(*(dot(n,k) for k in basis(parent)[:2])))*span<=2*eps:
        return dict(issues=['check_principal_face_or_trace'])
    def direct(spec,view,axis):
        if not isinstance(spec,dict) or set(spec) not in ({'arrow'},{'side'}):
            raise ValueError('每次给母图内的投射箭头或指向对齐视图所在侧的向量')
        screen=tuple(dot(axis,r) for r in basis(view)[:2])
        if 'side' in spec:
            if not method:raise ValueError('判断换面方位须先确认投影法')
            d=_unit(xy(spec['side']))
            c=dot(screen,d)*(1 if method=='third' else -1)
            if abs(c)*span<=eps:raise ValueError('视图所在侧不清楚')
        else:
            d=_unit(xy(spec['arrow']))
            c=-dot(screen,d)
            if abs(screen[0]*d[1]-screen[1]*d[0])*span>eps:
                raise ValueError('给定箭头与换面所需方向不符')
        return axis if c>0 else tuple(-x for x in axis)
    eye1=direct(directions[0],parent,_cross(n,pn))
    edge,first,intermediate=_projected(parent,eye1,xyz,marks)
    stations=edge['outline']
    start,end=max(((p,q) for i,p in enumerate(stations) for q in stations[:i]),
                  key=lambda pair:dist(*pair))
    u=_unit(_sub(end,start))
    offsets=[abs(dot(_sub(p,start),(-u[1],u[0]))) for p in stations]
    if max(offsets)>eps:return dict(issues=['first_projection_not_edge_on'])
    eye2=direct(directions[1],intermediate,n)
    face,frame,_=_projected(intermediate,eye2,xyz,marks)
    reverse,_,_=_projected(intermediate,tuple(-x for x in eye2),xyz,marks)
    return dict(issues=issues,frame=frame,model_vertices=xyz,max_pair_error=max(errors),
                intermediate=dict(frame=first,trace=[start,end],vertices=stations,
                                  marks=edge['marks'],max_trace_error=max(offsets)),
                true_area=abs(_area(face['outline'])),true_shape=face,
                same_from_reverse=_compare(face,reverse,eps)['matches']),reverse


def _primary(item,method,eps,issues):
    parent,source=item['parent'],item['source']
    if not isinstance(item['trace'],(list,tuple)) or len(item['trace'])!=2:
        raise ValueError('须给整个面的积聚线两端')
    a,b=map(xy,item['trace'])
    length=dist(a,b)
    if length<=4*eps:raise ValueError('积聚线无法定向')
    u=_unit(_sub(b,a))
    normal=(-u[1],u[0])
    if 'aligned_at' in item and not method:
        raise ValueError('按图面方位推定观察方向前须明确投影法')
    sign=None
    if 'aligned_at' in item:
        side=dot(normal,_sub(xy(item['aligned_at']),a))
        if abs(side)<=2*eps:raise ValueError('不能判别辅助投影位于哪一侧')
        sign=(1 if side>0 else -1)*(1 if method=='third' else -1)
    if 'arrow' in item:
        arrow=_unit(xy(item['arrow']))
        if abs(dot(arrow,u))*length>eps:raise ValueError('投射箭头必须垂直积聚线')
        actual=-1 if dot(normal,arrow)>0 else 1
        if sign is not None and sign!=actual:issues.append('arrow_placement_conflict')
        sign=actual
    if sign is None:raise ValueError('给定投射箭头，或确认未移位的辅助视图方位')
    eye=_point(parent,[sign*d for d in normal])
    org=_point(parent,a)
    ray=basis(source)[2]
    den=dot(ray,eye)
    if abs(den)*length<=2*eps:
        raise ValueError('所给轮廓也积聚成线，须换视图或做二次辅助投影')
    def lift(p):
        origin=_point(source,p)
        t=dot(eye,_sub(org,origin))/den
        return tuple(s+t*d for s,d in zip(origin,ray))
    xyz=list(map(lift,_ring(item['outline'],eps)))
    marks={k:lift(p) for k,p in _marks(item.get('marks',{})).items()}
    direction=_point(parent,u)
    def along(p):return dot(direction,_sub(p,org))
    ts=list(map(along,xyz))
    if abs(min(ts))>eps or abs(max(ts)-length)>eps:
        issues.append('trace_span_conflict')
    if any(along(p)<-eps or along(p)>length+eps for p in marks.values()):
        issues.append('landmark_out_of_span')
    face,frame,_=_projected(parent,eye,xyz,marks)
    reverse,_,_=_projected(parent,tuple(-x for x in eye),xyz,marks)
    return dict(issues=issues,frame=frame,model_vertices=xyz,
                true_area=abs(_area(face['outline'])),true_shape=face,
                same_from_reverse=_compare(face,reverse,eps)['matches']),reverse


def evaluate(item):
    if set(item)-{'id','kind','parent','source','trace','outline','marks','resolution',
                  'method','aligned_at','arrow','options','units','principal',
                  'parent_outline','parent_marks','passes'}:
        raise ValueError('真形核对应给积聚线、投影轮廓和投射依据')
    parent,source=item['parent'],item['source']
    if (not all(isinstance(v,str) and v in AXES for v in (parent,source)) or
            abs(AXES[parent][2])==abs(AXES[source][2])):
        raise ValueError('积聚线和轮廓来自不同轴向的两个基本视图')
    units=item.get('units','mm')
    eps=number(item.get('resolution',1.e-5))
    if not eps>0 or units not in ('mm','px'):raise ValueError('核实坐标单位和分辨率')
    issues=[]
    evidence=None
    method=item.get('method')
    if 'method' in item and method not in ('first','third'):raise ValueError('投影法无效')
    if 'principal' in item:
        from projection_method import evaluate as identify
        data=item['principal']
        if not isinstance(data,dict) or set(data)-{'views','symbol','y_down'}:
            raise ValueError('仅给对齐的主视图和其他基本视图同名点，或投影法标记')
        evidence=identify(dict(data,resolution=eps,**(dict(method=method) if method else {})))
        if evidence['issues']:
            return dict(issues=['principal_conflict'],principal=evidence)
        method=evidence.get('method')
    operation=_secondary if {'parent_outline','parent_marks','passes'}&set(item) else _primary
    result=operation(item,method,eps,issues)
    if isinstance(result,dict):return result
    output,reverse=result
    output.update(units=units)
    if evidence:output.update(principal=evidence)
    if method:output.update(method=method)
    if 'options' not in item:return output
    issues=output['issues']
    face=output['true_shape']
    options=item['options']
    if (not isinstance(options,dict) or not 1<=len(options)<=32 or
            not all(isinstance(k,str) and k.strip() for k in options)):
        raise ValueError('请分组给出一至三十二个独立轮廓')
    comparisons={}
    for name,row in options.items():
        if not isinstance(row,dict) or set(row)-{'outline','marks'}:raise ValueError('候选只给轮廓和对应点')
        observed=dict(outline=_ring(row['outline'],eps),marks=_marks(row.get('marks',{})))
        direct=_compare(face,observed,eps)
        opposite=_compare(reverse,observed,eps)
        comparisons[name]=dict(direct,reverse_matches=opposite['matches'])
    output.update(comparisons=comparisons,matches=[k for k,r in comparisons.items() if r['matches']])
    if not output['matches']:issues.append('no_matching_face')
    elif len(output['matches'])>1:issues.append('multiple_matching_faces')
    if any(r.get('reason')=='unpaired_landmarks' for r in comparisons.values()):
        issues.append('unpaired_landmarks')
    if not issues:output['candidate']=output['matches'][0]
    return output
