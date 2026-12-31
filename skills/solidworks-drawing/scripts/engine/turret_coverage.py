"""仅用活动配置的三维面、孔向导及原生阵列登记孔口和分布圆。坐标单位 mm。"""
from collections import defaultdict
from hashlib import sha256
from math import atan2, degrees, dist, hypot, pi, sqrt
from pathlib import Path
from statistics import median
import json


TOL = .003   # 模型扫描坐标保留 0.0001 mm，比较的是同一理论几何。


def dot(a, b):
    return sum(i*j for i, j in zip(a, b))


def plus(p, a, k):
    return tuple(v+x*k for v, x in zip(p, a))


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def unit(x):
    d = hypot(*x)
    if not d:
        raise ValueError('轴向量为空')
    return tuple(v/d for v in x)


def vec(x, precision=6):
    return [round(v, precision) or 0. for v in x]


def basis(a):
    # 正 Z 面以 X 为零角，正 X 面以 Y 为零角，另一轴按右手系确定。
    u = unit(cross((0., 0., 1.), a)) if abs(a[2]) < .99 else unit(cross((0., 1., 0.), a))
    if a[2] < -.99:
        u = tuple(-x for x in u)
    return u, cross(a, u)


def axis(f):
    a = unit(f['props'][3:6])
    return tuple(-x for x in a) if f['code'][0] == 4003 else a


def foot(p, a):
    return plus(p, a, -dot(p, a))


def limits(f, a):
    # 圆柱包围盒在轴不平行于坐标轴时还含有半径分量。
    box, p = f['code'][2], f['props']
    i = max(range(3), key=lambda j: abs(a[j]))
    radial = p[6] * sqrt(max(0., 1. - a[i]**2))
    s = dot(a, p)
    lo, hi = sorted(s + (b-p[i])/a[i] for b in (box[i]+radial, box[i+3]-radial))
    return lo, hi


def planes(f, a, model):
    for pair in model.bores.get(f['j'], ()):
        for i in pair:
            other = model.faces.get(i)
            if other is None or other['code'][0] != 4001:
                continue
            if dot(a, other['props']) < .999999:
                continue
            box = other['code'][2]
            center = [(box[j]+box[j+3])*.5 for j in range(3)]
            yield dot(center, a), i


