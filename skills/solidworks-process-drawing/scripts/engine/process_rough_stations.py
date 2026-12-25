"""Read real turning stations from native drawing associations and jogged witnesses.

The generic route checker handles tolerances and process history. This module
checks whether a drawing still points at the intended current-stage planes.
SW model targets here are in mm, dimension values in metres, paper in mm.
"""
from collections import defaultdict
from math import dist, isclose, isfinite, pi, sqrt

from process_bar_dimensions import _connect
from process_chain import require
from process_compare import geometry_signature
from process_printed_size import read_size
from process_rough_contour import trace
from process_turning_controls import compare, planes_of, scheme


def _number(x):
    return type(x) in (int, float) and isfinite(x)


def _eq(a, b, tol=.0002):
    return abs(a-b) <= tol


def _match(x, y):
    return _eq(x, y, .003)


def _frame(faces, axis):
    others = [i for i in range(3) if i != axis]
    rings = [f['props'] for f in faces if f['code'][0]==4002 and f.get('props') and
             abs(f['props'][axis+3]) > 0 and all(_eq(f['props'][i+3],0) for i in others)]
    require(rings, 'no longitudinal turning axis')
    require(all(all(_eq(p[i], rings[0][i]) for i in others) for p in rings),
            'different centres need their own station lists')
    return others, rings[0][:3]


def stations(faces, axis=0):
    """List actual end planes, including a blind bottom that reaches the axis."""
    require(type(axis) is int and axis in range(3), 'invalid model axis')
    other, center = _frame(faces,axis)
    result = []
    for f in faces:
        t,area,b = f['code']
        if t != 4001:
            continue
        normal = f['props']
        if not _eq(abs(normal[axis]),1):
            continue
        require(_eq(b[axis], b[axis+3]) and all(_eq(normal[i],0) for i in other),
                'off-axis face')
        rmax = max(b[i+3]-center[i] for i in other)
        require(rmax>0 and all(_eq(center[i]-rmax,b[i]) and _eq(center[i]+rmax,b[i+3])
                               for i in other) and area>0,'non-circular or incomplete end')
        r2 = rmax**2-area/pi
        require(r2>=-.0001,'annulus area disagrees with the envelope')
        rmin = sqrt(r2) if r2>.00001 else 0.
        result.append(dict(coordinate=b[axis],face=f['j'],normal=round(normal[axis]),
                           inside=round(rmin,5),outside=rmax))
    require(len(result)>=2,'two end planes required')
    result.sort(key=lambda v:(v['coordinate'],v['inside']))
    require(len({r['face'] for r in result})==len(result),'duplicate face')
    return result


def _boundary(target, axis, other, center):
    require(target[0]=='edge' and len(target)>=3,'missing physical edge')
    curve=target[1]
    if curve[0]=='line':
        _,a,b=curve
        require(_eq(a[axis],b[axis]) and dist(a,b)>.0001,'axial length must end on a plane')
        first=[a[i]-center[i] for i in other]
        last=[b[i]-center[i] for i in other]
        delta=[v-u for u,v in zip(first,last)]
        require(abs(first[0]*last[1]-first[1]*last[0])<=.0002*dist(first,last),
                'section edge does not pass through turning axis')
        foot=max(0,min(1,-sum(u*v for u,v in zip(first,delta))/sum(d*d for d in delta)))
        low=sqrt(sum((u+foot*d)**2 for u,d in zip(first,delta)))
        high=max(dist(p,[0,0]) for p in (first,last))
        x=a[axis]
    elif curve[0]=='circle':
        _,p,n,r,angle=curve
        require(_eq(angle,2*pi) and _eq(abs(n[axis]),1) and
                all(_eq(p[i],center[i]) and _eq(n[i],0) for i in other) and r>0,
                'expected a coaxial full model circle')
        low=high=r
        x=p[axis]
    else:
        raise ValueError('axial control needs an end edge')
    planes=[v for v in target[2] if v[:2]==['face',4001] and _eq(abs(v[4][axis]),1)
            and _eq(v[3][axis],x) and _eq(v[3][axis+3],x)]
    require(len(planes)==1,'edge must identify exactly one axial face')
    return x,low,high,planes[0]


def _plane(target, table, axis, other, center):
    x,lo,hi,plane=_boundary(target,axis,other,center)
    candidates=[]
    for v in table:
        if not _eq(v['coordinate'],x) or v['normal']!=round(plane[4][axis]):
            continue
        if _eq(lo,hi):
            if not any(_eq(hi,v[k]) for k in ('inside','outside')):
                continue
        elif not (_eq(lo,v['inside']) and _eq(hi,v['outside'])):
            continue
        full=pi*(v['outside']**2-v['inside']**2)
        if not any(isclose(plane[2],s*full,abs_tol=.003,rel_tol=.000003) for s in (.5,1.)):
            continue
        candidates.append(v)
    require(len(candidates)==1,'unresolved physical end or ambiguous station')
    return candidates[0]


