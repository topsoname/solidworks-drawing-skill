"""原生孔标注与分布圆的紧凑排布。允许线段相交，不允许标注压字或误指。"""
from math import dist,hypot,tau
from collections import defaultdict
from turret_compact import blocked_leader
from sheet_layout import Layout,bounds,inside,overlap,crosses
from turret_clearance import _arrow,_pose,_joined,_pad,_union,_boxes


def hull(points):
    points=sorted(set(tuple(t)for t in points))
    def lower(seq):
        chain=[]
        for p in seq:
            while len(chain)>1:
                a,b=chain[-2:]
                if (b[0]-a[0])*(p[1]-b[1])>(b[1]-a[1])*(p[0]-b[0]):break
                chain.pop()
            chain.append(p)
        return chain[:-1]
    return lower(points)+lower(reversed(points))


def exterior(point,outline):
    """点在轮廓凸包内返回 0，外侧返回纸面最短距离。用于排序，不代替实际轮廓相交校核。"""
    x,y=point
    if len(outline)<3:return 0.
    best=1e9
    within=True
    for i,(u,v) in enumerate(outline):
        a,b=outline[i-1]
        dx,dy=u-a,v-b
        if dx*(y-b)<dy*(x-a):within=False
        t=min(1.,max(0.,(dx*(x-a)+dy*(y-b))/(dx*dx+dy*dy)))
        best=min(best,hypot(a+t*dx-x,b+t*dy-y))
    return 0. if within else best


class _Field:
    """在纸面网格中一次查找可容纳完整字符与肩线的空域，随后逐段验证。"""
    def __init__(self,layout,limits,scale=3):
        import numpy as np
        self.scale=s=scale
        data=np.zeros((int(s*limits[3])+3,int(s*limits[2])+3),np.int32)
        nx,ny=data.shape[1],data.shape[0]
        for key,role,ln in layout.lines:
            a,b,c,d=ln
            steps=max(1,int(1.6*s*max(abs(c-a),abs(d-b))))
            x=np.rint(np.linspace(a*s,c*s,steps+1)).astype(int)
            y=np.rint(np.linspace(b*s,d*s,steps+1)).astype(int)
            valid=(x>0)&(x<nx)&(y>0)&(y<ny)
            data[y[valid],x[valid]]=1
        for _,(a,b,c,d) in layout.rects:
            data[max(0,int(b*s)):min(ny,int(d*s)+1),max(0,int(a*s)):min(nx,int(c*s)+1)]=1
        self.table=data.cumsum(axis=1,dtype=np.int32).cumsum(axis=0,dtype=np.int32)
    def clear(self,x,y,ft,limits):
        import numpy as np
        x1,y1,x2,y2=ft
        s=self.scale
        x0=np.floor((x+x1)*s).astype(int)-1
        xh=np.ceil((x+x2)*s).astype(int)
        yl=np.floor((y+y1)*s).astype(int)-1
        yh=np.ceil((y+y2)*s).astype(int)
        t=self.table
        ok=(x0>limits[0]*s)&(yl>limits[1]*s)&(xh<limits[2]*s)&(yh<limits[3]*s)
        k=np.nonzero(ok)[0]
        ok[k]=(t[yh[k],xh[k]]-t[yl[k],xh[k]]-t[yh[k],x0[k]]+t[yl[k],x0[k]]==0)
        return ok


def geometry_hulls(layout):
    cloud=defaultdict(list)
    for (k,_),role,l in layout.lines:
        if role=='e':cloud[k].extend((l[:2],l[2:]))
    return {k:hull(ps)for k,ps in cloud.items()}


def leader_report(ann,geometry,views,*,keys=None):
    """量取原生读回的实际引线长度、超出视图轮廓的距离及文字落点。"""
    scales={k:views[k]['scale']for k in geometry}
    shape=geometry_hulls(Layout({},geometry,scales))
    out={}
    for k,seq in ann.items():
        for row in seq:
            key=k,row['n']
            if keys is not None and key not in keys:continue
            if row['t']!=4 or row.get('type')not in (5,6)or not row.get('line'):continue
            l=_leader(row['line'],row['p']) or row['line'][0]
            out[key]=dict(length=round(dist(l[:2],l[2:]),2),
                          outside=round(exterior(row['p'][:2],shape.get(k,())),2),
                          hole=bool(row.get('hole')))
    return out

