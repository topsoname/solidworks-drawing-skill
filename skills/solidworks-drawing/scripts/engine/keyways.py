"""Recognize straight hub keyways and round-ended shaft keyseats.

Dimensions are derived from geometry only. A groove is not permission to
infer the service, key type, length of a mating key or manufacturing limits.
"""
from collections import defaultdict
from itertools import combinations
from math import asin, degrees, dist, pi, sqrt
from association_guard import require

from analytic_lands import EPS,_near,_range,_normal,_interval,_plane,_is_view

def _inside(a,b):
    return a[0]>=b[0]-EPS and a[1]<=b[1]+EPS

def _area(f,area):
    return abs(f['code'][1]-area)<max(.002,area*.00002)

def _open_end(faces,host,c,x,y,z,s,lo,hi,tip,r,R,level,edge):
    """A slot opens at an actual end, possibly through a concentric bevel.

    Require a complete end-face area (disk minus the notch), both cheek
    areas including the conical cut and one closed semicircle at the other
    end. Missing topology on a normal slot is not evidence of an open end.
    """
    from math import atan2,acosh
    at=tip['props'][z]
    sides=[(i,t) for i,t in enumerate((lo,hi)) if _near(abs(t-at),r)]
    if len(sides)!=1:return
    ix=1-sides[0][0]
    u=(lo,hi)[ix]
    sense=2*ix-1
    smin,smax=_range(host,z)
    if not smin+EPS<at<smax-EPS or not smin-EPS<=(lo,hi)[1-ix]<=smax+EPS:return
    if any(sense*(_range(f,z)[ix]-u)>EPS for f in faces):return
    if not _interval(tip,z,at,at-sense*r) or not _interval(tip,x,c[x]-r,c[x]+r):return
    wall_end=(smin,smax)[ix]
    length=abs(wall_end-at)
    bevel=sense*(u-wall_end)
    if bevel<-EPS or length<=EPS:return
    flat=[f for f in faces if _plane(f,z) and _interval(f,z,u,u)
          and _near(f['props'][z],sense)]
    if len(flat)!=1:return
    cap=flat[0]
    rt=(_range(cap,x)[1]-_range(cap,x)[0])/2
    if not r+EPS<rt<=R+EPS:return
    foot=sqrt(rt*rt-r*r)
    if foot<=level+EPS or not _interval(cap,x,c[x]-rt,c[x]+rt):return
    if not _interval(cap,y,c[y]-s*rt,c[y]+s*foot):return
    notch=r*foot+rt*rt*asin(r/rt)-2*r*level
    if not _area(cap,pi*rt*rt-notch):return
    wall_area=(edge-level)*length
    mouth=dict(index=ix,face=cap['j'],radius=round(rt,5))
    if bevel>EPS:
        if R-rt<EPS:return
        angle=atan2(R-rt,bevel)
        options=[]
        for f in faces:
            if f['code'][0]!=4003 or f.get('rev') is not False or not _interval(f,z,u,wall_end):continue
            p=f['props']
            if (len(p)<8 or abs(p[z+3]-1000*sense)>.001 or
                not _near(p[x],c[x]) or not _near(p[y],c[y]) or
                abs(abs(p[7]/1000)-angle)>.0003 or
                not _near(p[6]+(p[z]-wall_end)*sense*(R-rt)/bevel,R) or
                not _interval(f,x,c[x]-R,c[x]+R) or
                not _interval(f,y,c[y]-s*R,c[y]+s*edge)):continue
            options.append(f['j'])
        if len(options)!=1:return
        mouth['bevel']=options[0]
        # Integral of the cone/plane intersection, not a straight chord.
        def area(t):
            return .5*(t*sqrt(t*t-r*r)-r*r*acosh(t/r))
        wall_area+=bevel*((area(R)-area(rt))/(R-rt)-level)
    elif not _near(rt,R):return
    return mouth,wall_area,(wall_end+at)/2