def _basis(transform, axis):
    require(len(transform)>=13 and all(map(_number,transform[:13])) and transform[12]>0,
            'invalid longitudinal view')
    vector=transform[3*axis:3*axis+3]
    k=0 if abs(vector[0])>.99999 else 1
    require(_eq(abs(vector[k]),1) and _eq(vector[1-k],0) and _eq(vector[2],0),
            'longitudinal projection required')
    return k,transform[9+k]*1000,transform[12]*round(vector[k])


def _contains(a,b,tip):
    return _match(a[0],b[0]) and _match(a[0],tip[0]) and min(a[1],b[1])-.003<=tip[1]<=max(a[1],b[1])+.003


def _project(point,axis,transform):
    return 1000*transform[9+axis]+transform[12]*sum(v*transform[3*i+axis]
                                                    for i,v in enumerate(point))


def _origin(target,tip,k,transform):
    """Physical extremity of the selected section edge or projected circular rim."""
    curve=target[1]
    if curve[0]=='circle':
        center=_project(curve[1],1-k,transform)
        radial=curve[3]*transform[12]
        extremes=[center-radial,center+radial]
    else:
        extremes=sorted(_project(pt,1-k,transform) for pt in curve[1:3])
        require(abs(extremes[1]-extremes[0])>.0001,'section edge projected end-on')
        require(_eq(extremes[1]-extremes[0],dist(*curve[1:3])*transform[12],.002),
                'section edge tilted out of its actual view')
    level=tip[1-k]
    if level>extremes[1]:
        return [extremes[1]]
    if level<extremes[0]:
        return [extremes[0]]
    # A section arrow can terminate directly on a finite floor. The
    # selected straight edge has already been checked against the actual
    # axial face, both radial limits, edge length and orientation. A ring
    # in projection does not provide the same continuous section edge.
    if curve[0]=='line':
        return [*extremes,level]
    return extremes


def _trace(lines, start, tip, k, origin):
    """Follow both witness legs to a measured origin, in either enumeration order."""
    def uv(p):
        return (p[k],p[1-k])
    t=uv(tip)
    segments=[(uv(a),uv(b)) for a,b in lines]
    def anchored(x):
        return any(_match(x,v) for v in origin)
    if _match(t[0],start):
        if anchored(t[1]):
            return 0.
        direct=[(a,b) for u,v in segments for a,b in ((u,v),(v,u))
                if _contains(a,b,t) and anchored(a[1])]
        require(len(direct)==1,'witness does not start at the actual rim or section endpoint')
        return 0.
    candidates=[]
    for one,two in segments:
        for a,b in ((one,two),(two,one)):
            if not (_match(a[0],start) and _match(b[0],t[0]) and abs(a[1]-b[1])>.003):
                continue
            before=[c for u,v in segments for c,d in ((u,v),(v,u)) if dist(d,a)<.004 and
                    _match(c[0],start) and anchored(c[1]) and abs(c[1]-a[1])>.003]
            after=[c for u,v in segments for c,d in ((u,v),(v,u)) if dist(d,b)<.004 and _contains(c,d,t)]
            if len(before)==len(after)==1 and (a[1]-before[0][1])*(b[1]-a[1])>0 and (
                    t[1]-b[1])*(b[1]-a[1])>0:
                candidates.append((a,b))
    require(len(candidates)==1,'disconnected, displaced or ambiguous witness jog')
    return round(t[0]-start,4)


def trace_dimension(record,display,table,axis,frame,transform):
    """Follow the actual model entities, not the nearest projected edges."""
    k,base,scale=_basis(transform,axis)
    value=record['dimension']['value']*1000
    require(_number(value) and value>0 and _eq(value,display['value']),'native value mismatch')
    require(display['name']==record['name'] and record['visible']==1 and
            not display['override'] and not display['dangling'],'hidden, unlinked or overridden')
    require(len(record['targets'])==2,'two native references required')
    ordered=sorted(((_plane(t,table,axis,*frame),t) for t in record['targets']),
                   key=lambda v:v[0]['coordinate'])
    rows=[r for r,t in ordered]
    left,right=[r['coordinate'] for r in rows]
    require(_eq(right-left,value),'native span differs from measured faces')
    tips=sorted(([p[0]*1000,p[1]*1000] for p in display['dd']['arrows']),
                key=lambda p:p[k],reverse=scale<0)
    require(len(tips)==2 and _match(tips[0][1-k],tips[1][1-k]),'missing or displaced dimension terminals')
    require(_match(tips[1][k]-tips[0][k],scale*value),'paper span changed')
    shifts=[_trace(record['lines'],base+r['coordinate']*scale,tip,k,
                   _origin(t,tip,k,transform)) for tip,(r,t) in zip(tips,ordered)]
    require(_match(*shifts),'unequal witness offsets')
    return dict(name=record['name'],ends=[left,right],faces=[r['face'] for r in rows],
                span=round(value,5),paper_shift=shifts,reference=bool(record['dimension']['par']))


