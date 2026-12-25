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

def width_pair(lines,h,d,lo,hi,projection=None):
    """两个相对孔壁须平行孔轴，轴向区间重叠，径向向量正好相反。"""
    hits=[]
    for i,p0,p1 in lines:
        a,u=_world(p0,h);b,v=_world(p1,h)
        if dist(u,v)>EPS or abs(hypot(*u)-d/2)>EPS:continue
        if 'shaft_axis' in h:
            # On circular stock a true longitudinal cut reaches the exact
            # front and rear generators. A chord of a neighbouring bore or
            # a transverse end section may show two shorter parallel edges.
            extent=(lo,hi) if h.get('radial_step') else (0.,h['section_span'])
            if (None in extent or abs(abs(u[h['shaft_axis']])-d/2)>EPS or
                    dist(sorted((a,b)),extent)>EPS):continue
        # Opposite generators only give the diameter in a view containing
        # both of them at the same depth as the axis. Reject a shorter chord.
        if projection and (abs(projection.project(u)[2])>EPS or abs(projection.project(v)[2])>EPS):
            continue
        left,right=sorted((a,b))
        if h.get('channel_wall') and (None in (lo,hi) or dist((left,right),(lo,hi))>EPS):continue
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

def _radii(h,at):
    """Radii which actually meet the transverse cutting plane here."""
    start=h['mouth_diameter']/2. if h.get('channel_wall') else h['stages'][0]['diameter']/2.
    if abs(at)<EPS:
        return (start,), 'land'
    for j,s in enumerate(h['stages']):
        if s.get('depth') is None or abs(s['depth']-at)>EPS:
            continue
        r=s['diameter']/2.
        if j+1<len(h['stages']):
            return (r,h['stages'][j+1]['diameter']/2.), 'shoulder'
        return (r,), s.get('end')
    return (), None


def _transverse(p0,p1,h,at):
    """Distinguish a real ledge or bottom from a line behind the cut."""
    (a,u),(b,v)=_world(p0,h),_world(p1,h)
    if abs(a-at)>EPS or abs(b-at)>EPS or dist(p0,p1)<EPS:
        return False
    radii,kind=_radii(h,at)
    if not radii:return False
    r,s=hypot(*u),hypot(*v)
    if kind=='flat':
        return abs(r-radii[0])<EPS and abs(s-radii[0])<EPS and dist(u,[-t for t in v])<EPS
    if min(r,s)<EPS or dist(u,[t*r/s for t in v])>EPS:
        return False
    if kind=='land':
        return abs(min(r,s)-radii[0])<EPS and max(r,s)>radii[0]+EPS
    return kind=='shoulder' and dist(sorted((r,s)),sorted(radii))<EPS


