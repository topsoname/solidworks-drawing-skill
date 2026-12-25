"""Read relative stations in a parallel axonometric exercise.

Absolute pixel spans are never model dimensions. A projected corner alone
has one unconstrained 3D component. Reuse a station only when a physical
plane or a known direction supplies it, never to obtain a preferred answer.
"""
from fractions import Fraction
from math import hypot,isfinite
from axial_stack import _cycle,_limits

AXES='XYZ'


def _name(x):
    if not isinstance(x,str) or not x or x!=x.strip():
        raise ValueError('角点和已确认的坐标位置须有名称')
    return x


def _pair(x):
    if not isinstance(x,(tuple,list)) or len(x)!=2 or any(
            type(z) not in (float,int) or not isfinite(z) or abs(z)>1.e8 for z in x):
        raise ValueError('须给出同一幅图上有限的二维坐标或方向')
    return tuple(Fraction(str(q)) for q in x)


def _det(p,q):
    return p[0]*q[1]-p[1]*q[0]


def _frame(axes):
    if not isinstance(axes,dict) or set(axes)!=set(AXES):
        raise ValueError('从同一幅平行投影取得 X、Y、Z 三个正方向')
    basis=[_pair(axes[k]) for k in AXES]
    lengths=[Fraction(str(hypot(*p))) for p in basis]
    if min(lengths)<1.e-6:raise ValueError('坐标轴缺少方向')
    n=[_det(basis[i-2],basis[i-1]) for i in range(3)]
    if any(abs(n[i])<lengths[i-2]*lengths[i-1]/12 for i in range(3)):
        raise ValueError('两轴近乎平行，须改用其他视图')
    return basis,lengths,n


def _read(points,basis,lengths,n,error):
    if not isinstance(points,dict) or not 2<=len(points)<=96:
        raise ValueError('每组需要 2 至 96 个同图角点')
    labels={}
    edges=[]
    for key,p in points.items():
        if not isinstance(p,dict) or set(p)!={'xy','at'}:
            raise ValueError('按图像位置和三个已知站位给出角点')
        if not isinstance(p['at'],list) or len(p['at'])!=3:
            raise ValueError('各角点按 X、Y、Z 标出所在位置，未知位置另起名称')
        tags=tuple((i,_name(name)) for i,name in enumerate(p['at']))
        labels[_name(key)]=tags
        pos=_pair(p['xy'])
        # For a screen point p = sum(e_i*x_i), let t_i = x_i/n_i
        # with n the null vector of the parallel projection. Then
        # det(p,e_k) = n_i*n_j*(t_j - t_i) for cyclic i,j,k.
        # Each common station is the same node. The three strips enclose
        # the full reading disk. Feasibility is necessary, not sufficient.
        for k in range(3):
            i,j=k-2,k-1
            s=n[i]*n[j]
            center=_det(pos,basis[k])/s
            margin=error*lengths[k]/abs(s)
            edges.extend([(tags[i],tags[j],center+margin,key),
                          (tags[j],tags[i],-center+margin,key)])
    nodes=dict.fromkeys(t for tags in labels.values() for t in tags)
    return labels,nodes,edges


def _queries(raw,labels):
    if not isinstance(raw,list) or not 1<=len(raw)<=128:
        raise ValueError('须给出待独立复核的方向')
    seen=set()
    for check in raw:
        if not isinstance(check,dict) or not {'a','b','axis'}<=set(check)<={'a','b','axis','expect'}:
            raise ValueError('每条按起点、终点、方向给出，可加待检验的相对次序')
        a,b=_name(check['a']),_name(check['b'])
        if a not in labels or b not in labels or a==b:raise ValueError('须给出两个不同的已知点')
        axis=_name(check['axis'])
        if axis not in tuple(AXES):raise ValueError('待核方向应为 X、Y 或 Z')
        i=AXES.index(axis)
        u,v=labels[a][i],labels[b][i]
        if u==v:raise ValueError('不能用输入时已假定相同的位置来证明等位')
        if (i,min(a,b),max(a,b)) in seen:raise ValueError('相同位置和方向只核对一次')
        seen.add((i,min(a,b),max(a,b)))
        if 'expect' in check and check['expect'] not in ('equal','positive','negative'):
            raise ValueError('待查相对次序无效')
        yield check,i,u,v


def evaluate(item):
    """Return independent signed bounds along the projected unit axes.

    Pixel error is a radius around each observed point. Include the effect
    of frame reading uncertainty in this allowance. Intervals containing
    zero do not certify equality and must not close an unidentified slot.
    """
    if set(item)-{'id','kind','axes','points','error_px','checks'}:
        raise ValueError('轴测题只读相对位置，须单独核实投影法和图像误差')
    basis,lengths,n=_frame(item.get('axes'))
    error=item.get('error_px')
    if type(error) not in (int,float) or not isfinite(error) or not 0<error<1.e5:
        raise ValueError('须给出包括读点和轴向不确定性在内的像素误差上界')
    labels,nodes,edges=_read(item.get('points'),basis,lengths,n,Fraction(str(error)))
    checks=list(_queries(item.get('checks'),labels))
    result=dict(issues=[],units='axis_image_px',results=[],error_px=error)
    conflict=_cycle(nodes,edges)
    if conflict:
        result['issues'].append('incompatible_stations')
        result['recheck_points']=conflict['relations']
        return result
    cache={}
    def upper(a,b):
        if a not in cache:cache[a]=_limits(nodes,edges,a)
        return cache[a].get(b)
    for query,i,a,b in checks:
        row=dict(query)
        result['results'].append(row)
        hi=upper(a,b)
        if hi is None:
            row['status']='unknown_depth'
        else:
            factor=lengths[i]*n[i]
            low,high=sorted((-upper(b,a)*factor,hi*factor))
            row['range_px']=[float(low),float(high)]
            if low>0:row['order']='positive'
            elif high<0:row['order']='negative'
            else:row['order']='unresolved'
            expect=query.get('expect')
            if row['order']=='unresolved':row['status']='read_closer'
            elif expect and expect!=row['order']:row['status']='order_conflict'
            else:row['status']='separated'
        if row['status']!='separated' and row['status'] not in result['issues']:
            result['issues'].append(row['status'])
    affected={row[k] for row in result['results'] if row['status']!='separated' for k in ('a','b')}
    if affected:result['recheck_points']=sorted(affected)
    return result
