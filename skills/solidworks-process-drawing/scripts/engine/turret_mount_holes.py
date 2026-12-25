"""仅由当前实体的曲面、向导和端口邻接重建孔口与加工关系。

输入单位与 turret_scan 一致。origin 是向导名义起算点，entry 是实体进刀端，
normal 朝外，实际钻进方向取负。None 表示证据不足，不能按贯穿或盲孔写图。
没有定位公差数值、基准或攻通要求的设计证据时，本模块不会编造这些参数。
"""
from collections import defaultdict
from math import atan2, degrees, dist, hypot, pi, sin, sqrt, tan
from statistics import median

PLANE, CYL, CONE = 4001, 4002, 4003
EPS = .001  # 毫米，面参数已舍入到 0.0001 mm


def _dot(x, y):
    return sum(a*b for a,b in zip(x,y))


def _unit(x):
    s = hypot(*x)
    if s == 0:
        raise ValueError('孔轴向量为空')
    return [v/s for v in x]


def _axis(f):
    return _unit(f['props'][3:6])


def _shift(p, u, s):
    return [x+s*y for x,y in zip(p,u)]


def _delta(a,b):
    return [x-y for x,y in zip(a,b)]


def _point(p):
    return [round(x,4) for x in p]


def _basis(n):
    """轴向孔按 XY、XZ 或 YZ 正坐标量角。斜孔返回实际所用切向基底。"""
    k = max(range(3),key=lambda i:abs(n[i]))
    if abs(n[k]) > .999999:
        return [[int(i==j) for i in range(3)] for j in range(3) if j != k]
    j = min(range(3),key=lambda i:abs(n[i]))
    u = _unit(_shift([int(i==j) for i in range(3)],n,-n[j]))
    v = [n[i-2]*u[i-1]-n[i-1]*u[i-2] for i in range(3)]
    return [u,v]


def _kind(f):
    return f['code'][0]


def _tube(f):
    """斜向直筒先扣除半径在各轴的投影，再与整周面积反算的长度比较。"""
    p,r,n = f['props'][:3],f['props'][6],_axis(f)
    box = f['code'][2]
    bounds = []
    for i,a in enumerate(n):
        if abs(a) < .05:
            continue
        dr = r*sqrt(max(0.,1-a*a))
        bounds.append(sorted(((box[i]+dr-p[i])/a,(box[3+i]-dr-p[i])/a)))
    lo,hi = (median(v) for v in zip(*bounds))
    length = hi-lo
    full = (length > EPS and abs(f['code'][1]/(2*pi*r)-length) <= EPS and
            all(abs(x-lo) <= EPS and abs(y-hi) <= EPS for x,y in bounds))
    return dict(start=_point(_shift(p,n,hi)), stop=_point(_shift(p,n,lo)),
                length=round(length,3), full=full, normal=n, diameter=round(2*r,5))


def _on_plane(f, p, n, sign=1):
    if _kind(f) != PLANE or sign*_dot(f['props'],n)<.999999:
        return False
    box = f['code'][2]
    mid = [(box[i]+box[i+3])/2 for i in range(3)]
    return (all(box[i]-EPS <= p[i] <= box[i+3]+EPS for i in range(3))
            and abs(_dot(n,_delta(p,mid))) < EPS)


def _ends(j, bores, ff):
    rows = bores.get(j,bores.get(str(j),()))
    if not rows or len(rows)!=2 or any(not s or len(s)!=2 or s.count(j)!=1 or
                                      any(i not in ff or i<0 for i in s) for s in rows):
        return ()
    return [next(i for i in s if i!=j) for s in rows]


def _find_plane(ff, coords, n, candidates, sign=1):
    choices = [i for i in candidates if _on_plane(ff[i],coords,n,sign)]
    return choices[0] if len(choices)==1 else None


def _coaxial(f, p, n):
    if abs(_dot(_axis(f),n)) < .999999:
        return False
    diff = _delta(p,f['props'][:3])
    return hypot(*_shift(diff,n,-_dot(diff,n))) < EPS


def _tip(f, pt, n, d):
    return (_kind(f)==CONE and abs(f['props'][6]*2-d)<EPS and
            dist(f['props'][:3],pt)<EPS and _dot(_axis(f),n)<-.999999)


def _hole(j, w, kind, diameter, origin, normal):
    size = w.get('FastenerSize') or ''
    if kind=='pipe' and size and not size.startswith('Rc'):
        size = 'Rc'+size
    thread = w.get('ThreadDepth') or None
    depth = ((w.get('TapDrillDepth') if thread else w.get('HoleDepth')) or w.get('Depth') or None)
    return dict(face=j, feature=w['feature'], kind=kind,
                spec=size if thread else f'Ø{diameter:g}', diameter=diameter,
                origin=list(origin), normal=[round(v,8) for v in normal],
                entry=None, entry_face=None, exit_face=None, wall=None,
                bore_through=None, tap_through=None, counterbore=None,
                nominal_thread_depth=thread, nominal_bore_depth=depth,
                thread_end=w.get('ThreadEndCondition'), bore_end=w.get('EndCondition'),
                thread_depth=None, bore_depth=None, issues=[])


def _entry(h, position, plane):
    h['entry'],h['entry_face'] = list(position),plane
    shift = _dot(_delta(h['origin'],position),h['normal'])
    h['entry_offset'] = round(shift,3)
    t = h['nominal_thread_depth']
    if t:
        if abs(shift) <= EPS:
            h['thread_depth'] = t
        else:
            h['thread_depth_if_original'] = round(t-shift,3)
            h['issues'].append('最终端面与向导起算面不同，需确认牙深基准')


