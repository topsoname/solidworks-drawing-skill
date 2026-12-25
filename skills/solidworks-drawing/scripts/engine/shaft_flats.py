"""Measure the stock remaining at a shaft-end flat, in model mm.

Only parallel full-chord cuts on an exterior journal are eligible. A shoulder
arc locates the flat. For a single flat the far point is on the surviving
circular arc, never on an end chamfer. Two opposite flats measure to each other.
"""
from collections import defaultdict
from math import acos,degrees,dist,sqrt,tau
from association_guard import require
from feature_views import _camera,_ok,place_span
from analytic_lands import _range,_normal,_interval,_plane,_is_view,_wall

_E=.001


def _candidate(f,land):
    _,a,c,r,lo,hi=land
    n=_normal(f)
    if n is None or n==a:return
    w=3-n-a
    s=1 if f['props'][n]>0 else -1
    pos,other=_range(f,n)
    t=s*(pos-c[n])
    if abs(other-pos)>.00015 or not _E<t<r-_E:return
    u=sqrt(r*r-t*t)
    if not _interval(f,w,c[w]-u,c[w]+u):return
    p,q=_range(f,a)
    if lo+_E<p<hi-_E and q>=hi-.0001:
        sign=1
        start,end,lip=p,q,hi
    elif lo+_E<q<hi-_E and p<=lo+.0001:
        sign=-1
        start,end,lip=q,p,lo
    else:return
    if f['code'][1]+.002<2*u*abs(start-lip):return
    return dict(face=f['j'],radial=n,width_axis=w,side=s,offset=t,
                sign=sign,start=start,end=end,lip=lip,angle=2*acos(t/r),half=u)


def _end(f,a,c,r,cut):
    if not _plane(f,a) or not _interval(f,a,cut['end'],cut['end']):return False
    if f['props'][a]*cut['sign']<.99999:return False
    n,w=cut['radial'],cut['width_axis']
    l,h=_range(f,w)
    p,q=_range(f,n)
    return (abs(l+h-2*c[w])<.00025 and h<=c[w]+r+_E and
            p+_E<c[n]<q-_E and p>=c[n]-r-_E and q<=c[n]+r+_E)


def _contacts(scan,j):
    if isinstance(scan,dict):
        edges=scan.get('neighbors',{})
        return edges.get(str(j),edges.get(j,()))
    if not hasattr(scan,'face_at') or not hasattr(scan,'adj'):return ()
    from turret_scan import _optional
    def call(obj):
        return obj() if type(obj).__name__ in ('method','function','builtin_function_or_method') else obj
    return [scan.adj(edge) for edge in _optional(scan.face_at(j),'GetEdges',call) or ()]


def recognize(scan):
    """Only request CAD neighbours of geometrically plausible, interrupted lands."""
    faces=scan['faces'] if isinstance(scan,dict) else scan.faces
    by=defaultdict(list)
    planes=[]
    for f in faces:
        if f['code'][0]!=4001 or len(f.get('props') or ())!=3:continue
        n=_normal(f)
        if n is None:continue
        planes.append(f)
        for i in range(3):
            if i!=n:by[i,int(round(sum(_range(f,i))*500))].append(f)
    result=[]
    for f in faces:
        wall=_wall(f)
        if not wall:continue
        rev,a,c,r,lo,hi=wall
        if rev or f['code'][1]>tau*r*(hi-lo)-.0005:continue
        tests={}
        for w in range(3):
            if w==a:continue
            for delta in (-1,0,1):
                for p in by[w,int(round(c[w]*1000))+delta]:
                    if p['j'] in tests:continue
                    rec=_candidate(p,wall)
                    if rec:tests[p['j']]=rec
        if not tests:continue
        pairs=_contacts(scan,f['j'])
        cuts=[h for j,h in tests.items()
              if sum(1 for pair in pairs if pair and len(pair)==2 and set(pair)=={j,f['j']})==2]
        if len(cuts) not in (1,2):continue
        cuts.sort(key=lambda b:b['side'])
        first=cuts[0]
        n=first['radial']
        if len(cuts)==2:
            second=cuts[1]
            if (first['side']==second['side'] or first['radial']!=second['radial'] or
                any(abs(first[k]-second[k])>.00015 for k in ('start','end','offset','sign'))):continue
        # Area conservation excludes another groove, keyseat or local removal.
        area=tau*r*(hi-lo)-sum(h['angle']*r*abs(h['start']-h['lip']) for h in cuts)
        if abs(f['code'][1]-area)>max(.002,area*.000005):continue
        end=[p for p in planes if _end(p,a,c,r,first)]
        if len(end)!=1:continue
        ht=first['offset']+(r if len(cuts)==1 else cuts[1]['offset'])
        result.append(dict(carrier=f['j'],flats=[h['face'] for h in cuts],end_face=end[0]['j'],
                           end_diameter=round(_range(end[0],first['width_axis'])[1]-_range(end[0],first['width_axis'])[0],5),
                           axis=a,center=list(c),diameter=round(2*r,5),cuts=cuts,
                           height=round(ht,5),length=round(abs(first['end']-first['start']),5)))
    return result


