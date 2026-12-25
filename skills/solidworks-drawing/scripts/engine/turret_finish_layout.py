"""符号按实际轮廓、延长线、反向和整符号净空选位，不改变被标加工面。"""
from math import sin,cos,atan2,pi,hypot,dist,ceil
from collections import defaultdict
from turret_clearance import _Index
from sheet_layout import inside,overlap,crosses
from association_guard import require,confirm,nearest,shape
from finish_direction import aligned, angle as air_angle, issue as orientation_issue

def _to(p,u,t):
    return tuple(a+t*b for a,b in zip(p,u))

def _local(p,u,n,q):
    return tuple((q[j]-p[j])*u[j] for j in (0,1))

def _bounds(points):
    return (min(x for x,y in points),min(y for x,y in points),
            max(x for x,y in points),max(y for x,y in points))

def _tilt(p,u,n,a):
    return ((a[0]-p[0])*u[0]+(a[1]-p[1])*u[1],
            (a[0]-p[0])*n[0]+(a[1]-p[1])*n[1])

def _stroke(p,u,n,l):
    return _tilt(p,u,n,l[:2])+_tilt(p,u,n,l[2:])

def _footprint(origin,u,n,box):
    a,b,c,d=box
    return _bounds([_to(_to(origin,u,x),n,y) for x in (a,c)for y in (b,d)])

def options(shape,max_extension=40.,step=.5):
    """两侧方向相差 π。圆弧只取在弧上的切点。"""
    if shape[0]=='line':
        _,p,q=shape
        length=dist(p,q)
        if length<.15:return
        u=tuple((b-a)/length for a,b in zip(p,q))
        a=atan2(u[1],u[0])
        for i in range(ceil(-max_extension/step),int((length+max_extension)/step)+1):
            t=i*step
            end=p if t<0 else q
            if 0<=t<=length and min(t,length-t)<min(1.6,length*.28):continue
            extra=max(0.,-t,t-length)
            if 0.<extra<3.:continue
            x=_to(p,u,t)
            ext=None if extra==0 else tuple(end)+_to(x,u,-2 if t<0 else 2)
            for theta in (a,a+pi):yield x,theta%(2*pi),ext,extra
    elif shape[0]=='circle':
        _,p,r,start,sweep=shape
        for i in range(1,int(r*sweep/step)):
            a=start+i*step/r
            if min(a-start,start+sweep-a)*r<1.:continue
            x=_to(p,(cos(a),sin(a)),r)
            for theta in (a-pi/2,a+pi/2):yield x,theta%(2*pi),None,0.

def _assess(index,omit,p,a,ext,extra,row,limits,prefer=None):
    # Reject an inward symbol before testing any expensive intersections.
    if not aligned(prefer,p,a):return
    u=cos(a),sin(a);n=-u[1],u[0]
    height=max(t[4]for t in row['text'] if t[0].strip())
    ratio=height/3.5
    # 按实际文字方向检查斜边符号。顶点落线本身不算干涉。
    size=max(3.8,max(len(t[0]) for t in row['text'])*height*.34)
    boxes=[(-1.6,.4,1.6,2.1),(-3.45,2.,3.7,5.65),
           (-size-1.,4.8,6.75,10.7)]
    from surface_process import reach
    span=reach(row['text'][0][0])
    if span:
        boxes[-1]=(3.2,4.4,span,10.9)
    boxes=[tuple(t*ratio for t in box)for box in boxes]
    rect=_footprint(p,u,n,(min(b[0] for b in boxes),0.,max(b[2] for b in boxes),max(b[3] for b in boxes)))
    if min(rect[0]-limits[0],rect[1]-limits[1],limits[2]-rect[2],limits[3]-rect[3])<.4:return
    for key,bb in index.rects_near(rect):
        if key in omit or not overlap(bb,rect):continue
        l,b,r,t=bb
        local=_bounds([_tilt(p,u,n,(x,y)) for x in (l,r)for y in (b,t)])
        if any(overlap(local,box) for box in boxes):return
    for group in (index.layout,index.static):
        for key,kind,l in group.near(rect):
            if key in omit or not inside(l,rect):continue
            g=_stroke(p,u,n,l)
            if any(inside(g,box) for box in boxes):return
    cost=.19*extra + (3. if ext else 0.)
    if ext:
        if index.crosses_text(ext,omit):return
        labels,model=index.score([ext],omit)
        if model>1 or labels>3:return
        cost+=labels*5.+model*14.
    if row.get('leader'):
        cost+=min(dist(p,row['leader'][0][-3:-1]),80.)*.026
    if a>pi/2 and a<3*pi/2:cost+=.07
    return dict(cost=round(cost,4),xy=p,angle=a,extension=extra,box=rect,line=ext)

