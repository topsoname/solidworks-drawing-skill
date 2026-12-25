"""Origin-to-centre and centre-to-centre dimensions for a confirmed hole row.

The caller names the two *side faces* sharing edges with the entrance plane.
The dimensions stay in that plane's true-size view. Model measurements are
recovered from the selected edges, never inferred from the sheet outline.
"""
from math import dist, tau
from association_guard import require
from turret_reproject import dot
from feature_views import _camera, _straight, _ok, rim_options
from dimension_coverage import solve

EPS=.00021


def references(item,resolve):
    spec=item['locate']
    require(isinstance(spec,dict) and set(spec)=={'from_edges','method'} and
            spec['method'] in ('chain','baseline') and 'pitch_circle' not in item,
            '请确认本件孔列沿边连续定位或同一基准平行定位，圆周孔另按分布圆定位')
    keys=spec['from_edges']
    require(isinstance(keys,list) and len(keys)==2 and all(isinstance(j,str) and j for j in keys)
            and len(set(keys))==2,'请指定与开口面相接的两个独立定位侧面')
    return [resolve(j) for j in keys]


def _origins(data,k,m,ff,land,sides,depth):
    found={}
    for wall in sides:
        f=ff[wall]
        require(wall!=land and f['code'][0]==4001 and _ok(f,'location'),
                '孔列位置须从已确认的加工边起算')
        hits=[]
        for j,g in data.G[k].items():
            if set(data.A[k].get(j,()))!={wall,land}:continue
            for i in (0,1):
                if _straight(g,m,i) and abs(g[6]-depth)<.001*m[12]+.000002:
                    hits.append((i,j))
        require(len(hits)==1 and hits[0][0] not in found,
                '未找到与开口共面且互相垂直的唯一起算边，核实视图与相邻面')
        i,edge=hits[0]
        found[i]=edge
    return found


def _key(g,m):
    if g[1]=='l':
        return dict(ends=g[8:10])
    return dict(center=g[9],diameter=g[4],normal=list(m[2:9:3]))


def _level(g,m,i):
    return round(dot(g[9],m[i:9:3]),6)


def _collect(g,m,i,anchor,rims,method):
    # All peers at one station must have been validated as a single native
    # rectangular centre mark. Do not infer equal pitch from a pair of gaps.
    groups={}
    for rim in rims:
        x=_level(g[rim],m,i)
        groups.setdefault(x,[]).append(rim)
    zero=_level(g[anchor],m,i)
    require(min(abs(x-zero) for x in groups)>.001 and
            (zero<min(groups) or zero>max(groups)),
            '起算边穿过孔排或与孔心重合，需确认分段定位方式')
    xs=sorted(groups,reverse=zero>max(groups))
    origin='e'+str(anchor)
    coords={origin:zero}
    for x in xs:coords['c'+str(min(groups[x]))]=x
    ids=list(coords)
    candidates=[dict(id=str(j),nodes=[ids[0 if method=='baseline' else j-1],ids[j]])
                for j in range(1,len(ids))]
    result=solve(dict(axes={'local':coords},candidates=candidates))
    require(not result['issues'] and len(result['proposed'])==len(xs),
            '存在重复定位或未确定的孔心站位')
    return [[anchor]]+[groups[x] for x in xs],result['proposed']


def _ink_box(g,m,outline):
    """SOLIDWORKS GetOutline includes sheet-dependent dragging clearance."""
    xs,ys=[],[]
    for e in g.values():
        if e[1]=='l':
            xs.extend((e[2],e[4]))
            ys.extend((e[3],e[5]))
        elif e[1]=='c' and e[4]>0:
            r=e[4]*m[12]*.5
            xs.extend((e[2]-r,e[2]+r))
            ys.extend((e[3]-r,e[3]+r))
        else:
            return outline
    if not xs:return outline
    rect=(min(xs),min(ys),max(xs),max(ys))
    margins=[(a-b)*(1 if i<2 else -1) for i,(a,b) in enumerate(zip(rect,outline))]
    # Unequal or excessive margins can indicate a clipped / partial inventory.
    if min(margins)<-.001 or max(margins)>26. or max(margins)-min(margins)>.02:
        return outline
    return rect


