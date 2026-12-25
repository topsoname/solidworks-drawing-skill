"""Apply a fixture plan on a verified native drawing batch. All plane selection precedes annotation."""
from collections import defaultdict
from math import dist, hypot
import fixture_native as native
from fixture_sheet import require
import factory_holes as holes
from factory_datum import member,point,stations,shared_origins
from factory_spacing import arrow_fit
from factory_layout import common_lanes

def link_centers(draft,pack,*,outer_centers=None,call=None):
    """One graph per projection, no distance cut-off, independent of diameter and of group labels."""
    index=defaultdict(list)
    for p in pack['located']:index[p['view']].append(p['rim'])
    for k,indices in (outer_centers or {}).items():index[k].extend(indices)
    for k,indices in index.items():
        scale=draft.base['ex'][k]['mat'][12]
        pts,_=native.projected(draft.base['G'][k],indices,scale)
        sets=native.insert_centers(draft.m,draft.V[k],pts,lambda j:draft.edge(k,j),scale,call)
        for ids,r in sets:draft.centers.append([k,ids,r])
    return dict(index)

def footprint(scene,k):
    a=scene['G'][k];s=scene['ex'][k]['mat'][12]
    xy=[]
    for g in a.values():
        if g[1]=='l':xy.extend((g[2:4],g[4:6]))
        elif g[1]=='c' and 'projected'not in g and g[5]>359.999:
            r=g[4]*s/2;xy.extend([(g[2]-r,g[3]-r),(g[2]+r,g[3]+r)])
    require(xy,'缺少投影轮廓')
    return [op(p[j]for p in xy) for op in (min,max)for j in (0,1)]

def chains(scene,planes,*,blocked=(),first=5.2,pitch=5.1):
    """Project approved part origins first, then keep axial families on their reference side."""
    shared_origins(scene,planes,[q for p in planes for q in p.get('basis',())])
    preference=defaultdict(list)
    for one in planes:
        for d,side in enumerate(one.get('sides',(None,None))):
            if side:preference[one['view'],d].append(side)
    for key,x in preference.items():require(len(set(x))==1,'同向尺寸链的首选侧不唯一')
    by=defaultdict(list);used=set(blocked);rows=[]
    for plane in planes:
        if plane.get('table'):continue
        k=plane['view'];m=scene['ex'][k]['mat'];scale=m[12]
        g=scene['G'][k];box=footprint(scene,k)
        if plane.get('sharp_limits') is not None:require(plane.get('sharp_reason'),'虚交点需有明确依据')
        for axis,base in enumerate(plane['origin']):
            refs=stations(scene,k,plane['ids'],axis,base,plane['face'],limits=plane.get('sharp_limits'))
            side=plane.get('sides',[None,None])[axis]
            if not side:
                side=(preference.get((k,axis))or [-1])[0]
            for u,v in zip(refs,refs[1:]):
                start,end=[point(member(g,t),t,axis)for t in (u,v)]
                key=(k,axis,round(min(start,end),4),round(max(start,end),4))
                if key in used:continue
                used.add(key)
                mid=(start+end)/2
                length=abs(start-end)
                val=round(length/scale,3)
                precision=len(f'{val:.3f}'.rstrip('0').split('.')[-1])
                name=len(rows)
                arrow=arrow_fit(length,f'{val:.3f}'.rstrip('0').rstrip('.'))['arrow']
                by[k].append(dict(id=name,axis='hv'[axis],side=side,ends=[start,end],outside=bool(arrow)))
                rows.append(dict(k=k,kind='hv'[axis],ref=[u,v],mm=val,xy=[mid,mid],opt=dict(arrow=arrow,precision=precision)))
    for k,segments in by.items():
        lanes=common_lanes(footprint(scene,k),segments,first=first,pitch=pitch)
        for name,lane in lanes.items():rows[name]['xy'][int(rows[name]['kind']=='h')]=lane
    return rows

def point_distance(xy,line):
    x,y=xy;u,v,w,z=line[:4];dx=w-u;dy=z-v
    t=min(1.,max(0.,((x-u)*dx+(y-v)*dy)/max(1.e-10,dx*dx+dy*dy)))
    return hypot(x-u-t*dx,y-v-t*dy)

