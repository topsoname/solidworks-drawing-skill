"""Conservative comparison of two aligned SOLIDWORKS inspect reports, in mm."""
from collections import Counter
from math import asin, dist, isclose, isfinite, pi, radians, sqrt, tan
from re import fullmatch

from drawing_delivery import identity
from process_chain import identifier, require

# The scan records boxes and centers to 0.0001 mm. This is a matching tolerance,
# never a machining tolerance or a guarantee about the original measured values.
EPS = .0002
AXES = 'XYZ'


def _vector(values, n):
    require(isinstance(values, list) and len(values) == n and
            all(type(v) in (int, float) and isfinite(v) for v in values), '几何数据无效')
    return values


def _axis(direction):
    length = sqrt(sum(x*x for x in direction))
    require(length > 0, '轴向为零')
    i = max(range(3), key=lambda k: abs(direction[k]))
    if any(abs(v) > length * 1e-7 for k, v in enumerate(direction) if k != i):
        return None
    return i


def _cylinder(face, box, area):
    props = _vector(face.get('props'), 7)
    i = _axis(props[3:6])
    if i is None:
        return None
    radius = props[6]
    span = [box[i], box[i+3]]
    height = span[1] - span[0]
    require(height > 0 and radius > 0 and type(face.get('rev')) is bool, '圆柱参数或材料侧无效')
    radial = [k for k in range(3) if k != i]
    full_box = all(abs(box[k] - props[k] + radius) <= EPS and
                   abs(box[k+3] - props[k] - radius) <= EPS for k in radial)
    full_area = isclose(area, 2*pi*radius*height, rel_tol=1e-5, abs_tol=.0001)
    return dict(axis=AXES[i], center=[props[k] for k in radial], span=span,
                diameter=round(2*radius, 8), side='inner' if face['rev'] else 'outer',
                complete=full_area and full_box, area=area)


def _slot(wall, box, planes):
    """Recognize one centered, square-corner through keyseat on a principal axis."""
    axis = AXES.index(wall['axis'])
    radial = [k for k in range(3) if k != axis]
    center = dict(zip(radial, wall['center']))
    radius = wall['diameter']/2
    start, end = wall['span']
    height = end-start

    def near(x, y):
        return abs(x-y) <= EPS

    def rectangle(p, i, width):
        return (near(p[i], start) and near(p[i+3], end) and
                abs(p[6]-height*width) <= EPS*(height+width))

    outside = wall['side'] == 'outer'
    candidates = []
    for depth, across in (radial, radial[::-1]):
        for floor in planes[depth]:
            width = floor[across+3]-floor[across]
            if not EPS < width < 2*radius or not rectangle(floor, axis, width):
                continue
            base = floor[depth]-center[depth]
            sign = 1 if base > 0 else -1
            half = width/2
            if not near(floor[across]+half, center[across]):
                continue
            chord = sqrt(radius*radius - half*half)
            if outside:
                if not EPS < abs(base) < chord-EPS or floor[7] != sign:
                    continue
            elif abs(base) <= radius or floor[7] != -sign:
                continue
            edge = center[depth]+sign*chord
            if not (near(box[across], center[across]-radius)
                    and near(box[across+3], center[across]+radius)
                    and near(box[depth+(3 if sign > 0 else 0)], edge)
                    and near(box[depth+(0 if sign > 0 else 3)], center[depth]-sign*radius)):
                continue
            arc_length = (2*pi - 2*asin(half/radius))*radius
            if abs(wall['area']-arc_length*height) > EPS*(height+arc_length):
                continue
            lo, hi = sorted((edge, floor[depth]))
            walls = [p for p in planes[across] if rectangle(p, axis, hi-lo)
                     and near(p[depth], lo) and near(p[depth+3], hi)]
            if not all(sum(near(p[across], x) and p[7] == normal
                           for p in walls) == 1
                       for x, normal in ((floor[across], 1), (floor[across+3], -1))):
                continue
            # Derive both tangent readings from the same two ordinates.
            # A diameter kept to eight places can yield a ninth at its radius.
            # Extra digits preserve the identity, not extra scan precision.
            ordinate = round(abs(base), 8)
            candidate = dict(direction=('+' if base > 0 else '-')+AXES[depth],
                             width=round(width, 6), axis_to_floor=ordinate)
            if outside:
                candidate.update(depth=round(radius-ordinate, 9),
                                 across_shaft=round(ordinate+radius, 9))
            else:
                candidate['across_bore'] = round(ordinate+radius, 9)
            candidates.append(candidate)
    return candidates[0] if len(candidates) == 1 else None


