"""沿本件各真实孔轴匹配断面。剖切后的边不继承稳定面号，按三维两壁、同轴肩口和剖切面核实。"""
from math import dist,hypot
from turret_reproject import dot,dif,unit,normal
from turret_drill_text import D
from association_guard import require,AssociationError

EPS=.003

def _world(pts,h):
    u=dif(pts,h['entry'])
    a=dot(u,h['axis'])
    return a,dif(u,[x*a for x in h['axis']])

def width_pair(lines,h,d,lo,hi):
    """两个相对孔壁须平行孔轴，轴向区间重叠，径向向量正好相反。"""
    hits=[]
    for i,p0,p1 in lines:
        a,u=_world(p0,h);b,v=_world(p1,h)
        if dist(u,v)>EPS or abs(hypot(*u)-d/2)>EPS:continue
        left,right=sorted((a,b))
        if lo is not None and left<lo-EPS:continue
        if hi is not None and right>hi+EPS:continue
        if right-left<EPS:continue
        hits.append((i,left,right,u))
    pairs=[]
    for j,(i,a,b,u)in enumerate(hits):
        for t,c,e,v in hits[:j]:
            overlap=min(b,e)-max(a,c)
            if overlap<EPS or dist(u,[-z for z in v])>EPS:continue
            pairs.append((overlap,t,i,(min(b,e)+max(a,c))/2))
    require(pairs,'没有通过钻轴的成对实壁 Ø'+str(d))
    overlap,i,j,x=max(pairs)
    return [i,j],x

def _arc(q,h,depth,d=None):
    cand=[]
    for i,g in q.edges.items():
        if g[1]!='c' or (d and abs(g[4]-d)>EPS):continue
        a,u=_world(g[9],h)
        if abs(depth-a)>EPS or hypot(*u)>EPS:continue
        cand.append((-g[5],i))
    require(cand,'断面缺同轴圆肩 '+str(depth))
    return min(cand)[1]

def _plan(k,q,h,limits):
    p=q.project(h['entry'])
    u=q.project(h['axis'])
    require(abs(u[2])<1.e-5,'断面不平行于工序轴')
    u=unit(u[:2]);v=normal(u)
    mouth=_arc(q,h,0.,h['mouth_diameter'])
    lines=[(i,g[8],g[9])for i,g in q.edges.items() if g[1]=='l']
    out=[]
    def dim(ids,s,t,d,kind,lo=None,hi=None):
        direction=v if kind=='diameter' else u
        xy=q.paper([p[j]+s*u[j]+t*v[j] for j in (0,1)])
        axis='h' if abs(direction[0])>.999999 else 'v' if abs(direction[1])>.999999 else 'a'
        require(all(limits[j]+5<xy[j]<limits[j+2]-5 for j in (0,1)),'断面标注越界')
        out.append(dict(view=k,edges=ids,xy=xy,value=d,axis=axis,kind=kind,lo=lo,hi=hi,
                        source=h['face'],prefix=D if kind=='diameter' else ''))
    def diameter(d,lo,hi,index):
        ids,at=width_pair(lines,h,d,lo,hi)
        # 留出肩线和两侧尺寸的独立空间。
        if hi is not None and hi<=EPS:at=-(9.+index*5)/q.scale
        dim(ids,at,0.,d,'diameter',lo,hi)
    def depth(a,b,diameter=None):
        ids=[mouth if a==0 else _arc(q,h,a),_arc(q,h,b,diameter)]
        offset=max(h['mouth_diameter']/2,6.)+9./q.scale
        dim(ids,(a+b)*.5,offset,b-a,'depth',a,b)
    if h['kind']=='stepped':
        start=0.
        for index,stage in enumerate(h['stages']):
            d=stage['diameter'];stop=stage.get('depth')
            diameter(d,stage.get('start') or start,stop,index)
            if stop is not None:
                require(stop>start,'阶梯孔终点顺序不成立')
                depth(start,stop)
                start=stop
    else:
        layers=[s for s in h['stages'] if s['kind']=='deep_drill']
        require(len(layers)==1 and layers[0]['depth'] and h.get('bore_depth'),'没有独立长钻的可靠终点')
        layer=layers[0];d=layer['diameter'];dep=layer['depth']
        diameter(d,h['bore_depth'],dep,0)
        depth(0.,dep,d)
        try:diameter(h['recess']['diameter'],None,0.,1)
        except AssociationError:pass  # 非整圆沉台仍可在原生孔标注中表达直径。
    return dict(view=k,mouth=mouth,tasks=out,source=h['face'],scale=q.scale)

def section(qs,h,limits):
    alternatives=[]
    for k,q in qs.items():
        if q.meta.get('type')!=2:continue
        try:alternatives.append(_plan(k,q,h,limits))
        except AssociationError:continue
    require(alternatives,'没有同时显示轴线、两壁及真实终止面的剖视图')
    return max(alternatives,key=lambda x:(len(x['tasks']),x['scale']))

