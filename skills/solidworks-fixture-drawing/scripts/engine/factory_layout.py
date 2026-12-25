"""Native view relationships and clearances measured in paper millimetres."""
from math import dist
from fixture_sheet import require
def center(v):
    b=v.GetOutline
    return tuple((b[j]+b[j+2])*500 for j in (0,1))
def location(v):
    return [1000*x for x in v.Position[:2]]
def link_views(views,links,call):
    """Each child gets one parent. Child center alignment is a native SW view constraint."""
    for child,parent,kind in links:
        v=views[child];main=views[parent]
        require(kind in ('h','v','ho','vo') and v!=main,'无效视图对齐')
        require(v.AlignWithView({'h':2,'v':3,'ho':4,'vo':5}[kind],main),'无法建立原生对齐 '+child)
    return state(views,links,call)
def state(views,links,call):
    st={}
    for child,parent,kind in links:
        axis=1 if kind.startswith('h') else 0
        a,b=views[child],views[parent]
        aa=call(a.GetAlignment);bb=call(b.GetAlignment)
        require(aa & 2 and bb & 1,'原生对齐缺失 '+child+' '+str((aa,bb)))
        fn=location if kind.endswith('o') else center
        d=fn(a)[axis]-fn(b)[axis]
        require(abs(d)<.025,'对齐漂移 '+str((child,parent,d)))
        st[child]=[parent,kind,aa,bb,round(d,4)]
    return st
def drag(views,links,vec,delta=.84):
    """Measure actual response to a parent drag on an unannotated working sheet; always restore the parent."""
    result=[]
    for parent in dict.fromkeys(p for _,p,_ in links):
        v=views[parent]
        pos=v.Position[:2]
        children=[(k,1 if t[0]=='h' else 0) for k,p,t in links if p==parent]
        orig={k:location(views[k])[j] for k,j in children}
        try:
            v.Position=vec([x+delta/1000. for x in pos])
            for k,j in children:
                moved=location(views[k])[j]-orig[k]
                require(abs(moved-delta)<.025,'投影没有跟随母视图 '+str((k,moved)))
                result.append([parent,k,j,round(moved,4)])
        finally:v.Position=vec(list(pos))
        for k,j in children:require(abs(location(views[k])[j]-orig[k])<.025,'视图未复位 '+k)
    return result
def fit_name(m,call,width,clearance=.65):
    """Keep every native font attribute. Reduce only the name's height if its actual right edge crosses the cell."""
    call(m.EditTemplate)
    try:
        n,=[n for n in m.GetFirstView.GetNotes or ()if '$PRP:"名称"'in n.PropertyLinkedText]
        a=n.GetAnnotation
        tf=a.GetTextFormat(0)
        original=tf.CharHeight*1000
        left,_,_,right,_,_=n.GetExtent
        l=left*1000;r=right*1000
        stop=width-5-clearance
        if r<=stop:return [original,original,r]
        from math import floor
        size=floor(20*original*(stop-l-.65)/(r-l))/20
        require(2.5<=size<original,'名称无法在原版图框中清晰排下')
        tf.CharHeight=size/1000.
        require(a.SetTextFormat(0,False,tf),'名称字高调整失败')
        return [original,size,r]
    finally:call(m.EditSheet)
def allow_hole(kind,*,contour=False):
    return 'sleeve' if contour and kind=='diameter' else kind

def technical(doc,vector,move,width,*,right=None,base=60.,gap=1.25):
    """Stand the last line just above the ME title, not against the underside of the projection."""
    notes=[n for n in doc.GetFirstView.GetNotes or () if n.GetText.lstrip().startswith('技术要求')]
    require(len(notes)==1,'需要唯一的图纸技术要求')
    n=notes[0]
    a=n.GetAnnotation
    b=vector(n.GetExtent)
    x,y=vector(a.GetPosition)[:2]
    edge=width-27 if right is None else right
    move(a,x+edge-b[3],y+base+gap-b[1])
    return tech_bounds(doc,vector)

def tech_bounds(doc,vector):
    n,=[n for n in doc.GetFirstView.GetNotes or () if n.GetText.lstrip().startswith('技术要求')]
    b=vector(n.GetExtent)
    return [b[i] for i in (0,1,3,4)]

def check_tech(box,width,areas=(),*,base=60.,gap=1.25,headroom=4.0):
    a,b,c,d=box
    require(10<a<c<=width-26 and b<d and abs(b-base-gap)<.28,'技术要求应靠标题栏并避开图类格')
    for l,y,r,t in areas:
        require(r<a-1 or l>c+1 or y>=d+headroom or t<=b-1,'技术要求与投影或标注间隔不足')
    return box