def section_guides(ann,views,geometry,completed):
    """剖视中沿钻轴显示的入口半圆投影为线段。只移动已核实的原生管螺纹标注。"""
    rows={(k,a['n']):a for k,seq in ann.items() for a in seq}
    guides={}
    for item in completed:
        k=item['view']
        h=item.get('expected',{})
        if not item.get('binding') or views[k].get('type')!=2 or h.get('kind')!='pipe':continue
        key=k,item['binding'][1]
        a=rows.get(key)
        edge=geometry[k].get(item['edge'])
        if (not a or a.get('type')!=6 or not a.get('hole') or a.get('over') or a.get('ref')
                or len(a.get('line',()))!=2 or not _boxes(a)
                or abs(a['value']-h['diameter'])>.002 or not edge or edge[1]!='c'
                or len(edge)<10 or abs(edge[5]-180.)>.001
                or abs(h['mouth_diameter']-edge[4])>.002 or dist(edge[9],h['entry'])>.002):continue
        axis=views[k]['mat'][2:9:3]
        if abs(sum(u*v for u,v in zip(axis,h['axis'])))>.00001:continue
        p,q=edge[7][:2],edge[8][:2]
        c=tuple(item['center'])
        length=dist(p,q)
        if (abs(length-edge[4]*views[k]['scale'])>.003 or dist(c,edge[2:4])>.003
                or dist(c,[(u+v)/2 for u,v in zip(p,q)])>.003):continue
        ray,bar=a['line']
        if (abs(dist(p,ray[:2])+dist(q,ray[:2])-length)>.004
                or dist(ray[2:],bar[:2])>.015 or abs(bar[1]-bar[3])>.002):continue
        rect=min(bar[0],bar[2]),bar[1],max(bar[0],bar[2]),bar[3]
        guides[key]=dict(center=c,radius=0.,start=0.,sweep=tau,radial=False,
                         side=1 if bar[2]>bar[0] else -1,edge=item['edge'],tip=tuple(ray[:2]),
                         footprint=_union(_boxes(a,.62)+[_pad(rect,.34)]))
    return guides


def intersection_guides(ann, views, completed):
    """相交油孔可见边可能不是圆弧。仅为已核实的原生孔标注重建径向排版条件。"""
    from turret_production import _intersection
    rows = {(k,a['n']):a for k,seq in ann.items() for a in seq}
    guides = {}
    for item in completed:
        if item.get('signature',{}).get('t') != 'intersection' or not item.get('binding'):
            continue
        k = item['view']
        key = k,item['binding'][1]
        a = rows.get(key)
        h = item['expected']
        if not a or not _intersection(h) or h['face'] not in item['signature']['faces']:
            continue
        if (a.get('type')!=5 or not a.get('hole') or a.get('over') or a.get('ref')
                or len(a.get('line',()))!=2 or abs(2*a['value']-h['diameter'])>.002):
            continue
        ray,bar = a['line']
        c = tuple(item['center'])
        radius = a['value']*views[k]['scale']
        if (abs(dist(c,ray[:2])-radius)>.015 or dist(ray[2:],bar[:2])>.015
                or abs(dist(c,bar[:2])-radius-dist(ray[:2],bar[:2]))>.015
                or abs(bar[1]-bar[3])>.002 or not _boxes(a)):
            continue
        rect = min(bar[0],bar[2]),bar[1],max(bar[0],bar[2]),bar[3]
        guides[key] = dict(center=c,radius=radius,start=0.,sweep=tau,radial=True,
                           side=1 if bar[2]>bar[0] else -1,edge=item['edge'],
                           footprint=_union(_boxes(a,.62)+[_pad(rect,.34)]))
    return guides


