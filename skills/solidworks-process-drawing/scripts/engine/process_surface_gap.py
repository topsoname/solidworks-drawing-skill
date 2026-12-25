"""Audit native nearest-face witnesses between two aligned single solids.

The parts are never modified. A distance between disjoint solids is meaningless
as an allowance until a separate, registered intersection proves inclusion.
"""
from hashlib import sha256
from json import dumps
from math import dist, fsum, hypot, isclose, isfinite, sqrt, tan

from process_chain import fields, require


def _vector(v,n):
    require(isinstance(v,(list,tuple)) and len(v)==n and
            all(type(x) in (int,float) and isfinite(x) for x in v),'坐标或数值无效')
    return v


def _sub(a,b):
    return [x-y for x,y in zip(a,b)]


def _dot(a,b):
    return fsum(x*y for x,y in zip(a,b))


def _norm(v):
    return sqrt(_dot(v,v))


def _check_transform(tr):
    _vector(tr,12)
    x,y,z=[tr[i:i+3] for i in (0,3,6)]
    require(all(abs(_dot(a,a)-1)<1e-9 for a in (x,y,z)) and
            all(abs(_dot(a,b))<1e-9 for a,b in ((x,y),(x,z),(y,z))),'对位矩阵有缩放或倾斜')
    normal=[x[(i+1)%3]*y[(i+2)%3]-x[(i+2)%3]*y[(i+1)%3] for i in range(3)]
    require(dist(normal,z)<1e-9,'对位矩阵包含镜像')


def mapped(point,tr,*,direction=False):
    return [fsum(point[j]*tr[j*3+i] for j in range(3))+
            (0. if direction else 1000*tr[i+9]) for i in range(3)]


def inverse_point(point,tr):
    local=[x-d*1000 for x,d in zip(point,tr[9:])]
    return [_dot(row,local) for row in (tr[:3],tr[3:6],tr[6:9])]


def face_stamp(rows):
    """Bind the scan to the face ids used in pair measurements in THIS session.

    No approximate GetBox or localized feature name is used as an association.
    """
    records=[[r['j'],*r['code'][:2],r.get('rev'),r.get('props'),r.get('exact'),
              r.get('plane'),r.get('extrema'),r.get('rims')] for r in rows]
    b=dumps(sorted(records),separators=(',',':'),sort_keys=True,allow_nan=False)
    return sha256(b.encode()).hexdigest()


def _faces(rows):
    require(isinstance(rows,list) and rows,'缺少实体实面')
    indexed={}
    for f in rows:
        i=f['j']
        require(type(i) is int and i>=0 and i not in indexed,'扫描面号重复')
        kind,area,box=f['code']
        _vector(box,6)
        require(type(kind) is int,'未知曲面类型')
        require(type(area) in (float,int) and isfinite(area) and area>0 and
                all(a<=b for a,b in zip(box,box[3:])),'实面范围或面积无效')
        if kind in (4002,4003,4005):
            p=_vector(f['props'],7 if kind==4002 else 8)
            require(abs(_norm(p[3:6])-1000)<.001 and p[6]>0,'回转面法向或半径无效')
            require('exact' in f,'缺少未取整的回转面参数')
            q=_vector(f['exact'],len(p))
            require(abs(_norm(q[3:6])-1000)<1e-7 and q[6]>0 and
                    all(abs(a-b)<.000051 for a,b in zip(q,p)),'曲面原始参数与实面不一致')
            if kind==4003:
                require(0<abs(q[7])<1570.797,'锥面半角无效')
            if kind==4005:
                require(q[7]>0,'圆角半径无效')
        if kind in (4002,4003):
            extreme_points(f)
        if kind==4001:
            params=_vector(f['plane'],6)
            require(abs(_norm(params[:3])-1)<1e-9 and
                    abs(abs(_dot(_vector(f['props'],3),params[:3]))-1)<1e-6,'平面法向不一致')
        indexed[i]=f
    return indexed


def _on(face,pt,tol=.00025):
    kind=face['code'][0]
    if kind==4001 and 'plane' in face:
        p=face['plane']
        return abs(_dot(_sub(pt,p[3:]),p[:3]))<tol
    if kind not in (4002,4003,4005):
        return True  # The caller also verifies the trimmed IFace2 closest point.
    p=face.get('exact',face['props'])
    axis=[x/1000 for x in p[3:6]]
    delta=_sub(pt,p[:3])
    x=_dot(delta,axis)
    r=_norm(_sub(delta,[x*a for a in axis]))
    if kind==4002:
        return abs(r-p[6])<tol
    if kind==4003:
        return abs((r-p[6])+x*tan(p[7]/1000))<tol*2
    return abs(hypot(x,r-p[6])-p[7])<tol


def extreme_points(face):
    """Points read from a sheet copy of the trimmed face, along its support axis."""
    p=face['exact']
    u=[x/1000. for x in p[3:6]]
    rows=face['extrema']
    require(len(rows)==2,'轴向极点数量不符')
    points=[]
    for row in rows:
        a=_vector(row['point'],3)
        residual=_vector([row['residual']],1)[0]
        require(0<=residual<.0002 and _on(face,a),'极点离开实际曲面')
        points.append(a)
    require(_dot(points[0],u)<_dot(points[1],u),'轴向极点顺序错误')
    return points


