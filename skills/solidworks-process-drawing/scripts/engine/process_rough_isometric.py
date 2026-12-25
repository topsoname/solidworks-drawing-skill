"""Fit a single shop pictorial in the remaining space of an already drawn sheet.

Inputs are physical inner frame / obstacle rectangles in millimetres. Never
participates in the selection of a paper size, projection, or dimension lane.
"""
from math import hypot, isfinite, ulp
from process_chain import require
from process_rough_scale import choices,fit_rectangles
from process_sheet_space import Paper, _pixels


def _numbers(row,n):
    return (isinstance(row,(list,tuple)) and len(row)==n and
            all(type(v) in (int,float) and isfinite(v) for v in row))


def _rect(box):
    require(_numbers(box,4) and box[2]>box[0] and box[3]>box[1],'图框或占用范围无效')
    return list(box)


def _obstacle(box,occupied,gap,paper=None):
    """One obstacle suffices to split the search without skipping any open pocket."""
    a,b,c,d=box
    # Treat equal edges as equal even after scaling and adding a paper offset.
    # This tolerance is at machine precision, never a drawing clearance.
    eps=8*ulp(max(abs(a),abs(b),abs(c),abs(d),gap))
    for x,y,u,v in occupied:
        if a+eps<u+gap and x+eps<c+gap and b+eps<v+gap and y+eps<d+gap:
            return u+gap,v+gap
    if paper is not None:
        return paper.blocking_corner(box,gap)
    return None


def _free(box,occupied,gap):
    return _obstacle(box,occupied,gap) is None


def _site(frame,w,h,gap,preferred,local,occupied,paper,ratio,register):
    """Try the preferred corner, then search directly along real obstacle boundaries."""
    from heapq import heappop,heappush
    a,b,c,d=frame
    inset=gap+.5
    x0,y0=a+inset,b+inset
    x1,y1=c-inset-w,d-inset-h
    eps=8*ulp(max(abs(a),abs(b),abs(c),abs(d),gap))
    if x0>x1+eps or y0>y1+eps:
        return None
    x1,y1=max(x0,x1),max(y0,y1)

    def probe(x,y):
        box=[x,y,x+w,y+h]
        blocked=_obstacle(box,occupied,gap,paper)
        if blocked is not None or register is None:
            return box,blocked
        # The native picking margin can translate the entire view near a page
        # edge. Test the actual position against geometry and ink again.
        box=register(box,ratio)
        if box is None:
            return None,None
        u,v,r,t=_rect(box)
        require(abs(r-u-w)<.002 and abs(t-v-h)<.002,'实际视图缩放与选定的比例不符')
        clearance=gap-.001
        if min(c-r,d-t)<clearance:
            return None,None
        if u<a+clearance or v<b+clearance:
            return box,(a+clearance,b+clearance)
        return box,_obstacle(box,occupied,clearance,paper)

    if local:
        x1=min(x1,max(x0,a+.875*preferred[0]-.5*w))
        y1=min(y1,max(y0,b+.7*preferred[1]-.5*h))
        for x,y in ((x1,y1),(x0,y1),(x1,y0)):
            box,hit=probe(x,y)
            if box is not None and hit is None:
                return box
    todo=[]
    seen=set()
    def push(x,y):
        if x<=x1+eps and y<=y1+eps and (x,y) not in seen:
            seen.add((x,y))
            heappush(todo,((x-a)**2+(y-b)**2,y,x))
    push(x0,y0)
    while todo:
        _,y,x=heappop(todo)
        box,hit=probe(x,y)
        if box is None:
            continue
        if hit is None:
            return box
        # Every higher/rightward free origin clears this *same* obstruction
        # on at least one axis. Search by distance from the lower left.
        if hit[0]>x:
            push(hit[0],y)
        if hit[1]>y:
            push(x,hit[1])
    return None


