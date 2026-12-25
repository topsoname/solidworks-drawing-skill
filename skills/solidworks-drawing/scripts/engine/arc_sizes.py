"""True radii of a local cylindrical arc or the meridian of a toroidal blend.

A quarter of a bore clipped by a view is not a request for a radius. Start
with a confirmed model surface. Reconstruct its trimmed side in sheet space
and later check both the measured circle and the actual tip of the arrow.
"""
from collections import defaultdict
from math import atan2, cos, dist, hypot, isfinite, pi, radians, sin, tau

from association_guard import require
from feature_views import _camera, _matches, _ok
from turret_reproject import dot, dif
from radius_surfaces import _basis, _contains

EPS=.001
ANG=.00004


def axial_requests(ff,items,resolve):
    """Request a meridian only for a confirmed toroidal radius."""
    for item in items:
        key=item.get('face')
        require(isinstance(key,str),'请指定圆弧所属的实际曲面')
        fid=resolve(key)
        b=_basis(ff[fid])
        require(b and _ok(ff[fid],'location'),'该面不在允许标注半径的真实曲面内')
        if b[0]!=4005:continue
        typ,c,n,r=b
        a=max(range(3),key=lambda j:abs(n[j]))
        require(abs(n[a])>1.-1.e-12,'斜轴圆角需核实辅助剖视')
        yield dict(ids=(fid,),axis=a,center=tuple(c),r=r+ff[fid]['props'][6],
                   view=item.get('view'),blend=True)


def meridian(scan,q,u):
    """Select a cut crossing the actual torus trim. A parallel ring cannot qualify."""
    fid,=q['ids']
    fn=getattr(scan,'face_at',None)
    if not fn:return False
    face=next(f for f in scan.faces if f['j']==fid)
    _,c,n,r=_basis(face)
    a=face['props'][6]
    surf=fn(fid)
    for scale in (1.,-1.):
        d=[s*scale for s in u]
        o=[x+y*a for x,y in zip(c,d)]
        consecutive=0
        for j in range(26):
            p=_polar(o,d,n,r,j*pi/12.)
            if _contains(face,p):
                pt=[x*.001 for x in p]
                nearest=surf.GetClosestPointOn(*pt)
                if nearest and len(nearest)>=3 and dist(nearest[:3],pt)<3.e-7:
                    consecutive+=1
                    if consecutive==3:return True
                    continue
            consecutive=0
    return False


def _owns(f,center,normal,r):
    """Check true normal sections; exclude parallels and isometric ellipses."""
    basis=_basis(f)
    if not basis or abs(basis[3]-r)>.00025:
        return False
    t,base,n,_=basis
    v=dif(center,base)
    u=dot(v,n)
    radial=[x-u*y for x,y in zip(v,n)]
    if t==4002:
        return abs(dot(n,normal))>1.-1.e-10 and hypot(*radial)<EPS
    return (abs(dot(n,normal))<1.e-6 and abs(u)<EPS and
            abs(dot(radial,normal))<EPS and abs(hypot(*radial)-f['props'][6])<EPS)


def _polar(c,u,v,r,t):
    return [x+r*(a*cos(t)+b*sin(t)) for x,a,b in zip(c,u,v)]


def _trim(face,origin,u,v,r,t,span,surf):
    """Solid evidence along the arc including both trimmed endpoints."""
    for s in (.5,0.,1.,.25,.75,.06,.94):
        p=_polar(origin,u,v,r,t+span*s)
        if not _contains(face,p):
            return False
        pt=[x*.001 for x in p]
        near=surf.GetClosestPointOn(*pt)
        if not near or len(near)<3 or not dist(near[:3],pt)<3.e-7:
            return False
    if face['code'][0]==4002:
        # Exclude a clipped full bore, pin and journals containing the
        # diametrically opposite part of the same original cylinder.
        q=_polar(origin,u,v,r,t+span*.5+pi)
        if _contains(face,q):
            pt=[x*.001 for x in q]
            other=surf.GetClosestPointOn(*pt)
            if not other or len(other)<3 or not dist(other[:3],pt)>1.e-6:
                return False
    return True


def _sector(m,g):
    if len(g)!=10 or g[1]!='c' or not all(map(isfinite,g[2:7])):
        return
    x,y,D,a,z=g[2:7]
    if D<.002 or not 2.<abs(a)<=180.0005 or not _matches(m,g[9],(x,y,z)):
        return
    for p in g[7:9]:
        if (len(p)!=3 or not all(map(isfinite,p))
                or abs(z-p[2])>EPS*m[12]+2.e-6
                or abs(dist((x,y),p[:2])-D*m[12]/2)>EPS*m[12]+2.e-6):
            return
    span=min(pi,radians(abs(a)))
    angles=[atan2(p[1]-y,p[0]-x) for p in g[7:9]]
    starts=[t for t,b in (angles,angles[::-1]) if abs((b-t)%tau-span)<ANG]
    if starts:
        return starts,span