def obstacles(scene,k):
    scale=scene['ex'][k]['mat'][12]
    return [(g[2],g[3],g[4]*scale/2)for g in scene['G'][k].values()if g[1]=='c' and g[5]>359.99 and 'projected' not in g]

def clearance(scene,k,rim,leader,*,tip_length=4.12,tip_radius=.62):
    """Available paper gap, including the arrow, to other physical mouths. Don't test a target against itself."""
    origin=scene['G'][k][str(rim)][2:4]
    a,b,c,d=leader[:4]
    if dist([a,b],origin)>dist([c,d],origin):a,b,c,d=c,d,a,b
    length=hypot(c-a,d-b)
    if length<.001:return -100.
    t=min(1,tip_length/length)
    head=[a,b,a+(c-a)*t,b+(d-b)*t]
    gap=100.
    for x,y,r in obstacles(scene,k):
        if dist(origin,(x,y))<.005:continue
        gap=min(gap,point_distance([x,y],leader)-r,point_distance([x,y],head)-r-tip_radius)
    return gap

def reroute(scene,k,rim,leader,xy,*,minimum=.4):
    """When another hole masks the arrow, shift the whole landing minimally; retain the true target.
    This estimates the new native wing. The caller must read the solved leader back after the drag.
    """
    x,y=xy
    if clearance(scene,k,rim,leader)>=minimum:return xy
    g=scene['G'][k][str(rim)]
    px,py=g[2:4];r=scene['ex'][k]['mat'][12]*g[4]/2
    a,b,c,d=leader[:4]
    if dist([a,b],[px,py])>dist([c,d],[px,py]):c,d=a,b
    trial=[]
    for step in range(1,17):
        for dx in (0,-step*.5,step*.5):
            for dy in (0,-step*.5,step*.5):
                if not (dx or dy):continue
                ax,ay=c+dx,d+dy;l=hypot(ax-px,ay-py)
                if l<r+4.25 or (ax-px)*(c-px)<=0:continue
                if abs(ay-py)<1.7:continue
                uv=[px+r*(ax-px)/l,py+r*(ay-py)/l,ax,ay]
                free=clearance(scene,k,rim,uv)
                if free>=minimum:trial.append((hypot(dx,dy)-min(1.5,free)*.2,x+dx,y+dy))
        if trial:break
    if trial:return list(min(trial)[1:])
    return None

def spot(scene,g,bounds,occupied=(),*,dimensions=(),clearance_mm=.48):
    """Find a short unambiguous leader. Blank areas inside and outside compete on usable space."""
    k=g['view'];gs=scene['G'][k];s=scene['ex'][k]['mat'][12]
    x0,y0,x1,y1=bounds
    size=34 if g['kind'] in ('cb','blind_cb','tap','partial') else 20
    high=5 if size==34 else 3.35
    choices=[]
    from factory_job import outside
    halo=obstacles(scene,k)
    lines=[v[2:6]for v in gs.values() if v[1]=='l']
    spans=[('edge',j,z)for j,z in enumerate(lines)]
    spans.extend(('dimension',j,z)for j,z in enumerate(dimensions))
    for rim in g['rims']:
        e=gs[str(rim)];px,py=e[2:4];r=e[4]*s*.5
        for side in (-1,1):
            for dy in (-6,6,-10,10,0,-16,16):
                for gap in (6,10,14,21,28,36,46):
                    x=px+side*(r+gap+.5*size);y=py+dy
                    a,b,c,d=x-size/2,y-high,x+size/2,y+high
                    rect=[a,b,c,d]
                    if a<x0+1 or b<y0+1 or c>x1-1 or d>y1-1:continue
                    if any(not outside(rect,q)for q in occupied):continue
                    if any(max(a-X,0,X-c)**2+max(b-Y,0,Y-d)**2<(R+.45)**2 for X,Y,R in halo):continue
                    if any(not outside(rect,(min(u,w),min(v,z),max(u,w),max(v,z)))for u,v,w,z in lines):continue
                    ex=x-side*size/2;ey=y-2.04 if size==20 else y
                    length=hypot(ex-px,ey-py);u=px+r*(ex-px)/length;v=py+r*(ey-py)/length
                    room=clearance(scene,k,rim,[u,v,ex,ey])
                    if room<clearance_mm or next(arrow_hits([u,v,ex,ey],spans),None) is not None:continue
                    choices.append((length-min(4.,room)*.65+(3. if dy==0 else 0),rim,x,y,rect))
    if choices:
        _,j,x,y,rect=min(choices)
        return dict(rim=j,view=k,xy=[x,y],box=rect)
    return None