def _station_edge(q,h,at,side):
    """A section may expose only the cut generator, not a circular model edge."""
    radii,kind=_radii(h,at)
    choices=[]
    for i,g in q.edges.items():
        if g[1]=='l' and _transverse(g[8],g[9],h,at):
            ends=[q.project(_world(end,h)[1]) for end in g[8:10]]
            if max(abs(p[2]) for p in ends)>EPS:continue
            along=[dot(p[:2],side) for p in ends]
            choices.append(((0 if max(along)>0 else 1, -abs(along[1]-along[0]), sorted(g[8:10])),i))
        elif g[1]=='c' and any(abs(g[4]/2-r)<EPS for r in radii):
            a,u=_world(g[9],h)
            if abs(at-a)>EPS or hypot(*u)>EPS:continue
            # A split rim at a drill point may yield two equal quarter arcs.
            # Prefer the one ending on the section generator on the dimension
            # side. Coincident arcs on that side still require a review.
            physical=any(len(pt)>=3 and abs(pt[2]-g[6])<EPS*q.scale
                         and abs(dot(dif(pt[:2],g[2:4]),side)-g[4]*q.scale/2)<EPS*q.scale
                         for pt in g[7:9])
            choices.append(((2,not physical,-g[5],g[4]),i))
    require(choices,'断面缺少真实台肩或终止面 '+str(at))
    choices.sort(key=lambda x:x[0])
    require(len(choices)==1 or choices[0][0]!=choices[1][0],'剖切交线有重合候选')
    return choices[0][1]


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
    if 'section_normal' in h:
        require(abs(dot(q.a[2:9:3],h['section_normal']))>.999999999,'剖切方向未显示侧面相贯窗口')
    if 'shaft_axis' in h:
        require(abs(q.a[3*h['shaft_axis']+2])<1.e-6,'横孔剖切平面须平行于外圆轴线')
    mouth=_station_edge(q,h,0.,v) if h.get('solid') else _arc(q,h,0.,h['mouth_diameter'])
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
        ids,at=width_pair(lines,h,d,lo,hi,q)
        # 留出肩线和两侧尺寸的独立空间。
        if hi is not None and hi<=EPS:at=-(9.+index*5)/q.scale
        dim(ids,at,0.,d,'diameter',lo,hi)
    def depth(a,b,diameter=None):
        if h.get('solid'):
            ids=[mouth if a==0 else _station_edge(q,h,a,v),_station_edge(q,h,b,v)]
        else:
            ids=[mouth if a==0 else _arc(q,h,a),_arc(q,h,b,diameter)]
        offset=max(h['mouth_diameter']/2,6.)+9./q.scale
        dim(ids,(a+b)*.5,offset,b-a,'depth',a,b)
        if h.get('solid'):
            from turret_continuous import TWO_HEADS
            out[-1]['arrow']=int((b-a)*q.scale<TWO_HEADS)
            # The lane optimizer may choose the other side of the bore. Keep
            # the nearer real shoulder and rim ready for that case, too.
            try:
                opposite=[_station_edge(q,h,z,tuple(-w for w in v)) for z in (a,b)]
            except AssociationError:
                return
            if ids!=opposite and out[-1]['axis'] in ('h','v'):
                out[-1]['reverse_edges']=opposite
    if h['kind']=='stepped':
        start=0.
        for index,stage in enumerate(h['stages']):
            d=stage['diameter'];stop=stage.get('depth')
            diameter(d,stage.get('start') or start,stage.get('end_limit',stop),index)
            out[-1]['wall']=stage.get('face')
            if stop is not None:
                require(stop>start,'阶梯孔终点顺序不成立')
                depth(0. if h.get('common_origin') else start,stop)
                start=stop
    else:
        layers=[s for s in h['stages'] if s['kind']=='deep_drill']
        require(len(layers)==1 and layers[0]['depth'] and h.get('bore_depth'),'没有独立长钻的可靠终点')
        layer=layers[0];d=layer['diameter'];dep=layer['depth']
        diameter(d,h['bore_depth'],dep,0)
        depth(0.,dep,d)
        try:diameter(h['recess']['diameter'],None,0.,1)
        except AssociationError:pass  # 非整圆沉台仍可在原生孔标注中表达直径。
    return dict(view=k,mouth=mouth,origin=q.paper(p[:2]),tasks=out,source=h['face'],scale=q.scale)

def section(qs,h,limits):
    alternatives=[]
    for k,q in qs.items():
        if q.meta.get('type')!=2 and not (h.get('local_section') and q.meta.get('broken_out')):continue
        try:alternatives.append(_plan(k,q,h,limits))
        except AssociationError:continue
    require(alternatives,'没有同时显示轴线、两壁及真实终止面的剖视图')
    return max(alternatives,key=lambda x:(len(x['tasks']),x['scale']))

def depth_levels(tasks,axis,scale):
    """Chain touching depths, put longer depths over shorter common-origin spans."""
    bands=[]
    levels={}
    for t in sorted(tasks,key=lambda t:(t['value'],t['xy'][axis])):
        x=t['xy'][axis];half=t['value']*scale/2.
        span=x-half,x+half
        for j,others in enumerate(bands):
            if all(min(span[1],v)-max(span[0],u)<=.001*scale+2.e-6 for u,v in others):
                break
        else:
            j=len(bands)
            bands.append([])
        levels[id(t)]=j
        bands[j].append(span)
    return [levels[id(t)] for t in tasks]