def _arrange(data,k,m,i,levels,steps,limits,obstacles,method,model_box=None):
    from turret_chains import _aligned, _place
    from sheet_layout import inside
    g=data.G[k]
    view=data.views[k]
    box=model_box or _ink_box(g,m,view['outline'])
    boxes=[box]+[v['outline'] for key,v in data.views.items() if key!=k and v.get('outline')]
    trials=[]
    for side in (-1,1):
        def end(j):
            z=g[j]
            return (max if side>0 else min)(z[3-i],z[5-i]) if z[1]=='l' else z[3-i]
        nodes=[min(row,key=lambda j:(-side*end(j),j)) for row in levels]
        batch=[]
        for j,r in enumerate(steps,1):
            a,b=nodes[j-1 if method=='chain' else 0],nodes[j]
            val=r['value']
            span=sorted((g[a][2+i],g[b][2+i]))
            require(val>.001 and abs(span[1]-span[0]-val*m[12])<=.001*m[12]+.000005,
                    '定位跨距与三维实距不符')
            precision=len(f'{val:.6f}'.rstrip('0').partition('.')[2])
            batch.append(dict(view=k,axis='hv'[i],value=val,precision=precision,side=side,
                              span=span,edges=[a,b]))
        labels=list(obstacles)
        args=(dict(box=box),limits,boxes,labels,{})
        hits=_aligned(batch,*args) if method=='chain' else None
        if not hits:
            hits=[]
            for t in batch:
                hit=_place(t,*args)
                if not hit:break
                hits.append(hit)
                labels.append(hit[1])
        if len(hits)!=len(batch):continue
        cost=16.*(len({h[0] for h in hits})-1)
        skip=False
        for level,space,row in hits:
            y=row['xy'][1-i]
            cost+=8.*level
            for e in row['edges']:
                dx=g[e][2+i]
                a=end(e)
                cost+=abs(y-a)
                line=(a,dx,y,dx) if i else (dx,a,dx,y)
                if any(inside(line,r) for r,_ in obstacles):skip=True
        if not skip:trials.append((cost,hits))
    require(trials,'孔排定位被相邻视图或标注遮挡，需调整布局')
    best=min(trials,key=lambda t:t[0])[1]
    obstacles.extend(q for _,q,_ in best)
    return [r for _,_,r in best]


def model_box(data,k,ff):
    """Project the real part envelope, excluding native drag/scroller margins."""
    from turret_chains import _extent,_projection
    meta=data.views[k]
    rect=None
    if meta.get('type')==7:
        # A section identifier can extend the drag outline on just one side.
        bbox=_projection(meta,_extent(ff))
        if bbox and all(bbox['box'][j]>=meta['outline'][j]-.001 and
                        bbox['box'][j+2]<=meta['outline'][j+2]+.001 for j in (0,1)):
            rect=bbox['box']
    return rect


def plan(data,ff,item,group,first,resolve,limits,obstacles):
    from bore_actions import Measurement
    sides=references(item,resolve)
    mark=first.get('native_group')
    require(isinstance(mark,dict) and mark.get('kind')==(2 if len(group)==1 else 3),
            '需在同一正视投影用真实中心符号连接所有合标孔心')
    k=mark['k']
    m=_camera(data.views[k])
    require(m and data.views[k].get('outline'),'缺少定向视图或图幅')
    g=data.G[k]
    walls=[]
    for h in group:
        choices=rim_options(data,ff,h,view=k,entry_only=True)
        require(len(choices)==1,'定位孔与实际入口不是同一正投影')
        walls.append(choices[0]['edges'][0])
    require(len(walls)==len(set(walls)) and set(walls)==set(mark['ix']),
            '中心符号与定位尺寸的成员不一致')
    land=group[0]['entry']['plane']
    require(all(h['entry']['plane']==land for h in group),'孔列定位不能跨面')
    require(_ok(ff[land],'location') and all(_ok(ff[h['entry']['face']],'location') for h in group),
            '开口或起算面不在本件允许定位范围')
    origins=_origins(data,k,m,ff,land,sides,g[walls[0]][6])
    method=item['locate']['method']
    result=[]
    owner=first['proof']['face']
    proof_group=dict(view=data.views[k].get('name',k),members=[h['entry']['face'] for h in group])
    first['proof']['location']=proof_group
    rect=model_box(data,k,ff)
    for i,edge in sorted(origins.items()):
        proof_group['hv'[i]]=[list(m[i:9:3]),g[edge][8:10]]
        rows,steps=_collect(g,m,i,edge,walls,method)
        for t in _arrange(data,k,m,i,rows,steps,limits,obstacles,method,rect):
            ids=t['edges']
            proof=dict(role='center_location',location_owner=owner,axis=t['axis'],value=t['value'],
                       endpoints=[_key(g[j],m) for j in ids],direction=list(m[i:9:3]))
            result.append(Measurement(kind='size',id=None,view=k,axis=t['axis'],value=t['value'],
                                      ids=ids,xy=t['xy'],spec=dict(precision=t['precision']),proof=proof))
    return result