def _match(host,walls,bottom,ends,faces=None):
    hub=not ends
    z=_normal(host)
    y=_normal(bottom)
    if y is None or z is None or y==z:return
    x=3-z-y
    c=list(host['props'][:3])
    R=host['props'][6]
    if R<EPS or bool(host.get('rev'))!=hub:return
    a,b=_range(bottom,x)
    r=(b-a)/2
    if not EPS<r<R-EPS or not _near((a+b)/2,c[x]):return
    lo,hi=_range(bottom,z)
    open_end=len(ends)==1
    if hi-lo<EPS or (not open_end and not _inside((lo,hi),_range(host,z))):return
    if hub and not _interval(host,z,lo,hi):return
    at=_range(bottom,y)[0]
    s=1 if at>c[y] else -1
    if not _near(bottom['props'][y],-s if hub else s):return
    level=abs(at-c[y])
    edge=sqrt(R*R-r*r)
    if not (level>R+EPS if hub else EPS<level<edge-EPS):return
    center=(lo+hi)/2
    if open_end:
        tip=ends[0]
        result=_open_end(faces,host,c,x,y,z,s,lo,hi,tip,r,R,level,edge)
        if not result:return
        mouth,wall_area,center=result
        tip_stations=[tip['props'][z]]
        start,stop=sorted(((lo,hi)[mouth['index']],tip['props'][z]))
        shape=(stop-start)*2*r+pi*r*r/2
    else:
        start,stop=(lo,hi) if hub else (lo+r,hi-r)
        shape=(hi-lo)*2*r if hub else (stop-start)*2*r+pi*r*r
        wall_area=(stop-start)*abs(level-edge)
        tip_stations=[start,stop]
    if stop-start<EPS:return
    if not _area(bottom,shape):return
    ordered=sorted(walls,key=lambda f:_range(f,x)[0])
    for wall,pos,n in zip(ordered,(a,b),(1,-1)):
        if (not _plane(wall,x) or not _interval(wall,x,pos,pos)
            or not _near(wall['props'][x],n) or not _interval(wall,z,start,stop)
            or not _interval(wall,y,at,c[y]+s*edge)
            or not _area(wall,wall_area)):return
    ends=sorted(ends,key=lambda f:f['props'][z])
    for tip,t in zip(ends,tip_stations):
        p=tip['props']
        if (_normal(tip)!=y or not _near(p[6],r) or not _near(p[x],c[x])
            or not _near(p[z],t) or not _interval(tip,y,at,c[y]+s*R)):return
    c[z]=center
    return dict(**(dict(mouth=mouth) if open_end else {}),kind='hub' if hub else 'shaft',floor=bottom['j'],carrier=host['j'],
                walls=[f['j'] for f in ordered],ends=[f['j'] for f in ends],
                axis=z,width_axis=x,radial=y,side=s,center=c,width=round(2*r,5),
                diameter=round(2*R,5),depth=round(abs(level-R),5),
                span=round(R+level,5),length=round(hi-lo,5),interval=[lo,hi],
                straight=[start,stop])