def _depth_offset(key,axis,at,base,tasks,scale,layout,levels):
    """Clear a nearby parallel outer wall on the same side of the measured stack."""
    if not any('arrow' in t for t in tasks):return base
    i=axis
    sign=1 if base>0 else -1
    lo=min(t['xy'][i]-t['value']*scale/2 for t in tasks)
    hi=max(t['xy'][i]+t['value']*scale/2 for t in tasks)
    best=abs(base)
    # A long common-origin dimension sits farther out than the first
    # short one. Check the clearance of the WHOLE nested set. Do not
    # drag it across a distant part just because one contour is parallel.
    reach=abs(base)+7.+8.*max(levels,default=0)
    for (v,_),_,line in layout.lines:
        if v!=key or abs(line[1-i]-line[3-i])>.005:continue
        a,b=sorted((line[i],line[i+2]))
        if min(b,hi)-max(a,lo)<min(3.,(hi-lo)*.8):continue
        off=(line[1-i]-at)*sign
        if 0<off<=reach:
            best=max(best,off+7.)
    return sign*best


def space_sections(sections,data,limits,*,blocked=()):
    """同轴深度共线，平行孔向外分层，小直径给箭头让位。只调整纸面位置。"""
    from sheet_layout import Layout, inside, overlap, crosses
    from collections import defaultdict
    from math import copysign
    if not sections:return
    layout=Layout({},data.G,{k:v['scale'] for k,v in data.views.items()})
    occupied=list(blocked);strokes=[]
    depth=defaultdict(list);widths=[]
    for sec in sections:
        k=sec['view']
        origin=sec.get('origin') or data.G[k][sec['mouth']][2:4]
        for t in sec['tasks']:
            if t['axis'] not in ('h','v'):continue
            i=int(t['axis']=='v')
            if t['kind']=='depth':depth[k,i,round(origin[1-i],3)].append(t)
            else:widths.append((k,i,t))

    def point(i,x,y):return (y,x) if i else (x,y)
    def box(i,x,y,half):
        a,b=(-4.,.55) if i else (-.55,4.)
        return point(i,x-half,y+a)+point(i,x+half,y+b)
    def depth_box(i,x,y,half):
        # Actual glyphs sit above the dimension baseline. An outside tail
        # coincident with the next segment is not a stroke through its number.
        a,b=(-4.,-.15) if i else (.15,4.)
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
        if len(updates)==1 and updates[0][0].get('kind')=='diameter':
            updates[0][0]['paper_lines']=lines
        occupied.extend(rects)
        strokes.extend(lines)

    for (k,i,at),tasks in depth.items():
        nearby=[z for view,j,z in depth if (view,j)==(k,i) and abs(z-at)>.01]
        base=tasks[0]['xy'][1-i]-at
        levels=depth_levels(tasks,i,data.views[k]['scale'])
        best=None
        for sign in (1.,-1.):
            side=_depth_offset(k,i,at,sign*base,tasks,data.views[k]['scale'],layout,levels)
            # Retain the compact original candidates if a border or another
            # view blocks both outer alternatives.
            offsets=[(side+copysign(n*1.5,side),.3*n) for n in range(30)]
            if abs(side)>abs(base)+.01:
                offsets.extend((sign*base+copysign(n*1.5,side),9.+.3*n) for n in range(30)
                               if abs(base)+n*1.5<abs(side)-.01)
            for offset,extra in offsets:
                cost=extra+(sign<0)*.35+sum(6. for z in nearby if (z-at)*offset>0)
                if best and cost>=best[0]:continue
                updates=[];rects=[];lines=[]
                for t,level in zip(tasks,levels):
                    lane=at+offset+copysign(level*8.,offset)
                    x=t['xy'][i]
                    half=t['value']*data.views[k]['scale']/2.
                    a,b=point(i,x-half,lane),point(i,x+half,lane)
                    # 窄段若不能容纳内箭头，给模板外箭头和尾线留出位置。
                    tail=6.5 if t.get('arrow',half<10.) else 0.
                    segs=[point(i,x-half-tail,lane)+point(i,x+half+tail,lane),
                          point(i,x-half,at)+a,point(i,x+half,at)+b]
                    width=.8+len(f"{t['value']:g}")*1.1
                    for dx in [0.]+[z*sign*.5 for z in range(1,12) for sign in (-1,1)
                                  if z*.5+width+.5<half]:
                        rect=depth_box(i,x+dx,lane,width)
                        penalty=score(rect,segs)
                        if (penalty is not None and not any(overlap(rect,r) for r in rects)
                                and not any(inside(l,rect) for l in lines)
                                and not any(inside(l,r) for r in rects for l in segs)):break
                    else:break
                    cost+=abs(dx)*.25
                    cost+=penalty
                    updates.append((t,point(i,x+dx,lane)));rects.append(rect);lines+=segs
                else:
                    if not best or cost<best[0]:best=(cost,updates,rects,lines)
        if best:reserve(best)
        else:
            for t,level in zip(tasks,levels):
                x,y=t['xy'][i],t['xy'][1-i]+copysign(8.*level,base)
                t['xy']=point(i,x,y)
                half=t['value']*data.views[k]['scale']/2.
                occupied.append(box(i,x,y,1.+len(f"{t['value']:g}")*1.1))
                strokes.append(point(i,x-half,y)+point(i,x+half,y))

        for t in tasks:
            alternative=t.pop('reverse_edges',None)
            if alternative and (t['xy'][1-i]-at)*base<0:
                t['edges']=alternative

    from control_space import rect as control_box
    for k,i,t in sorted(widths,key=lambda row:-row[2].get('footprint',(0.,))[0]):
        x,y=t['xy'][i],t['xy'][1-i]
        rad=t['value']*data.views[k]['scale']/2.
        span=1.+len(t['prefix'].replace(D,'00')+f"{t['value']:g}")*1.1
        footprint=t.get('footprint')
        if footprint:span=footprint[0]
        walls=[data.G[k][e] for e in t['edges']]
        ends=[sorted((e[3-i],e[5-i])) for e in walls]
        low=min(a for a,b in ends);high=max(b for a,b in ends)
        options=[y]+[b+side*(7.+n*3.) for side,b in ((-1,low),(1,high)) for n in range(7)]
        best=None
        for lane in options:
            for delta in ([0.] if rad>=span+.5 else [])+[
                    side*(rad+span+3.+2.*n) for n in range(17) for side in (1,-1)]:
                # Outside text between the lip and bottom would land on the
                # cut material beside the hole. Prefer the exit of the lane.
                if delta and low<lane<high:continue
                cost=.19*abs(lane-y)+.29*abs(delta)+(1. if delta else 0.)
                if best and cost>=best[0]:continue
                rect=(control_box(i,x+delta,lane,footprint) if footprint
                      else box(i,x+delta,lane,span))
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
        elif footprint:
            raise AssociationError('孔径、偏差与轴线公差组合后无安全空白，请换侧或局部放大')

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
        ends=[]
        for t in targets:
            g=t[1]
            if h.get('solid') and g[0]=='line':
                hits=[z for z in (lo,hi) if _transverse(g[1],g[2],h,z)]
                require(len(hits)==1,'断面端线不在孔口、台肩或平底')
                ends.append(hits[0])
                continue
            require(g[0]=='circle','断面深度缺少同轴肩部')
            a,r=_world(g[1],h)
            require(hypot(*r)<EPS and abs(dot(g[2],h['axis']))>.99999,'深度错绑到相邻轴')
            if h.get('solid'):
                require(any(abs(g[3]-v)<EPS for v in _radii(h,a)[0]),'圆肩半径与本层不符')
            ends.append(a)
        require(dist(sorted(ends),[lo,hi])<EPS,'深度起止面不符')