def verify_groups(receipts,profiles):
    """Every approved row needs a complete path back to both origin edges.

    Same coordinates on separate rows cannot cancel. A connected center
    group has one station for each distinct level along an axis.
    """
    from collections import defaultdict
    grouped=defaultdict(list)
    wanted={}
    for t in receipts:
        if 'location' in t:
            key=t['face']
            require(key not in wanted,'同一孔口重复要求定位')
            wanted[key]=t['location']
        if 'location_owner' in t or t['role']=='center_location':
            require('location_owner' in t,'定位尺寸缺少所属孔列')
            require(t['role']=='center_location','非孔心定位尺寸被纳入定位链')
            grouped[t['location_owner']].append(t)
    require(set(wanted)==set(grouped),'孔排缺少整组定位或存在未配对的定位尺寸')
    if not wanted:return
    openings={h['entry']['face']:h['entry'] for h in profiles if h.get('entry')}
    for key,target in wanted.items():
        members=target['members']
        require(key in members and len(set(members))==len(members) and all(i in openings for i in members),
                '孔列定位缺少实际入口')
        entries=[openings[i] for i in members]
        require(all(e['plane']==entries[0]['plane'] for e in entries),'定位孔发生换面')
        rows=grouped[key]
        require(all(t['binding'][0]==target['view'] for t in rows),'孔口及两向定位不在同一正投影')
        for axis in 'hv':
            direction,ends=target[axis]
            coordinates={'origin':round(dot(direction,ends[0]),6)}
            stations={round(dot(direction,e['center']),6) for e in entries}
            names={x:'p'+str(j) for j,x in enumerate(sorted(stations))}
            coordinates.update({k:v for v,k in names.items()})
            def node(e):
                if 'ends' in e:
                    require(e['ends']==ends,'孔列改用了另一条起算边')
                    return 'origin'
                hits=[q for q in entries if dist(q['center'],e['center'])<.001 and
                      abs(q['diameter']-e['diameter'])<.001]
                require(len(hits)==1,'定位端点不属于原孔列')
                return names[round(dot(direction,hits[0]['center']),6)]
            controls=[]
            for t in rows:
                if t['axis']!=axis:continue
                require(dist(t['direction'],direction)<.000001,'孔列定位方向改变')
                nodes=[node(e) for e in t['endpoints']]
                controls.append(dict(id=t['binding'][1],nodes=nodes,value=t['value']))
            result=solve(dict(axes={axis:coordinates},given=controls))
            require(not result['issues'],'孔列定位漏项、重复控制或未接到起算边 '+str(result['unresolved'][:3]))


def _same(actual,endpoint,arc):
    if actual[0]!='edge':return False
    geom=actual[1]
    if 'ends' in endpoint:
        return geom[0]=='line' and any(max(dist(x,y) for x,y in zip(ends,geom[1:3]))<.001
                    for ends in (endpoint['ends'],endpoint['ends'][::-1]))
    return (geom[0]=='circle' and arc==1 and abs(geom[4]-tau)<.00001 and
            abs(dot(geom[2],endpoint['normal']))>.999999999 and
            dist(geom[1],endpoint['center'])<.001 and
            abs(2*geom[3]-endpoint['diameter'])<.001)


def readback(r,proof):
    d=r['dimension']
    i='hv'.index(proof['axis'])
    require(r['kind']==4 and d['type'] in (2,11+i) and d['axis']==proof['axis'] and not d.get('par')
            and abs(d['value']*1000-proof['value'])<EPS,
            '孔列定位尺寸数值、测量方向或控制状态改变')
    refs=list(r['targets'])
    if r.get('center_reference'):
        for i,curve in r.get('center_support',()):
            require(0<=i<len(refs) and refs[i][:3]==['sketch',0,False],'中心臂与孔口不对应')
            refs[i]=['edge',curve]
    require(len(refs)==2 and len(d['arc'])==2 and
            any(all(_same(a,e,c) for a,e,c in zip(refs,ends,d['arc']))
                for ends in (proof['endpoints'],proof['endpoints'][::-1])),
            '定位尺寸未保留本件孔中心和原起算边')
    x,y=[dot(e['center'] if 'center' in e else e['ends'][0],proof['direction'])
         for e in proof['endpoints']]
    require(abs(abs(x-y)-proof['value'])<EPS,'定位尺寸与三维实距不符')
