"""Confirm insertion side from independent asymmetric features and coaxial walls.

Use the head-side vector (toward the outside of the clearance hole). This
answers a directional question only. Axial overlap, thread callouts, bearing
area, tool access and a swept assembly path need separate evidence.
"""
from math import dist,hypot
from axial_stack import _name
from section_scope import product,direction,vector
from fixture_constraints import sub,cross,_scale
from projection_intervals import number

EPS=.001
ALIGN=1.-1.e-7


def _diameter(x):
    if number(x)<=0:raise ValueError('各圆柱面的名义直径须为正')
    return x


def _triad(basis):
    if not isinstance(basis,dict) or set(basis)!={'offset','arm'}:
        raise ValueError('分别指定偏置方向和径向伸出方向')
    u,v=(direction(basis[k]) for k in ('offset','arm'))
    if abs(product(u,v))>1.e-5:raise ValueError('偏置轴线和径向臂须正交')
    return direction(cross(u,v))


def _expected(drawing,frame):
    if not isinstance(drawing,dict) or set(drawing)!={'offset','arm','head_side'}:
        raise ValueError('从零件原始投影确定偏置、径向臂及螺钉头侧方向')
    n=_triad({k:drawing[k] for k in ('offset','arm')})
    sense=product(n,direction(drawing['head_side']))
    if abs(sense)<ALIGN:raise ValueError('原图头侧与前两方向须互相垂直')
    if frame is None:return None
    return _scale(_triad(frame),1. if sense>0 else -1.)


def _assess(row,expected):
    key=_name(row['id'])
    head=direction(row['wall_head_side'])
    r=dict(id=key,wall_head_side=head,issues=[])
    if expected is not None:
        r['expected_head_side']=expected
        value=product(expected,head)
        if value<-ALIGN:r['issues'].append('clearance_side_reflected')
        elif value<ALIGN:r['issues'].append('entry_axis_conflict')
    if 'bolt_head_side' in row:
        actual=direction(row['bolt_head_side'])
        r['bolt_head_side']=actual
        if product(head,actual)<ALIGN:r['issues'].append('head_on_wrong_side')
    if not set(r['issues'])&{'clearance_side_reflected','entry_axis_conflict'}:
        r['from_head_to_thread']=_scale(head,-1.)
    return r


def evaluate(item):
    if set(item)-{'kind','id','drawing','frame','pairs'}:
        raise ValueError('按原图、装配局部方向和孔组实际头侧核对')
    if ('drawing' in item)!=('frame' in item):
        raise ValueError('原图方向与装配方向应同时提供')
    expected=_expected(item['drawing'],item['frame']) if 'drawing' in item else None
    pairs=item['pairs']
    if not isinstance(pairs,list) or not pairs:raise ValueError('须提供实际孔组')
    results=[]
    issues=[]
    seen=set()
    for row in pairs:
        if set(row)-{'id','wall_head_side','bolt_head_side'}:raise ValueError('核对孔壁与螺钉头方向')
        r=_assess(row,expected)
        if not expected and 'bolt_head_side' not in row:raise ValueError('缺少独立的方向证据')
        if r['id'] in seen:raise ValueError('同一连接位置不能出现两次')
        seen.add(r['id'])
        results.append(r)
        issues.extend(e+':'+r['id'] for e in r['issues'])
    return dict(pairs=results,issues=issues)


def _identity(v):return v


def _cylinders(model,transform):
    from turret_mount_holes import _tube
    point,rotate=transform
    faces={f['j']:f for f in model['faces']}
    adj=model['neighbors']
    for j,f in faces.items():
        if f['code'][0]!=4002:continue
        tube=_tube(f)
        axis=direction(rotate(tube['normal']))
        origin=vector(point(f['props'][:3]))
        # Actual adjacent faces identify the exit direction even if an
        # outside blend interrupts the far end of the tapped cylinder.
        planes=set()
        for link in adj.get(str(j),adj.get(j,())):
            if len(link)!=2 or j not in link:continue
            for q in link:
                if q in faces and faces[q]['code'][0]==4001:planes.add(q)
        ends=[]
        for q in sorted(planes):
            plane=faces[q]
            n=direction(rotate(plane['props'][:3]))
            k=product(axis,n)
            if abs(k)<ALIGN:continue
            box=plane['code'][2]
            mid=point([(x+y)/2 for x,y in zip(box,box[3:])])
            level=product(sub(mid,origin),n)/k
            ends.append((q,n,sub(origin,axis,-level)))
        start,stop=point(tube['start']),point(tube['stop'])
        c=tuple((a+b)*.5 for a,b in zip(start,stop))
        yield dict(id=j,d=tube['diameter'],inner=bool(f['rev']),full=tube['full'],
                   n=axis,c=c,start=start,stop=stop,planes=ends)