def options(data,scan,ff,fid,view=None):
    """Find a unique face for each usable rim, including regenerated section edges."""
    fn=getattr(scan,'face_at',None)
    if not fn:
        return
    f=ff[fid]
    for k,meta in data.views.items():
        if view not in (None,k):
            continue
        m=_camera(meta)
        section=meta.get('type')==2
        if not m or meta.get('type',7) not in (2,4,5,6,7,8):
            continue
        u,v,n=(m[j:9:3] for j in range(3))
        for i,g in data.G[k].items():
            if len(g)!=10 or g[1]!='c' or not _owns(f,g[9],n,g[4]*.5):
                continue
            picked=_sector(m,g)
            if not picked:
                continue
            adj=data.A[k].get(i,())
            cut=section and len(adj)==2 and -2 in adj and max(adj)<0
            if f['code'][0]==4005 and not cut:
                continue
            if not cut and (len(adj)!=2 or fid not in adj or min(adj)<0 or
                            not any(j in ff and ff[j]['code'][0]==4001 and
                                    abs(dot(ff[j]['props'],n))>1.-1.e-10 for j in adj)):
                continue
            ts,span=picked
            c,r=g[9],g[4]*.5
            owners=[]
            for j,face in ff.items() if cut else [(fid,f)]:
                if _owns(face,c,n,r):
                    for start in ts:
                        if _trim(face,c,u,v,r,start,span,fn(j)):
                            owners.append((j,start))
            if len(owners)!=1 or owners[0][0]!=fid:
                continue
            t=owners[0][1]
            ends=[_polar(c,u,v,r,t+a) for a in (0.,span)]
            yield dict(view=k,index=i,value=r*2.,center=list(g[2:4]),
                       sector=[t,span],proof=dict(role='radius',face=fid,surface=f['code'][0],
                       center=list(c),normal=n,ends=ends,span=span,value=r,
                       mid=_polar(c,u,v,r,t+span*.5),
                       paper=list(g[2:4]),scale=m[12],sector=[t,span],
                       owner=list(f['props']),bounds=list(f['code'][2])))


def _label(r,spec):
    precision=spec.get('precision')
    decimals=precision if type(precision)==int and 0<=precision<=8 else None
    text=('R'+(f'{r:.{decimals}f}' if decimals is not None else f'{r:g}'))
    if spec.get('reference'):text='('+text+')'
    if spec.get('limits'):text+=' ±'+max((str(x) for x in spec['limits']),key=len)
    return [text]


def _opposite(first,choices):
    """Two independently trimmed meridians of the same semicircular groove."""
    q=first['proof']
    if q['surface']!=4005 or abs(q['span']-pi)>ANG:return
    c=q['owner'][:3]
    d=dif(q['center'],c)
    length=hypot(*d)
    if length<=q['value'] or q['value']*q['scale']<.95:return
    n=[x/length for x in d]
    def reflected(p):
        s=2*dot(dif(p,c),n)
        return [x-s*z for x,z in zip(p,n)]
    def matches(row):
        t=row['proof']
        return (row['view']==first['view'] and t['surface']==4005 and
                t['face']==q['face'] and t['owner']==q['owner'] and
                abs(t['span']-pi)<ANG and abs(t['value']-q['value'])<EPS and
                dist(reflected(q['center']),t['center'])<EPS and
                dist(reflected(q['mid']),t['mid'])<EPS and
                any(all(dist(reflected(p),z)<EPS for p,z in zip(q['ends'],points))
                    for points in (t['ends'],t['ends'][::-1])))
    other=[row for row in choices if row['index']!=first['index'] and matches(row)]
    if len(other)==1:return other[0]