def _profile_table(report,axis,faces,proof,view):
    require(proof['model']['sha256']==report['model_digest'] and
            proof['views'][view]['config']==report['config'] and
            geometry_signature(faces)==geometry_signature(report['faces']),
            '实测截面与图纸的模型或配置不一致')
    profile=trace(report)
    require(profile['axis']==axis,'纵向视图轴与实测回转轴不一致')
    depths=[s['planes'] for s in profile['segments'] if s.get('function')=='end_recess']
    return planes_of(profile),depths,profile


def _sources(proof, display, view, axis, profile, plan):
    """The same part can have a scaled vertical detail and a reversed section.

    Use each view's own transform before merging the actual model face pairs.
    A sheet end view has no axial direction and cannot locate a station.
    """
    records=defaultdict(list)
    names=defaultdict(set)
    for r in proof['records']:
        if r['kind']==4:
            records[r['view']].append(r)
            names[r['name']].add(r['view'])
    shown=defaultdict(list)
    issues=[]
    for d in display.values():
        if d.get('t')!=4:
            continue
        key=d['name']
        owner=d.get('view',view)
        if plan is not None and 'view' not in d:
            choices=names.get(key,set())
            if len(choices)>1:
                issues.append(dict(kind='ambiguous_view',name=key,views=sorted(choices)))
                continue
            if choices:
                owner=next(iter(choices))
        shown[owner,key].append(d)
    work=[view]
    if plan is not None:
        work.extend(sorted((set(records)|{v for v,n in shown})-{view}))
    sources={}
    for v in work:
        detail=proof['views'].get(v)
        if detail is None:
            issues.append(dict(kind='missing_view',view=v))
            continue
        mat=detail['transform']
        if v!=view:
            require(len(mat)>=13 and all(map(_number,mat[:13])) and mat[12]>0,
                    '缺少其他视图的有效投影变换')
            vector=mat[axis*3:axis*3+3]
            if max(abs(vector[0]),abs(vector[1]))<.99999:
                continue
        k,_,_=_basis(mat,axis)
        direction='hv'[k]
        if v!=view and not any(r['dimension'].get('axis')==direction
                and not r['dimension'].get('hole') for r in records[v]):
            for owner,key in shown:
                if owner==v and v not in names.get(key,set()):
                    issues.append(dict(kind='missing_proof',view=v,name=key))
            continue
        if v!=view and detail.get('config')!=profile['config']:
            issues.append(dict(kind='station_configuration',view=v,expected=profile['config'],
                               observed=detail.get('config')))
            continue
        sources[v]=(mat,direction)
    return sources,records,shown,issues


def _measure(sources, records, shown, table, axis, frame, plan, checks):
    from process_turning_widths import expand
    measured=[]
    for v,(transform,direction) in sources.items():
        found=set()
        for record in records[v]:
            name=record['name']
            repeated=name in found
            found.add(name)
            dim=record['dimension']
            if dim.get('axis')!=direction or dim.get('hole'):
                continue
            try:
                require(not repeated and len(shown[v,name])==1,'missing or repeated dimension in this view')
                d=shown[v,name][0]
                row=trace_dimension(record,d,table,axis,frame,transform)
                size=read_size(record,d,diameter_groups=plan is not None)
                require(size['kind']=='length','轴向长度被标为另一种尺寸')
                row['printed_mm']=size['printed_mm']
                if plan is not None:
                    row['view']=v
                    if len(sources)>1:
                        # RD1 may be the first dimension in each view. The actual
                        # two faces identify the independent control in a calculation.
                        a,b=row['faces']
                        row['control_key']=f'@axis{a},{b}'
                measured.extend(expand(row,size,plan))
            except (ValueError,KeyError,TypeError,IndexError) as e:
                checks.append(dict(kind='association',view=v,name=name,detail=str(e)))
        for name in sorted(n for owner,n in shown if owner==v and n not in found):
            checks.append(dict(kind='missing_proof',view=v,name=name))
    return measured