def _select(rows,d,inner):
    return [r for r in rows if r['inner']==inner and abs(r['d']-d)<EPS]


def _same(a,b):
    return (abs(product(a['n'],b['n']))>=ALIGN and
            hypot(*cross(a['n'],sub(a['c'],b['c'])))<=EPS)


def _frame(rows,dims):
    if not isinstance(dims,dict) or set(dims)!={'hub_mm','stem_mm'}:
        raise ValueError('提供轮毂孔及偏置杆端直径')
    hubs=_select(rows,_diameter(dims['hub_mm']),True)
    arms=_select(rows,_diameter(dims['stem_mm']),False)
    if len(hubs)!=1 or len(arms)!=1:return None
    h,a=hubs[0],arms[0]
    ends=h['planes']
    if len(ends)!=2 or product(ends[0][1],ends[1][1])>-ALIGN or not a['full']:return None
    if abs(product(h['n'],a['n']))>1.e-6:return None
    if abs(product(cross(h['n'],a['n']),sub(h['c'],a['c'])))>EPS:return None
    mid=tuple((u+v)/2 for u,v in zip(ends[0][2],ends[1][2]))
    delta=sub(a['c'],mid)
    off=product(delta,h['n'])
    ray=product(delta,a['n'])
    if min(abs(off),abs(ray))<EPS:return None
    if dist(ends[0][2],ends[1][2])/2<abs(off)-EPS:return None
    return dict(offset=direction(_scale(h['n'],off)),arm=direction(_scale(a['n'],ray)))


def _under_head(s):
    candidates=[(p,_scale(n,-1.)) for _,n,p in s['planes']
                if product(sub(s['c'],p),n)>EPS and
                min(dist(p,s[k]) for k in ('start','stop'))<=EPS]
    return candidates[0] if len(candidates)==1 else None


def _sides(c,t):
    if not c['full'] or len(c['planes'])!=2:return
    v=c['n']
    step=product(v,sub(c['c'],t['c']))
    if abs(step)<EPS:return
    u=_scale(v,1. if step>0 else -1.)
    def station(p):return product(u,sub(p,c['c']))
    (_,n0,p0),(_,n1,p1)=sorted(c['planes'],key=lambda row:station(row[2]))
    if (product(n0,u)>-ALIGN or product(n1,u)<ALIGN
            or station(p1)-station(p0)<EPS or
            any(min(dist(p,c[k]) for k in ('start','stop'))>EPS for p in (p0,p1))):
        return
    # A flat blind bottom also faces outward. It lies behind the
    # midpoint and cannot be the lip nearest the clearance member.
    lips=[p for _,n,p in t['planes'] if product(n,u)>ALIGN
          and station(p)>station(t['c'])+EPS]
    # The back end can be interrupted by a curved surface. Check the
    # measured mouth of the declared thread and the whole axial span.
    if len(lips)!=1:return
    lip=lips[0]
    if (station(lip)>station(p0)+EPS or
            abs(max(station(t[k]) for k in ('start','stop'))-station(lip))>EPS or
            max(station(t[k]) for k in ('start','stop'))>station(p0)+EPS):
        return
    return u,p1,lip


def names(spec):
    required={'kind','id','clearance_part','thread_part','shank_mm','clearance_mm',
              'thread_wall_mm','bolts'}
    if (not isinstance(spec,dict) or not required<=set(spec)<=required|{'drawing','frame'}
            or spec['kind']!='fastener_entry' or ('drawing' in spec)!=('frame' in spec)):
        raise ValueError('核对螺钉、通孔及已确认螺纹壁和可选的原图方向依据')
    _name(spec['id'])
    parts={_name(spec[k]) for k in ('clearance_part','thread_part')}
    ids=spec['bolts']
    if (not isinstance(ids,list) or not ids or len({_name(k) for k in ids})!=len(ids)
            or parts.intersection(ids)):
        raise ValueError('螺钉实例不完整或重复')
    d,c,t=(_diameter(spec[k+'_mm']) for k in ('shank','clearance','thread_wall'))
    if c<=max(d,t)+EPS:raise ValueError('通孔应大于螺杆和螺纹壁')
    return parts.union(ids)


