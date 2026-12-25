"""Register one nominated set of openings through coaxially mounted plates.

Measure every axis in the assembly frame, with no best-fit alignment.
Different diameters on the two plates are intentional in e.g. drill jigs.
The expected PCD, count and angular registration never select the evidence.
"""
from math import atan2, cos, degrees, dist, fsum, hypot, pi, sin, tau
from section_scope import direction, vector, product
from projection_intervals import number

EPS=.001  # mm, comparison of model geometry only, not a position tolerance


def _id(s):
    if not isinstance(s,str) or not s or s.strip()!=s:
        raise ValueError('孔或零件实例名须非空')
    return s


def _size(x):
    n=number(x)
    if n<=0:raise ValueError('需正直径')
    return n


def _cross(a,b):
    return tuple(a[i-2]*b[i-1]-a[i-1]*b[i-2] for i in range(3))


def _frame(spec):
    o=vector(spec['origin'])
    n=direction(spec['axis'])
    j=min(range(3),key=lambda i:abs(n[i]))
    ref=[float(k==j) for k in range(3)]
    if 'zero' in spec:
        ref=direction(spec['zero'])
        if abs(product(n,ref))>1.e-7:raise ValueError('角度零向须垂直于装配轴')
    y=direction(_cross(n,ref))
    x=_cross(y,n)
    def loc(p):
        d=tuple(a-b for a,b in zip(vector(p),o))
        return product(d,x),product(d,y),product(d,n)
    return loc,n


def _angle(p):
    return atan2(p[1],p[0])%tau


def _turn(p,a):
    return cos(a)*p[0]-sin(a)*p[1],sin(a)*p[0]+cos(a)*p[1]


def _describe(plate,loc,uniform):
    if not isinstance(plate,dict) or set(plate)-{'name','diameter','centers','pcd','count','outside','inside'}:
        raise ValueError('孔组需指定实例、孔径和实测孔心')
    name=_id(plate['name'])
    d=_size(plate['diameter'])
    raw=plate['centers']
    if not isinstance(raw,dict):raise ValueError('孔心须按各自的孔编号给出')
    pts={_id(k):loc(p)[:2] for k,p in raw.items()}
    ids=sorted(pts,key=lambda k:(_angle(pts[k]),k))
    n=len(ids)
    issues=[]
    out=dict(name=name,diameter=d,count=n,issues=issues)
    if 'count' in plate:
        if type(plate['count'])!=int or plate['count']<2:raise ValueError('孔数至少为 2')
        if n!=plate['count']:issues.append('count_conflict')
    inside=_size(plate['inside']) if 'inside' in plate else 0
    outside=_size(plate['outside']) if 'outside' in plate else None
    if outside is not None and inside>=outside:raise ValueError('支承内外径次序有误')

    def check_land(pcd,prefix):
        land={}
        if inside:land['inside']=(pcd-inside-d)/2
        if outside:land['outside']=(outside-pcd-d)/2
        for key,t in land.items():
            if t<=EPS:issues.append(prefix+'_breakout:'+key)
        if land:out[prefix+'_margin_mm']={k:round(t,6) for k,t in land.items()}
    marked=_size(plate['pcd']) if 'pcd' in plate else None
    if marked is not None:check_land(marked,'marked')
    if n<2:
        issues.append('confirm_opposite_axes')
        return out,pts
    radii=[hypot(*v) for v in pts.values()]
    out['radial_span_mm']=[round(min(radii),6),round(max(radii),6)]
    if min(radii)<=EPS or max(radii)-min(radii)>EPS:
        issues.append('not_one_pitch_circle')
        return out,pts
    pcd=2*fsum(radii)/n
    out['measured_pcd_mm']=round(pcd,6)
    check_land(pcd,'measured')
    if marked is not None and abs(marked-pcd)>EPS:
        issues.append('pcd_conflict')
        if abs(marked-2*pcd)<=EPS or abs(marked*2-pcd)<=EPS:
            out['check_radius_diameter']=True
    angles={k:_angle(pts[k]) for k in ids}
    gaps=[(angles[b]-angles[a])%tau for a,b in zip(ids,ids[1:]+ids[:1])]
    out['angles_deg']={k:round(degrees(v),6)%360 for k,v in angles.items()}
    out['uniform']=all(abs(g-tau/n)*pcd/2<=EPS for g in gaps)
    if uniform and not out['uniform']:issues.append('indexing_conflict')
    pitch=min(dist(pts[a],pts[b]) for a,b in zip(ids,ids[1:]+ids[:1]))
    out['closest_edge_mm']=round(pitch-d,6)
    if pitch<=d+EPS:issues.append('openings_overlap_or_touch')
    return out,pts