class _Model:
    def __init__(self, scan):
        raw = scan if isinstance(scan, dict) else vars(scan)
        self.faces = {int(f['j']): f for f in raw['faces']}
        self.bores = {int(i): pairs for i, pairs in raw.get('bores', {}).items()}
        self.features = dict(raw['features'])
        self.wizards = raw['wizards']
        self.config = raw.get('config', '')
        self.unresolved, self.empty, self.holes = [], [], []
        self.wizard_faces = set()

    def add(self, windex, members, source='wizard', seed=None):
        w = self.wizards[windex]
        cylinders = [f for f in members if f['code'][0] == 4002]
        cones = [f for f in members if f['code'][0] == 4003]
        # 拆出的弧面可能只有原圆柱很短的一段，先认最大直径，再选覆盖面积最大的片段。
        main = max(members, key=lambda f: (f['props'][6], f['code'][1]))
        a = axis(main)
        origin = main['props'][:3]
        entrance = dot(a, origin)
        plane, reason = None, 'cone'
        if main in cylinders:
            lo, hi = limits(main, a)
            candidates = [(s, i) for s, i in planes(main, a, self) if lo-TOL <= s <= hi+TOL]
            if candidates:
                entrance, plane = max(candidates)
                reason = 'adjacent_plane'
            elif (abs(a[0]) > .999999 or abs(a[1]) > .999999 or abs(a[2]) > .999999 or
                  abs(main['code'][1] - 2*pi*main['props'][6]*(hi-lo)) < .05):
                entrance, reason = hi, 'cylinder_end'
            else:
                reason = 'axis_reference'
        center = plus(origin, a, entrance-dot(origin, a))
        fid = main['j']
        row = dict(id='h'+str(fid), wizard=windex, feature=w['feature'], source=source,
                   seed=seed, face=fid, codes=sorted(f['j'] for f in members),
                   cylinder_codes=sorted(f['j'] for f in cylinders), cone_codes=sorted(f['j'] for f in cones),
                   axis=vec(a, 10), center=vec(center), entry=reason, plane=plane,
                   diameter=round(main['props'][6]*2, 5),
                   origin=vec(origin), wizard_type=w.get('Type'), end_condition=w.get('EndCondition'),
                   thread_end_condition=w.get('ThreadEndCondition'), thread_class=w.get('ThreadClass') or '',
                   bore=w.get('TapDrillDiameter') or w.get('HoleDiameter') or w.get('Diameter')
                        or w.get('ThruHoleDiameter') or (round(main['props'][6]*2,5)
                            if w.get('ThreadEndCondition')==2 and main in cylinders else None),
                   thread=w.get('ThreadDiameter') or None, spec=w.get('FastenerSize') or '',
                   thread_depth=w.get('ThreadDepth') or None,
                   drill_depth=w.get('TapDrillDepth') or w.get('HoleDepth') or None)
        self.holes.append(row)
        return row

    def collect(self):
        seen = set()
        for wi, w in enumerate(self.wizards):
            faces = [self.faces[i] for i in dict.fromkeys(w['codes']) if i in self.faces
                     and self.faces[i]['ft'] == w['feature']]
            self.wizard_faces.update(f['j'] for f in faces)
            if not w['codes']:
                self.empty.append(dict(wizard=wi, feature=w['feature'], reason='no_active_faces'))
                continue
            parts = []
            for f in faces:
                if not f['rev'] or f['code'][0] not in (4002, 4003):
                    continue
                if f['code'][0] == 4003:
                    # Rc 的入口是锥螺纹面。钻尖圆锥的基圆直径等于底孔，不能另算作孔口。
                    drill = w.get('TapDrillDiameter') or w.get('HoleDiameter') or 0.
                    if not drill or f['props'][6]*2 <= drill+TOL:
                        continue
                a = axis(f)
                point = foot(f['props'][:3], a)
                match = next((g for g in parts if dist(g[0], a) < 1.e-6 and dist(g[1], point) <= TOL), None)
                if match is None:
                    match = (a, point, [])
                    parts.append(match)
                match[2].append(f)
            if not parts:
                self.unresolved.append(dict(wizard=wi, feature=w['feature'], reason='no_confirmed_mouth'))
            for _, _, members in parts:
                codes = {f['j'] for f in members}
                if seen.intersection(codes):
                    raise ValueError('一个模型面被多个向导重复引用')
                seen.update(codes)
                self.add(wi, members)

        copies = defaultdict(list)
        for f in self.faces.values():
            if (f['j'] not in self.wizard_faces and f['code'][0] == 4002 and f['rev']
                    and self.features.get(f['ft']) == 'CirPattern'):
                copies[f['ft']].append(f)
        seeds = list(self.holes)
        for name, rows in copies.items():
            # 只在轴向、入口面、底径、轴长和实际面积同时吻合时继承种子的向导参数。
            for f in rows:
                a = axis(f)
                lo, hi = limits(f, a)
                candidates = []
                for h in seeds:
                    q = self.faces[h['face']]
                    if q['code'][0] != 4002 or dist(h['axis'], a) > 1.e-6:
                        continue
                    if abs(q['props'][6]-f['props'][6]) > TOL or abs(q['code'][1]-f['code'][1]) > .01:
                        continue
                    if max(abs(x-y) for x, y in zip((lo, hi), limits(q, a))) <= TOL:
                        candidates.append(h)
                if len(candidates)>1:
                    same_face={j for u,j in planes(f,a,self) if abs(u-hi)<TOL}
                    if len(same_face)==1:
                        candidates=[z for z in candidates if z.get('plane') in same_face]
                if len(candidates) != 1:
                    self.unresolved.append(dict(pattern=name, face=f['j'], reason='ambiguous_pattern_seed',
                                                candidates=[c['id'] for c in candidates]))
                    continue
                seed = candidates[0]
                clone = self.add(seed['wizard'], [f], 'circular_pattern', seed['id'])
                clone['pattern'] = name