def fit(frame,extent,occupied,*,paper=None,preferred=(24.,22.),gap=2.,register=None):
    """Keep one uniform scale. First shrink in the corner, then try other gaps.

    A register callback clamps both axes to the physical sheet after scaling.
    Returning None means the native view cannot fit at that size.
    'extent' is the true width and height at 1:1 along the isometric axes,
    not a 3-D box, the main projection or the padded selection rectangle.
    The size target is a drawing preference, not a manufacturing dimension.
    """
    frame=_rect(frame)
    occupied=[_rect(b) for b in occupied]
    require(all(_numbers(a,2) and min(a)>0 for a in (extent,preferred))
            and _numbers([gap],1) and gap>0,'轴测图占位和图形间距须为正值')
    if paper is not None:
        require(list(paper.bounds)==frame,'原生图像的图框与实测图框不一致')
    # Keep the bound rational until a standard scale is selected. A rounded
    # decimal 1/6 can wrongly reject an exact fit, or overflow the precision
    # allowed for an explicitly entered dimension when divided by 32.
    high=fit_rectangles(extent,preferred)
    require(0<high<1e8 and isfinite(high),'轴测投影比例无效')
    scales=choices(high/32,high)
    require(scales,'缺少可用的轴测图比例')
    for local in (True,False):
        for scale in scales:
            k=scale['factor']
            if local and k<scales[0]['factor']*.5:
                break
            w,h=(v*k for v in extent)
            box=_site(frame,w,h,gap,preferred,local,occupied,paper,scale['ratio'],register)
            if box is not None:
                return dict(box=box,ratio=scale['ratio'],factor=k,scale=scale['title'],
                            corner=local,gap_mm=gap,projected_mm=list(extent))
    raise ValueError('当前二维图和图签之外未找到空位，保留二维排版')


def isometric(matrix):
    """SW standard views are rounded, e.g. 0.5772877 instead of sqrt(1/3)."""
    if not isinstance(matrix,(tuple,list)) or len(matrix)<13 or not _numbers(matrix[:13],13):
        return False
    cols=[matrix[i:9:3] for i in range(3)]
    a,b,c=cols
    cross=[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
    return (matrix[12]>0 and all(abs(abs(z)-3**-.5)<.0002 for z in c)
            and all(abs(hypot(*q)-1)<1.e-6 for q in cols)
            and all(abs(x-y)<1.e-6 for x,y in zip(cross,c)))


def projected_limits(bodies,matrix):
    """Four supporting planes along the actual view axes, including circular faces."""
    require(isometric(matrix) and bodies,'需要本序实体和原生等轴测方向')
    out=[]
    for sign in (-1.,1.):
        for j in (0,1):
            unit=matrix[j:9:3]
            points=[]
            for body in bodies:
                p=body.GetExtremePoint(*(x*sign for x in unit))
                require(isinstance(p,(tuple,list)) and len(p)==4 and p[0] and _numbers(p[1:],3),
                        '无法求取本序实体在轴测方向的极点')
                points.append(1000*sum(a*b for a,b in zip(unit,p[1:])))
            out.append((min if sign<0 else max)(points))
    return _rect(out)


def project(limits,matrix):
    require(isometric(matrix),'需要有效的轴测视图变换')
    return [x*matrix[12]+1000*matrix[9+i%2] for i,x in enumerate(_rect(limits))]


def verify_space(frame,box,occupied,*,gap=2.,paper=None):
    a,b,c,d=_rect(frame)
    x,y,u,v=_rect(box)
    require(_numbers([gap],1) and gap>0 and min(x-a,y-b,c-u,d-v)>=gap-.001,
            '轴测小图越过图框可用区')
    require(_free(box,[_rect(t) for t in occupied],gap-.001),'轴测小图侵入既有视图、技术要求或图签')
    if paper is not None:
        require(list(paper.bounds)==list(frame) and paper.count(box,gap-.001)==0,
                '小图处已有标注或图线')


def compare_print(before,after,frame,box):
    """Same camera, same paper. The only ink difference must be the new view."""
    import numpy as np
    a=_pixels(before,176)
    b=_pixels(after,176)
    require(a.shape==b.shape,'前后原生图像规格有变化')
    left=Paper(a,frame,frame)
    require(left.count(box,1.)==0,'放置轴测小图前已有图线')
    ys,xs=np.nonzero(a!=b)
    require(len(xs)>0 and not a[ys,xs].any(),'新增小图后原有图线消失或没有新增轮廓')
    actual=[(float(xs.min())-left.left)/left.scale,(left.bottom-float(ys.max()))/left.scale,
            (float(xs.max())-left.left)/left.scale,(left.bottom-float(ys.min()))/left.scale]
    tolerance=.35+2/left.scale
    require(all(abs(x-y)<tolerance for x,y in zip(actual,box)),
            '实际小图与实体投影范围不符，或其他区域发生变化')
    return dict(ink_box=actual,added_pixels=int(len(xs)),changed_outside=0)