def recognize(faces,bores):
    """Use real end-wall topology plus areas and limits; no feature-name guesses."""
    ff={f['j']:f for f in faces}
    planes=defaultdict(list)
    for f in faces:
        if f['code'][0]==4001 and _normal(f) is not None:
            planes[_normal(f)].append(f)
    seats=defaultdict(list)
    accepted=defaultdict(list)
    for host in faces:
        i=host['j']
        if host['code'][0]!=4002 or not host.get('rev'):continue
        z=_normal(host)
        if z is None:continue
        if not bores:continue
        pairs=bores.get(str(i),bores.get(i,())) or ()
        if len(pairs)<4 or any(not p or len(p)!=2 or p.count(i)!=1 or
                               any(type(j) is not int or j<0 for j in p) for p in pairs):
            continue
        refs={j for p in pairs for j in p if j!=i}
        if any(j not in ff for j in refs):continue
        walls=[ff[j] for j in sorted(refs) if ff[j]['code'][0]==4001]
        # The two end mills share the carrier, floor and both straight side walls.
        outer=[ff[j] for j in refs if ff[j]['code'][0]==4002 and not ff[j].get('rev')]
        if len(outer)==1 and len(refs)==4 and len(walls)==3:
            seats[tuple(sorted(refs))].append(host)
        # A hub has two cut side edges on the cylinder. Test all real planar candidates.
        for p,q in combinations(walls,2):
            x=_normal(p)
            if x is None or x==z or not _plane(q,x) or p['props'][x]*q['props'][x]>-.999:continue
            if not _near(sum(_range(v,x)[0] for v in (p,q)),host['props'][x]*2):continue
            for bottom in planes[3-x-z]:
                row=_match(host,[p,q],bottom,[])
                if row:accepted[row['floor']].append(row)
    for refs,pair in seats.items():
        if len(pair) not in (1,2):continue
        host=next(ff[j] for j in refs if ff[j]['code'][0]==4002)
        walls=[ff[j] for j in refs if j!=host['j']]
        for bottom in walls:
            row=_match(host,[v for v in walls if v is not bottom],bottom,pair,faces)
            if row:accepted[row['floor']].append(row)
    return [rows[0] for _,rows in sorted(accepted.items()) if len(rows)==1]

def suggestions(faces,bores,keys):
    def public(h):
        if 'mouth' not in h:return h
        mouth=dict(h['mouth'])
        for key in ('face','bevel'):
            if key in mouth:mouth[key]=keys[mouth[key]]
        return dict(h,mouth=mouth)
    return [dict(public(h),floor=keys[h['floor']],carrier=keys[h['carrier']],
                 walls=[keys[i] for i in h['walls']],ends=[keys[i] for i in h['ends']])
            for h in recognize(faces,bores)]

def _vec(i,sgn=1):
    return [sgn*int(j==i) for j in range(3)]

def _has(edge,a,b):
    if len(edge)<10 or not all(edge[8:10]):return False
    u,v=edge[8:10]
    return min(max(dist(u,a),dist(v,b)),max(dist(v,a),dist(u,b)))<EPS and dist(a,b)>EPS

def _station(h,g):
    u=g[9][h['axis']]
    if h['kind']=='shaft':
        a,b=h['straight']
        return a+EPS<u<b-EPS
    return any(_near(u,t) for t in h['interval'])

def _profile(h,g):
    """Return exact XYZ for the four line ends of a transverse keyway."""
    d=h['diameter']
    width=h['width']
    c=list(h['center'])
    u=h['axis']
    if (g[1]!='c' or not _near(g[4],d) or not _station(h,g)
        or abs(360-2*degrees(asin(width/d))-g[5])>.002):return
    c[u]=g[9][u]
    if dist(c,g[9])>EPS:return
    edge=sqrt(d*d-width*width)/2
    axis=h['width_axis']
    depth=h['radial']
    wall=[[],[]]
    for ix,s in enumerate((-1,1)):
        for level in (edge,h['span']-d/2):
            p=list(c)
            p[axis]+=s*width/2
            p[depth]+=h['side']*level
            wall[ix].append(p)
    return wall