def _stacks(model):
    """同向、同轴、钻削区间重合的原始钻孔与锥螺纹共用入口。保留原始起算面。"""
    stacks = []
    for tap in model.holes:
        if not (tap['thread'] and tap['entry'] == 'cone' and tap['drill_depth'] and tap['bore']):
            continue
        a = tap['axis']
        start = dot(tap['center'], a)
        stages = []
        for h in model.holes:
            if h is not tap:
                if (h['thread'] or not h['drill_depth'] or not h['bore'] or
                        h['bore'] > tap['bore']+TOL or dist(a, h['axis']) > 1.e-6 or
                        dist(foot(h['origin'], a), foot(tap['origin'], a)) > TOL):
                    continue
                end = dot(h['origin'], a)
                if max(start-tap['drill_depth'], end-h['drill_depth']) >= min(start, end)-TOL:
                    continue
            # 投影到螺纹入口，仅描述向导的理论钻削终点，不当作检验深度。
            offset = round(start-dot(h['origin'], a), 4)
            role = ('thread' if h is tap else
                    'counterbore' if h['diameter'] > h['bore']+TOL else 'pilot')
            stages.append(dict(id=h['id'], role=role, origin=h['origin'], offset=offset,
                               diameter=h['diameter'], bore=h['bore'], drill_depth=h['drill_depth'],
                               thread_depth=h['thread_depth'], end_condition=h['end_condition'],
                               theoretical_end_from_thread=round(offset+h['drill_depth'], 4)
                               if h['end_condition'] == 0 else None))
        if len(stages) < 2:
            continue
        stages.sort(key=lambda s:(s['role'] != 'thread', -s['diameter']))
        members = [s['id'] for s in stages]
        rows = [h for h in model.holes if h['id'] in members]
        if any('stack' in h for h in rows):
            model.unresolved.append(dict(reason='ambiguous_stacked_drilling', members=members))
            continue
        stack_id = 's'+str(len(stacks)+1)
        for h in rows:
            h['stack'] = stack_id
        stacks.append(dict(id=stack_id, axis=a, center=tap['center'], representative=tap['id'],
                           members=members, stages=stages, codes=sorted({i for h in rows for i in h['codes']}),
                           evidence='coaxial_same_direction_overlapping_drills'))
    return stacks


def _angles(group, center, u, v):
    def angle(h):
        offset = plus(h['center'], center, -1.)
        return round(degrees(atan2(dot(offset, v), dot(offset, u))) % 360, 5) % 360
    ordered = sorted(group, key=angle)
    angles = list(map(angle, ordered))
    gaps = [round(y-x, 5) for x, y in zip(angles, angles[1:]+[angles[0]+360])]
    result = dict(members=[h['id'] for h in ordered], count=len(ordered), angles=angles,
                  gaps=gaps, even=len(group) > 1 and max(gaps)-min(gaps) < .005)
    # 多个间隔属于同一个节距时只报告实孔和空位，绝不由理论槽数增加加工孔。
    if len(group) >= 4 and not result['even']:
        for slots in range(len(group)+1, 2*len(group)+1):
            step = 360 / slots
            increments = [round(gap/step) for gap in gaps]
            if (min(increments) == 1 and increments.count(1) >= 2 and sum(increments) == slots
                    and all(abs(n*step-g) < .005 for n, g in zip(increments, gaps))):
                result['grid_pitch'] = round(step, 5)
                result['unoccupied_angles'] = sorted(round((a+i*step) % 360, 5)
                    for a, n in zip(angles, increments) for i in range(1, n))
                break
    return result


def _fit(points):
    # 必须对一个完整向导族拟合，禁止从任意三孔组合制造分布圆。
    a = points[0]
    b = max(points, key=lambda p: dist(p, a))
    x, y = b[0]-a[0], b[1]-a[1]
    c = max(points, key=lambda p: abs(x*(p[1]-a[1])-y*(p[0]-a[0])))
    s, t = c[0]-a[0], c[1]-a[1]
    det = 2*(x*t-y*s)
    if abs(det) < .01*(x*x+y*y) or abs(det) < 1.e-9:
        return None
    return (a[0] + ((x*x+y*y)*t-(s*s+t*t)*y)/det,
            a[1] + ((s*s+t*t)*x-(x*x+y*y)*s)/det)