def _opening(h, length, exit_face):
    h.update(wall=round(length,3), bore_through=True, exit_face=exit_face, bore_depth=None)
    t = h['nominal_thread_depth']
    if t and h['thread_depth'] is not None:
        h['tap_through'] = h['thread_depth'] >= length-EPS
    elif t and max(t,h.get('thread_depth_if_original',t)) < length-EPS:
        h['tap_through'] = False


def _simple(j, w, ff, tubes, bores, seed=None, tips=()):
    f,g = ff[j],tubes[j]
    n = g['normal']
    kind = 'thread' if w.get('ThreadDepth') else 'clearance' if (
        w.get('FastenerSize') or '').startswith('M') else 'plain'
    h = _hole(j,w,kind,g['diameter'],f['props'][:3],n)
    ends = _ends(j,bores,ff)
    plane = _find_plane(ff,g['start'],n,ends)
    if seed is not None:
        h['seed_face'] = seed['face']
        if not ends and seed['entry_face'] is not None:
            plane = _find_plane(ff,g['start'],n,[seed['entry_face']])
    if not g['full']:
        h['issues'].append('圆柱被交叉孔或槽截断，保留原钻孔参数')
    if plane is not None:
        _entry(h,g['start'],plane)
    if g['full'] and plane is not None:
        far = _find_plane(ff,g['stop'],n,ends,-1)
        if far is not None:
            _opening(h,g['length'],far)
        elif any(_tip(ff[i],g['stop'],n,h['diameter']) and ff[i]['ft']==f['ft']
                 for i in (ends or tips)):
            h['bore_through'] = False
            h['bore_depth'] = g['length']
            h['tap_through'] = False if kind=='thread' else None
            if h['nominal_bore_depth'] and abs(g['length']+h['entry_offset']-h['nominal_bore_depth'])>EPS:
                h['issues'].append('钻尖起点与向导深度不符')
    if not ends and seed is None and plane is None:
        h['issues'].append('未取得可唯一核实的两端邻面')
    if h['bore_through'] is None and not h['issues']:
        h['issues'].append('孔口或终止条件待核实')
    return h


def _counterbore(main, step, w, ff, tubes, bores):
    small,large = tubes[main],tubes[step]
    a,b = _ends(main,bores,ff),_ends(step,bores,ff)
    n = large['normal']
    if not a or not b or not small['full'] or not large['full']:
        return
    common = set(a)&set(b)
    if len(common)!=1 or dist(large['stop'],small['start'])>EPS or _dot(n,small['normal'])<.999999:
        return
    shoulder = next(iter(common))
    D,d = large['diameter'],small['diameter']
    if D<=d or not _on_plane(ff[shoulder],large['stop'],n):
        return
    if abs(ff[shoulder]['code'][1]-pi*(D*D-d*d)/4)>.02:
        return
    first = _find_plane(ff,large['start'],n,b)
    last = _find_plane(ff,small['stop'],n,a,-1)
    if first is None or last is None:
        return
    h = _hole(main,w,'counterbore',d,ff[main]['props'][:3],n)
    _entry(h,large['start'],first)
    _opening(h,large['length']+small['length'],last)
    h['counterbore'] = dict(face=step, diameter=D, depth=large['length'], shoulder=shoulder,
                            opening_face=first, side='entry')
    if h['nominal_bore_depth'] and h['nominal_bore_depth']<h['wall']+h['entry_offset']-EPS:
        h['issues'].append('向导总深不足以贯通实测壁厚')
    return h


def _chamfer_ends(h, ff, tubes, planes, bores):
    j = h['face']
    tube = tubes[j]
    ends = _ends(j,bores,ff)
    if not tube['full'] or len(ends)!=2 or any(_kind(ff[z])!=CONE for z in ends):
        return
    n = tube['normal']
    k = max(range(3),key=lambda i:abs(n[i]))
    if abs(n[k])<.999999:
        return
    result = []
    for p,sign in ((tube['start'],1),(tube['stop'],-1)):
        matches = [z for z in ends if _tip(ff[z],p,[sign*x for x in n],h['diameter'])]
        if len(matches)!=1:
            return
        z = matches[0]
        box = ff[z]['code'][2]
        length = box[k+3]-box[k]
        pt = _point(_shift(p,n,sign*length))
        host = _find_plane(ff,pt,n,planes,sign)
        if host is None:
            return
        result.append(dict(face=z,plane=host,position=pt,axial=round(length,3),
                           angle=round(degrees(ff[z]['props'][7]/1000.),3)))
    h['issues'].clear()
    h['chamfers'] = result
    _entry(h,result[0]['position'],result[0]['plane'])
    _opening(h,dist(result[0]['position'],result[1]['position']),result[1]['plane'])


def _axial_key(row):
    return tuple(round(x,5) for x in row['normal'])


def _station(h):
    return _axial_key(h),round(_dot(h['normal'],h['entry']),3)


def _process(h):
    step = h.get('counterbore') or {}
    return (h['kind'],h['spec'],h['diameter'],h['thread_depth'],h['bore_depth'],
            h['nominal_thread_depth'],h['bore_through'],h['tap_through'],
            step.get('diameter'),step.get('depth'))


def _summarize(group):
    seed = min(group,key=lambda h:('seed_face'in h, h['origin']))
    row = {key:seed[key] for key in ('kind','spec','normal','diameter','thread_depth',
                                      'bore_depth','bore_through','tap_through')}
    row.update(target=seed['face'],count=len(group),members=[h['face'] for h in group],
               entry_faces=sorted({h['entry_face'] for h in group if h['entry_face'] is not None}),
               issues=sorted({x for h in group for x in h['issues']}))
    if seed['kind']=='pipe':
        row['levels'] = seed.get('levels',[])
        recess = seed.get('recess') or seed.get('partial_recess')
        if recess:
            row['recess'] = {k:recess[k] for k in ('diameter','depth')}
    if seed['counterbore']:
        row['counterbore'] = {k:seed['counterbore'][k] for k in ('diameter','depth')}
    return row