def _cone(terminal, face, wizard, wall, envelope):
    """Join a full blind pilot to its native tip, excluding sinks and annular transitions."""
    if wall['side'] != 'inner' or not wall['complete'] or terminal.get('rev') is not True:
        return None
    params = _vector(terminal.get('props'), 8)
    axis = wall['axis']
    i = AXES.index(axis)
    ends = [abs(a-b) <= EPS for a, b in zip(wall['span'], envelope[axis])]
    if sum(ends) != 1 or _axis(params[3:6]) != i:
        return None
    hi = int(ends[1])
    sign = 1-2*hi
    start, stop = wall['span'][hi], wall['span'][1-hi]
    _, area, box = terminal['code']
    radius = wall['diameter']/2
    radial = [k for k in range(3) if k != i]
    if (abs(params[i+3]-1000*sign) > EPS or abs(params[6]-radius) > EPS
            or abs(params[i]-stop) > EPS or abs(box[i+3*hi]-stop) > EPS):
        return None
    if any(abs(params[k]-v) > EPS or abs(box[k]-(v-radius)) > EPS
           or abs(box[k+3]-(v+radius)) > EPS for k, v in zip(radial, wall['center'])):
        return None
    angle = wizard.get('point_angle_deg')
    if type(angle) not in (float, int) or not 0 < angle < 180:
        return None
    half = radians(angle/2)
    # The scanner multiplies every surface parameter by 1000, including the half-angle.
    if abs(params[7]-1000*half) > .000051:
        return None
    apex = box[i+3*(1-hi)]
    height = (apex-stop)*sign
    web = (envelope[axis][1-hi]-apex)*sign
    if height <= EPS or web <= EPS or abs(height-radius/tan(half)) > EPS:
        return None
    slant = sqrt(radius**2+height**2)
    if abs(area-pi*radius*slant) > max(.0001, pi*EPS*(radius+slant)):
        return None
    if (wizard.get('EndCondition') != 0 or wizard.get('Type') != 22
            or wizard.get('type') != 'HoleWzd' or not face.get('ft')
            or not (face['ft'] == terminal.get('ft') == wizard.get('feature'))):
        return None
    ids = wizard.get('codes')
    a, b = face.get('j'), terminal.get('j')
    if (type(a) is not int or type(b) is not int or a == b or not isinstance(ids, list)
            or ids.count(a) != 1 or ids.count(b) != 1):
        return None
    return dict(entry=('-+'[hi])+axis, depth=round(abs(start-stop), 6), station=stop,
                angle_deg=angle, point_height=round(height, 6), apex=apex,
                apex_depth=round(abs(start-apex), 6), web=round(web, 6))


def _tips(walls, faces, cones, wizards, envelope):
    """Only consume unambiguous one-to-one matches. Any other cone stays unsupported."""
    hits = []
    for k, (wall, face) in enumerate(zip(walls, faces)):
        if 'counterbore' in wall or 'flat_bottom' in wall:
            continue
        for j, cone in enumerate(cones):
            if cone.get('ft') != face.get('ft'):
                continue
            for wizard in wizards:
                if wizard.get('feature') != face.get('ft'):
                    continue
                point = _cone(cone, face, wizard, wall, envelope)
                if point:
                    hits.append((k, j, point))
    left = Counter(k for k, _, _ in hits)
    right = Counter(j for _, j, _ in hits)
    unseen = len(cones)
    for k, j, point in hits:
        if left[k] == right[j] == 1:
            walls[k]['drill_point'] = point
            unseen -= 1
    return unseen


