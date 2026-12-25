"""Projected gravity on a bounded plane, for point-construction exercises.

Stop on reaching the requested horizontal level or the first side edge.
No ballistic continuation, rolling dynamics or finite radius is implied.
"""
from math import atan2, degrees, dist, hypot
from folded_projection import _allowed, _delta, _dot, _unit
from projection_intervals import number
from plane_projection import _domain, _step, _raw


def _crossings(loop,start,d,eps):
    # Section the actual polygon by the vertical plane through the drop
    # in the fall direction. The first positive crossing can precede a
    # second piece on the same plane, even if the target is inside it.
    w=_unit(d[:2])
    v=(-w[1],w[0])
    def local(p):
        diff=_delta(start,p)
        return _dot(diff,w),_dot(diff,v)
    pts=list(map(local,loop))
    for i,((a,b),(c,e)) in enumerate(zip(pts,pts[1:]+pts[:1])):
        if max(a,c)<=0:continue
        if abs(b)<=eps and a>0:yield a,i,'vertex'
        if b*e<0:
            x=a+(c-a)*(b/(b-e))
            if x>0:yield x,i,'edge'


def solve(row,job,plane,n,eps):
    spec=job['descent']
    _allowed(spec,('origin','target_z_mm'))
    source=spec.get('origin')
    if type(source)!=str or source not in row['points_mm'] or source in job['plane']:
        raise ValueError('给出边界之外单独登记的下落点')
    z=number(spec.get('target_z_mm',0))
    q=row['points_mm'][source]
    diag=max(dist(p,plane[0])for p in plane)
    issues=row['issues']
    if abs(n[2])*diag<=eps:
        issues.append('vertical_plane')
        return
    g=(0.,0.,-1.)
    a=_dot(_delta(plane[0],q),n)/n[2]
    if a<=eps:
        issues.append('no_vertical_drop')
        return
    p=_step(q,g,a)
    where=_domain(p,plane,n,eps)
    row.update(hit_mm=p,hit_projection=_raw(job,p),domain=where)
    if where!='inside':
        issues.append('drop_'+where)
        return
    if hypot(*n[:2])*diag<=eps:
        issues.append('horizontal_plane')
        return
    if p[2]<=z+eps:
        issues.append('target_not_below_impact')
        return
    d=_unit(_step(g,n,n[2]))
    # A horizontal through the impact transfers its height and fixes
    # the perpendicular plan direction without guessing a side edge.
    level=_unit((-n[1],n[0],0.))
    guides=[]
    for sign in (-1,1):
        u=tuple(sign*v for v in level)
        witness=min(_crossings(plane,p,u,eps),default=None)
        if witness:guides.append(_step(p,u,witness[0]))
    if len(guides)==2:row['level_mm']=guides
    run=(z-p[2])/d[2]
    foot=_step(p,d,run)
    spans=sorted(_crossings(plane,p,d,eps))
    if not spans:
        issues.append('missing_plane_exit')
        return
    x,i,kind=spans[0]
    lateral=hypot(*d[:2])
    end=_step(p,d,x/lateral)
    tags=job['plane']
    row.update(direction=d,slope_deg=degrees(atan2(-d[2],lateral)),drop_mm=a,
               exit_mm=end,exit_edge=[tags[i],tags[(i+1)%len(tags)]])
    if x<run*lateral-eps and dist(end,foot)>eps:
        issues.append('side_before_target')
        return
    if kind=='vertex' and abs(x-run*lateral)<=eps:
        issues.append('target_near_vertex')
        return
    where=_domain(foot,plane,n,eps)
    if where=='outside':
        issues.append('target_outside')
        return
    row.update(end_mm=foot,end_projection=_raw(job,foot),end_domain=where,
               travel_mm=run,horizontal_mm=run*lateral,fall_mm=p[2]-z)


def summary(row,line,label,mark):
    r=row['horizontal_mm']
    h=row['fall_mm']
    f=70/row['travel_mm']
    p=193-r*f/2,93-h*f/2
    q=193+r*f/2,93+h*f/2
    line(p,(q[0],p[1]))
    line((q[0],p[1]),q)
    line(p,q,'stroke="#be421c" stroke-width=".55"')
    mark(p)
    mark(q)
    label((193,37),f"{row['slope_deg']:.5g}°")
    label((193,149),f"DROP    {row['drop_mm']:.6g} mm")
    label((193,159),f"ON PLANE    {row['travel_mm']:.6g} mm")