def _angles(rows, center, basis):
    def polar(h):
        x,y = [_dot(_delta(h['entry'],center),ax) for ax in basis]
        return round(degrees(atan2(y,x))%360,4)%360
    rows.sort(key=polar)
    angles = [polar(h) for h in rows]
    gaps = [b-a for a,b in zip(angles,angles[1:]+[angles[0]+360])]
    return dict(angles=angles, even=len(rows)>=3 and max(gaps)-min(gaps)<.001)


def _stepped_patterns(ff, kinds, wizards):
    """有沉孔证据的阵列必须整组核对，不能将入口的大径单独继承为一个孔。"""
    claims = defaultdict(list)
    diameters = set()
    for w in wizards:
        if w.get('CounterBoreDiameter') or w.get('Type') == 14:
            diameters.add(w.get('CounterBoreDiameter'))
        for claim in w.get('counterbore_patterns') or ():
            if isinstance(claim, dict) and isinstance(claim.get('name'), str):
                claims[claim['name']].append((w, claim))
    members = defaultdict(list)
    for i, f in ff.items():
        if kinds.get(f['ft']) == 'CirPattern':
            members[f['ft']].append(i)
    for name, ids in members.items():
        walls = [ff[i] for i in ids if _kind(ff[i]) == CYL and ff[i].get('rev')]
        if (walls and any(_kind(ff[i]) == PLANE for i in ids) and
                len({round(f['props'][6], 4) for f in walls}) > 1):
            claims.setdefault(name, [])
        elif any(isinstance(d, (int, float)) and abs(d-2*f['props'][6]) < EPS
                 for f in walls for d in diameters):
            if not any(_kind(ff[i]) == CONE for i in ids):
                claims.setdefault(name, [])
    return {name: (rows, members[name]) for name, rows in claims.items()}


def _step_bounds(hole, ff, tubes):
    """以同轴两端和半径复算两段外包范围，平肩取大径在孔肩上的整圆。"""
    step = hole['counterbore']
    for j in (hole['face'], step['face'], step['shoulder']):
        shoulder = j == step['shoulder']
        tube = tubes[step['face'] if shoulder else j]
        box = ff[j]['code'][2]
        for i, a in enumerate(tube['normal']):
            start, stop = tube['start'][i], tube['stop'][i]
            if shoulder:
                start = stop
            half = tube['diameter']*sqrt(max(0., 1.-a*a))/2
            if (abs(box[i] - (min(start, stop)-half)) > EPS or
                    abs(box[i+3] - (max(start, stop)+half)) > EPS):
                return False
    return True


def _step_instances(w, claim, ids, holes, ff, tubes, bores, kinds, structures):
    """逐肩核实原孔及复制孔。任何缺段、换面或不等距均放弃整组继承。"""
    def exact(codes, expected):
        return (isinstance(codes, (list, tuple)) and len(codes) == len(expected)
                and all(type(i) is int and i >= 0 for i in codes) and set(codes) == set(expected))

    count = claim.get('count')
    d, D, depth = (w.get(k) for k in ('ThruHoleDiameter', 'CounterBoreDiameter', 'CounterBoreDepth'))
    if (w.get('type') != 'HoleWzd' or w.get('Type') != 14 or w.get('EndCondition') != 1 or
            kinds.get(w['feature']) != 'HoleWzd' or kinds.get(claim['name']) != 'CirPattern' or
            w.get('ThreadDepth') or w.get('ThreadDiameter') or w.get('TapDrillDiameter') or
            not all(type(v) in (int, float) and 0 < v < float('inf') for v in (d, D, depth))
            or D <= d+EPS or type(count) is not int or count < 3 or len(ids) != 3*(count-1)
            or not exact(claim.get('codes'), ids) or len(w['counterbore_patterns']) != 1):
        return
    seeds = [h for h in holes if h['feature'] == w['feature']]
    if len(seeds) != 1 or seeds[0]['kind'] != 'counterbore' or seeds[0]['issues']:
        return
    seed = seeds[0]
    step = seed['counterbore']
    original = {seed['face'], step['face'], step['shoulder']}
    if (not exact(w.get('codes'), original) or
            original != {j for j, f in ff.items() if f['ft'] == w['feature']} or
            abs(seed['diameter']-d) > EPS or abs(step['diameter']-D) > EPS or
            abs(step['depth']-depth) > EPS):
        return
    shoulders = {i: [] for i in ids if _kind(ff[i]) == PLANE}
    if len(shoulders) != count-1:
        return
    for i in ids:
        if i in shoulders:
            continue
        ends = set(_ends(i, bores, ff)).intersection(shoulders)
        if i not in tubes or len(ends) != 1:
            return
        shoulders[ends.pop()].append(i)
    group = [seed]
    for shoulder, walls in shoulders.items():
        if len(walls) != 2:
            return
        main, large = sorted(walls, key=lambda j: tubes[j]['diameter'])
        row = _counterbore(main, large, w, ff, tubes, bores)
        if (not row or row['issues'] or row['counterbore']['shoulder'] != shoulder or
                any(row[k] != seed[k] for k in ('entry_face', 'exit_face', 'wall')) or
                dist(row['normal'], seed['normal']) > 1.e-6 or _process(row) != _process(seed)):
            return
        row['seed_face'] = seed['face']
        group.append(row)
    if not all(_step_bounds(h, ff, tubes) for h in group):
        return
    n = seed['normal']
    centers = set()
    for j, f in structures:
        if (kinds.get(f['ft']) in ('Fillet', 'Chamfer') or abs(_dot(n, _axis(f))) < .999999 or
                not _tube(f)['full']):
            continue
        p = f['props'][:3]
        center = _shift(p, n, _dot(n, _delta(seed['entry'], p)))
        radii = [dist(center, h['entry']) for h in group]
        if (max(radii)-min(radii) <= EPS and 2*min(radii)*sin(pi/count) > D+EPS
                and _angles(group[:], center, _basis(n))['even']):
            centers.add(tuple(_point(center)))
    if len(centers) == 1:
        return group