def common_lanes(outline,segments,*,first=5.2,pitch=5.1,head=4.08,gap=.48):
    """Fit parallel dimension segments to paper-space lanes. Preserve measured anchors and gaps."""
    from collections import defaultdict
    from math import isfinite
    x0,y0,x1,y1=outline
    require(0<first and pitch>0 and x1>x0 and y1>y0,'需提供实体投影的有效边界')
    groups=defaultdict(list);result={}
    for r in segments:
        name=r['id'];axis=r['axis'];side=r['side'];a,b=sorted(r['ends'])
        require(axis in ('h','v') and side in (-1,1) and all(map(isfinite,[a,b]))and b>a,'尺寸段无效')
        allow=r.get('outside',False)
        ia,ib=(allow,allow) if isinstance(allow,bool) else allow
        left,right=r.get('ink',(a,b))
        lo=min(a-head*ia,left);hi=max(b+head*ib,right)
        groups[axis,side].append((a,b,lo,hi,name))
    def fits(u,v):
        if u[1]>v[0]+.005 and v[1]>u[0]+.005:return False
        # Shared endpoints remain a true chain; its arrow pair gets a separate native dot check.
        if abs(u[1]-v[0])<.005 or abs(v[1]-u[0])<.005:return True
        return u[3]+gap<=v[2] or v[3]+gap<=u[2]
    for (axis,side),items in groups.items():
        lanes=[]
        offset=(y0 if side<0 else y1)if axis=='h'else(x0 if side<0 else x1)
        for u in sorted(items,key=lambda z:(z[1]-z[0],z[0])):
            j=next((j for j,prior in enumerate(lanes)if all(fits(u,v)for v in prior)),len(lanes))
            if j==len(lanes):lanes.append([])
            lanes[j].append(u)
            result[u[4]]=offset+side*(first+pitch*j)
    require(len(result)==len(segments),'尺寸标识重复')
    return result

def projected_lanes(o,view,edges,segments,**kwargs):
    """Compute lane positions before writing the original dimensions. No extension lines are invented."""
    lo,bot,hi,top=edges
    bounds=[o.loc(view,e,j%2) for j,e in enumerate((lo,bot,hi,top))]
    items=[]
    for name,ax,side,a,b,external in segments:
        ends=[o.loc(view,j,int(ax=='v')) for j in (a,b)]
        items.append(dict(id=name,axis=ax,side=side,ends=ends,outside=external))
    return common_lanes(bounds,items,**kwargs)

def small_iso(width,height,anchor,usable,ratio,*,margin=1.8,maximum=34.):
    """Reduce the independent model view until its full silhouette fits a lower-left slot. Never move the frame."""
    from math import ceil
    a,b,c,d=usable
    require(width>0 and height>0 and c-a>2*margin and d-b>2*margin,'轴测图空位无效')
    room_x=min(c-a-2*margin,maximum);room_y=min(d-b-2*margin,maximum)
    den=max(ratio,ceil(max(width/room_x,height/room_y)-1e-6))
    dx=width/(2*den)+margin;dy=height/(2*den)+margin
    return (max(a+dx,min(c-dx,anchor[0])),max(b+dy,min(d-dy,anchor[1])),den)

def fit_iso(doc,view,host,vec,update,slot,anchor,ratio,*,pad=4.2,maximum=34.):
    w,h=[(view.GetOutline[k+2]-view.GetOutline[k])*1000-2*pad for k in (0,1)]
    factor=view.ScaleDecimal
    x,y,den=small_iso(w/factor,h/factor,anchor,slot,ratio,maximum=maximum)
    view.UseSheetScale=0
    view.ScaleRatio=vec([1.,float(den)])
    update(doc);host.center(view,(x,y))
    require(abs(view.ScaleDecimal-1./den)<.000001,'小图未保持独立比例')
    return x,y,den

def iso_clear(view,slot,pad,margin=1.6):
    l,b,r,t=[q*1000 for q in view.GetOutline]
    real=(l+pad,b+pad,r-pad,t-pad)
    a,b,c,d=slot
    gaps=[real[0]-a,real[1]-b,c-real[2],d-real[3]]
    require(min(gaps)>margin-.05 and not view.UseSheetScale,'轴测图侵占图框、孔表或公差表')
    return {'outline':real,'gaps':gaps,'scale':view.ScaleDecimal}
