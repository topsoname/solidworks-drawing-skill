"""按原生显示的实际墨迹复查，坐标为同一渲染比例下的整数像素。"""

def components(pixels):
    """八邻域分量，斜接触也视为相连。"""
    unseen=set(pixels)
    result=[]
    while unseen:
        point=unseen.pop()
        reached={point}
        todo=[point]
        while todo:
            x,y=todo.pop()
            for u in (x-1,x,x+1):
                for v in (y-1,y,y+1):
                    q=(u,v)
                    if q in unseen:
                        unseen.remove(q)
                        reached.add(q)
                        todo.append(q)
        result.append(reached)
    return result


def contact(first,second,*,keep=(),clear_pixels=1):
    """碰撞只看实际像素，忽略预先确认的接点。适用于分层渲染的笔画、字母和界线。"""
    if type(clear_pixels) is not int or clear_pixels<0:
        raise ValueError('invalid clearance')
    ink=set(second)-set(keep)
    return any((x+dx,y+dy) in ink for x,y in set(first)-set(keep)
               for dx in range(-clear_pixels,clear_pixels+1)
               for dy in range(-clear_pixels,clear_pixels+1))


def native_run(pixels,size,advances,*,min_pixels=2):
    """核对原生单笔画组的数字、字母、小数点等。每项须是可分离的真实字形。
    由调用方按已确认的字体、方向和字高给出每字的横向区间。穿过空隙的线
    在边界进出，单独归类。字形并入该线、相邻两字相触、字形越界均不通过。
    """
    w,h=size
    if not advances or not w>0 or not h>0:
        raise ValueError('empty or uncalibrated text run')
    strokes=[]
    lines=[]
    for region in components(pixels):
        xx,yy=zip(*region)
        box=(min(xx),min(yy),max(xx),max(yy))
        if min(box)<0 or box[2]>=w or box[3]>=h:
            raise ValueError('ink outside supplied image')
        if 0 in box[:2] or box[2]==w-1 or box[3]==h-1:
            lines.append(box)
        elif len(region)>=min_pixels:
            strokes.append((sum(xx)/len(xx),box,len(region)))
    strokes.sort()
    if len(strokes)!=len(advances):
        raise ValueError(f'字形缺失、相连或有额外内容，预期 {len(advances)} 组，实得 {len(strokes)} 组。')
    for (center,box,area),(u,v) in zip(strokes,advances):
        if not u<=center<v:
            raise ValueError('实际字形与标注位置不符')
    return dict(ink=[list(b) for c,b,a in strokes],lines=lines)


def arrow_line_contacts(labels):
    """Check SW filled arrow wings against other dimensions' witness lines.

    GetArrowHeadAtIndex2 uses metres. Segment endpoints have already been
    projected into paper mm. A line ending on a shared station, or running
    along a common shaft, is not a crossing. Do not hide a transverse hit.
    """
    from math import hypot, isfinite
    heads=[]
    strokes=[]
    for name,row in labels.items():
        for x,y,z,u,v,w,length,width,style,*rest in row['dd']['arrows']:
            if style!=1:
                continue
            if not (all(map(isfinite,(x,y,u,v,length,width))) and
                    length>0 and width>0 and abs(hypot(u,v)-1)<.0001):
                raise ValueError('箭头方向或比例无效')
            heads.append((name,x*1000,y*1000,u,v,length*1000,width*500))
        for x,y,_,a,b,_ in row['dd']['segs']:
            if not all(map(isfinite,(x,y,a,b))):
                raise ValueError('标注线段无效')
            strokes.append((name,x,y,a,b))
    hits=[]
    for key,x,y,u,v,length,radius in heads:
        def local(a,b):
            return (a-x)*u+(b-y)*v,(b-y)*u-(a-x)*v
        def crossing(a,b,c,d):
            start,end=local(a,b),local(c,d)
            if abs(start[1])+abs(end[1])<.004:
                return False
            # Clip to the wing triangle in local coordinates. Allow the very
            # tip to meet a station and account for the thin line width.
            low,high=0.,1.
            for edge in (lambda t,h:t-.085,lambda t,h:length-t+.025,
                         lambda t,h:radius*t/length-h+.06,lambda t,h:radius*t/length+h+.06):
                g0,g1=edge(*start),edge(*end)
                if g0<0 and g1<0:
                    return False
                if g0<0:low=max(low,-g0/(g1-g0))
                if g1<0:high=min(high,-g0/(g1-g0))
                if low>high:
                    return False
            return True
        for name,a,b,c,d in strokes:
            if name!=key and crossing(a,b,c,d):
                hits.append((key,name,[a,b,c,d]))
    return hits