def parallel_bound(finished,rough,tr):
    """Bound two parallel cylinders. Never use the approximate IFace2.GetBox.

    The true trimmed face is a subset of the unrestricted cylindrical patch
    between its two axial extrema. A radial bound alone still works without
    the extrema. Off-axis holes need not be coaxial with the rough model.
    """
    if any(f['code'][0]!=4002 or 'exact' not in f for f in (finished,rough)):
        return None
    p,q=finished['exact'],rough['exact']
    u=[x/1000. for x in p[3:6]]
    v=mapped([x/1000. for x in q[3:6]],tr,direction=True)
    if min(dist(u,v),dist(u,[-x for x in v]))>1e-12 or abs(_dot(u,u)-1)>1e-12:
        return None
    axial=0.
    if all('extrema' in f for f in (finished,rough)):
        a,b=[_dot(x,u) for x in extreme_points(finished)]
        c,d=sorted(_dot(mapped(x,tr),u) for x in extreme_points(rough))
        axial=max(0.,a-d,c-b)
    shift=_sub(p[:3],mapped(q[:3],tr))
    spacing=_norm(_sub(shift,[_dot(shift,u)*x for x in u]))
    radial=max(0.,spacing-p[6]-q[6],abs(p[6]-q[6])-spacing)
    # Deduct an allowance for native sampling and numeric precision.
    return dict(radial=radial,axial=axial,lower=max(0.,hypot(axial,radial)-.001))


def _valid(w,finished,rough,tr):
    if w.get('ok') is not True:
        return False
    a,b=_vector(w['model'],3),_vector(w['rough'],3)
    length=_vector([w['d']],1)[0]
    residual=_vector(w['checks'],2)
    return (length>=0 and min(residual)>=0 and max(residual)<.0002 and
            abs(dist(a,b)-length)<.0002 and _on(finished,a) and _on(rough,inverse_point(b,tr)))


def _audit(data):
    require(data['stage']=='rough_turning' and data['units']=='mm','仅用于同一粗车件名义模型，单位 mm')
    keys=('stage_digest','finished_digest','stage_config','finished_config')
    fields(data,('stage','units','minimum_mm','transform','observed','coverage',*keys))
    ev=data['observed']
    coverage=data['coverage']
    tr=ev['transform']
    _check_transform(tr)
    require(tr==data['transform']==coverage['transform'],'测量与实体覆盖的对位不一致')
    for name in keys:
        h=ev[name]
        require(h==data[name]==coverage[name] and isinstance(h,str) and h.strip(),
                '模型或配置不一致')
        if name.endswith('_digest'):
            require(len(h)==64 and all(c in '0123456789abcdef' for c in h),'模型版本不完整')
    volume,common,delta=_vector([coverage[k] for k in ('finished','common','delta')],3)
    require(coverage.get('contained') is True and type(coverage['components']) is int and
            coverage['components']==1 and isclose(delta,volume-common,abs_tol=1.e-8) and
            volume>0 and isclose(volume,common,abs_tol=.0001,rel_tol=1e-9),
            '未确认同一对位下粗车实体完整包含成品')
    target=_vector([data['minimum_mm']],1)[0]
    require(target>=0,'单边要求不能为负')
    finished,rough=_faces(ev['finished']),_faces(ev['stage'])
    for i,(prefix,table) in enumerate((('stage',rough),('finished',finished))):
        n=coverage[prefix+'_faces']
        require(type(n) is int and n==len(table),'实面数量与量测不符')
        before,after=(_vector(coverage[k][i],2) for k in ('before','after'))
        require(min(before)>0 and all(isclose(a,b,rel_tol=2.e-13,abs_tol=1.e-8)
                for a,b in zip(before,after)),'测前测后实体发生变化')
        # IFace2.GetArea is an approximation. Never equate its sum with the
        # independent solid integral, especially on intersecting hole walls.
        require(face_stamp(ev[prefix])==coverage[prefix+'_stamp'],'实面证据与量测时不一致')
        if i==1:
            require(isclose(before[0],volume,rel_tol=1.e-10,abs_tol=.000001),'成品体积与求交依据不一致')
    pairs=set()
    unsupported=[]
    confirmed=[]
    bounds=[]
    for w in ev['results']:
        i,j=w['f'],w['r']
        require(type(i) is int and type(j) is int and i in finished and j in rough and (i,j) not in pairs,
                '多余或重复的面间量测')
        pairs.add((i,j))
        first,last=finished[i],rough[j]
        if _valid(w,first,last,tr):
            confirmed.append(w)
            continue
        bound=parallel_bound(first,last,tr)
        if bound is None:
            unsupported.append(dict(f=i,r=j,kind='invalid_witness'))
        else:
            bounds.append(dict(f=i,r=j,**bound))
    require(len(pairs)==len(finished)*len(rough),'实面组合没有查全')
    actual=min((w['d'] for w in confirmed),default=None)
    known=[]
    for b in bounds:
        if actual is None or b['lower']<actual:
            unsupported.append(dict(f=b['f'],r=b['r'],kind='unresolved_lower_bound',lower=b['lower']))
        else:
            known.append(b)
    witnesses=[v for v in confirmed if v['d']==actual]
    issues=unsupported[:]
    if actual is not None and actual<target:
        issues.append(dict(kind='stock_shortfall',required_mm=target,
                           short_by_mm=round(target-actual,7)))
    return dict(status='hold' if issues else 'review_only',complete=not unsupported,
                nominal_only=True,approved=False,released=False,total=len(pairs),
                measured=len(confirmed),excluded_by_bound=len(known),
                minimum_proved_bound=min((v['lower'] for v in known),default=None),
                minimum_gap_mm=None if unsupported else actual,nearest_measured=actual,
                required_mm=target,meets=False if actual is not None and actual<target else
                None if unsupported else True,closest=witnesses,checkpoints=issues)


def surface_gap(data):
    """Never treat nominal geometric clearance as a tolerance or route guarantee."""
    try:
        return _audit(data)
    except (TypeError,KeyError,IndexError,AttributeError,ZeroDivisionError,OverflowError) as exc:
        raise ValueError('模型或最近点记录不完整') from exc