def _profiles(walls, flat, envelope):
    """Resolve only an uninterrupted flat floor, or a through pilot with one annular step."""
    merged, consumed = {}, set()
    for index, top in enumerate(walls):
        if 'drill_point' in top or top['side'] != 'inner' or not top['complete']:
            continue
        axis = top['axis']
        i = AXES.index(axis)
        ends = [abs(a-b) <= EPS for a, b in zip(top['span'], envelope[axis])]
        if sum(ends) != 1:
            continue
        high = int(ends[1])
        sign = 1 if high else -1
        outer, stop = top['span'][high], top['span'][1-high]
        radius = top['diameter']/2
        radial = [k for k in range(3) if k != i]
        floors = [p for p in flat[i] if p[7] == sign and abs(p[i]-stop) <= EPS
                  and all(abs(p[k]-(v-radius)) <= EPS and abs(p[k+3]-(v+radius)) <= EPS
                          for k, v in zip(radial, top['center']))]
        if len(floors) != 1:
            continue
        peers = [(j, c) for j, c in enumerate(walls) if j != index and c['side'] == 'inner'
                 and c['axis'] == axis and dist(c['center'], top['center']) <= EPS]
        face = dict(entry=('-+'[high])+axis, depth=round(abs(outer-stop), 6), station=stop)
        area = floors[0][6]
        if not peers and abs(area - pi*radius**2) <= max(.0001, EPS*2*pi*radius):
            top['flat_bottom'] = face
        if len(peers) != 1:
            continue
        j, pilot = peers[0]
        r = pilot['diameter']/2
        if not (pilot['complete'] and r + EPS < radius
                and abs(pilot['span'][high]-stop) <= EPS
                and abs(pilot['span'][1-high]-envelope[axis][1-high]) <= EPS
                and abs(area - pi*(radius**2-r**2)) <= max(.0001, EPS*2*pi*(radius+r))):
            continue
        # Keep both actual intervals. Only the logical opening spans the full thickness.
        step = dict(**face, diameter=top['diameter'], span=top['span'], pilot_span=pilot['span'])
        merged[j] = dict(pilot, counterbore=step, span=envelope[axis], area=pilot['area']+top['area'])
        consumed.add(index)
    return [merged.get(i, c) for i, c in enumerate(walls) if i not in consumed]


def geometry_signature(faces):
    """Independent of enumeration order, coloring and localized feature labels."""
    return identity(sorted(identity([f['code'], f.get('props'), f.get('rev')]) for f in faces))


def opening_signature(wizards, holes):
    """Recheck model-derived hole facts without depending on feature/face enumeration order."""
    def selected(item, keys):
        return {key: item.get(key) for key in keys}

    parameters = ('feature', 'type', 'Diameter', 'HoleDiameter', 'Depth', 'EndCondition')
    facts = ('feature', 'entry', 'kind', 'diameter', 'axis', 'mouth_diameter', 'bore_depth',
             'bore_through', 'bore_end', 'wall', 'nominal_bore_depth', 'issues', 'counterbore')
    require(isinstance(wizards, list) and all(isinstance(w, dict) for w in wizards),
            '缺少完整的孔特征清单')
    def feature(w):
        data = selected(w, parameters)
        if w.get('type') == 'HoleWzd' and w.get('Type') == 22:
            data.update(selected(w, ('Type', 'HoleDepth', 'point_angle_deg')))
        if w.get('type') == 'HoleWzd' and w.get('Type') == 14:
            data.update(selected(w, ('Type', 'ThruHoleDiameter', 'ThruHoleDepth',
                                     'CounterBoreDiameter', 'CounterBoreDepth')))
            patterns = w.get('counterbore_patterns', [])
            require(isinstance(patterns, list) and all(isinstance(p, dict) for p in patterns),
                    '沉孔阵列来源无效')
            data['patterns'] = sorted(identity(selected(p, ('name', 'count'))) for p in patterns)
        return identity(data)

    records = []
    for hole in holes:
        segments = hole.get('segments', [])
        require(isinstance(segments, list) and all(isinstance(s, dict) for s in segments),
                '孔壁记录无效')
        data = selected(hole, facts)
        step = data.get('counterbore')
        if isinstance(step, dict) and 'face' in step:
            # 先在本次读回中核实拓扑，跨次比较只用实际台阶和圆柱，不依赖重新编号的面。
            walls = [s for s in segments if s.get('face') == step['face']]
            require(len(walls) == 1 and walls[0].get('diameter') == step.get('diameter')
                    and walls[0].get('length') == step.get('depth')
                    and hole.get('mouth_face') == step['face']
                    and hole.get('entry_face') == step.get('opening_face')
                    and step.get('shoulder') not in (None, hole.get('face'), step['face'],
                                                     hole.get('entry_face'), hole.get('exit_face')),
                    '沉孔入口、孔肩或台阶与实测圆柱不一致')
            data['counterbore'] = dict(selected(step, ('side', 'diameter', 'depth')),
                                       source=walls[0].get('feature'))
        data['segments'] = sorted(identity(selected(s, ('diameter', 'endpoints', 'full', 'length')))
                                  for s in segments)
        records.append(identity(data))
    return identity([sorted(feature(w) for w in wizards), sorted(records)])