def plan_direct(annotations,geo,views,sources,*,limits=(25.,10.,1179.,831.),
                exclusions=(),skip=(),extra=40.,details=None,step=.5):
    """在同一张图上统一分配空间。优先处理可选位置最少的面。"""
    omit={(v['k'],v['row']['n'],name)for name,v in sources.items()
          if (v['row'].get('leader') or v.get('repair')) and v.get('outward')
          and v['shape'] and name not in skip}
    idx=_Index(annotations,geo,views,exclusions,details)
    choices={}
    for k,native,name in sorted(omit):
        r=sources[name];row=r['row']
        cand=[]
        points=options(r['shape'],extra,step)
        if r.get('repair'):
            # Restore the air side on an existing direct symbol in place.
            # Do not lose a selected extension or shift it onto a shorter edge.
            p=tuple(row['p'][:2])
            angle=air_angle(r['outward'],p)
            points=[(p,angle,None,0.)] if angle is not None else []
        for point,angle,line,length in points:
            proposal=_assess(idx,{(k,native)},point,angle,line,length,row,limits,r['outward'])
            if proposal:cand.append(dict(proposal,direction=r['outward'],repair=r.get('repair')))
        choices[name]=sorted(cand,key=lambda z:z['cost'])
    used=[];strokes=[];plans={}
    for name,opts in sorted(choices.items(),key=lambda e:(len(e[1]),e[0])):
        for idea in opts:
            box,l=idea['box'],idea['line']
            if any(overlap(box,b) or (l and inside(l,b)) for b in used):continue
            if any(inside(stroke,box) or (l and crosses(l,stroke)) for stroke in strokes):continue
            plans[name]=idea
            used.append(box)
            if l:strokes.append(l)
            break
    return plans

def _actual(a,direction):
    dd=a.GetDisplayData
    if callable(dd) and not hasattr(dd,'_oleobj_'):dd=dd()
    if not dd or dd.GetTextCount!=1:return False
    p=[q*1000 for q in a.GetPosition[:2]]
    return not orientation_issue(direction,p,a.GetSpecificAnnotation.GetAngle,
                                 dd.GetTextAngleAtIndex(0))


def turn_direct(view,a,job,ddtext):
    """Turn a proven plain symbol in place. Keep the original on failure."""
    from surface_process import capture,plain
    refs=list(a.GetAttachedEntities3 or ())
    if len(refs)!=1 or a.GetLeaderCount or a.IsDangling:return False
    symbol=a.GetSpecificAnnotation
    original=capture(symbol)
    if not plain(original):return False
    labels,old=ddtext(a),symbol.GetAngle
    if len(labels)!=1 or 1.-cos(old-job['angle'])<1.e-8:return False
    def retained():
        return (not a.GetLeaderCount and not a.IsDangling and ddtext(a)==labels
                and capture(symbol)==original and
                dist([v*1000 for v in a.GetPosition[:2]],job['xy'])<.05)
    keep=False
    try:
        symbol.SetAngle(job['angle'])
        if retained() and _actual(a,job['direction']):
            confirm(view,a,refs)
            keep=True
            return True
        return False
    finally:
        if not keep:
            symbol.SetAngle(old)
            require(retained() and 1.-cos(symbol.GetAngle-old)<1.e-7,'粗糙度方向未能复位')
            confirm(view,a,refs)