def _rings(model):
    stations = []
    for hole in model.holes:
        a, center = hole['axis'], hole['center']
        z = dot(a, center)
        match = next((p for p in stations if dist(p[0],a)<1.e-6 and abs(p[1]-z)<=TOL), None)
        if match is None:
            match = (a, z, [])
            stations.append(match)
        match[2].append(hole)
    candidates = []
    for a, z, holes in stations:
        if len(holes) < 2:
            continue
        u, v = basis(a)
        anchors, families = [], defaultdict(list)
        for h in holes:
            families[h['wizard']].append(h)
        for f in model.faces.values():
            if (f['code'][0] != 4002 or f['j'] in model.wizard_faces or
                    model.features.get(f['ft']) in ('CirPattern', 'Fillet', 'Chamfer') or
                    abs(dot(axis(f), a)) < .9999999):
                continue
            center = plus(f['props'][:3], a, z-dot(f['props'], a))
            anchor = next((p for p in anchors if dist(p[0],center)<=TOL), None)
            if anchor is None:
                anchor = (center, [])
                anchors.append(anchor)
            anchor[1].append(f)
        for members in families.values():
            native = any(h.get('pattern') for h in members)
            if len(members) < (3 if native else 5):
                continue
            xy = _fit([(dot(u,h['center']), dot(v,h['center'])) for h in members])
            if xy is None:
                continue
            ctr = plus(plus(plus((0,0,0), a, z), u, xy[0]), v, xy[1])
            if not any(dist(ctr, anchor[0])<=TOL for anchor in anchors):
                anchors.append((ctr, []))
        for ctr, support in anchors:
            bands = []
            for h in sorted(holes, key=lambda h: dist(h['center'], ctr)):
                radius = dist(h['center'], ctr)
                if not bands or radius-bands[-1][0] > TOL:
                    bands.append((radius, []))
                bands[-1][1].append(h)
            for _, members in bands:
                if len(members) < 2:
                    continue
                radii = [dist(h['center'], ctr) for h in members]
                dia = 2 * median(radii)
                if dia <= max(h['diameter'] for h in members):
                    continue
                by_wizard = defaultdict(list)
                for h in members:
                    by_wizard[h['wizard']].append(h)
                full = [g for k,g in by_wizard.items() if len(g)==len(families[k])]
                native = [g for g in full if any(h.get('pattern') for h in g) and
                          all(not h['seed'] or h['seed'] in {q['id'] for q in g} for h in g)]
                near = [f for f in support if dia*.20 <= f['props'][6]*2 <= dia*2.5 and
                        limits(f,a)[0]-2 <= z <= limits(f,a)[1]+2]
                angle_data = _angles(members, ctr, u, v)
                if min(angle_data['gaps']) < .005:
                    continue
                evidence = None
                if native and max(map(len,native)) >= 3:
                    evidence = 'native_circular_pattern'
                elif (near and len(members)>=5 and len(full)==len(members)
                      and (angle_data['even'] or len(angle_data.get('unoccupied_angles',()))==1)
                      and len({h['plane'] for h in members})==1 and members[0]['plane'] is not None
                      and len({round(h['diameter'],4) for h in members})==1
                      and all(h['end_condition']==1 and model.features.get(h['feature'])=='SketchHole'
                              and not h.get('thread') for h in members)):
                    # 多个独立简单通孔。同平面同径且有真实相邻轴。仅接受完整等分或唯一缺位。
                    # 四角等距安装孔也能恰好共圆，不用此分支推断四角阵列。
                    evidence = ('simple_holes_adjacent_axis_and_equal_pitch' if angle_data['even']
                                else 'simple_holes_adjacent_axis_one_gap')
                elif near and any(len(g)>=3 for g in full):
                    evidence = 'complete_wizard_and_adjacent_axis'
                elif (near and len(full)>=2 and min(map(len,full))>=2
                      and sum(map(len,full))==len(members)
                      and len({h['plane'] for h in members if h.get('plane') is not None})==1
                      and sum(h.get('plane') is not None for h in members)>=2
                      and all(h.get('origin') and dist(h['origin'],h['center'])<=TOL for h in members)
                      and max(h['diameter'] for h in members)-min(h['diameter'] for h in members)<=TOL
                      and all(abs(2*ang-round(2*ang))<.003 for ang in angle_data['angles'])):
                    # 同一止口周围的通钻与浅钻可分属多个向导，各自不足三个成员。
                    # 要求每个特征完整、同径、等深度起算且有相邻实体轴与角向证据。
                    evidence = 'complete_coaxial_drilling_families'
                elif (near and len(members)==2 and sum(map(len,full))==2 and
                      abs(members[0]['diameter'] - members[1]['diameter']) <= TOL and
                      members[0]['plane'] is not None and members[0]['plane']==members[1]['plane']):
                    # Equal radii to a boss or an outer rim also occur in straight
                    # rows. Two points need an actual internal cylindrical land.
                    plane = members[0]['plane']
                    verified = []
                    for f in near:
                        if not f.get('rev') or 2*f['props'][6]+max(h['diameter']for h in members)>=dia-TOL:
                            continue
                        ends = list(planes(f,a,model))
                        if any(i==plane and abs(height-z)<=TOL for height,i in ends):
                            verified.append(f)
                        elif f['j'] not in model.bores:
                            # Older scans omit edges on non-wizard cylinders.
                            lo,hi = limits(f,a)
                            if (abs(hi-z)<=TOL and hi-lo>TOL and
                                    abs(f['code'][1]-2*pi*f['props'][6]*(hi-lo))<=.05):
                                verified.append(f)
                    if not verified:
                        continue
                    near = verified
                    evidence = 'two_holes_common_plane_and_adjacent_axis'
                elif (len(members)>=5 and any(len(g)==len(members) for g in full) and
                      (angle_data['even'] or 'grid_pitch' in angle_data)):
                    evidence = 'full_feature_angular_grid'
                if not evidence:
                    continue
                if len(members)==4 and not native and all(abs(g-angle_data['gaps'][i%2])<.005
                                                         for i,g in enumerate(angle_data['gaps'])):
                    # 四角矩形不可仅靠共圆作为证据。需要同平面的轴对称安装轮廓。
                    if not any(abs(f['props'][6]*2-dia) < dia*.5 for f in near):
                        continue
                row = dict(center=vec(ctr), axis=a, basis=[vec(u,10),vec(v,10)],
                           diameter=round(dia,3), measured_diameter=round(dia,6),
                           max_radial_error=round(max(abs(x-dia/2)for x in radii),6),
                           support=sorted(f['j'] for f in near), evidence=evidence, **angle_data)
                candidates.append((len(native), len(members), len(near), row, by_wizard))
    used, rings = set(), []
    alternatives = defaultdict(list)
    for _,count,_,row,_ in candidates:
        if count==2:
            for member in row['members']:
                alternatives[member].append(row)
    ambiguous = set()
    for _, _, _, ring, subgroups in sorted(candidates, key=lambda c:c[:3], reverse=True):
        if len(ring['members'])==2 and not used.intersection(ring['members']):
            choices = [m for m in ring['members'] if sum(not used.intersection(q['members'])
                       for q in alternatives[m])>1]
            if choices:
                for m in set(choices)-ambiguous:
                    model.unresolved.append(dict(member=m, reason='ambiguous_pair_axis',
                        axes=[r['center'] for r in alternatives[m] if not used.intersection(r['members'])]))
                    ambiguous.add(m)
                continue
        if used.intersection(ring['members']):
            continue
        used.update(ring['members'])
        ring['id'] = 'r'+str(len(rings)+1)
        ring['groups'] = []
        for wi, group in subgroups.items():
            for h in group:
                h['ring'] = ring['id']
            ring['groups'].append(dict(wizard=wi, feature=group[0]['feature'],
                                       **_angles(group, ring['center'], *ring['basis'])))
        rings.append(ring)
    return rings


