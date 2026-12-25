"""Two successive changes of projection plane about a registered edge.

The first auxiliary plane is vertical and parallel to AB. The second is
normal to AB. Directional questions use *model* handedness, never a visual
90-degree turn on the unfolded page, which can itself be reflected.
"""
from math import atan2, cos, degrees, dist, fsum, hypot, sin
from projector_marks import registered

from folded_projection import _frame, _point, _allowed, _unit, _cross, _delta, _dot
from plane_projection import _raw
from projection_intervals import number


def _move(p,d,k):
    return tuple(number(x+k*t) for x,t in zip(p,d))


def _angle(u,v):
    return degrees(atan2(hypot(*_cross(u,v)),_dot(u,v)))


def _fold(points,ends,offsets,sides):
    a,b=[points[k] for k in ends]
    direction=_delta(a,b)
    h=hypot(*direction[:2])
    u=_unit(direction[:2]) if h else (1.,0.)
    n=(-sides[0]*u[1],sides[0]*u[0])
    # Q1 transfers height from the original elevation. Its line of fold
    # is exactly parallel to the retained plan segment.
    d1=_dot(n,a[:2])+offsets[0]
    heights={k:d1-_dot(n,p[:2]) for k,p in points.items()}
    first={k:_move(p[:2],n,heights[k]+p[2]) for k,p in points.items()}
    along=_unit(_delta(first[ends[0]],first[ends[1]]))
    p0=first[ends[0]]
    N=tuple(t*sides[1] for t in along)
    d2=_dot(p0,N)+offsets[1]
    # The perpendicular distance to the *first* replacement plane is the
    # transferred coordinate. No absolute value is valid for a crossing.
    second={k:_move(p,N,d2-_dot(p,N)+heights[k]) for k,p in first.items()}
    if (abs(dist(*(first[k] for k in ends))-hypot(*direction))>1.e-7 or
            dist(*(second[k] for k in ends))>1.e-7):
        raise ValueError('换面后首视图未实长或端视未积聚，核对坐标尺度')
    return dict(first=first,end=second,folds=[dict(normal=n,station_mm=d1),
                                      dict(normal=N,station_mm=d2)])


def _ray(ends,unit,point):
    base=ends[0]
    v=_delta(base,point)
    return _delta(_move(base,unit,_dot(unit,v)),point)


def _fit(vectors,u,eps):
    """Line fit through the projected common edge. Keep the oriented half-face."""
    e=_unit(vectors[0])
    v=_cross(u,e)
    plane=[(_dot(r,e),_dot(r,v)) for r in vectors]
    diag=fsum(x*x-y*y for x,y in plane)
    off=fsum(2*x*y for x,y in plane)
    if hypot(diag,off)<eps*eps:return
    t=.5*atan2(off,diag)
    guide=tuple(x*cos(t)+y*sin(t) for x,y in zip(e,v))
    if min(_dot(q,guide) for q in vectors)<=eps:return
    return guide, max(abs(_dot(_cross(q,guide),u)) for q in vectors)


def _faces(groups,points,ends,d,eps,out):
    if not isinstance(groups,list) or len(groups)!=2:raise ValueError('沿公共棱指定两组面内点')
    seen=set()
    fitted=[]
    for g in groups:
        if (not isinstance(g,list) or not g or any(type(k)!=str or k not in points for k in g)
                or len(set(g))!=len(g) or seen.intersection(g)):
            raise ValueError('每个面在共同边以外单独给点')
        seen.update(g)
        rows=[_ray(ends,d,points[k]) for k in g]
        if min(hypot(*v) for v in rows)<=eps:
            out['issues'].append('point_on_shared_edge')
            return
        r=_fit(rows,d,eps)
        if r is None:
            out['issues'].append('unspecified_face_side')
            return
        fitted.append((r,rows))
    ((u,a),g1),((v,b),g2)=fitted
    theta=_angle(u,v)
    angles=[_angle(_unit(j),_unit(k)) for j in g1 for k in g2]
    out.update(fit_error_mm=[a,b],sample_deg=[min(angles),max(angles)])
    if max(a,b)>eps:
        out['estimate_deg']=theta
        out['issues'].append('nonplanar')
        return
    out.update(included_deg=theta,plane_angle_deg=min(theta,180-theta))


@registered
def evaluate(job):
    _allowed(job,('id','kind','axis','points','edge','faces','perpendicular','sides',
                  'mm_per_unit','resolution_mm','y_down','offsets_mm'))
    ends=job.get('edge')
    points=job.get('points')
    if (not isinstance(points,dict) or not points or any(
            type(k)!=str or not k.strip() or k!=k.strip() for k in points)
            or not isinstance(ends,list) or len(ends)!=2 or ends[0]==ends[1] or
            any(type(k)!=str or k not in points for k in ends)
            or ('faces'in job)==('perpendicular'in job)):
        raise ValueError('给两端点和面内点，选择二面角或有向垂线')
    eps=number(job.get('resolution_mm',1.e-6))
    offsets=job.get('offsets_mm')
    signs=job.get('sides',[1,-1])
    if (not isinstance(offsets,list) or len(offsets)!=2 or eps<=0 or
            any(number(q)<=eps for q in offsets) or not isinstance(signs,list)
            or len(signs)!=2 or any(number(q) not in (-1,1) for q in signs)):
        raise ValueError('两次换面须指定起点到新投影面的正距离，侧向用 ±1')
    read=_frame(job,eps)
    pts={}
    out=dict(issues=[],points_mm=pts)
    for k,q in points.items():
        rec,issue=_point(q,read,eps)
        if issue:out['issues'].append(k+':'+issue)
        else:pts[k]=rec['xyz_mm']
    if out['issues']:return out
    a,b=[pts[k] for k in ends]
    if dist(a,b)<=eps:
        out['issues'].append('collapsed_axis')
        return out
    d=_unit(_delta(a,b))
    out['true_length_mm']=dist(a,b)
    if 'perpendicular'in job:
        spec=job['perpendicular']
        _allowed(spec,('from','to','sense','length_mm'))
        start,end=spec.get('from'),spec.get('to')
        h=number(spec.get('length_mm'))
        sign=spec.get('sense')
        if (type(start)!=str or start not in pts or type(end)!=str or not end.strip()
                or end!=end.strip() or end in pts or h<=eps or
                sign not in ('axis_cross_radius','radius_cross_axis')):
            raise ValueError('指定轴外起点、新点、垂线真长和有向叉乘次序')
        c=pts[start]
        radius=_ray((a,b),d,c)
        if hypot(*radius)<=eps:
            out['issues'].append('on_axis')
            return out
        t=_unit(_cross(d,radius))
        pts[end]=_move(c,t,h if sign=='axis_cross_radius' else -h)
        out['result']=_raw(job,pts[end])
        out['foot_mm']=_move(c,radius,-1)
    else:_faces(job['faces'],pts,(a,b),d,eps,out)
    if out['issues']:return out
    out.update(_fold(pts,ends,offsets,signs))
    if 'perpendicular'in job:
        if abs(dist(out['end'][start],out['end'][end])-h)>1.e-7:
            raise ValueError('端视垂线的实长未保持')
    return out