def apply_direct(view,a,job,*,model,rough,remove,ddtext):
    """先在原投影边上创建直标。实测落点、方向或数值不符时保留原符号。"""
    targets=list(a.GetAttachedEntities3 or ())
    require(a.GetType==7 and len(targets)==1,'粗糙度没有唯一投影边')
    text=ddtext(a)
    if len(text)!=1 or not a.GetLeaderCount:return a
    from surface_process import capture,plain
    original=capture(a.GetSpecificAnnotation)
    if not plain(original):return a
    edge=targets[0]
    marker=shape(view,edge)
    if not marker:return a
    point=job['xy']
    safe=nearest(marker,point,.95)[0]
    model.ClearSelection2(True)
    require(model.ActivateView(view.GetName2),'不能激活粗糙度目标视图')
    created=None
    try:
        created=rough(model,view,edge,*point,text[0],safe,0)
        symbol=created.GetSpecificAnnotation
        if 1.-cos(symbol.GetAngle-job['angle'])>.000001:
            symbol.SetAngle(job['angle'])
        actual=[x*1000 for x in created.GetPosition[:2]]
        if (created.IsDangling or created.GetLeaderCount or ddtext(created)!=text or
                capture(symbol)!=original or not _actual(created,job['direction']) or
                dist(actual,point)>.07 or 1.-cos(symbol.GetAngle-job['angle'])>.000001):
            return a
        confirm(view,created,targets)
        require(remove(model,a),'原符号未移除，拒绝保留重复粗糙度')
        keep,created=created,None
        return keep
    finally:
        if created is not None:require(remove(model,created),'无法撤回不合格的直标')
        model.ClearSelection2(True)


def fit_symbols(batch,annotations,geometry,views,*,limits,exclusions=(),details=None,guides=()):
    """对已验证属面的单边粗糙度二次排布。避免全图 COM 重扫。"""
    api=batch.api
    guides={tuple(d['source']):d for d in guides}
    if not guides:return 0
    sources={}
    for k,rows in annotations.items():
        view=batch.b.V[k]
        for row in rows:
            if row['t']!=7:continue
            guide=guides.get((k,row['n']))
            if not guide or len(row.get('leader',()))!=(0 if guide['repair'] else 1):continue
            if len([t for t in row.get('text',()) if t[0].strip()])!=1:continue
            name=row['n']
            a=batch.ob[k][name]
            edges=a.GetAttachedEntities3 or ()
            if len(edges)!=1 or edges[0]!=batch.verify_edge(k,guide['edge']):continue
            from surface_process import capture,plain
            if not plain(capture(a.GetSpecificAnnotation)):continue
            marker=shape(view,edges[0])
            if marker:sources[k,name]=dict(k=k,row=row,shape=marker,
                repair=guide['repair'],outward=guide['direction'])
    if not sources:return 0
    plans=plan_direct(annotations,geometry,views,sources,limits=limits,exclusions=exclusions,details=details)
    changed=0
    for key,job in plans.items():
        k,name=key
        old=batch.ob[k][name]
        if job.get('repair'):
            if not turn_direct(batch.b.V[k],old,job,api['ddtext']):continue
            new=old
        else:
            new=apply_direct(batch.b.V[k],old,job,model=batch.b.m,rough=api['rough'],
                             remove=api['remove'],ddtext=api['ddtext'])
            if new is old:continue
            del batch.ob[k][name]
            batch.ob[k][new.GetName]=new
        row=sources[key]['row']
        row.clear()
        row.update(api['anno4'](batch.b,k,new,True))
        changed+=1
    return changed
