"""Pattern SOLIDWORKS-independent practice views only. Distances in paper mm."""
from bisect import bisect_left
from math import acos,atan2,cos,hypot,sin,tau
from projection_intervals import number


def _crossings(a,unit,edges):
    """Find witness events on a straight axis, including trimmed oblique rims."""
    dx,dy=unit
    def local(p):
        x,y=p[0]-a[0],p[1]-a[1]
        return dx*x+dy*y,dx*y-dy*x
    for e in edges:
        if 'a' in e:
            x,y=local(e['a'])
            X,Y=local(e['b'])
            if abs(Y-y)<1.e-7:continue
            t=-y/(Y-y)
            if -1.e-6<=t<=1.+1.e-6:yield x+t*(X-x)
        elif 'center' in e:
            x,y=local(e['center'])
            if abs(y)<1.e-6:yield x
            if 'radius' in e:long=short=e['radius']
            else:long,short=e['semi_major'],e['semi_minor']
            phi=e.get('rotation_rad',0.)-atan2(dy,dx)
            u,v=long*sin(phi),short*cos(phi)
            if abs(y)>hypot(u,v):continue
            shift=acos(-y/hypot(u,v))
            for t in (atan2(v,u)+shift,atan2(v,u)-shift):
                offset=(t-e.get('start_rad',0))%tau
                if offset<=e.get('sweep_rad',tau)+1.e-6 or tau-offset<1.e-6:
                    yield x+long*cos(phi)*cos(t)-short*sin(phi)*sin(t)


def _draw(length,hits):
    """Choose long strokes around centres, intersections and both ends.

    Alternate one small dash between long strokes. If obstacles leave no
    room for a break in a short span, keep it thin and continuous.
    """
    hits=sorted({h for h in hits if 0<=h<=length})
    if length<12:return [(0.,length)]
    # Greedy positions, each chosen near a regular centre, with a bounded
    # shift. No paper-wide dense sampling even for a long axis.
    count=max(1,round(length/15.))
    step=length/count
    breaks=[]
    for i in range(count):
        goal=(i+.5)*step
        def room(p):
            j=bisect_left(hits,p)
            return (p>=4.6 and p<=length-4.6 and
                    (not breaks or p-breaks[-1]>=10.) and
                    (j==0 or p-hits[j-1]>1.9) and (j==len(hits) or hits[j]-p>1.9))
        options=[goal+q*j*.25 for j in range(28) for q in (-1,1)]
        best=next((p for p in options if room(p)),None)
        if best is not None:breaks.append(best)
    left=0.
    spans=[]
    for p in breaks:
        spans.extend([(left,p-1.5),(p-.32,p+.32)])
        left=p+1.5
    spans.append((left,length))
    return spans


def pattern(traces,scale,edges=(),*,hidden=True):
    """Return grouped strokes in model coordinates, never native sketch geometry."""
    scale=number(scale)
    if scale<=0:raise ValueError('视图比例须为正')
    lines=[(a,b) for row in traces for a,b in row['strokes']]
    others=[dict(a=a,b=b) for a,b in lines]+[e for e in edges if hidden or e['visible']]
    result=[]
    for a,b in lines:
        length=hypot(b[0]-a[0],b[1]-a[1])
        if length<=1.e-7:raise ValueError('中心线过短')
        u=((b[0]-a[0])/length,(b[1]-a[1])/length)
        hits=[x*scale for x in _crossings(a,u,others)]
        def point(t):return [v+d*t/scale for v,d in zip(a,u)]
        result.append([[point(x),point(y)] for x,y in _draw(length*scale,hits)])
    return result