def plan(data,scan,actions,limits,blocked):
    from bore_actions import Measurement
    from size_limits import specification
    from shop_rules import face_key
    from turret_engine import CANVAS
    import leader_space
    ff={f['j']:f for f in scan.faces}
    by=defaultdict(list)
    for i,f in ff.items():
        by[face_key(f)].append(i)
    bank=[]
    indexes=[]
    known=set()
    keep=list(blocked)
    for ix,a in enumerate(actions):
        if a['kind']!='radius':
            if 'xy' in a:
                x,y=a['xy']
                keep.append((x-8.,y-4.5,x+8.,y+4.5))
            continue
        require(set(a)<={'kind','face','id','value','view','spec','center_mark','locate'} and
                type(a.get('center_mark',False))==bool and
                isinstance(a.get('face'),str) and len(by[a['face']])==1,
                '半径须给出本件唯一的局部圆柱面或圆角环面')
        fid,=by[a['face']]
        require(fid not in known and _ok(ff[fid],'location'),'圆角重复或超出加工标注范围')
        known.add(fid)
        spec=a.get('spec',{})
        require(set(spec)<={'reference','tol','limits','precision'},'圆弧半径不可用配合或改写显示值')
        specification(spec,5)
        choices=list(options(data,scan,ff,fid,a.get('view')))
        require(choices,'未找到真实圆弧，核实裁剪范围并选择正投影或过轴剖视')
        if 'locate' in a:
            from arc_location import restrict
            choices=restrict(data,ff,by,a,choices)
        for row in choices:
            r=row['value']/2
            given=a.get('value',r)
            require(type(given) in (int,float) and abs(r-given)<.00025,
                    '要求的半径与模型不符')
            row['rows']=_label(r,spec)
        bank.append(choices)
        indexes.append(ix)
    opts=leader_space.options(bank,data.views,data.G,limits or CANVAS,keep)
    picks=leader_space.place(opts)
    require(len(picks)==len(indexes),'半径引线无法落在实弧的可读区，需调整视图或局部放大')
    result=list(actions)
    orders={}
    for j,q in picks.items():
        ix=indexes[j]
        item=actions[ix]
        a=bank[j][int(q[11])]
        result[ix]=Measurement(kind='size',view=a['view'],axis='r',ids=[a['index']],
                               value=a['value']/2,spec=item.get('spec',{}),
                               xy=[float(v) for v in q[:2]],id=item.get('id'),proof=a['proof'])
        if 'origins' in a:orders[ix]=a['origins']
        if 'center_mark' in item:result[ix]['center_mark']=item['center_mark']
        if item.get('center_mark') is not False:
            other=_opposite(a,bank[j])
            if other:
                result[ix]['mirror_mark']=dict(index=other['index'],proof=other['proof'])
    if orders:
        from arc_location import expand
        return expand(data,result,orders,limits or CANVAS,keep,ff)
    return result


def _surface(near,proof):
    if (len(near)!=5 or near[0]!='face' or near[1]!=proof['surface']
            or len(near[4])!=len(proof['owner'])):
        return False
    face={'code':[near[1],near[2],near[3]],'props':[1000*x for x in near[4]]}
    if not _owns(face,proof['center'],proof['normal'],proof['value']):
        return False
    if near[1]==4005:
        p,q=face['props'],proof['owner']
        if (dist(p[:3],q[:3])>EPS or abs(p[6]-q[6])>EPS or
                abs(dot(_basis(face)[2],_basis({'code':face['code'],'props':q})[2]))<.999999999):
            return False
    b=proof['bounds']
    return (all(b[j]-.002<=near[3][j] and near[3][j+3]<=b[j+3]+.002 for j in range(3))
            and all(_contains(face,p) for p in proof['ends']))


def _tip(lines,proof):
    """Native arrow must meet this finite arc, not its extension or the far side."""
    c=proof['paper']
    r=proof['value']*proof['scale']
    a,span=proof['sector']
    margin=min(span*.15,max(.014,.12/r))
    from turret_clearance import canonical_leader
    rays=canonical_leader(dict(type=5,line=[list(p)+list(q) for p,q in lines]))
    if len(rays)!=2 or abs(rays[1][1]-rays[1][3])>.002 or dist(rays[0][2:],rays[1][:2])>.01:
        return False
    p,q=rays[0][:2],rays[0][2:]
    if abs(dist(c,p)-r)>.012 or dist(c,q)<=r+1.5:
        return False
    theta=(atan2(p[1]-c[1],p[0]-c[0])-a)%tau
    return margin<theta<span-margin and abs(dist(p,q)+r-dist(c,q))<.002


def same_arc(target,proof):
    """The center and the radius must reference the very same trimmed rim."""
    if len(target)!=3 or target[0]!='edge':return False
    g=target[1]
    if not (len(g)==7 and g[0]=='circle' and dist(g[1],proof['center'])<EPS and
            abs(abs(dot(g[2],proof['normal']))-1.)<1.e-7 and abs(g[3]-proof['value'])<EPS and
            abs(g[4]-proof['span'])<ANG and
            any(max(dist(x,y) for x,y in zip(g[5:7],ends))<EPS for ends in
                (proof['ends'],proof['ends'][::-1]))):return False
    if abs(proof['span']-pi)<1.e-5 and 'mid' in proof:
        from trimmed_arc import from_proof
        middle=from_proof(g)
        if middle is None or dist(middle,proof['mid'])>EPS:return False
    return sum(_surface(n,proof) for n in target[2])==1