def _match(ref,pts):
    # Fitting a rotation may hide a wrong indexing angle. Report actual
    # unmatched positions first. Check a common rotation as a hint only.
    pairs={}
    for i,p in ref.items():
        found=[j for j,q in pts.items() if dist(p,q)<=EPS]
        if len(found)==1 and sum(dist(k,pts[found[0]])<=EPS for k in ref.values())==1:
            pairs[i]=found[0]
    missing=sorted(set(ref)-pairs.keys())
    extra=sorted(set(pts)-set(pairs.values()))
    out=dict(pairs=pairs,reference_only=missing,other_only=extra)
    if (not missing or len(pts)!=len(ref) or len(pts)<2 or
            min(hypot(*p) for p in (*pts.values(),*ref.values()))<=EPS):
        return out
    # Angular sorting and a cyclic shift preserve the actual order.
    a=sorted(ref.values(),key=_angle)
    b=sorted(pts.values(),key=_angle)
    rotations=set()
    for j in range(len(b)):
        seq=b[j:]+b[:j]
        turn=(_angle(a[0])-_angle(seq[0])+pi)%tau-pi
        if all(dist(p,_turn(q,turn))<=EPS for p,q in zip(a,seq)):
            rotations.add(round(degrees(turn),6))
    if rotations:out['rotation_candidates_deg']=sorted(rotations,key=lambda v:(abs(v),v))
    return out


def evaluate(item):
    if set(item)-{'id','kind','axis','origin','zero','plates','uniform'}:
        raise ValueError('分布圆装配核对字段无效')
    loc,_=_frame(item)
    uniform=item.get('uniform',False)
    plates=item.get('plates')
    if type(uniform)!=bool or not isinstance(plates,list) or len(plates)<2:
        raise ValueError('至少指定两组相互配准的孔，均布要求须明确')
    names=set()
    rows=[]
    issues=[]
    for plate in plates:
        out,pts=_describe(plate,loc,uniform)
        name=out['name']
        if name in names:raise ValueError('实例名须不同')
        names.add(name)
        if not rows:ref=pts
        else:
            match=_match(ref,pts)
            if match['reference_only'] or match['other_only']:out['issues'].append('axis_mismatch')
            out['registration']=match
        rows.append(out)
        issues.extend(name+':'+s for s in out['issues'])
    result=dict(plates=rows,issues=issues)
    # Only report a common *measurement*. It does not authorize a design change.
    if all(set(r['issues'])<={'pcd_conflict','marked_breakout:inside','marked_breakout:outside'} for r in rows):
        values=[r['measured_pcd_mm'] for r in rows]
        if max(values)-min(values)<=EPS:result['common_pcd_mm']=values[0]
    return result