def _pattern(center, group, support):
    n = group[0]['normal']
    axes = _basis(n)
    vals = [2*dist(center,h['entry']) for h in group]
    if max(vals)-min(vals)>2*EPS or min(vals)<=max(h['diameter'] for h in group):
        return
    angle = _angles(group,center,axes)
    if len(set(angle['angles']))!=len(group):
        return
    parts = defaultdict(list)
    for h in group:
        parts[_process(h), h.get('counterbore_pattern')].append(h)
    if not any(len(g)>=3 and (g[0]['kind']=='thread' or g[0].get('counterbore_pattern'))
               for g in parts.values()):
        return
    families = [dict(_summarize(items),**_angles(items,center,axes)) for items in parts.values()]
    return dict(center=_point(center),axes=axes,normal=n,count=len(group),families=families,
                diameter=round(median(vals),3),members=[h['face'] for h in group],
                support=support, **angle)


def _patterns(holes, structures):
    groups = defaultdict(list)
    for h in holes:
        if h['entry'] is not None and (h['kind'] in ('thread','plain','clearance')
                                       or h.get('counterbore_pattern')):
            groups[_station(h)].append(h)
    candidates = {}
    for group in groups.values():
        if len(group)<3:
            continue
        seen = set()
        n = group[0]['normal']
        for j,f in structures:
            if abs(_dot(n,_axis(f)))<.999999:
                continue
            p = f['props'][:3]
            c = _shift(p,n,_dot(n,_delta(group[0]['entry'],p)))
            key = tuple(_point(c))
            if key in seen:
                continue
            seen.add(key)
            # 以实测结构轴为中心，同一分布圆可以包含若干独立工艺。
            rings = []
            for h in sorted(group,key=lambda r:dist(c,r['entry'])):
                if not rings or abs(dist(c,h['entry'])-dist(c,rings[-1][0]['entry']))>EPS:
                    rings.append([])
                rings[-1].append(h)
            for same in rings:
                if len(same)>=3:
                    result = _pattern(c,same,j)
                    if result:
                        candidates[frozenset(result['members'])] = result
    maximal = {s:p for s,p in candidates.items() if not any(s<t for t in candidates)}
    return sorted((p for s,p in maximal.items() if not any(t!=s and t&s for t in maximal)),
                  key=lambda p:(p['diameter'],p['center']))


def _mounts(holes):
    """由背面锪台的开口和对侧同一块平面上的螺纹定位，不依赖面色或特征名。"""
    steps = defaultdict(list)
    threaded = defaultdict(list)
    for h in holes:
        if h['counterbore'] and h['bore_through'] and not h['issues']:
            steps[_station(h),_process(h),h['wall']].append(h)
        if h['kind']=='thread' and h['entry_face'] is not None and not h['issues']:
            threaded[h['entry_face']].append(h)
    result = []
    for group in steps.values():
        pads = defaultdict(list)
        for h in group:
            pads[h['exit_face']].append(h)
        if len(pads)<2 or min(map(len,pads.values()))<2:
            continue
        n = group[0]['normal']
        axes = _basis(n)
        locations, signatures = [],set()
        for face,items in sorted(pads.items()):
            others = [h for h in threaded[face] if _dot(h['normal'],n)<-.999999]
            if not others:
                continue
            # 仅孔数相同不足以说明是同一安装结构。保留每个螺纹孔和所有安装孔的相对距离。
            signatures.add(frozenset((_process(t),tuple(sorted(round(dist(h['entry'],t['entry']),3)
                                                               for h in items))) for t in others))
            coords = [[round(_dot(h['entry'],a),3) for a in axes] for h in items]
            center = [round(sum(s)/len(s),3) for s in zip(*coords)]
            rows = defaultdict(list)
            for u,v in coords:
                rows[v].append(u)
            pitch_rows = [dict(at=v, centers=sorted(us),pitch=round(max(us)-min(us),3))
                          for v,us in sorted(rows.items()) if len(us)==2]
            locations.append(dict(face=face, holes=[h['face'] for h in items], rows=pitch_rows,
                                  threads=[h['face'] for h in others],center=center,
                                  spacing=[sorted({round(abs(x-y),3) for x in s for y in s if abs(x-y)>EPS})
                                           for s in zip(*coords)]))
        if len(signatures)!=1 or len(locations)!=len(pads) or len({len(x['holes']) for x in locations})!=1:
            continue
        if len({len(x['threads']) for x in locations})!=1:
            continue
        if len({tuple(map(tuple,x['spacing'])) for x in locations})!=1:
            continue
        through = [i for loc in locations for i in loc['holes']]
        taps = [i for loc in locations for i in loc['threads']]
        result.append(dict(pads=locations,faces=sorted(pads),axes=axes,normal=[-v for v in n],
                           offset=round(_dot(n,group[0]['entry'])-group[0]['wall'],3),
                           entry_faces=sorted({h['entry_face'] for h in group}),
                           through=through,threads=taps,position_candidates=through+taps,
                           position_tolerance=None,datums=None,
                           role='重复安装台，需依据装配确认位置度控制范围'))
    return result