def suggestions(scan,keys):
    return [dict(carrier=keys[h['carrier']],flats=[keys[j] for j in h['flats']],
                 end_face=keys[h['end_face']],axis=h['axis'],diameter=h['diameter'],
                 height=h['height'],length=h['length'],
                 measure='to_opposite_tangent' if len(h['cuts'])==1 else 'across_flats')
            for h in recognize(scan)]

def _paper(p,m):
    return [sum(p[j]*m[j*3+i] for j in range(3))*m[12]+m[9+i]*1000 for i in range(3)]


def _points(h,cut,x):
    for s in (-1,1):
        p=list(h['center'])
        p[h['axis']]=x
        p[cut['radial']]+=cut['side']*cut['offset']
        p[cut['width_axis']]+=s*cut['half']
        yield p


def _arc(data,k,h,cut,m,shoulder=True):
    """Verify angle, diameter, actual endpoints and axial station together."""
    p=list(h['center'])
    p[h['axis']]=x=cut['start'] if shoulder else cut['lip']
    angle=degrees(cut['angle'])
    if not shoulder:angle=360.-angle
    ends=list(_points(h,cut,x))
    for i,e in data.G[k].items():
        if (len(e)<10 or e[1]!='c' or h['carrier'] not in data.A[k][i]
            or abs(e[4]-h['diameter'])>.0003 or abs(e[5]-angle)>.003
            or not e[9] or dist(p,e[9])>_E or dist(_paper(p,m),[e[2],e[3],e[6]])>_E
            or not all(any(dist(_paper(q,m),u)<_E for u in e[7:9]) for q in ends)):continue
        yield i,ends


def _end_rims(data,k,h,m):
    end=h['cuts'][0]['end']
    a=h['axis']
    center=list(h['center'])
    center[a]=end
    for j,g in data.G[k].items():
        if (len(g)<10 or g[1]!='c' or h['end_face'] not in data.A[k][j] or not g[9]
                or abs(h['end_diameter']-g[4])>_E or dist(g[9],center)>_E
                or dist(_paper(center,m),[g[2],g[3],g[6]])>_E):continue
        # Only outer arcs on the end face, never a concentric bore.
        yield j


def _choices(data,h,measure,view):
    a=h['axis']
    cuts=h['cuts']
    cut=cuts[0]
    n=cut['radial']
    height=measure=='height'
    dim=n if height else a
    for k,v in data.views.items():
        if view and view!=k or v.get('type') in (2,3) or v.get('broken_out'):continue
        m=_camera(v)
        if not m or not _is_view(m,a if height else n):continue
        if height and m[3*a+2]*cut['sign']<0:continue
        idx=[u for u in range(2)if abs(m[dim*3+u])>.999999999]
        if len(idx)!=1:continue
        i=idx[0]
        fi=0
        if not height:
            near=[j for j,c in enumerate(cuts) if m[3*n+2]*c['side']>.999999]
            if not near:continue
            fi=near[0]
        short=list(_arc(data,k,h,cuts[fi],m))
        if len(short)!=1:continue
        (first,pts),=short
        other=None
        p1=[_paper(p,m) for p in pts]
        if height:
            if len(cuts)==1:
                long=list(_arc(data,k,h,cut,m,False))
                if len(long)!=1:continue
                (second,ends),=long
                o=list(h['center'])
                o[n]-=cut['side']*h['diameter']/2
                o[a]=cut['lip']
                p2=[_paper(o,m)]
            else:
                mate=list(_arc(data,k,h,cuts[1],m))
                if len(mate)!=1:continue
                (second,other),=mate
                p2=[_paper(p,m) for p in other]
        else:
            rim=list(_end_rims(data,k,h,m))
            if not rim:continue
            e=data.G[k]
            second=max(rim,key=lambda j:(e[j][4],e[j][5],max(p[1-i]for p in e[j][7:9])))
            c=e[second]
            # An axial view measures between projected arcs, with no end offset.
            p2=c[7:9]
        def bounds(uvs):return [f(z[1-i] for z in uvs) for f in (min,max)]
        span=sorted([p1[0][i],p2[0][i]])
        val=h[measure]
        if (max(max(abs(z[i]-pq[0][i]) for z in pq) for pq in (p1,p2))>_E or
                abs(span[1]-span[0]-m[12]*val)>.001):continue
        yield dict(view=k,axis='hv'[i],scale=m[12],value=val,span=span,overlap=0.,
                   edges=[first,second],endpoints=[bounds(p1),bounds(p2)],
                   vertices=[pts,other] if height else [None,None])


def _geometry(data,job,h):
    k=job['view']
    m=data.views[k]['mat']
    other=int(job['axis']=='h')
    for i,pts in zip(job['edges'],job['vertices']):
        if pts:
            station=job['xy'][other]
            p=min(pts,key=lambda x:abs(_paper(x,m)[other]-station))
            yield ['vertex',p]
        else:
            g=data.G[k][i]
            yield ['circle',g[9],g[4]/2,g[5],h['axis']]


