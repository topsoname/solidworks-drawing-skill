"""Match a trimmed intersection of two cylindrical faces for half sections.

When the smaller tube lies strictly within the shadow of the larger tube,
each generator of the smaller one meets the larger one twice, on separate
closed branches. Face IDs, branch and actual trim distinguish them. The
seam of a periodic curve is not a physical endpoint.
"""
from math import dist,isfinite,sqrt
from association_guard import require
from turret_reproject import dot,unit


def _add(p,q,t=1.):
    return tuple(x+t*y for x,y in zip(p,q))


def _orth(p,u):
    return _add(p,u,-dot(p,u))


def _norm(p):
    return sqrt(dot(p,p))


def axes(first,second):
    """Parameters in model mm. Surface vectors may be scaled or reversed."""
    for f in (first,second):
        p=f.get('props') or ()
        require(f['code'][0]==4002 and len(p)>=7 and all(map(isfinite,p[:7]))
                and p[6]>.003 and _norm(p[3:6])>1.e-9,
                '非常规边界需要两个真实的非退化圆柱邻面')
    a,b=sorted((first['props'],second['props']),key=lambda p:-p[6])
    u,v=unit(a[3:6]),unit(b[3:6])
    w=_orth(v,u)
    ww=dot(w,w)
    require(ww>1.e-6,'平行或近乎平行的圆柱交线另核')
    q=_add(b[:3],v,dot(_add(a[:3],b[:3],-1.),w)/ww)
    delta=_orth(_add(q,a[:3],-1.),u)
    require(_norm(delta)+b[6]<a[6]-.002,'圆柱交线可能相切、分叉或首尾相连')
    return dict(q=q,u=u,v=v,w=w,ww=ww,delta=delta,R=a[6],r=b[6])


def _hit(frame,radial,side):
    """Unique point on one signed branch in a known radial direction."""
    base=_add(frame['q'],radial,frame['r'])
    y=_add(frame['delta'],_orth(radial,frame['u']),frame['r'])
    k=dot(y,frame['w'])
    rho=frame['ww']*(frame['R']**2-dot(y,y))
    require(rho>0,'圆柱交线缺少独立分支')
    t=(-k+side*sqrt(k*k+rho))/frame['ww']
    return _add(base,frame['v'],t)


def _on(edge,p):
    point=edge.GetClosestPointOn(*(x*.001 for x in p))
    require(point is not None and len(point)>=3 and all(map(isfinite,point[:3])),
            '未能从实际裁剪边读到最近点')
    separation=dist(tuple(x*1000 for x in point[:3]),p)
    require(separation<=.001 or separation>=.003,'交线分支落点不清')
    return separation<=.001


def _metres(p):
    return tuple(x*.001 for x in p)


def border(edge,call,first,second,a,b):
    """Closed component, or two endpoints plus a point on the retained arc."""
    frame=axes(first,second)
    q,u,v=frame['q'],frame['u'],frame['v']
    radial=[]
    side=None
    for point in (a,b):
        p=tuple(x*1000 for x in point)
        d=_add(p,q,-1.)
        branch=1 if dot(d,v)>0 else -1
        require(side is None or side==branch,'交线两端落在不同分支')
        side=branch
        normal=_orth(d,v)
        require(_norm(normal)>.001,'交线端点与轴线重合')
        h=unit(normal)
        require(dist(_hit(frame,h,side),p)<.001,'端点不在两个真实圆柱面上')
        radial.append(h)
    vertices=(call(edge.GetStartVertex),call(edge.GetEndVertex))
    def perp(p):
        return unit(tuple(v[(j+1)%3]*p[(j+2)%3]-v[(j+2)%3]*p[(j+1)%3] for j in range(3)))
    if dist(a,b)<1.e-8:
        require(not any(x is not None for x in vertices),'有真实顶点的闭合交线另核')
        axis=unit(_orth(u,v))
        require(all(_on(edge,_hit(frame,[s*t for t in h],side))
                    for h in (axis,perp(axis)) for s in (-1,1)),'圆柱闭合交线不完整')
        return ('cylinder_loop',_metres(q),_metres(_add(q,v,side*frame['R'])))
    require(all(x is not None for x in vertices),'裁剪交线缺少实体顶点')
    mid=_add(*radial)
    direction=unit(mid) if _norm(mid)>1.e-8 else perp(radial[0])
    test=[_hit(frame,tuple(s*x for x in direction),side) for s in (1,-1)]
    selected=[p for p in test if _on(edge,p)]
    require(len(selected)==1,'无法判别实际保留的圆柱交线段')
    return ('cylinder_arc',a,b,_metres(selected[0]))