def analyze(scan):
    """模型入口记录，向外轴为正。每个同轴复合向导分层保留，不在这里改写工艺。"""
    model = _Model(scan)
    model.collect()
    stacks = _stacks(model)
    rings = _rings(model)
    grouped = defaultdict(list)
    for h in model.holes:
        grouped[h['wizard'],tuple(h['axis']),h.get('ring')].append(h)
    groups = []
    for (wi, a, ring), members in grouped.items():
        group = dict(id='g'+str(len(groups)+1), wizard=wi, feature=members[0]['feature'],
                     axis=list(a), ring=ring, count=len(members), members=[h['id'] for h in members])
        groups.append(group)
        for h in members:
            h['group'] = group['id']
    return dict(config=model.config, units='mm', holes=model.holes, groups=groups, rings=rings, stacks=stacks,
                inactive=model.empty, unresolved=model.unresolved,
                summary=dict(wizards=len(model.wizards), active=len({h['wizard']for h in model.holes}),
                             groups=len(groups), holes=len(model.holes), rings=len(rings),
                             compound_stacks=len(stacks),
                             stations=len(model.holes)-sum(len(s['members'])-1 for s in stacks),
                             copies=sum(h['source']=='circular_pattern' for h in model.holes),
                             ring_members=sum(g['count']for g in rings)))


def supplement(coverage, bound_codes=(), circle_members=()):
    """输入已按本模型实际挂接的面号和分布圆成员集，只返回缺口，不为缺位补造孔。"""
    bound = set(bound_codes)
    covered = {h['id']for h in coverage['holes'] if bound.intersection(h['codes'])}
    known = {frozenset(group) for group in circle_members}
    return dict(holes=[h for h in coverage['holes'] if h['id'] not in covered],
                groups=[g for g in coverage['groups'] if not covered.issuperset(g['members'])],
                stacks=[s for s in coverage.get('stacks', ()) if not covered.issuperset(s['members'])],
                rings=[g for g in coverage['rings'] if frozenset(g['members']) not in known])


def write_coverage(source, destination):
    data = Path(source).read_bytes()
    result = analyze(json.loads(data.decode('utf-8-sig')))
    result['source_sha256'] = sha256(data).hexdigest()
    Path(destination).write_text(json.dumps(result, ensure_ascii=False, separators=(',', ':'),
                                            allow_nan=False), encoding='utf8')
    return result