def _clones(holes, tubes, ff, owner, bores, kinds, tips):
    seeds = defaultdict(list)
    for h in holes:
        j = h['face']
        if h['kind']=='thread' and h['bore_through'] is False and not h['issues']:
            seeds[_station(h),h['diameter'],tubes[j]['length']].append(h)
    result = []
    for j,t in tubes.items():
        f = ff[j]
        if j in owner or not t['full'] or kinds.get(f['ft']) not in (None,'CirPattern'):
            continue
        candidates = tips.get(f['ft'],())
        if not any(_tip(ff[z],t['stop'],t['normal'],t['diameter']) for z in candidates):
            continue
        key = _station(dict(entry=t['start'],normal=t['normal'])),t['diameter'],t['length']
        src = seeds.get(key,())
        if len(src)>1:
            entry=_find_plane(ff,t['start'],t['normal'],_ends(j,bores,ff))
            if entry is not None:
                src=[h for h in src if h['entry_face']==entry]
        if not src or len({_process(r) for r in src})!=1:
            continue
        # 同一孔型有多个特征且来源无法唯一核实时，不把复制面归给任意一个。
        if len({id(owner[r['face']]) for r in src})!=1:
            continue
        row = _simple(j,owner[src[0]['face']],ff,tubes,bores,src[0],candidates)
        if not row['issues']:
            result.append(row)
    return result


def _verified_rings(candidates, copies, ff, tubes, kinds, review):
    """阵列的同型复制孔及原孔应同时出现在同一分布圆。几何冲突不输出缩减的数量。"""
    members = defaultdict(set)
    def family(j):
        return ff[j]['ft'],tubes[j]['diameter'],_axial_key(tubes[j])
    for j in tubes:
        if kinds.get(ff[j]['ft'])=='CirPattern':
            members[family(j)].add(j)
    seed = {h['face']:h['seed_face'] for h in copies}
    out = []
    for ring in candidates:
        ids = set(ring['members'])
        missing = set()
        for j in ids.intersection(seed):
            missing.update(members[family(j)]-ids)
            if seed[j] not in ids:
                missing.add(seed[j])
        if missing:
            review.append(dict(faces=sorted(ids|missing),issue='圆周阵列与实测孔数不符，暂不自动合标'))
        else:
            out.append(ring)
    return out


def _pipe(j, w, ff, planes):
    f = ff[j]
    n = [-v for v in _axis(f)]
    h = _hole(j,w,'pipe',2*f['props'][6],f['props'][:3],n)
    plane = _find_plane(ff,h['origin'],n,planes)
    if plane is not None:
        _entry(h,h['origin'],plane)
    else:
        h['issues'].append('锥管螺纹进刀端缺少唯一承接面')
    h['tap_drill_diameter'] = w.get('TapDrillDiameter')
    return h


def _intersections(holes, ff, planes, tips):
    """被交叉钻孔截断时，只恢复可证明的端面和原设深度，不据此推断攻通。"""
    cut = []
    for h in holes:
        if h['kind']!='thread' or h['bore_through'] is not None:
            continue
        n,p,d = h['normal'],h['origin'],h['diameter']
        depth = h['nominal_bore_depth']
        if not depth:
            continue
        plane = _find_plane(ff,p,n,planes)
        bottom = _shift(p,n,-depth)
        points = [i for i in tips.get(h['feature'],()) if _tip(ff[i],bottom,n,d)]
        if plane is not None and len(points)==1:
            _entry(h,p,plane)
            h['design_tip'] = points[0]
            cut.append(h)
    out = []
    for i,a in enumerate(cut):
        for b in cut[i+1:]:
            # 限于直角交叉。利用两正交轴的最近点及有限钻深检查实际相交。
            if abs(_dot(a['normal'],b['normal']))>.000001:
                continue
            u = _dot(_delta(a['origin'],b['origin']),a['normal'])
            v = _dot(_delta(b['origin'],a['origin']),b['normal'])
            du,dv = a['nominal_bore_depth'],b['nominal_bore_depth']
            if u<0 or v<0 or u-du>=b['diameter']/2 or v-dv>=a['diameter']/2:
                continue
            x = _shift(a['origin'],a['normal'],-u)
            y = _shift(b['origin'],b['normal'],-v)
            gap = dist(x,y)
            if gap >= (a['diameter']+b['diameter'])/2:
                continue
            out.append(dict(members=[a['face'],b['face']],axis_distance=round(gap,4),
                            depths=[du,dv],confirmed_thread_contact=None))
    return out