def _read(report, *, two_bodies=False):
    require(isinstance(report, dict) and report.get('action') == 'inspect', '需要只读 inspect 报告')
    expected = 2 if two_bodies else 1
    count = report.get('solid_count', expected)
    require(type(count) is int and count == expected and ('planar_bodies' in report) == two_bodies,
            '读回实体数量与用途不符，双实体请用 project --bodies')
    config = identifier(report.get('config'))
    digest = identifier(report.get('model_digest'))
    require(fullmatch('[0-9a-f]{64}', digest), '缺少有效模型摘要')
    faces = report.get('faces')
    require(isinstance(faces, list) and faces, '没有读回模型面')
    holes = report.get('holes')
    require(isinstance(holes, list) and all(isinstance(h, dict) for h in holes), '孔清单无效')
    issues = report.get('issues')
    require(isinstance(issues, list), '缺少读回问题清单')
    planes, cylinders, boxes, unknown = [], [], [], 0
    flat = [[], [], []]
    interrupted, sources, cones = [], [], []
    for f in faces:
        code = f.get('code') if isinstance(f, dict) else None
        require(isinstance(code, list) and len(code) == 3, '缺少面类型、面积或范围')
        kind, area, box = code
        require(type(area) in (float, int) and area > 0 and isfinite(area), '面积无效')
        _vector(box, 6)
        require(all(box[i] <= box[i+3] for i in range(3)), '包围盒倒置')
        boxes.append(box)
        if kind == 4001:
            index = _axis(_vector(f.get('props'), 3))
            if index is not None and box[index+3] - box[index] <= EPS:
                flat[index].append([*box, area, 1 if f['props'][index] > 0 else -1])
                planes.append((AXES[index], round((box[index]+box[index+3])/2, 6)))
                continue
        if kind == 4002:
            wall = _cylinder(f, box, area)
            if wall:
                if not wall["complete"]:
                    interrupted.append((wall, box))
                cylinders.append(wall)
                sources.append(f)
                continue
        if kind == 4003:
            cones.append(f)
            continue
        unknown += 1
    for wall, box in interrupted:
        slot = _slot(wall, box, flat)
        if slot:
            wall['keyseat_candidate'] = slot
    envelope = {axis: [min(b[i] for b in boxes), max(b[i+3] for b in boxes)]
                for i, axis in enumerate(AXES)}
    wizards = report.get('wizards', [])
    signature = opening_signature(wizards, holes)
    if cones:
        unknown += _tips(cylinders, sources, cones, wizards, envelope)
    info = dict(config=config, model_digest=digest, envelope=envelope,
                geometry_signature=geometry_signature(faces),
                opening_signature=signature,
                hole_records=len(holes), inner_cylindrical_faces=sum(
                    c['side'] == 'inner' for c in cylinders),
                unsupported_faces=unknown, source_issues=len(issues))
    return info, Counter(planes), _profiles(cylinders, flat, envelope)


def _overlap(a, b):
    return (a['axis'] == b['axis'] and a['side'] == b['side'] and
            dist(a['center'], b['center']) <= EPS and
            max(a['span'][0], b['span'][0]) + EPS < min(a['span'][1], b['span'][1]))