def pack(ann,geometry,views,supports,*,guides=None,targets=None,
         limits=(28.,15.,1173.,825.),exclusions=(),strokes=(),extra=None,details=None,openings=None):
    """以实际孔口为原点选位。自动缩短引线，优先视图内部及就近留白，同组外标尽量对齐。"""
    import numpy as np
    from turret_polar import radial_order, arc_lines
    guides=guides or {}
    openings=openings or {}
    active={}
    todo={}
    for k,seq in ann.items():
        if k not in geometry:continue
        for row in seq:
            key=(k,row['n'])
            if targets is not None and key not in targets:continue
            if row['t']!=4 or row.get('type')not in (5,6) or row.get('tol'):continue
            ref=supports.get(k,{}).get(row['n'])
            if not ref:continue
            g=_arrow(row,geometry[k],views[k]['scale'],ref,views[k].get('mat'),views[k].get('half_mids'))
            if not g:g=(extra or {}).get(key)
            if not g or _joined(row,seq):continue
            g['detail']=(details or {}).get(k)
            active[key]=g
            todo[key]=dict(row,line=[g['ray'],g['bar']]) if 'ray'in g and len(row['line'])==2 else row
    if not active:return dict(moves=[],unresolved=[],placed=[])
    filtered={k:[r for r in vs if (k,r['n'])not in active]for k,vs in ann.items()}
    static=Layout(filtered,geometry,{k:views[k]['scale'] for k in geometry},exclusions,details=details)
    hulls=geometry_hulls(static)
    # SW exposes angular arcs separately from their straight witness lines.
    # Reserve the measured arcs before packing callouts into apparently free space.
    for k,seq in filtered.items():
        for row in seq:
            z=row.get('sector')
            if z:
                for seg in arc_lines(z['c'],z['r'],z['start'],z['span']):
                    static.add((k,row['n']),'arc',seg)
    for j,line in enumerate(strokes):static.add(('mark',j),'axis',line)
    field=_Field(static,limits)
    rings={k:[dict(point=g[2:4],radius=g[4]*views[k]['scale']/2)
              for g in seq.values() if g[1]=='c' and g[5]>359.95]
           for k,seq in geometry.items()}
    def candidates(key,step,wide):
        row=todo[key]
        g=active[key]
        px,py=row['p'][:2]
        cx,cy=g['center'];side=g['side']
        # 漏出另一端的圆口也可能造成错读，另算软约束。外包整列孔的大轮廓不参与。
        small=[z for z in rings[key[0]] if z['radius']<dist(g['center'],z['point'])-.03
               and z['radius']<=max(4.,g['radius']*1.25) and z['radius']<=10.]
        c0=guides.get(key,(px,py))
        ex,ey=c0
        ft=_pad(g['footprint'],.5)
        ft=ft[0]-px,ft[1]-py,ft[2]-px,ft[3]-py
        near=cx+side*max(abs(ft[0]),abs(ft[2]))
        xs=np.unique(np.r_[np.arange(near-side*1.,near+side*wide,step*side),
                           np.arange(ex-9,ex+10,1.5),ex,px])
        ys=np.unique(np.r_[np.arange(cy-wide,cy+wide,step),np.arange(ey-9,ey+10,1.5),ey,py])
        x,y=(v.ravel() for v in np.meshgrid(xs,ys))
        ok=field.clear(x,y,ft,limits)
        x,y=x[ok],y[ok]
        u,v=x+row['line'][-1][0]-px-cx,y+row['line'][-1][1]-py-cy
        length=np.hypot(u,v)-g['radius']
        good=(u*side>.3)&(length>3.75)
        x,y,length=x[good],y[good],length[good]
        aim=key in guides
        dx,dy=np.abs(x-ex),np.abs(y-ey)
        penalty=(.18*dx+.085*dy+3.6*(dx>.03)+2.*(dy>.03))if aim else .02*(dx+dy)
        costs=.54*length+penalty
        # 每格留几组候选，避免首选位置都挤在同一种摆法。
        retain=[]
        buckets=defaultdict(int)
        order=np.argsort(costs)
        for j in order:
            a,b=float(x[j]),float(y[j])
            cell=int(a/9),int(b/9)
            if buckets[cell]>=3:continue
            pose=_pose(row,g,a,b)
            if not pose:continue
            box,lines=pose
            box=_pad(box,.30)
            rays=lines[:-1]
            if blocked_leader(rays[0],openings.get(key[0],()),g["center"]):continue
            if any(inside(ln,r) for ln in rays for _,r in static.rects
                   if max(ln[0],ln[2])>r[0] and min(ln[0],ln[2])<r[2] and
                   max(ln[1],ln[3])>r[1] and min(ln[1],ln[3])<r[3]):continue
            if any(inside(ln,box) for _,_,ln in static.near(box)):continue
            dim=0;outline=0
            for ray in rays:
                for n,kind,ln in static.near(ray):
                    if not crosses(ln,ray):continue
                    if kind in ('e','axis','w'):outline+=1
                    else:dim+=1
            outer=exterior((a,b),hulls.get(key[0],[]))
            total=costs[j]+.42*outer+.6*outline+1.5*dim
            if blocked_leader(rays[0],small,g['center'],pad=.25):total+=18.
            if outer>26:total+=.38*(outer-26)
            if length[j]>55:total+=.22*(length[j]-55)
            retain.append((round(float(total),5),(a,b),box,lines))
            buckets[cell]+=1
            if len(retain)>70:break
        return sorted(retain)

    choices={}
    for key in active:
        candidates0=candidates(key,3.,66.)
        if len(candidates0)<6:candidates0=candidates(key,2.5,95.)
        choices[key]=candidates0
    used={}
    def arrange(key):
        best=None
        for score,xy,box,lines in choices[key]:
            if best and score>best[0]+5:break
            aligned=0.;pieces=0;out_of_order=0.
            for other,(cost,pt,rect,segs) in used.items():
                if (overlap(_pad(box,.37),rect) or any(inside(s,box) for s in segs)
                        or any(inside(s,rect)for s in lines)):break
                if key[0]==other[0]:
                    arcs=not todo[key].get('hole') and not todo[other].get('hole')
                    if abs(xy[0]-pt[0])<.05 or abs(xy[1]-pt[1])<.05:
                        aligned=max(aligned,4.5 if arcs else 3.)
                    if arcs:
                        out_of_order+=radial_order(lines[0],segs[0])
                    pieces+=sum(crosses(x,y)for x in lines for y in segs)
            else:
                cost=score-aligned+4.8*pieces+out_of_order
                if not best or cost<best[0]:best=(cost,xy,box,lines)
        return best
    order=sorted(choices,key=lambda k:(len(choices[k]),-(choices[k][0][0]if choices[k]else 900),k))
    unresolved=[]
    for key in order:
        best=arrange(key)
        if not best:
            unresolved.append(key)
            row=todo[key]
            used[key]=(0,row['p'][:2],active[key]['footprint'],row['line'])
        else:used[key]=best
    for _ in range(2):
        changed=0
        for key in order[::-1]:
            cur=used.pop(key)
            best=arrange(key)
            used[key]=best or cur
            if best and best[1]!=cur[1]:
                changed+=1
                if key in unresolved:unresolved.remove(key)
        if not changed:break
    result=[]
    for (k,n),(cost,xy,box,lines) in used.items():
        if dist(xy,todo[k,n]['p'][:2])<.05:continue
        result.append(dict(view=k,name=n,xy=xy,line=lines))
    return dict(moves=result,unresolved=unresolved,placed=[k for k in used if k not in unresolved])