def _oil_levels(port, ff, tubes, owner, tips, by_feature, drills):
    """由保留钻尖找最终基准，不把被后续钻削吃掉的原深度当作现状。"""
    p,n = port['entry'],port['normal']
    d,length = port['tap_drill_diameter'],port['nominal_bore_depth']
    levels = []
    if d and length:
        bottom = _shift(p,n,-length)
        confirmed = [i for i in owner[port['face']]['codes'] if i in ff and _tip(ff[i],bottom,n,d)]
        if confirmed:
            levels.append(dict(diameter=d, depth_from_port=length, tips=confirmed, source='pipe'))
    for drill in drills:
        if drill['depth_from_port'] is not None:
            levels.append(dict(diameter=drill['diameter'],depth_from_port=drill['depth_from_port'],
                               face=drill['face'],source='wizard'))
    land = ff[port['entry_face']]
    # 旋转切除的锥顶半径为零。将锥顶位置换算到圆柱和钻尖的交界。
    for j in by_feature.get(land['ft'],()):
        g = tubes[j]
        r = g['diameter']/2
        if j in owner or r*2 >= port['diameter'] or not _coaxial(ff[j],p,n):
            continue
        by_depth = defaultdict(list)
        for i in tips.get(land['ft'],()):
            f = ff[i]
            cone = f['props']
            if (cone[6]>EPS or not 0<cone[7]<pi*500 or not f.get('rev') or
                _dot(_axis(f),n)>-.999999 or not _coaxial(f,p,n)):
                continue
            dep = _dot(_delta(p,cone[:3]),n)-r/tan(cone[7]/1000.)
            if dep>(length or 0.)+EPS and dist(_shift(p,n,-dep),g['stop'])<=EPS:
                by_depth[round(dep,3)].append(i)
        if len(by_depth)==1:
            depth, cones = next(iter(by_depth.items()))
            levels.append(dict(diameter=g['diameter'],depth_from_port=depth,tips=cones,
                               face=j,source='revolve'))
    levels.sort(key=lambda x:x['depth_from_port'])
    same = [v['depth_from_port'] for v in levels if d and abs(v['diameter']-d)<EPS]
    if same and length and max(same)>=length-EPS:
        port['bore_depth'] = max(same)
        if port['bore_depth']>length+EPS:
            port['issues'].append('同径钻削已超过攻丝向导设定深度，列出实体钻尖实测值')
    return levels


def _cross_channels(holes, passages, ff, bores):
    """实测圆柱邻接优先。另一端为横向油道时保留正交油道关系，勿按攻通处理。"""
    links = []
    ports = [h for h in holes if h['kind']=='pipe' and h['entry'] is not None]
    info = {p['face']:p for p in passages}
    for h in holes:
        if h['kind']!='plain' or h['entry_face'] is None or h['bore_through'] is not None:
            continue
        ends = _ends(h['face'],bores,ff)
        if h['entry_face'] not in ends:
            continue
        far = next((i for i in ends if i!=h['entry_face']),None)
        if far is None or _kind(ff[far])!=CYL or not ff[far].get('rev'):
            continue
        p,n = h['entry'],h['normal']
        axis = _axis(ff[far])
        if abs(_dot(axis,n))>.000001:
            continue
        depth = _dot(_delta(p,ff[far]['props'][:3]),n)
        if depth<=0:
            continue
        at = _shift(p,n,-depth)
        off = _delta(at,ff[far]['props'][:3])
        gap = hypot(*_shift(off,axis,-_dot(off,axis)))
        if gap>=(h['diameter']/2+ff[far]['props'][6]):
            continue
        candidates = [v for v in ports if _coaxial(ff[far],v['entry'],v['normal'])
                      and _dot(v['normal'],_delta(v['entry'],at))>0]
        link = dict(face=h['face'],channel=far,diameter=2*ff[far]['props'][6],
                    axis_depth=round(depth,3),axis_offset=round(gap,3),port=None)
        if len(candidates)==1:
            link['port'] = candidates[0]['face']
            info[link['port']].setdefault('branches',[]).append(h['face'])
        h['channel'] = link
        h['issues'] = ['钻入横向油道，中心距不能代替实际钻深']
        links.append(link)
    return links


def _passages(holes, ff, tubes, owner, tips, by_feature):
    """汇集锥管螺纹口、沉台及同轴钻削记录。不同起算面不能直接比较标称深度。"""
    passages = []
    drills = [h for h in holes if h['kind'] in ('plain','clearance') and
              h['bore_through'] is None]
    for port in holes:
        if port['kind']!='pipe' or port['entry'] is None:
            continue
        p,n = port['entry'],port['normal']
        land = ff[port['entry_face']]
        lips, partial = [],[]
        for j in by_feature.get(land['ft'],()):
            g = tubes[j]
            if g['diameter']<=port['diameter']+EPS or not _coaxial(ff[j],p,n):
                continue
            area = pi*(g['diameter']**2-port['diameter']**2)/4
            if abs(land['code'][1]-area)>.02:
                continue
            first,last = sorted((g['start'],g['stop']),key=lambda pt:_dot(n,pt))
            if g['full'] and dist(first,p)<EPS:
                lips.append(dict(face=j,diameter=g['diameter'],depth=g['length'],entry=last))
            elif not g['full']:
                # 斜面或曲面切去部分孔口时，圆环面积能确认直径，不能得出统一深度。
                partial.append(dict(face=j,diameter=g['diameter'],depth=None,entry=None))
        if len(lips)==1:
            port['recess'] = lips[0]
        elif not lips and len(partial)==1:
            port['partial_recess'] = partial[0]
        linked = []
        for h in drills:
            if _dot(h['normal'],n)<.999999 or not _coaxial(ff[h['face']],p,n):
                continue
            shift = _dot(_delta(h['origin'],p),n)
            nominal = h['nominal_bore_depth']
            if not nominal or nominal<=shift+EPS:
                continue
            bottom = _shift(h['origin'],n,-nominal)
            feature = owner[h['face']]
            drilled = any(j in feature['codes'] and _tip(ff[j],bottom,n,h['diameter'])
                          for j in tips.get(h['feature'],()))
            linked.append(dict(face=h['face'],diameter=h['diameter'],origin=h['origin'],
                               nominal_depth=nominal, offset=round(shift,3),
                               depth_from_port=round(nominal-shift,3) if drilled else None))
            h['coaxial_port'] = port['face']
        levels = _oil_levels(port,ff,tubes,owner,tips,by_feature,linked)
        port['levels'] = [{k:stage[k] for k in ('diameter','depth_from_port')} for stage in levels]
        if port['bore_depth'] is None:
            port['issues'].append('未检出同径实体钻尖，不能直接采用螺纹向导的底孔深度')
        for drill in linked:
            if drill['depth_from_port'] is not None:
                continue
            if any(abs(drill['diameter']-v['diameter'])<EPS and
                   drill['nominal_depth']-drill['offset']<=v['depth_from_port']+EPS for v in levels):
                drill['superseded'] = True
                port['issues'].append('原有同径孔已被后续钻削覆盖，按保留的钻尖核实')
            else:
                port['unconfirmed_deep_drill'] = True
                port['issues'].append('同轴长钻缺少保留钻尖，实际最深段未能核实')
        if 'partial_recess' in port:
            port['issues'].append('沉台与外形相交，不能按整周量取沉深')
        passages.append(dict(face=port['face'],entry=p,entry_face=port['entry_face'],
                             spec=port['spec'],recess=port.get('recess'),drills=linked,levels=levels,
                             partial_recess=port.get('partial_recess'),bore_depth=port['bore_depth']))
    return passages