def _spec(action,measure,value):
    from size_limits import specification
    sp=action.get(measure+'_spec',{})
    require(isinstance(sp,dict) and set(sp)<={'precision','tol','limits','middle','arrow'},
            '轴类线性量取只接受已确认的偏差和显示属性')
    digits=len(f'{value:.5f}'.rstrip('0').partition('.')[2])
    sp={'precision':digits,**sp}
    require(type(sp['precision']) is int and digits<=sp['precision']<=8,'轴类线性尺寸显示精度不足')
    kind,lo,hi,*_=specification(sp,2)
    return sp,dict(tol=kind,limits=[lo,hi] if kind in (2,4,8) else None)


def plan(data,scan,actions,limits,occupied):
    from shop_rules import face_key
    from bore_actions import _measure
    ff={f['j']:f for f in scan.faces}
    candidates=recognize(scan)
    keys={j:face_key(f) for j,f in ff.items()}
    seen=set()
    out={}
    for ix,act in enumerate(actions):
        if act['kind']!='shaft_flat':continue
        require(set(act)<={'kind','id','carrier','flats','height_spec','length_spec',
                           'view','length_view','length'},'铣扁尺寸须从本件取值')
        flats=act.get('flats')
        require(isinstance(flats,list) and 1<=len(flats)<=2 and all(isinstance(k,str) for k in flats)
                and len(set(flats))==len(flats),'须列出一个铣平面或一对相对平面')
        match=[h for h in candidates if keys[h['carrier']]==act.get('carrier') and
               sorted(keys[j] for j in h['flats'])==sorted(flats)]
        require(len(match)==1,'未找到唯一的轴端铣平面及完整外圆证据')
        h,=match
        take_length=act.get('length',True)
        require(type(take_length) is bool and (take_length or not {'length_view','length_spec'}&set(act)),
                '轴向长度选项与精度设置不符')
        faces=[h['carrier'],*h['flats']]+([h['end_face']] if take_length else [])
        require(all(list(keys.values()).count(keys[i])==1 and _ok(ff[i],'location') for i in faces),
                '铣扁或端面不唯一或不在本件确认的加工和定位范围内')
        require(h['carrier'] not in seen,'同一铣扁重复控制')
        seen.add(h['carrier'])
        out[ix]=[]
        for name in (('height','length') if take_length else ('height',)):
            view=act.get('view' if name=='height' else 'length_view')
            choices=list(_choices(data,h,name,view))
            require(choices,'铣扁缺少直接可见的端视肩弧、对侧轮廓或轴向起止边')
            sp,tol=_spec(act,name,h[name])
            job=place_span(choices,data.views,limits,occupied,spec=sp)
            alias=(act['id']+'_'+name) if act.get('id') else None
            out[ix].append(_measure(job,h['carrier'],'shaft_flat',sp,alias,measure=name,
                           axis=job['axis'],geometry=list(_geometry(data,job,h)),**tol))
    return out

def references(batch,k,ids,proof):
    """Vertex order returned by GetCurveParams3 can differ from GetStartVertex."""
    out=[]
    for idx,g in zip(ids,proof['geometry']):
        if g[0]=='circle':
            out.append(idx)
            continue
        edge=batch.b.E[k][idx]
        match=[]
        for j,v in enumerate((edge.GetStartVertex,edge.GetEndVertex)):
            if v is not None and dist(batch.b.vector(batch.b.call(v.GetPoint)),g[1])<_E:match.append(j)
        require(len(match)==1,'铣扁的实际肩角顶点不再唯一')
        out.append((idx,match[0]))
    return out


def _same(target,expected):
    if expected[0]=='vertex':
        return target[0]=='vertex' and dist(target[1],expected[1])<_E
    if target[0]!='edge' or target[1][0]!='circle':return False
    _,center,r,sweep,a=expected
    e=target[1]
    return (dist(e[1],center)<_E and abs(e[3]-r)<_E and abs(degrees(e[4])-sweep)<.002
            and abs(e[2][a])>.999999)


def readback(rec,proof):
    dm=rec['dimension']
    require(rec['kind']==4 and dm['type']==2 and not dm['hole'] and dm['axis']==proof['axis']
            and abs(dm['value']*1000-proof['value'])<.0005,'铣扁尺寸方向、实测值或类型改变')
    require(len(rec['targets'])==len(proof['geometry'])==2,'须有两个铣扁尺寸关联')
    used=set()
    for g in proof['geometry']:
        hits=[i for i,t in enumerate(rec['targets']) if _same(t,g)]
        require(len(hits)==1 and hits[0] not in used,'铣扁转挂到另一截面、端点或倒角')
        used.add(hits[0])
        if proof['measure']=='height' and g[0]=='circle':
            require(dm['arc'][hits[0]]==3,'剩余高度应量至实际外圆的对侧切线')
    tol=dm['tolerance']
    require(tol['type']==proof['tol'],'铣扁公差类型改变')
    if proof['limits']:
        lo,hi=proof['limits']
        require(abs(tol['high']*1000-hi)<.00001 and
                (proof['tol']==4 or abs(tol['low']*1000-lo)<.00001),'铣扁尺寸偏差改变')