def section_source(profile):
    """Measure from the open end to each real shoulder, never to a drill point.

    The last axial length of an open stack is a remaining wall thickness.
    It is not a drilling depth. Use its interval to constrain the diameter.
    """
    if profile.get('kind') in ('stepped_to_channel','channel_stop'):
        from channel_sections import source
        return source(profile)
    if profile.get('kind')=='radial_channel':
        a,b=profile['entry'],profile['other']
        span=profile['section_span']
        joint=profile['intersection']
        outer,inner=joint['outer_diameter']/2,joint['diameter']/2
        require(a['mode']=='curved' and b['mode']=='channel' and profile['through'] is None and
                profile['depth_mm'] is None and inner>b['diameter']/2 and span>EPS and
                abs(outer-inner-span)<EPS and joint['axis_offset']<EPS and
                all(dist(p['center'],[x+y*r for x,y in zip(joint['center'],a['normal'])])<EPS
                    for p,r in ((a,outer),(b,inner))),'径向孔未证实从同轴外圆通至内孔')
        radial_step='shoulder' in profile
        if radial_step:
            from radial_seats import section_layers
            stages=section_layers(profile)
        else:
            require(len(profile['stages'])==1 and abs(a['diameter']-b['diameter'])<EPS,
                    '径向孔入口直径与出口不符且无已核实台阶')
            stages=[dict(face=a['face'],diameter=a['diameter'],start=0.,depth=None,end_limit=span,end='channel')]
        return dict(face=a['face'],kind='stepped',entry=a['center'],axis=[-x for x in a['normal']],
                    mouth_diameter=a['diameter'],shaft_axis=profile['shaft_axis'],section_span=span,
                    stages=stages,solid=True,radial_step=radial_step)
    if profile.get('kind') in ('shaft_through','shaft_blind'):
        a,b=profile['entry'],profile['other']
        through=profile['kind']=='shaft_through'
        span=profile['section_span']
        require(a['mode']=='curved' and span>EPS and abs(span-dist(a['center'],b['center']))<EPS
                and profile.get('through') is through and profile.get('depth_mm') is None
                and (b['mode']=='curved' if through else b['mode'] in ('flat','tip')),
                '横孔的外圆交点或孔底与实体不一致')
        layer=dict(face=a['face'],diameter=a['diameter'],start=0.,
                   depth=None if through else span,end_limit=span,end=b['mode'])
        return dict(face=a['face'],kind='stepped',entry=a['center'],axis=[-x for x in a['normal']],
                    mouth_diameter=a['diameter'],shaft_axis=profile['shaft_axis'],section_span=span,
                    stages=[layer],solid=True)
    require(profile.get('through') in (True,False) and profile.get('stages')
            and profile['entry']['mode']=='open', '实体孔的开口或终止条件不明')
    start=profile['entry']
    stop=profile['other']
    require((stop['mode']=='open' and profile['through'] is True)
            or (stop['mode'] in ('flat','tip') and profile['through'] is False),
            '实体孔的贯通状态与终止面不一致')
    stages=[]
    prior=0.
    for j,t in enumerate(profile['stages']):
        last=j==len(profile['stages'])-1
        require(t['face']==profile['faces'][j] and t['diameter']>0 and
                abs(t['from_mm']-prior)<EPS and t['to_mm']>prior and
                t['end']==(stop['mode'] if last else 'shoulder'),
                '同轴孔分层不连续或肩面不成立')
        prior=t['to_mm']
        stages.append(dict(face=t['face'],diameter=t['diameter'],start=t['from_mm'],
                           depth=None if last and profile['through'] else prior,end_limit=prior,end=t['end']))
    require(abs(prior-dist(start['center'],stop['center']))<EPS and
            (profile['depth_mm'] is None if profile['through'] else
             abs(profile['depth_mm']-prior)<EPS), '终止面与孔轴长度不符')
    return dict(face=start['face'],kind='stepped',entry=start['center'],
                axis=[-x for x in start['normal']],mouth_diameter=start['diameter'],
                stages=stages,solid=True,**(dict(section_normal=profile['intersection']['axis'])
                    if profile.get('intersection',{}).get('side_window') else {}))