def _matches(data,h,view=None):
    for k,v in data.views.items():
        m=v['mat']
        if view and view!=k or not _is_view(m,h['axis']):continue
        if h['kind']=='shaft' and v.get('type')!=2:continue
        if h['kind']=='hub' and v.get('type') in (2,3):continue
        if abs(abs(m[h['width_axis']*3])-1)>.000001 and abs(abs(m[h['width_axis']*3+1])-1)>.000001:continue
        edges=data.G[k]
        def face(i,j):
            a=data.A[k][i]
            return j in a or v.get('type')==2 and all(f<0 for f in a)
        for i,g in edges.items():
            corners=_profile(h,g)
            if not corners or not face(i,h['carrier']):continue
            wanted=[*zip(h['walls'],corners),(h['floor'],[p[1] for p in corners])]
            pairs=[]
            for wall,(a,b) in wanted:
                ids=[n for n,l in edges.items() if l[1]=='l' and _has(l,a,b) and face(n,wall)]
                if len(ids)!=1:break
                pairs.append(ids[0])
            if len(pairs)!=3 or len(set(pairs))!=3:continue
            # In the underlying circle the missing portion must be the slot itself.
            joins=[[any(dist(p[:2],edges[n][off:off+2])<EPS for off in (2,4))
                    for p in g[7:9]] for n in pairs[:2]]
            if not all(sum(row)==1 for row in joins) or joins[0]==joins[1]:continue
            yield k,pairs,i,corners

def _requests(actions,scan):
    asks=[(ix,a) for ix,a in enumerate(actions) if a['kind']=='keyway']
    if not asks:return {}
    from shop_rules import face_key
    rows=recognize(scan.faces,scan.bores)
    keys={f['j']:face_key(f) for f in scan.faces}
    used=set()
    carrier_sizes={a.get('face') for a in actions if a['kind']=='journal'}
    from feature_views import _ok
    ff={f['j']:f for f in scan.faces}
    decisions={}
    for ix,a in asks:
        require(set(a)<={'kind','id','floor','carrier','view','width_spec','span_spec','length_spec','from_face','offset_spec',
                          'diameter','diameter_spec','key_standard'},
                '键槽只接受实面、视图和已确认的公差')
        options=[h for h in rows if a.get('floor')==keys[h['floor']] and a.get('carrier')==keys[h['carrier']]]
        require(len(options)==1,'键槽定位面或对应轴、孔不唯一')
        h=dict(options[0])
        if 'key_standard' in a:
            from keyway_standard import prepare
            try:h['approved_dimensions']=prepare(a,h)
            except (ValueError,TypeError,KeyError,AttributeError) as exc:require(False,str(exc))
        require(type(a.get('diameter',False)) is bool and ('diameter_spec' not in a or a.get('diameter')),
                '键槽配合直径需单独确认')
        require(len([j for j in keys if keys[j]==a['floor']])==1 and
                len([j for j in keys if keys[j]==a['carrier']])==1,'键槽的实面标识重复')
        marks=[h['floor'],h['carrier'],*h['walls'],*h['ends']]
        if 'mouth' in h:
            marks.extend(h['mouth'][k] for k in ('face','bevel') if k in h['mouth'])
            require('from_face' not in a,'开口轴槽长度从实际轴端量取，不再重复定位')
        require(all(_ok(ff[j],'location') for j in marks),'键槽或轴孔属于毛坯或未纳入定位加工范围')
        if a.get('diameter'):
            require(a['carrier'] not in carrier_sizes,'键槽所在轴径或孔径已标注')
            carrier_sizes.add(a['carrier'])
        require(h['floor'] not in used,'同一键槽不能重复标注')
        if h['kind']=='hub':
            require(not {'length_spec','from_face','offset_spec'}.intersection(a),'贯通毂槽不重复标轴向长度')
        require('offset_spec' not in a or 'from_face' in a,'必须从已确认端面定位轴向距离')
        if 'from_face' in a:
            candidates=[f for f in scan.faces if keys[f['j']]==a['from_face']]
            require(len(candidates)==1 and _plane(candidates[0],h['axis']),'定位面须为实际垂直轴线的端面')
            require(_ok(candidates[0],'location'),'轴向定位端面不在适用范围')
            h['datum']=candidates[0]['j']
            h['origin']=_range(candidates[0],h['axis'])[0]
            require(h['origin']<h['interval'][0]-EPS or h['origin']>h['interval'][1]+EPS,
                    '槽长定位面不在键槽的外侧')
        used.add(h['floor'])
        decisions[ix]=h
    return decisions