def read_groups(spec,models,frames=None):
    wanted=names(spec)
    if set(models)!=wanted or (frames is not None and set(frames)!=wanted):
        raise ValueError('实例、位姿与穿入组不匹配')
    rows={k:list(_cylinders(m,frames[k] if frames is not None else (_identity,_identity)))
          for k,m in models.items()}
    host=rows[spec['clearance_part']]
    cs=_select(host,spec['clearance_mm'],True)
    ts=_select(rows[spec['thread_part']],spec['thread_wall_mm'],True)
    expected=None
    result=dict(kind=spec['kind'],id=spec['id'],pairs=[],issues=[])
    issues=result['issues']
    if 'drawing' in spec:
        frame=spec['frame']
        if isinstance(frame,dict) and 'hub_mm' in frame:frame=_frame(host,frame)
        expected=_expected(spec['drawing'],frame)
        result['frame']=frame
        if expected is None:issues.append('datum_frame_unknown')
    occupied={}
    for key in spec['bolts']:
        shanks=_select(rows[key],spec['shank_mm'],False)
        if len(shanks)!=1 or not shanks[0]['full']:
            issues.append('shank_uncertain:'+key)
            continue
        s=shanks[0]
        possible=[(c,t) for c in cs if _same(s,c) for t in ts if _same(s,t) and _same(c,t)]
        if len(possible)!=1:
            issues.append('wall_pair_uncertain:'+key)
            continue
        c,t=possible[0]
        ends=_sides(c,t)
        if ends is None:
            issues.append('wall_order_uncertain:'+key)
            continue
        u,seat,lip=ends
        item=dict(id=key,wall_head_side=u)
        bolt=_under_head(s)
        if bolt:item['bolt_head_side']=bolt[1]
        r=_assess(item,expected)
        r.update(clearance_face=c['id'],thread_face=t['id'],shank_face=s['id'],
                 seat_center=seat,thread_entry=lip)
        result['pairs'].append(r)
        if not bolt:r['issues'].append('head_seat_unknown')
        elif 'head_on_wrong_side' not in r['issues']:
            if dist(bolt[0],seat)>EPS:r['issues'].append('head_not_at_seat')
            if min(product(u,sub(s[k],lip)) for k in ('start','stop'))>=-EPS:
                r['issues'].append('shank_short_of_thread')
        occupied.setdefault((c['id'],t['id']),[]).append(r)
    for group in occupied.values():
        for r in group:
            if len(group)>1:r['issues'].append('duplicate_station')
            if ('datum_frame_unknown' in issues or len(group)>1 or
                    'head_seat_unknown' in r['issues']):
                r.pop('from_head_to_thread',None)
            issues.extend(e+':'+r['id'] for e in r['issues'])
    # Only treat additional walls as unoccupied when both members match.
    # Other holes of the same diameter can serve unrelated functions.
    extra=[(c['id'],t['id']) for c in cs for t in ts if (c['id'],t['id']) not in occupied
           and _same(c,t) and _sides(c,t)]
    if extra:
        result['unmatched_walls']=extra
        issues.append('check_unused_wall_pairs')
    return result


def occurrences(spec,components,call,vector):
    """Read direct resolved SW occurrences with shared per-configuration scans."""
    from plate_register import scan_occurrences
    from turret_scan import _face_data,_Topology,_optional
    def precise(values,d=None):
        return vector(values,d) if d is not None else [v*1000 for v in values]
    def scan(part):
        faces,entities=_face_data(part,call,precise)
        lookup=_Topology(faces,entities,call,precise)
        neighbors={str(i):[lookup.adj(e) for e in (_optional(entities[i],'GetEdges',call) or ())]
                   for i,f in enumerate(faces) if f['code'][0]==4002}
        return dict(faces=faces,neighbors=neighbors)
    return read_groups(spec,*scan_occurrences(components,call,scan))