def _read(spec,plate,faces,to_world):
    """Scan full interior cylindrical walls; never use a label to pick a radius."""
    from turret_mount_holes import _tube
    loc,n=_frame(spec)
    if 'centers' in plate:raise ValueError('实测时不再提供孔心清单')
    args=dict(plate)
    seed=args.pop('seed',None)
    level=args.pop('station',None)
    if level is not None:level=number(level)
    target=_size(plate['diameter'])
    point,rotate=to_world
    candidates=[]
    support=[]
    for f in faces:
        if f['code'][0]!=4002:continue
        t=_tube(f)
        if abs(product(n,rotate(t['normal'])))<1-1.e-10:continue
        a,b=map(point,(t['start'],t['stop']))
        # The stored endpoints are rounded for comparison. The analytic
        # cylinder carries a better centre and the same projected axis.
        xyz=point(f['props'][:3])
        xy=loc(xyz)[:2]
        if hypot(*xy)<=EPS:
            if t['full']:support.append((f['rev'],t['diameter']))
            continue
        if not f['rev'] or abs(t['diameter']-target)>EPS:continue
        z1,z2=sorted((loc(a)[2],loc(b)[2]))
        if level is not None and not z1+EPS<level<z2-EPS:continue
        candidates.append((str(f['j']),xyz,xy,t['full']))
    if seed is not None:
        uv=loc(seed)[:2]
        if len([q for q in candidates if dist(uv,q[2])<=EPS])!=1:
            raise ValueError('选定的实体孔轴不唯一')
        radius=hypot(*uv)
        candidates=[q for q in candidates if abs(hypot(*q[2])-radius)<=EPS]
    if any(not f for *_,f in candidates):
        raise ValueError('存在残缺、分片或相交的孔壁，不能把它们从孔数中略去')
    ids={k:p for k,p,_,_ in candidates}
    if len(ids)!=len(candidates):raise ValueError('实测孔编号重复')
    args['centers']=ids
    issues=[]
    if not support:issues.append('confirm_common_axis')
    for k in ('inside','outside'):
        if k in plate and not any(i==(k=='inside') and abs(d-_size(plate[k]))<=EPS for i,d in support):
            issues.append('confirm_support:'+k)
    return args,issues


def read_groups(spec,models,frames=None):
    """Reuse STEP or native model face records, optionally with SW placements."""
    if not isinstance(spec.get('plates'),list):raise ValueError('按装配实例给出孔组')
    complete=[]
    pending=[]
    for p in spec['plates']:
        name=_id(p['name'])
        if name not in models:raise ValueError('装配实例缺少模型')
        if frames is None:
            point=lambda x:x
            tr=(point,point)
        else:tr=frames[name]
        faces=models[name]
        row,issues=_read(spec,p,faces.values() if isinstance(faces,dict) else faces,tr)
        complete.append(row)
        pending.append(issues)
    out=evaluate(dict(spec,plates=complete))
    for row,extra in zip(out['plates'],pending):
        if extra:
            if 'confirm_common_axis' in extra:out.pop('common_pcd_mm',None)
            row['issues'].extend(extra)
            out['issues'].extend(row['name']+':'+q for q in extra)
    return out


def scan_occurrences(components,call,scan):
    """Read at most once per active (file, configuration), transform per instance."""
    from native_section_scope import _identity, _transform
    from turret_interfaces import _move
    frame=[1.,0.,0.,0.,1.,0.,0.,0.,1.,0.,0.,0.,1.]
    sources={}
    transforms={}
    models={}
    for comp in components:
        name,_,path,configuration,_=_identity(comp)
        if name in models:raise ValueError('重复的装配实例')
        part=call(comp.GetModelDoc2)
        if not part or call(part.GetType)!=1 or len(part.GetBodies2(0,False) or ())!=1:
            raise ValueError('装配实例需完整解析到单实体零件')
        active=call(call(part.ConfigurationManager).ActiveConfiguration)
        if call(active.Name)!=configuration:raise ValueError('当前配置与实例不同')
        key=path,configuration
        if key not in sources:sources[key]=scan(part)
        models[name]=sources[key]
        transforms[name]=_move(_transform(comp),frame)
    return models,transforms


def occurrences(spec,components,call,vector):
    """Direct, resolved SW part occurrences in the same assembly. No selection."""
    from turret_scan import _face_data
    def precise(values,d=None):
        return vector(values,d) if d is not None else [v*1000 for v in values]
    def scan(part):
        return _face_data(part,call,precise)[0]
    return read_groups(spec,*scan_occurrences(components,call,scan))