def requested(scan,case):
    case=case or {}
    items=_requests(case.get('targets',{}).get('actions',()),scan)
    if items:require(case.get('config')==scan.config,'键槽的确认配置已变化')
    return [h for h in items.values() if h['kind']=='shaft']

def add_sections(routes,slots,requests,bounds,cameras):
    """Use one real cross-section per shaft station, one axial section per plane."""
    if not requests:return
    from turret_reproject import dot
    existing={}
    def add(h,normal,along,base_axis,station,base_sign):
        token=(normal,round(station,5))
        if token in existing:return
        choices=[k for k,m in cameras.items() if _is_view(m,base_axis)]
        require(choices,'轴键槽缺少原生母视图')
        base=min(choices,key=lambda k:(-base_sign*cameras[k][base_axis*3+2],str(k)))
        m=cameras[base]
        path=[]
        for sign,end in zip((-1,1),bounds[along]):
            p=h['center'][:]
            p[normal]=station
            p[along]=end+sign*8.
            path.append([dot(p,m[u:9:3]) for u in (0,1)])
        j=len(routes)
        require(j<len(slots)+1 and j<4,'键槽剖切会超出图幅，需复用合适的断面或分张')
        existing[token]=j
        axis=h['width_axis'] if normal==h['axis'] else h['axis']
        routes.append(dict(base=base,line=path,axis=_vec(axis),
                           label='ABCE'[j],slot=slots[j-1] if j else 'main'))
    for h in requests:
        z,x,y=h['axis'],h['width_axis'],h['radial']
        add(h,z,y,x,h['center'][z],-1)
        add(h,x,z,y,h['center'][x],h['side'])

def _long(data,h,faces):
    """Find both real end walls in the same axial section, away from projected edges."""
    x,y,z=h['width_axis'],h['radial'],h['axis']
    c=h['center']
    def endpoints(station):
        a=c[:]
        a[z]=station
        a[y]+=h['side']*h['diameter']/2
        b=a[:]
        b[y]-=h['side']*h['depth']
        return a,b
    segments=[endpoints(u) for u in h['interval']]
    if 'mouth' in h:
        opening=h['mouth']
        a=segments[opening['index']][0]
        a[y]=c[y]-h['side']*opening['radius']
    segments.append([v[1] for v in segments])
    for k,v in data.views.items():
        m=v['mat']
        if v.get('type')!=2 or not _is_view(m,x):continue
        edges=data.G[k]
        lines={i:e for i,e in edges.items() if e[1]=='l'}
        found=[[i for i,e in lines.items() if _has(e,a,b)] for a,b in segments]
        if any(len(ids)!=1 for ids in found):continue
        pair=[ids[0] for ids in found[:2]]
        datum=None
        if 'datum' in h:
            f=faces[h['datum']]
            valid=[]
            for i,e in lines.items():
                if not all(_near(p[x],c[x]) and _near(p[z],h['origin']) and
                           _inside((p[y],p[y]),_range(f,y)) for p in e[8:10]):continue
                if not _inside((c[x],c[x]),_range(f,x)):continue
                if h['datum'] not in data.A[k][i] and any(j>=0 for j in data.A[k][i]):continue
                valid.append(i)
            if len(valid)==2:
                # A transverse annular shoulder cuts the section twice.
                # Both fragments must recover this one annulus. Select the
                # fragment on the slot side to avoid crossing the shaft.
                traces=[]
                for i in valid:
                    lo,hi=sorted((p[y]-c[y])*h['side'] for p in lines[i][8:10])
                    traces.append((lo,hi,i))
                (a,b,_),(r,R,j)=sorted(traces)
                if (r<=EPS or R-r<=EPS or not _near(a,-R) or not _near(b,-r)
                    or not all(_interval(f,u,c[u]-R,c[u]+R) for u in (x,y))
                    or not _area(f,pi*(R*R-r*r))):continue
                valid=[j]
            if len(valid)!=1:continue
            datum=valid[0]
        yield k,pair,datum

