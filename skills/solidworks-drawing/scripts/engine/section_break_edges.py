"""Complete a partial section from both real silhouettes and the open side.

Each wave segment cuts a line or conic analytically. Use the break to
separate clipped spans only. It is never added to the set of model edges.
"""
from bisect import bisect_right
from math import acos, atan2, cos, dist, hypot, sin, tau

from section_linework import _bundle, _rims, _minus
from section_planes import Unclear
from study_views import strokes

_T=1.e-5


def _portions(row,wave,n,side):
    """Express every member of the edge in its original parameter."""
    m=1-n
    stops=[p[m] for p in wave]
    straight='a' in row
    if straight:
        o=row['a']
        u=[x-y for x,y in zip(row['b'],o)]
        span=1.
        speed=dist(row['a'],row['b'])
        def point(t):return [o[i]+t*u[i] for i in (0,1)]
    else:
        o=row['center']
        a,b,phi=((row['radius'],row['radius'],0.) if 'radius' in row else
                 (row['semi_major'],row['semi_minor'],row['rotation_rad']))
        u=(a*cos(phi),a*sin(phi))
        v=(-b*sin(phi),b*cos(phi))
        first=row['start_rad']
        span=row['sweep_rad']
        speed=a
        def point(t):return [o[i]+u[i]*cos(first+t)+v[i]*sin(first+t) for i in (0,1)]
    if speed*span<=2*_T:return
    events=[0.,span]
    for p,q in zip(wave,wave[1:]):
        length=dist(p,q)
        f=(q[m]-p[m])/length
        g=(p[n]-q[n])/length
        def normal(vec):return f*vec[n]+g*vec[m]
        c=normal(o)-normal(p)
        x=normal(u)
        if straight:
            if abs(x)<1.e-10:
                if abs(c)<_T:
                    lo,hi=sorted((o[m],row['b'][m]))
                    if min(hi,q[m])-max(lo,p[m])>_T:
                        raise Unclear('局部剖分界与轮廓重合，调整分界线')
                continue
            roots=[-c/x]
        else:
            y=normal(v)
            h=hypot(x,y)
            if abs(c)>h:continue
            a0=atan2(y,x)-first
            t=acos(-c/h)
            roots=[(a0-t)%tau,(a0+t)%tau]
        for t in roots:
            if 0.<t<span and p[m]-_T<=point(t)[m]<=q[m]+_T:
                events.append(t)
    events.sort()
    intervals=[]
    for x,y in zip(events,events[1:]):
        if (y-x)*speed<=1.e-8:continue
        pt=point(.5*(x+y))
        i=max(0,min(len(stops)-2,bisect_right(stops,pt[m])-1))
        p,q=wave[i:i+2]
        t=(pt[m]-p[m])/(q[m]-p[m])
        if (pt[n]-(p[n]+t*(q[n]-p[n])))*side<0:continue
        if intervals and (x-intervals[-1][1])*speed<1.e-8:intervals[-1][1]=y
        else:intervals.append([x,y])
    for x,y in intervals:
        if (y-x)*speed<=2*_T:continue
        if straight:yield dict(row,a=point(x),b=point(y))
        else:yield dict(row,start_rad=(first+x)%tau,sweep_rad=y-x)


def linework(view,solid,original,spec,wave,n,sign,remaining,regions):
    """Compare only true solid outlines. Source and section are one drawing."""
    if original is None:
        from step_sight import _project
        original=_project(solid,view)
    full,other=original
    if other:raise Unclear('外形存在未解析曲线，暂不推断局部剖缺线')
    def inside(edges,s):
        return strokes(segment for e in edges if e['visible']
                       for segment in _portions(e,wave,n,s))
    outer=inside(full,-sign)
    cut=inside(remaining,sign)
    # A recess or seat beyond the hatch can remain in sight through a port.
    beyond=strokes(_minus(cut,list(_rims(regions)),_T))
    truth=strokes(outer+cut)
    report=_bundle(truth,spec,beyond,0)
    if spec.get('complete') and (report.get('add') or report.get('remove')):
        # A new in-memory study outline, never replacement entity IDs in CAD.
        updated=dict(complete=True,drawn=[dict(e,id='outline-'+str(i))
                                         for i,e in enumerate(report['visible'],1)])
        again=_bundle(truth,updated,beyond,0)
        if (again['add'] or again['remove'] or again['missing_beyond']
                or any(q['status']!='agrees' for q in again['checks'])):
            raise Unclear('局部剖实线重编后未能复原全部区间，保留原图')
        report['revised']=updated
    return report