def compose(scene,pack,fields,*,reserved=(),hints=(),existing=(),lines=None):
    """Prepare in memory. Hints are optional local placement choices only, never lengths or hole counts."""
    occupied=list(reserved);pending=list(pack['issues']);result=[]
    for g in sorted(pack['groups'],key=lambda g:len(g['rims'])):
        k=g['view']
        if g['table'] or any(set(x.get('faces',()))&set(g['ids']) for x in pending):continue
        found=[e for e in existing if e['kind']in ('hole','d') and e['k']==k and e['ref'][0]in g['rims']]
        if len(found)>1:pending.append(dict(code='duplicate',view=k,faces=g['ids'],rims=g['rims'],problem='同一孔系有多个关联尺寸'))
        if found:continue
        matches=[q for q in hints if q['view']==k and q['rim'] in g['rims']]
        require(len(matches)<=1,'同一孔组位置不唯一')
        where=matches[0] if matches else spot(scene,g,fields[k],occupied,dimensions=(lines or {}).get(k,()))
        if not where:
            pending.append(dict(code='space',view=k,faces=g['ids'],rims=g['rims'],problem='没有同时避开孔口和周围视图的位置'))
            continue
        if where.get('box'):occupied.append(where['box'])
        result.append(dict(**where,spec=holes.specification(g)))
    return result,pending

def apply(draft,pack,positions,*,dimensions=()):
    """Commit only independent, uniquely resolved groups; re-running a closed group adds nothing."""
    writer=holes.emit(draft,pack)
    for d in dimensions:
        if any(d['k']==e['k'] and d['kind']==e['kind'] and d['ref'] in (e['ref'],e['ref'][::-1]) for e in draft.done):continue
        draft.push(d['k'],d['kind'],d['ref'],*d['xy'],d['mm'],**d['opt'])
    for p in positions:writer(p['view'],p['rim'],*p['xy'])
    require(not getattr(draft,'errors',()),'原生对象未全部完成，保留工作副本')
    return draft.done

class NativeDraft:
    """Attach only to the working copy. Keep native entities matched by 3D geometry and view, never by index alone."""
    def __init__(self,batch,scene,*,owned=()):
        self.batch=batch;self.m=batch.b.m;self.V=batch.b.V;self.base=scene
        self.done=list(owned);self.errors=[];self.centers=[];self.lookup={}
        require(not self.m.IsOpenedReadOnly,'只允许操作已登记的可写工作副本')
        for k,v in self.V.items():
            prior=scene['ex'][k]
            require(prior['name']==v.GetName2 and
                    max(abs(a-b) for a,b in zip(prior['mat'][:13],v.ModelToViewTransform.ArrayData[:13]))<.000002,
                    '投影名称、比例或位置有变化，应重新采集')
    def key(self,k,r):return member(self.base['G'][k],r)
    def loc(self,k,r,axis):return point(self.key(k,r),r,axis)
    def reid(self,k,ref):
        from auto_associate import edge_key,key
        idx=ref if isinstance(ref,int)else ref[0]
        entry=self.key(k,idx)
        if (k,idx)not in self.lookup:
            target=key(edge_key(entry))
            choices=[n for n,q in self.batch.b.G[k].items() if entry[1]==q[1]
                     and key(edge_key(q))==target and dist(q[2:4],entry[2:4])<.004 and
                     (q[1]!='c' or abs(q[6]-entry[6])<.004)]
            require(len(choices)==1,'目标边和视图没有唯一对应，不能就近转挂')
            self.batch.verify_edge(k,choices[0])
            self.lookup[k,idx]=choices[0]
        hit=self.lookup[k,idx]
        if isinstance(ref,int):return hit
        require(entry[1]=='l' and ref[1] in (0,1),'无效的定位端点')
        v=self.batch.b.E[k][hit];p=entry[8+ref[1]]
        ends=[i for i,t in enumerate((v.GetStartVertex,v.GetEndVertex))
              if t is not None and dist([a*1000 for a in t.GetPoint],p)<.002]
        require(len(ends)==1,'找不到实际定位顶点')
        return hit,ends[0]
    def edge(self,k,ref):
        from turret_writer import get_object
        return get_object(self.batch,k,self.reid(k,ref))
    def push(self,k,kind,refs,x,y,num=None,**opt):
        from turret_writer import dimension
        q=dimension(self.batch,k,[self.reid(k,j)for j in refs],(x,y),kind,num,spec=opt)
        self.done.append(dict(k=k,n=q.GetName,kind=kind,ref=refs,xy=[x,y],mm=num,opt=opt))
        return q