def _spec(item,role,value,side):
    from size_limits import member_spec,specification
    sp=dict(item.get(role+'_spec',{}))
    if role in ('diameter','width'):
        sp=member_spec(sp,value,'shaft' if role=='diameter' and side=='shaft' else 'hole')
    else:require('fit' not in sp and 'pair' not in sp,'槽深及定位仅接受已确认的线性偏差')
    require(set(sp)<={'precision','tol','limits','fit','middle','arrow'},'键槽尺寸不允许覆盖显示文字')
    kind,lo,hi,_,_=specification(sp,6 if role=='diameter' else 2)
    decimals=len(f'{value:.6f}'.rstrip('0').partition('.')[2])
    sp.setdefault('precision',decimals)
    require(type(sp['precision']) is int and decimals<=sp['precision']<=8,'键槽尺寸显示精度不足')
    return sp,dict(tol=kind,limits=[lo,hi] if kind in (2,4,8) else None,fit=sp.get('fit'))

def _proof(e,h,corners):
    if e[1]=='l':return ['line',*sorted(e[8:10])]
    return ['circle',e[9],e[4]/2,e[5],h['axis'],[p[0] for p in corners]]

def _dims(data,k,ids,value):
    """Use the paper endpoints of the actual measured span, not the circle center."""
    v=data.views[k]
    g,f=(data.G[k][i] for i in ids)
    axis=int(abs(g[3]-g[5])<EPS)
    a=g[2+axis]
    lands=sorted((g[3-axis],g[5-axis]))
    if f[1]=='c':
        r=f[4]*v['scale']/2
        b=f[2+axis]+(-r if a>f[2+axis] else r)
        other=[f[3-axis]]*2
    else:
        b=f[2+axis]
        other=sorted((f[3-axis],f[5-axis]))
    require(_near(abs(a-b),v['scale']*value),'键槽图上尺寸与断面实值不符')
    return dict(view=k,axis='hv'[axis],edges=ids,value=value,span=sorted((a,b)),
                scale=v['scale'],overlap=lands[1]-lands[0],endpoints=[lands,other])

def _lines(data,k,ids,job):
    """Reserve the two actual witnesses on this view, including the far rim."""
    d=int(job['axis']=='v')
    y=job['xy'][1-d]
    s=data.views[k]['scale']
    starts=[]
    lines=[]
    def pt(x,u):return (u,x) if d else (x,u)
    for i in ids:
        g=data.G[k][i]
        a=g[2+d]
        if g[1]=='c':
            a+=s*g[4]*(.5 if starts[0]<a else -.5)
            b=g[3-d]
        else:b=min((g[3-d],g[5-d]),key=lambda x:abs(x-y))
        starts.append(a)
        lines.append(pt(a,b)+pt(a,y+(2. if y>=b else -2.)))
    return (*lines,pt(starts[0],y)+pt(starts[1],y))