def _stepped_axis(h, outer, ff, tubes, bores):
    """沉孔后又被其他特征扩孔。仅恢复有实测孔肩、同轴圆柱及倒角支持的截面。"""
    j,n,p = h['face'], h['normal'], h['origin']
    k = max(range(3),key=lambda i:abs(n[i]))
    if abs(n[k])<.999999:
        return
    def along(pt):
        return round(_dot(n,_delta(p,pt)),3)
    coax = [z for z in tubes if _coaxial(ff[z],p,n)]
    stairs = [z for z in outer if z in coax and tubes[z]['full']]
    if len(stairs)!=1:
        return
    step = stairs[0]
    shape = tubes[step]
    ends = _ends(step,bores,ff)
    shoulder = _find_plane(ff,shape['stop'],n,ends)
    if shoulder is None:
        return
    area = ff[shoulder]['code'][1]
    inside = [z for z in coax if z!=step and tubes[z]['full'] and
              min(dist(tubes[z][s],shape['stop']) for s in ('start','stop'))<EPS and
              abs(area-pi*(shape['diameter']**2-tubes[z]['diameter']**2)/4)<.02]
    if len(inside)!=1 or inside[0]==j:
        return
    sequence = [step,inside[0],j]
    segments = []
    for z in sequence:
        g = tubes[z]
        lo,hi = sorted((along(g['start']),along(g['stop'])))
        if lo<0 or hi<=lo or (segments and lo<segments[-1]['end']-EPS):
            return
        segments.append(dict(face=z,diameter=g['diameter'],start=lo,end=hi,full=g['full']))
    chamfers = []
    for z,f in ff.items():
        if _kind(f)!=CONE or not f.get('rev') or not _coaxial(f,p,n):
            continue
        vals,box = f['props'],f['code'][2]
        angle = vals[7]/1000.
        if not 0<angle<pi/2:
            continue
        length = round(box[k+3]-box[k],3)
        large = 2*vals[6]
        small = large-2*length*tan(angle)
        at = along(vals[:3])
        depth = round(at-length*_dot(n,_axis(f)),3)
        if at<0 or small<=EPS or not any(abs(small-g['diameter'])<EPS for g in segments):
            continue
        if not any(abs(depth-end)<EPS or (not s['full'] and min(at,depth)<=end<=max(at,depth))
                   for s in segments if abs(small-s['diameter'])<EPS for end in (s['start'],s['end'])):
            continue
        chamfers.append(dict(face=z,axial=length,angle=round(degrees(angle),3),
                             start=min(at,depth),end=max(at,depth)))
    chamfers.sort(key=lambda x:x['start'])
    if not any(z['face'] in ends and z['start']==0 for z in chamfers):
        return
    for section in segments:
        if not section['full']:
            # 非整周圆柱的包围盒越过倒角时，边界不可用于尺寸或通孔判定。
            section['start'] = section['end'] = None
    return dict(face=j,origin=p,normal=n,shoulder=shoulder,shoulder_depth=along(shape['stop']),
                segments=segments,chamfers=chamfers,through=None)


def _groups(holes, patterns, owner):
    families = [f for p in patterns for f in p['families']]
    used = {j for p in patterns for j in p['members']}
    by_spec = defaultdict(list)
    for h in holes:
        if h['face'] in used:
            continue
        if h.get('coaxial_port') is not None:
            continue
        key = id(owner[h.get('seed_face',h['face'])])
        if h['kind']=='pipe' and h.get('levels') and not h.get('unconfirmed_deep_drill'):
            recess = h.get('recess') or h.get('partial_recess') or {}
            stages = tuple((q['diameter'],q['depth_from_port']) for q in h['levels'])
            by_spec['pipe',_station(h),_process(h),stages,
                    recess.get('diameter'),recess.get('depth'),key].append(h)
        elif h.get('channel'):
            by_spec['branch',_station(h),_process(h),h['nominal_bore_depth'],
                    h['channel']['diameter'],key].append(h)
        elif h['kind']=='thread' and h['bore_through'] is True and h['issues']:
            by_spec['offset',_station(h),_process(h),h['entry_offset'],key].append(h)
        elif h['entry'] is None or h['issues']:
            by_spec['single',h['face']].append(h)
        else:
            by_spec[_station(h),_process(h),key].append(h)
    families.extend(_summarize(g) for g in by_spec.values())
    return families