def center_plans(actions,existing):
    """One cross for a dimensioned common center or a confirmed locating arc.

    A fillet and a coaxial trace at a different depth are insufficient. Avoid
    inserting a second cross over an existing slot, bore or pitch member.
    """
    from bore_actions import Measurement
    groups=[]
    marked=[]
    for a in actions:
        if not isinstance(a,Measurement) or a['proof']['role']!='radius':continue
        if 'mirror_mark' in a and a.get('center_mark') is not False:
            other=a['mirror_mark']
            marked.extend((dict(a,center_mark=True),
                           dict(a,center_mark=True,ids=[other['index']],proof=other['proof'])))
        else:marked.append(a)
    for a in marked:
        k=a['view']
        q=a['proof']
        hits=[items for key,items in groups if key==k and
              any(dist(other['proof']['center'],q['center'])<EPS for other in items)]
        require(len(hits)<=1 and all(dist(x['proof']['center'],q['center'])<EPS and
                dist(x['proof']['paper'],q['paper'])<.003 for group in hits for x in group),
                '临界圆弧中心不可合并，核实实际位置与视图比例')
        if hits:hits[0].append(a)
        else:groups.append((k,[a]))
    out=[]
    for k,items in groups:
        candidates=[a for a in items if a.get('center_mark') is not False]
        if not candidates:continue
        explicit=any(a.get('center_mark') is True for a in candidates)
        if not explicit and max(x['value'] for x in candidates)-min(x['value'] for x in candidates)<EPS:
            continue
        a=min(candidates,key=lambda a:(-a['proof']['span'],-a['value'],a['ids'][0]))
        q=a['proof']
        p=q['paper']
        xyz=q['center']
        old=[m for s in [*existing,*out] if s.get('k')==k and s.get('kind') in (2,3,4)
             for m in s['members'] if dist(m['p'],p)<.003]
        if old:
            require(len(old)==1 and dist(old[0]['xyz'],xyz)<EPS,
                    '圆心已有同投影不同深度或重复的中心符号，需核对')
            continue
        # A common center is valid only in this view. Two complete orthogonal
        # axes already crossing here suffice without superposing a cross.
        directions=[]
        for s in existing:
            if s.get('k')!=k or s.get('kind')!=15:continue
            axis=s.get('axis')
            if not axis:continue
            u,v=axis
            h=dist(u,v)
            if h<1. or min(dist(p,t) for t in axis)<.5:continue
            vec=[(b-f)/h for f,b in zip(u,v)]
            if (dist(p,u)+dist(p,v)-h<.003 and
                abs((p[0]-u[0])*vec[1]-(p[1]-u[1])*vec[0])<.003):
                directions.append(vec)
        if any(abs(dot(x,y))<1.e-5 for x in directions for y in directions):continue
        size=min(2.5/q['scale'],.65*min(x['value'] for x in items))
        require(size*q['scale']>=.6,'标注圆心的图上净距不足，需放大局部')
        member=dict(xyz=xyz,p=p,d=2.*a['value'],arc=q)
        out.append(dict(k=k,kind=2,ix=a['ids'],members=[member],connect=0,
                        cross=dict(extend=False,size=size)))
    return out


def insert_centers(batch,requests,existing):
    import turret_sw_centers as native
    from slot_features import _annotations,_trim
    for row in requests:
        k=row['k']
        v=batch.b.V[k]
        before=_annotations(v,13)
        try:
            batch.verify_edge(k,row['ix'][0])
            native.create_group(batch.b,k,row)
            require(row['name'] not in before and
                    _annotations(v,13).keys()==before.keys()|{row['name']},
                    '圆弧中心符号改变了其他原生标注')
        except Exception:
            _trim(batch,v,13,before)
            raise
        existing.append(row)


def readback(record,proof):
    d=record['dimension']
    require(record['kind']==4 and d['type']==5 and not d['hole'] and
            abs(d['value']*1000-proof['value'])<.001 and len(record['targets'])==1 and
            d['fields'][0].strip()=='R','半径尺寸、符号或引用数量不符')
    require(same_arc(record['targets'][0],proof),'半径改挂到另一弧段、深度或曲面')
    require(_tip(record['lines'],proof),'半径箭头偏离真实弧段、靠近端点或不沿径向')