def prepare(model,scene,policy,fields,*,decisions=None,rest=(),reserved=(),hints=(),planes=(),lines=None):
    """Compute a draft without opening another document. Only resolved groups become native mark candidates."""
    import factory_loop as loop
    facts,pack=loop.analyze(model,scene,policy,decisions=decisions,return_pack=True)
    places,points=compose(scene,pack,fields,existing=rest,reserved=reserved,hints=hints,lines=lines)
    lengths=chains(scene,planes) if planes else []
    return dict(pack=pack,positions=places,dimensions=lengths,points=points)

def arrow_hits(leader,spans,length=4.08,half=.56,pad=.1):
    """Clip each obstacle to the actual tapered arrow, not to the whole leader's bounding box."""
    a,b,c,d=leader[:4]
    size=hypot(c-a,d-b)
    if size<.01:return
    dx,dy=(c-a)/size,(d-b)/size
    def uv(x,y):return ((x-a)*dx+(y-b)*dy,(y-b)*dx-(x-a)*dy)
    for other,j,line in spans:
        p,q=uv(*line[:2]);r,s=uv(*line[2:4])
        if min(p,r)>length+pad or max(p,r)<.15:continue
        lo=0.;hi=1.
        for h,i in ((p-.15,r-.15),(length+pad-p,length+pad-r),
                    (half*p/length+pad-q,half*r/length+pad-s),
                    (half*p/length+pad+q,half*r/length+pad+s)):
            if max(h,i)<0:lo=2;break
            if h<0:lo=max(lo,-h/(i-h))
            if i<0:hi=min(hi,h/(h-i))
        if lo<=hi:yield other,j

def flag_arrows(plan,scene=None,*,length=4.08,half=.56,pad=.1):
    """Contact with the filled arrow is a defect. A clear crossing beyond its base is allowed.
    Intersect dimension strokes with the tapered triangle in leader coordinates.
    """
    result=[]
    for k,rows in plan['rows'].items():
        desc={q['n']:q for q in plan['done'] if q['k']==k}
        spans=[(row['n'],j,line) for row in rows if desc.get(row['n'],{}).get('kind') in ('h','v')
               for j,line in enumerate(row.get('line',()))]
        if scene:
            spans.extend(('edge',int(j),line[2:6]) for j,line in scene['G'].get(k,{}).items() if line[1]=='l')
        for row in rows:
            n=row['n'];g=desc.get(n,{});kind=g.get('kind')
            lines=row.get('line',())
            if kind=='a' and g.get('opt',{}).get('arrow')==1 and len(lines)==5:
                # Two witness strokes, two native tails and the measured segment. Check the two tips
                # from the display data only when both tails start at actual ends and face outwards.
                p,q=lines[3][:2],lines[3][2:4]
                pair=[lines[2],lines[4]]
                def points_out(line,p,q):
                    x,y,u,v=line[:4]
                    return (hypot(x-p[0],y-p[1])<.005 and
                        (u-x)*(q[0]-x)+(v-y)*(q[1]-y)<0 and
                        abs((u-x)*(q[1]-y)-(v-y)*(q[0]-x))<.005)
                if not (points_out(pair[0],p,q)and points_out(pair[1],q,p)):continue
            elif kind in ('c','d','hole','r') and len(lines)>int(kind=='c'):
                pair=[lines[int(kind=='c')]]
            else:continue
            for ray in pair:
                a,b,c,d=ray[:4]
                for other,j in arrow_hits((a,b,c,d),spans,length,half,pad):
                    result.append(dict(code='arrow',view=k,name=n,obstacle=other,stroke=j,
                          problem='尺寸线、界线或轮廓穿过箭头实体',box=[a-11,b-11,a+11,b+11]))
    return result