def analyze_model(faces, wizards, bores, *, features=()):
    """从当次快照解析。保留同名向导，用实际所属面交集核实特征归属。"""
    ff = ({int(j):f for j,f in faces.items()} if isinstance(faces,dict)
          else {f['j']:f for f in faces})
    if len(ff)!=len(faces):
        raise ValueError('实体面标识重复')
    kinds = dict(features)
    wi = list(wizards.values()) if isinstance(wizards,dict) else list(wizards)
    tubes, planes, tips = {},[],defaultdict(list)
    for i,f in ff.items():
        if _kind(f)==CYL and f.get('rev') and f['props'][6]>0:
            tubes[i] = _tube(f)
        elif _kind(f)==PLANE:
            planes.append(i)
        elif _kind(f)==CONE:
            tips[f['ft']].append(i)
    owner,holes,review,profiles = {},[],[],[]
    for w in wi:
        for i in w.get('codes',()):
            if i in ff and ff[i]['ft']==w['feature']:
                if i in owner and owner[i]!=w:
                    raise ValueError('一个面同时从属于参数不同的向导')
                owner[i] = w
    for w in wi:
        ids = [i for i in w.get('codes',()) if owner.get(i) is w]
        if w.get('Type')==37:
            cones = [i for i in ids if _kind(ff[i])==CONE and
                     w.get('ThreadDiameter') and abs(2*ff[i]['props'][6]-w['ThreadDiameter'])<EPS]
            holes.extend(_pipe(j,w,ff,planes) for j in cones)
            if not cones:
                review.append(dict(feature=w['feature'],issue='未找到锥管螺纹的真实入口'))
            continue
        d = (w.get('TapDrillDiameter') or w.get('HoleDiameter') or w.get('Diameter')
             or w.get('ThruHoleDiameter'))
        if not d and w.get('ThreadDiameter') and w.get('ThreadEndCondition')==2:
            diameters={tubes[i]['diameter'] for i in ids if i in tubes and
                       tubes[i]['full'] and tubes[i]['diameter']<w['ThreadDiameter']}
            if len(diameters)==1:
                d=next(iter(diameters))
        if not d:
            review.append(dict(feature=w['feature'],issue='缺少实际孔径参数'))
            continue
        mains = [i for i in ids if i in tubes and abs(tubes[i]['diameter']-d)<EPS]
        outer = [i for i in ids if i in tubes and tubes[i]['diameter']>d+EPS]
        segments = defaultdict(list)
        for i in mains:
            segments[tuple(ff[i]['props'][:6])].append(i)
        if not segments:
            review.append(dict(feature=w['feature'],faces=ids,issue='无可核实直筒，可能已由后续加工取代'))
        for pieces in segments.values():
            j = max(pieces,key=lambda z:ff[z]['code'][1])
            matches = [_counterbore(j,i,w,ff,tubes,bores) for i in outer
                       if _coaxial(ff[i],ff[j]['props'][:3],tubes[j]['normal'])]
            matches = [m for m in matches if m]
            if len(matches)==1:
                h = matches[0]
            else:
                h = _simple(j,w,ff,tubes,bores)
                if h['kind']=='plain':
                    _chamfer_ends(h,ff,tubes,planes,bores)
                if outer or w.get('Type') in (10,12):
                    h.update(bore_through=None, bore_depth=None, wall=None, exit_face=None)
                    prof = _stepped_axis(h,outer,ff,tubes,bores)
                    if prof is None:
                        h['issues'].append('复合孔缺少唯一连续的沉台和孔肩')
                    else:
                        profiles.append(prof)
                        h['profile'] = prof
                        h['issues'].append('多级同轴复合孔，按各段实际变径点核对，不采用单一总深')
            if len(pieces)>1:
                h['segments'] = pieces
                h['issues'].append('同轴多段圆柱，不能按单段长度推断总深')
            holes.append(h)
    by_feature = defaultdict(list)
    for j in tubes:
        by_feature[ff[j]['ft']].append(j)
    crossings = _intersections(holes,ff,planes,tips)
    passages = _passages(holes,ff,tubes,owner,tips,by_feature)
    branches = _cross_channels(holes,passages,ff,bores)
    copies = _clones(holes,tubes,ff,owner,bores,kinds,tips)
    structures = [(j,f) for j,f in ff.items() if _kind(f)==CYL and j not in owner
                  and kinds.get(f['ft'])!='CirPattern']
    stepped = _stepped_patterns(ff, kinds, wi)
    copies = [h for h in copies if ff[h['face']]['ft'] not in stepped]
    checked = {}
    for name, (claims, ids) in stepped.items():
        group = (_step_instances(*claims[0], ids, holes, ff, tubes, bores, kinds, structures)
                 if len(claims) == 1 else None)
        if group:
            for h in group:
                h['counterbore_pattern'] = name
            copies.extend(group[1:])
            checked[name] = {h['face'] for h in group}
    patterns = _verified_rings(_patterns(holes+copies,structures),copies,ff,tubes,kinds,review)
    for name, (_, ids) in stepped.items():
        if not any(name in checked and checked[name].issubset(p['members']) for p in patterns):
            review.append(dict(pattern=name, faces=sorted(ids), issue='沉孔阵列的种子、孔肩或分度未能整组核实'))
    registered = {i for p in patterns for i in p['members']}
    holes.extend(h for h in copies if h['face'] in registered)
    for h in holes:
        if h['issues']:
            review.append(dict(feature=h['feature'],face=h['face'],issue='，'.join(h['issues'])))
    return dict(holes=holes,patterns=patterns,families=_groups(holes,patterns,owner),
                mounts=_mounts(holes),passages=passages,branches=branches,profiles=profiles,
                intersections=crossings,review=review)


def analyze(record):
    """接受 scan_model 的返回对象或同格式 JSON 字典。"""
    raw = record if isinstance(record,dict) else vars(record)
    return analyze_model(raw['faces'],raw['wizards'],raw['bores'],features=raw.get('features',()))