def _join(rows, checks):
    seen,tree={},{}
    for row in rows:
        if row['reference']:
            continue
        pair=tuple(row['faces'])
        key=(row.get('view'),row['name'])
        if pair in seen:
            earlier=seen[pair]
            problem=dict(kind='repeated',names=[earlier[1],key[1]],ends=row['ends'])
            if earlier[0]!=key[0]:
                problem.update(views=[earlier[0],key[0]],faces=list(pair))
            checks.append(problem)
            continue
        seen[pair]=key
        cycle=_connect(tree,*pair,key)
        if cycle:
            problem=dict(kind='closed_chain',names=[n for v,n in cycle])
            if len({v for v,n in cycle})>1:
                problem['views']=[v for v,n in cycle]
            checks.append(problem)
    return seen,tree


def review(faces, proof, display, view, *, axis=0, required=(), profile=None, station_rule=None):
    """Verify direct control of every requested span plus overall axial extent.

    Advice about a machining datum is separate from this drawing readback.
    A derived value does not count as a required direct measurement.
    """
    plan=None
    if profile is not None:
        table,depths,shape=_profile_table(profile,axis,faces,proof,view)
        if station_rule is not None:
            plan=scheme(shape,station_rule)
    else:
        require(station_rule is None,'按本序定位规则复核前需要实际回转轮廓')
        depths=[]
        table=stations(faces,axis)
    # A bore floor and an external shoulder may have exactly the same
    # coordinate. Keep each trimmed end surface as an independent node.
    coords={p['face']:p['coordinate'] for p in table}
    require(len(coords)==len(table),'端面身份不唯一')
    def by_station(x):
        hits=[f for f,v in coords.items() if _eq(v,x)]
        require(len(hits)==1,'required span must identify one physical face at each station')
        return hits[0]
    def ordered(pair):
        return tuple(sorted(pair,key=coords.__getitem__))
    frame=_frame(faces,axis)
    sources,records,shown,checks=_sources(proof,display,view,axis,profile,plan)
    rows=_measure(sources,records,shown,table,axis,frame,plan,checks)
    seen,tree=_join(rows,checks)
    first,last=(by_station(table[i]['coordinate']) for i in (0,-1))
    # Without an operation rule, retain the original direct depth check.
    # A single-datum process locates the recess floor from that actual end.
    # 'compare' checks each physical face, including coplanar shoulders.
    wanted={(first,last)}
    if plan is None or plan.get('datum_face') is None:
        wanted.update(ordered(pair) for pair in depths)
    else:
        for d in plan['axial']:
            if 'entry' in d and d['origin']==d['entry']:
                wanted.add(ordered(d['faces']))
    for a,b in required:
        require(_number(a) and _number(b) and not _eq(a,b),'invalid direct control')
        wanted.add(ordered((by_station(a),by_station(b))))
    for pair in sorted(wanted-seen.keys(),key=lambda p:(coords[p[0]],coords[p[1]],p)):
        ends=[coords[f] for f in pair]
        note=dict(kind='direct_missing',ends=ends)
        if any(sum(_eq(v,x) for v in coords.values())>1 for x in ends):
            note['faces']=list(pair)
        checks.append(note)
    visited=set()
    todo=[first]
    while todo:
        x=todo.pop()
        if x in visited:
            continue
        visited.add(x)
        todo.extend(tree.get(x,{}))
    for point in table:
        if point['face'] not in visited:
            checks.append(dict(kind='unlocated_station',station=point['coordinate'],face=point['face']))
    result=dict(stations=table,measurements=rows)
    if plan is not None:
        result['longitudinal_views']=list(sources)
        comparison=compare(plan,rows)
        result['path']=comparison
        if comparison['complete']:
            from process_turning_datum import measure_stations
            station_result=measure_stations(plan,rows)
            result['datum']=station_result
            checks.extend(station_result['checkpoints'])
        missing={tuple(q['ends']) for q in checks if q['kind']=='direct_missing' and 'faces' not in q}
        for problem in comparison['checkpoints']:
            if problem['kind']=='missing_span' and (tuple(problem['ends']) in missing or any(
                    q.get('faces')==problem['faces'] and q['kind']=='direct_missing' for q in checks)):
                continue
            checks.append(problem)
    return dict(result,checkpoints=checks,complete=not checks)

def readback(data):
    """With a station rule, trace the complete sheet using the primary longitudinal view."""
    require(isinstance(data,dict) and data.get('stage')=='rough_turning' and data.get('units')=='mm',
            '仅用于粗车图的原生轴向尺寸复核，单位为 mm')
    try:
        result=review(data['faces'],data['proof'],data['display'],data['view'],
                      axis=data.get('axis',0),required=data.get('required',()),profile=data.get('profile'),
                      station_rule=data.get('station_rule'))
    except (KeyError,TypeError,AttributeError,IndexError,ZeroDivisionError,OverflowError) as exc:
        raise ValueError('缺少有效的模型面、纵向视图或原生标注读回数据') from exc
    return dict(status='review_only' if result['complete'] else 'hold',released=False,approved=False,**result)