def _leader(lines,position):
    """原生凭证按端点排序。由肩线相连的端点识别引线，不能固定取第一段。"""
    bars=[l for l in lines if abs(l[1]-l[3])<.002]
    if not bars:
        return
    bar=min(bars,key=lambda l:dist(position[:2],((l[0]+l[2])/2,l[1])))
    adjoining=[l for l in lines if l is not bar and any(
        dist(p,q)<.01 for p in (l[:2],l[2:]) for q in (bar[:2],bar[2:]))]
    if len(adjoining)==1:
        return adjoining[0]


def read_layout(proof, groups=(), openings=None, outlines=None):
    """直接复核已重建的图。线段交叉单列计数，压字、穿错孔单列返回具体对象。"""
    records = defaultdict(list)
    visible = set(tuple(t) for t in groups)
    for row in proof['records']:
        if row['kind'] not in (2,4,5,7):
            continue
        lines = [tuple(a)+tuple(b) for a,b in row.get('lines',()) if a!=b]
        text = [[s,xy[0],xy[1],0.,h,angle] for (s,h),(xy,angle) in
                zip(row.get('text',()),row.get('placement',())) if s.strip()]
        records[row['view']].append(dict(n=row['name'],t=row['kind'],p=row['position'],
               type=row.get('dimension',{}).get('type'),text=text,line=lines))
    index = Layout(records,{}, {})
    crossed, contacts = set(),set()
    lengths, gaps = [],[]
    through = []
    for view,seq in records.items():
        for z in seq:
            key = view,z['n']
            line=_leader(z['line'],z['p']) if key in visible else None
            if line is not None:
                lengths.append(dist(line[:2],line[2:]))
                outline = (outlines or {}).get(view)
                if outline:
                    gaps.append(exterior(z['p'][:2],outline))
                # 以读回的同组实际附着孔心为准，允许同组代表孔已重绑。
                targets = (openings or {}).get(key)
                if targets and blocked_leader(line,targets['members'],targets['origin']):
                    through.append(key)
            for line in z['line']:
                for other,kind,segment in index.near(line):
                    if other>key and crosses(line,segment):
                        crossed.add((key,other))
            for t in z['text']:
                box=bounds(t,z['t'],pad=0.)
                for other,_,line in index.near(box):
                    if other!=key and inside(line,box):
                        contacts.add(tuple(sorted((other,key))))
    boxes = sorted((bounds(t,z['t'],pad=0.),(view,z['n'])) for view,seq in records.items()
                   for z in seq for t in z['text'])
    for i,(box,key) in enumerate(boxes):
        for j in range(i+1,len(boxes)):
            rect,other=boxes[j]
            if rect[0]>box[2]:break
            if key!=other and overlap(box,rect):
                contacts.add(tuple(sorted((key,other))))
    return dict(crossings=len(crossed),contacts=sorted(contacts),through=through,
                count=len(lengths),total=round(sum(lengths),2),longest=round(max(lengths,default=0.),2),
                farthest=round(max(gaps),2) if gaps else None)