def _changes(old, new, issues, deposits, corrections):
    # Move the search center only for a uniquely bound, verified boring step.
    # No nearest-neighbor search is allowed for an unmatched cylinder.
    relocated = {i: corrections[k] for i, a in enumerate(old)
                 if (k := (a['axis'], a['side'], *a['center'])) in corrections}
    search = [dict(a, center=relocated[i]['center']) if i in relocated else a
              for i, a in enumerate(old)]
    pairs = [(i, j) for i, a in enumerate(search) for j, b in enumerate(new) if _overlap(a, b)]
    left = Counter(i for i, _ in pairs)
    right = Counter(j for _, j in pairs)
    if len(relocated) != len(corrections) or any(left[i] != 1 for i in relocated):
        issues.append('镗孔纠偏未唯一对应前后实体')
    if max([*left.values(), *right.values()], default=0) > 1:
        issues.append('同轴分层或圆柱分裂，不能唯一配对')
    additions = [item for j, item in enumerate(new) if j not in right]
    lost = [item for i, item in enumerate(old) if i not in left]
    if lost:
        issues.append('有前序圆柱未匹配，核对坐标系、交叉切除和分层')
    changed = []
    for i, j in pairs:
        if left[i] != 1 or right[j] != 1:
            continue
        a, b = old[i], new[j]
        delta = b['diameter'] - a['diameter']
        span_change = any(abs(v-w) > EPS for v, w in zip(a['span'], b['span']))
        same_profile = all(a.get(k) == b.get(k) for k in ('keyseat_candidate', 'counterbore', 'flat_bottom', 'drill_point'))
        if same_profile and abs(delta) <= EPS and \
                not span_change and a['complete'] == b['complete'] and \
                isclose(a['area'], b['area'], abs_tol=.0001):
            continue
        row = dict(before=a, after=b)
        if i in relocated:
            row['relocated_bore'] = relocated[i]['feature']
        if not all(c['complete'] or 'keyseat_candidate' in c for c in (a, b)):
            issues.append('圆柱面被切断或范围不足，需按槽边和剩余弧段复核')
        elif a.get('drill_point') != b.get('drill_point'):
            issues.append('钻尖或剩余壁厚改变，需复核实际终止条件')
        elif 'counterbore' in a and a.get('counterbore') != b.get('counterbore'):
            issues.append('原沉孔台肩发生变化，核对层次和起算面')
        elif 'keyseat_candidate' in a and 'keyseat_candidate' not in b:
            issues.append('原键槽未能复核，请检查加工区间')
        elif span_change:
            issues.append('轴向范围变化，需复核入口和终止位置')
        elif abs(delta) > EPS:
            radial = (delta if a['side'] == 'inner' else -delta) / 2
            deposit = deposits.get((a['axis'], a['side'], *a['center']))
            if deposit and radial < 0 and a['complete'] and b['complete'] and same_profile:
                row['coating'] = deposit
                row['nominal_radial_build'] = round(-radial, 8)
            elif radial > 0:
                row['nominal_radial_change'] = round(radial, 8)
            else:
                issues.append('直径变化不符合普通去料方向')
        changed.append(row)
    if any(not f['complete'] and 'keyseat_candidate' not in f for f in additions):
        issues.append('新增圆柱不完整，不得直接计为孔')
    return dict(added=additions, unmatched_before=lost, changed=changed)


def compare(before, after, *, same_frame):
    """Unplanned growth always remains on hold for a bare comparison."""
    return _compare(before, after, same_frame=same_frame, deposits={}, panels=True)


def _compare(before, after, *, same_frame, deposits, corrections=None, panels=False):
    require(same_frame is True, '需要先确认相同的坐标系、方向和单位')
    a, planes_a, old = _read(before)
    b, planes_b, new = _read(after)
    issues = []
    if a['source_issues'] or b['source_issues']:
        issues.append('原始报告仍有未处理项')
    if a['unsupported_faces'] or b['unsupported_faces']:
        issues.append('存在曲面、斜面或斜孔，需另核实')
    growth_axes = {d for axis, side, *_ in deposits if side == 'outer' for d in AXES if d != axis}
    envelope = {}
    for axis in AXES:
        start, end = a['envelope'][axis], b['envelope'][axis]
        if any(abs(x-y) > EPS for x, y in zip(start, end)):
            if axis not in growth_axes and (end[0] < start[0]-EPS or end[1] > start[1]+EPS):
                issues.append('包围盒向外扩大，核对坐标系和工序次序')
            envelope[axis] = dict(before=start, after=end)
    result = dict(units='mm', released=False, before=a, after=b, envelope_changes=envelope,
                  plane_stations_added=sorted((planes_b - planes_a).elements()),
                  plane_stations_removed=sorted((planes_a - planes_b).elements()), issues=issues)
    if panels:
        from process_ring import compare as compare_rings
        ring = compare_rings(before, after, result)
        if ring is not None:
            return ring
        from process_fork import compare as compare_forks
        fork = compare_forks(before, after, result)
        if fork is not None:
            return fork
        from process_angle import compare as compare_angles
        angle = compare_angles(before, after, result)
        if angle is not None:
            return angle
        from process_panel import compare as compare_panels
        checked = compare_panels(before, after, result)
        if checked is not None:
            return checked
    for description, items in ((a, old), (b, new)):
        for item in items:
            span = description['envelope'][item['axis']]
            if not {'flat_bottom', 'drill_point'}.intersection(item) and any(
                    abs(x-y) > EPS for x, y in zip(item['span'], span)):
                issues.append('轴向区间不完整，需核对平底、钻尖或同轴台肩')
    walls = _changes(old, new, issues, deposits, corrections or {})
    if sorted(row['coating'] for row in walls['changed'] if 'coating' in row) != sorted(deposits.values()):
        issues.append('未能逐项对应本序涂覆圆柱')
    return dict(result, status='hold' if issues else 'review_only',
                cylinders=walls, issues=list(dict.fromkeys(issues)))