def plan(data,scan,actions,faces,limits,occupied):
    from bore_actions import _measure
    from feature_views import place_span
    result={}
    for ix,h in _requests(actions,scan).items():
        item=h.get('approved_dimensions',actions[ix])
        out=result[ix]=[]
        def emit(role,k,ids,value):
            sp,tol=_spec(item,role,value,h['kind'])
            dims=_dims(data,k,ids,value)
            edge=[_proof(data.G[k][i],h,corners) for i in ids]
            job=place_span([dims],data.views,limits,occupied,spec=sp)
            alias=(item['id']+'_'+role) if item.get('id') else None
            out.append(_measure(job,h['floor'],'keyway',sp,alias,measure=role,axis=dims['axis'],
                                geometry=edge,**tol))
            out[-1].paper_lines=_lines(data,k,ids,job)
        options=list(_matches(data,h,item.get('view')))
        require(options,'未能从同一真实断面核实槽底、两侧和对侧圆边')
        k,ids,arc,corners=min(options,key=lambda row:(-data.views[row[0]]['scale'],row[0]))
        emit('width',k,ids[:2],h['width'])
        emit('span',k,[ids[2],arc],h['span'])
        if item.get('diameter'):
            from turret_engine import arrange
            sp,tol=_spec(item,'diameter',h['diameter'],h['kind'])
            g=data.G[k][arc]
            m=data.views[k]['mat']
            # Require the arrow landing on the intact half, away from the keyway.
            normal=[-h['side']*d for d in m[3*h['radial']:3*h['radial']+2]]
            job=dict(view=k,edges=[arc],axis='d',value=h['diameter'],center=g[2:4],
                     land_half=normal,rows=['Ø'+str(h['diameter'])+sp.get('fit','')])
            arrange([job],data.views,data.G,[],limits,
                    blocked_boxes=[b for rects in occupied for b in rects])
            require(job.get('xy'),'完整圆弧一侧没有直径标注净空')
            x,y=job['xy']
            rect=(x-10,y-4,x+10,y+4)
            occupied.append((rect,rect))
            alias=(item['id']+'_diameter') if item.get('id') else None
            out.append(_measure(job,h['floor'],'keyway',sp,alias,measure='diameter',axis='d',
                                geometry=[_proof(g,h,corners)],**tol))
        if h['kind']=='shaft':
            candidates=list(_long(data,h,faces))
            require(candidates,'轴向剖面没有唯一完整键槽端壁或定位端面')
            v,pair,datum=min(candidates,key=lambda row:(-data.views[row[0]]['scale'],row[0]))
            if datum is not None:
                i=int(h['origin']>h['interval'][-1])
                emit('offset',v,[datum,pair[i]],round(abs(h['origin']-h['interval'][i]),5))
            emit('length',v,pair,h['length'])
    return result

def _same(actual,expected):
    if actual[0]!=expected[0]:return False
    if actual[0]=='line':
        return all(any(dist(p,q)<EPS for q in actual[1:3]) for p in expected[1:3])
    _,center,radius,sweep,axis,ends=expected
    return (dist(actual[1],center)<EPS and _near(actual[3],radius) and _near(degrees(actual[4]),sweep)
            and abs(actual[2][axis])>.999999 and len(actual)>=7 and
            all(any(dist(p,q)<EPS for q in actual[5:7]) for p in ends))

def readback(record,proof):
    dim=record['dimension']
    diameter=proof['measure']=='diameter'
    match=(dim['type']==6 if diameter else dim['type']==2 and dim['axis']==proof['axis'])
    require(record['kind']==4 and not dim['hole'] and match
            and abs(dim['value']*1000-proof['value'])<.0005,'键槽实测值、方向或标注类型发生变化')
    incoming=list(record['targets'])
    require(len(incoming)==len(proof['geometry'])==(1 if diameter else 2) and all(t[0]=='edge' for t in incoming),
            '键槽尺寸的实际几何边数量错误')
    for g in proof['geometry']:
        matches=[i for i,t in enumerate(incoming) if _same(t[1],g)]
        require(len(matches)==1,'键槽转挂至其他截面或端点改变')
        i=matches[0]
        if g[0]=='circle' and not diameter:
            require(dim['arc'][i]==3,'槽底应量至圆弧对侧切线，不能量至轴心或近侧')
    tol=dim['tolerance']
    require(tol['type']==proof['tol'],'键槽尺寸公差类型改变')
    if proof['limits']:
        lo,hi=proof['limits']
        require(abs(tol['high']*1000-hi)<.00001 and
                (proof['tol']==4 or abs(tol['low']*1000-lo)<.00001),'键槽尺寸偏差改变')
    if proof['fit']:
        from size_limits import fit_fields
        require(list(fit_fields(proof['fit']))==tol.get('fit'),'键槽配合等级或内外侧不符')