def space_sections(sections,data,limits):
    """同轴深度共线，平行孔向外分层，小直径给箭头让位。只调整纸面位置。"""
    from sheet_layout import Layout, inside, overlap, crosses
    from collections import defaultdict
    from math import copysign
    if not sections:return
    layout=Layout({},data.G,{k:v['scale'] for k,v in data.views.items()})
    occupied=[];strokes=[]
    depth=defaultdict(list);widths=[]
    for sec in sections:
        k=sec['view']
        origin=data.G[k][sec['mouth']][2:4]
        for t in sec['tasks']:
            if t['axis'] not in ('h','v'):continue
            i=int(t['axis']=='v')
            if t['kind']=='depth':depth[k,i,round(origin[1-i],3)].append(t)
            else:widths.append((k,i,t))

    def point(i,x,y):return (y,x) if i else (x,y)
    def box(i,x,y,half):
        a,b=(-4.,.55) if i else (-.55,4.)
        return point(i,x-half,y+a)+point(i,x+half,y+b)
    def score(rect,lines):
        if any(rect[j]<limits[j]+1. or rect[j+2]>limits[j+2]-1. for j in range(2)):return
        if any(overlap(rect,r) for r in occupied) or any(inside(l,rect) for l in strokes):return
        if any(inside(l,rect) for _,_,l in layout.near(rect)):return
        if any(inside(l,r) for l in lines for r in occupied):return
        return (sum(3. for l in lines for s in strokes if crosses(l,s))
                +sum(.52 for l in lines for _,_,s in layout.near(l) if crosses(l,s)))
    def reserve(choice):
        _,updates,rects,lines=choice
        for t,xy in updates:t['xy']=xy
        occupied.extend(rects)
        strokes.extend(lines)

    for (k,i,at),tasks in depth.items():
        nearby=[z for view,j,z in depth if (view,j)==(k,i) and abs(z-at)>.01]
        base=tasks[0]['xy'][1-i]-at
        best=None
        for sign in (1.,-1.):
            for n in range(30):
                offset=sign*copysign(abs(base)+n*1.5,base)
                lane=at+offset
                cost=.3*n+(sign<0)*.35+sum(6. for z in nearby if (z-at)*offset>0)
                if best and cost>=best[0]:continue
                updates=[];rects=[];lines=[]
                for t in tasks:
                    x=t['xy'][i]
                    half=t['value']*data.views[k]['scale']/2.
                    a,b=point(i,x-half,lane),point(i,x+half,lane)
                    # 窄段若不能容纳内箭头，给模板外箭头和尾线留出位置。
                    tail=6.5 if half<10. else 0.
                    segs=[point(i,x-half-tail,lane)+point(i,x+half+tail,lane),
                          point(i,x-half,at)+a,point(i,x+half,at)+b]
                    width=.8+len(f"{t['value']:g}")*1.1
                    for dx in [0.]+[z*sign*.5 for z in range(1,12) for sign in (-1,1)
                                  if z*.5+width+.5<half]:
                        rect=box(i,x+dx,lane,width)
                        penalty=score(rect,segs)
                        if penalty is not None and not any(overlap(rect,r) for r in rects):break
                    else:break
                    cost+=abs(dx)*.25
                    cost+=penalty
                    updates.append((t,point(i,x+dx,lane)));rects.append(rect);lines+=segs
                else:
                    if not best or cost<best[0]:best=(cost,updates,rects,lines)
        if best:reserve(best)
        else:
            for t in tasks:
                x,y=t['xy'][i],t['xy'][1-i]
                half=t['value']*data.views[k]['scale']/2.
                occupied.append(box(i,x,y,1.+len(f"{t['value']:g}")*1.1))
                strokes.append(point(i,x-half,y)+point(i,x+half,y))

    for k,i,t in widths:
        x,y=t['xy'][i],t['xy'][1-i]
        rad=t['value']*data.views[k]['scale']/2.
        span=1.+len(t['prefix'].replace(D,'00')+f"{t['value']:g}")*1.1
        walls=[data.G[k][e] for e in t['edges']]
        ends=[sorted((e[3-i],e[5-i])) for e in walls]
        low=min(a for a,b in ends);high=max(b for a,b in ends)
        options=[y]+[b+side*(7.+n*3.) for side,b in ((-1,low),(1,high)) for n in range(7)]
        best=None
        for lane in options:
            for delta in ([0.] if rad>=span+.5 else [])+[
                    side*(rad+span+3.+2.*n) for n in range(17) for side in (1,-1)]:
                cost=.19*abs(lane-y)+.29*abs(delta)+(1. if delta else 0.)
                if best and cost>=best[0]:continue
                rect=box(i,x+delta,lane,span)
                segs=[point(i,x+min(-rad-6.5,delta-span),lane)+
                      point(i,x+max(rad+6.5,delta+span),lane)]
                for e,(a,b) in zip(walls,ends):
                    if not a<=lane<=b:
                        segs.append(point(i,e[i+2],max(a,min(lane,b)))+point(i,e[i+2],lane))
                penalty=score(rect,segs)
                if penalty is None:continue
                cost+=penalty
                if not best or cost<best[0]:best=cost,[(t,point(i,x+delta,lane))],[rect],segs
        if best:reserve(best)

def verify_stage(record,h,kind,lo,hi,expected):
    require(record['kind']==4 and abs(abs(record['dimension']['value']*1000)-expected)<.002,
            '断面实测尺寸错误')
    targets=record['targets']
    require(len(targets)==2 and all(t[0]=='edge' for t in targets),'断面尺寸未挂接一对实体')
    if kind=='diameter':
        require(all(t[1][0]=='line'for t in targets),'断面直径未指向两壁')
        width_pair([(i,*t[1][1:3])for i,t in enumerate(targets)],h,expected,lo,hi)
        require(D in ''.join(t[0]for t in record['text']),'断面缺直径符号')
    else:
        require(all(t[1][0]=='circle'for t in targets),'断面深度缺少同轴肩部')
        ends=[]
        for t in targets:
            a,r=_world(t[1][1],h)
            require(hypot(*r)<EPS and abs(dot(t[1][2],h['axis']))>.99999,'深度错绑到相邻轴')
            ends.append(a)
        require(dist(sorted(ends),[lo,hi])<EPS,'深度起止面不符')
