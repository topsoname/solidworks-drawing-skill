"""Keep projected parts and connecting lines clear of fixed drawing fields."""
from math import ceil,dist

from projection_intervals import number
from turret_proximity import hull


class SpaceError(ValueError):
    """A different arrangement may fit without changing scale."""


def zones(plan):
    areas=plan.get('keep_clear',[])
    if not isinstance(areas,list) or areas and 'paper' not in plan:
        raise ValueError('固定留白区按指定图幅的左上角坐标给出')
    result=[]
    for row in areas:
        if not isinstance(row,(list,tuple)) or len(row)!=4:
            raise ValueError('留白区依次给左、上、右、下坐标')
        x,y,u,v=map(number,row)
        w,h=map(number,plan['paper'])
        if not (0<=x<u<=w and 0<=y<v<=h):
            raise ValueError('留白区须在图幅内且宽高均为正')
        result.append((x,y,u,v))
    return result


def _span(polygon,x):
    """Open vertical interval forbidden at x. Edges include an ink margin."""
    xs=[p[0] for p in polygon]
    if x<=min(xs) or x>=max(xs):return None
    points=[]
    for i,(u,v) in enumerate(polygon):
        a,b=polygon[i-1]
        if min(a,u)<=x<=max(a,u) and abs(a-u)>1.e-10:
            points.append(v+(x-u)/(a-u)*(b-v))
    if points:return min(points),max(points)


def _lowest_cost(blockers,target,box):
    """Find the closest sampled free offset, keeping all marks in the frame."""
    left,top,right,bottom=box
    px,py=target
    # Explore the centre first, then sheet edges, obstacle vertices and
    # regularly spaced stations. Never accept a near miss as a clearance.
    n=max(1,min(300,ceil(right-left)))
    xs={px,left,right}
    xs.update(left+(right-left)*(i/n) for i in range(1,n))
    xs.update(x for pol in blockers for x,y in pol if left<=x<=right)
    best=float('inf')
    result=None
    for x in sorted(xs,key=lambda x:(abs(px-x),x)):
        if abs(x-px)>=best:break
        spans=[]
        for pol in blockers:
            seg=_span(pol,x)
            if not seg:continue
            a,b=seg
            if b>top and a<bottom:spans.append(seg)
        # As the y sweep enters each prohibited interval, close any gap.
        start=top
        def check(a,b):
            nonlocal best,result
            if a>b:return
            y=min(b,max(a,py))
            cost=dist((x,y),target)
            if cost<best:best,result=cost,(x,y)
        for a,b in sorted(spans):
            check(start,min(a,bottom))
            start=max(start,b)
            if start>bottom:break
        check(start,bottom)
    if result is None:raise SpaceError('没有找到能避开固定留白区的整图位置')
    return result


def place(parts,lines,plan):
    """Choose a common offset. Do not alter any relative feature positions."""
    from exploded_study import _fit
    reserved=zones(plan)
    paths=list(parts)+[(p['a'],p['b']) for p in lines]
    points=[p for line in paths for p in line]
    paper,centre=_fit(points,plan)
    if not reserved:return paper,centre
    w,h=paper
    left,top,right,bottom=plan.get('margins',[10]*4)
    xs,ys=zip(*points)
    x,y=left-min(xs),top-min(ys)
    u,v=max(x,w-right-max(xs)),max(y,h-bottom-max(ys))
    forbidden=[]
    for a,b,c,d in reserved:
        # Offset space: a convex part touches a rectangle iff the offset
        # is inside their Minkowski difference. Include the pen width.
        corners=[(i,j) for i in (a-.38,c+.38) for j in (b-.38,d+.38)]
        for path in paths:
            px,py=zip(*path)
            if (max(px)+u<a-.38 or max(py)+v<b-.38
                    or min(px)+x>c+.38 or min(py)+y>d+.38):continue
            forbidden.append(hull((i-m,j-n) for i,j in corners for m,n in path))
    shift=_lowest_cost(forbidden,centre,(x,y,u,v))
    return paper,shift
