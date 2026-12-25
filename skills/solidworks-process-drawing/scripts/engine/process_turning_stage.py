"""Bind a stepped bar or sleeve to two scans in a fixed work coordinate system."""
from math import dist, pi

from process_chain import bounds, fmt, number, pair, require, sqrt_interval
from process_compare import AXES, EPS, _axis, _read
from process_groove import control_face


def _sequence(state):
    """Follow the declared endpoints. The scan is never paired by face enumeration."""
    face = next(k for k, v in state.items() if v['kind'] == 'plane' and v['normal'][0] == '-')
    faces = [face]
    journals = []
    while True:
        following = [k for k, v in state.items() if v['kind'] == 'journal' and v['ends'][0] == face]
        if not following:
            break
        require(len(following) == 1 and following[0] not in journals, '轴段顺序有分叉或闭环')
        journal, = following
        journals.append(journal)
        face = state[journal]['ends'][1]
        faces.append(face)
    bores = [v for v in state.values() if v['kind'] == 'through_bore']
    chamfers = sum(v['kind'] == 'od_chamfer' for v in state.values())
    require(len(bores) <= 1 and len(journals)+len(faces)+len(bores)+chamfers == len(state),
            '轴向轮廓未连通')
    return faces, journals


def _check(value, interval, label):
    lo, hi = bounds(interval, True)
    require(lo <= value <= hi, f'{label} 实测 {fmt(value)} mm 超出 {interval}')


def _plane(flat, i, center, radii, sign, position):
    kind, area, box = flat['code']
    if kind != 4001 or _axis(flat['props']) != i or sign*flat['props'][i] <= 0:
        return False
    if max(abs(box[j]-position) for j in (i, i+3)) > EPS:
        return False
    low, high = sorted(radii)
    for j, x in zip([a for a in range(3) if a != i], center):
        if abs(box[j]-x+high) > EPS or abs(box[j+3]-x-high) > EPS:
            return False
    return abs(area-pi*(high**2-low**2)) <= max(.0001, 2*pi*(high+low)*EPS)


def match(state, report, *, changes=(), retained=None):
    info, planes, cylinders = _read(report)
    n = sum(v['kind'] == 'od_chamfer' for v in state.values())
    require(not info['source_issues'] and info['unsupported_faces'] == n, '阶梯轴存在额外或未识别表面')
    require(not report['holes'] and not report.get('wizards'), '轴类模型出现额外孔口或孔特征')
    faces, journals = _sequence(state)
    axis = state[journals[0]]['axis']
    center = list(map(float, state[journals[0]]['xy']))
    i = AXES.index(axis)
    from process_sleeve import check_walls, separate
    result, inside = separate(state, cylinders, axis, center)
    walls = sorted((c for c in cylinders if c['side'] == 'outer'), key=lambda w: w['span'][0])
    require(len(faces) == sum(planes.values()) and len(walls) == len(journals),
            '轴段数或端面与轴肩数不符')
    radii = [inside]
    for name, wall in zip(journals, walls):
        require(wall['axis'] == axis and wall['side'] == 'outer' and wall['complete']
                and dist(wall['center'], center) <= EPS, f'{name} 轴向、轴心或材料侧不符')
        _check(number(wall['diameter']), state[name]['diameter'], name+' 直径')
        radii.append(wall['diameter']/2)
        result[name] = {k: wall[k] for k in ('axis', 'center', 'diameter', 'span')}
        result[name]['span'] = list(wall['span'])
    radii.append(inside)
    bevels = {}
    if n:
        from process_chamfer_scan import resolve
        bevels = resolve(state, report, result)
        info.update(unsupported_faces=0, external_chamfers=n)
    flat = [f for f in report['faces'] if f['code'][0] == 4001]
    for j, name in enumerate(faces):
        positions = []
        pair_radii = list(radii[j:j+2])
        contact = None
        for side, index in enumerate((j-1, j)):
            if 0 <= index < len(walls):
                source = journals[index]
                positions.append(result[source]['span'][1-side])
                if (source, name) in bevels:
                    pair_radii[side], contact = bevels[source, name]
        sign = 1 if state[name]['normal'][0] == '+' else -1
        require(sign*(pair_radii[0]-pair_radii[1]) > EPS, f'{name} 台肩材料侧与计划不符')
        candidates = [f for f in flat if (contact is None or f == contact)
                      and all(_plane(f, i, center, pair_radii, sign, pos) for pos in positions)]
        require(len(candidates) == 1, f'{name} 端面或轴肩未与相邻圆柱完整衔接')
        item = candidates[0]
        flat.remove(item)
        coord = item['code'][2][i]
        result[name] = dict(coordinate=coord, normal=state[name]['normal'])
    for name, value in (retained or {}).items():
        actual = result[name]['coordinate']
        require(value == actual, f'{name} 非本序加工，位置由 {value} 变为 {actual} mm')
    # Diagnose a shifted groove group at its controlling datum before
    # reporting a derived leftover length at the opposite end.
    for c in changes:
        if 'far_shoulder' in c:
            near, far, ref = c['shoulder'], c['far_shoulder'], c['reference']
            sign = 1 if c['direction'][0] == '+' else -1
            x, y, z = (_position(result, k) for k in (ref, near, far))
            to = control_face(c)
            _check(sign*((y if to == near else z)-x), c['size'], f"{c['feature']} 槽定位 {ref} 到 {to}")
            _check(sign*(z-y), c['width'], f"{c['feature']} 槽宽 {near} 到 {far}")
    for journal in journals:
        a, b = state[journal]['ends']
        width = number(result[b]['coordinate'])-number(result[a]['coordinate'])
        _check(width, state[journal]['length'], journal+' 轴向长度')
        if 'straight_length' in state[journal]:
            x, y = result[journal]['straight_span']
            _check(number(y)-number(x), state[journal]['straight_length'], journal+' 直段长度')
    check_walls(state, result)
    return info, result


def _position(state, key):
    return number(state[key]['coordinate'])


def _transition(row, incoming, outgoing):
    """Do not accept an extra cut just because both endpoints remain in tolerance."""
    old, new = row['incoming'], row['outgoing']
    owners = {k: v['source'] for k, v in old.items() if v['kind'] == 'od_chamfer'}
    for change in row['changes']:
        if change['method'] == 'chamfer_od':
            owners[change['feature']] = change['source']
        for key in change.get('carried_chamfers', ()):
            require(owners.get(key) == change['source'] and new[key]['end'] != change['retain'],
                    f'{key} 倒角不能转到指定保留段')
            owners[key] = change['land']
    require(all(new[k]['source'] == v for k, v in owners.items()), '开槽后倒角归属不符')
    for key, obj in old.items():
        a, b = incoming[key], outgoing[key]
        if obj['kind'] == 'through_bore':
            require(a['span'][0] <= b['span'][0] < b['span'][1] <= a['span'][1],
                    f'{key} 来料孔轴向范围出现增长')
        if key in row['control']:
            continue
        if obj['kind'] == 'od_chamfer':
            require(all(a[k] == b[k] for k in ('end', 'direction', 'leg'))
                    and all(a[e][k] == b[e][k] for e in ('od', 'flat') for k in ('diameter', 'center')),
                    f'{key} 非本序加工，倒角发生变化')
        elif obj['kind'] in ('journal', 'through_bore'):
            require(a['diameter'] == b['diameter'] and a['center'] == b['center'],
                    f'{key} 非本序改径，直径或轴心发生变化')
        else:
            require(a == b, f'{key} 非本序加工，端面或轴肩发生变化')
    prior = dict(incoming)
    records = []
    for c in row['changes']:
        name = c['feature']
        record = dict(feature=name, method=c['method'])
        if c['method'] == 'chamfer_od':
            edge = outgoing[name]
            record.update(source=edge['source'], end=edge['end'], leg=edge['leg'],
                          od_mm=edge['od']['diameter'], face_mm=edge['flat']['diameter'])
        inner = new[name]['kind'] == 'through_bore'
        if inner:
            wall = outgoing[name]
            require(outgoing[c['entry']]['normal'] == c['direction'], '进刀端法向与声明不符')
            record.update(diameter=fmt(number(wall['diameter'])), entry=c['entry'],
                          direction=c['direction'], entry_source='route', method_source='route')
            if c['method'] == 'drill':
                drift = sum((number(a)-number(b))**2 for a, b in zip(new[name]['xy'], wall['center']))
                require(drift <= number(c['max_offset'])**2, f'{name} 首钻轴线偏移超限')
                record.update(center_offset=pair(sqrt_interval(drift)))
        if 'radial_stock' in c:
            original = prior[c.get('source', name)]
            finished = outgoing[name]
            radial = (number(original['diameter']) - number(finished['diameter']))/2
            if inner:
                radial = -radial
            _check(radial, c['radial_stock'], name+' 单边余量')
            offset = number(c['max_offset'])
            r2 = sum((number(a)-number(b))**2 for a, b in zip(original['center'], finished['center']))
            require(r2 <= offset**2, f'{name} 轴线偏移超限')
            record['radial_stock'] = fmt(radial)
            if inner:
                lo, hi = bounds(c['radial_stock'])
                require((radial-lo)**2 >= r2 and (hi-radial)**2 >= r2, f'{name} 实测单边余量超限')
                offset_range = sqrt_interval(r2)
                record.update(center_offset=pair(offset_range),
                              radial_limits=pair((radial-offset_range[1], radial+offset_range[1])))
        if 'reference' in c:
            face = control_face(c)
            length = abs(_position(prior, c['reference']) - _position(outgoing, face))
            _check(length, c['size'], face+' 本序轴向尺寸')
            record.update(reference=c['reference'], face=face, size=fmt(length))
        if 'stock' in c:
            sign = 1 if new[name]['normal'][0] == '+' else -1
            start = _position(prior, name)
            finish = _position(outgoing, name)
            stock = sign*(start-finish)
            _check(stock, c['stock'], name+' 端面余量')
            record.update(stock=fmt(stock), before_mm=fmt(start), after_mm=fmt(finish))
            if 'removal' in c:
                _check(stock, c['removal'], name+' 指定去量')
                record.update(controlled_removal=True)
        if 'far_shoulder' in c:
            from process_groove import measure
            measure(c, prior, outgoing, record)
            if 'carried_chamfers' in c:
                record['carried_chamfers'] = c['carried_chamfers']
            for key in ('far_shoulder', 'land'):
                prior[c[key]] = outgoing[c[key]]
        if 'shoulder' in c:
            prior[c['shoulder']] = outgoing[c['shoulder']]
        prior[name] = outgoing[name]
        records.append(record)
    for d in row['distances']:
        a, b = d['ends']
        _check(_position(outgoing, b)-_position(outgoing, a), d['size'], f'{a} 到 {b}')
    # Compare the complete physical intervals, including both sides of each shifted shoulder.
    for a in incoming.values():
        if 'diameter' not in a or a.get('through_bore'):
            continue
        for b in outgoing.values():
            if 'diameter' not in b or b.get('through_bore'):
                continue
            if max(a['span'][0], b['span'][0]) < min(a['span'][1], b['span'][1]):
                require(b['diameter'] + 2*dist(a['center'], b['center']) <= a['diameter'],
                        '轴向重叠区间出现未解释的材料增加')
    return records


def _rim(journal, face, wall, direction, high):
    center = list(wall['center'])
    center.insert(AXES.index(wall['axis']), wall['span'][high])
    return dict(journal=journal, face=face, entry=direction, role='outside', center=center,
                diameter=wall['diameter'], sweep=360., extent=wall.get('straight_span', wall['span']))


def contour(row, measured):
    """Pick the near edge at each affected step. Never emphasize a hidden end ring."""
    faces, journals = _sequence(row['outgoing'])
    end = row['shaft_view']
    direction = measured[end]['normal']
    high = int(direction[0] == '+')
    features = {k for k in row['control'] if not measured[k].get('through_bore')}
    targets, covered = [], set()
    nearer = 0
    sequence = list(enumerate(journals))
    for i, journal in sequence[::-1] if high else sequence:
        face = faces[i+high]
        owners = [key for key in (face, journal) if key in features]
        wall = measured[journal]
        if owners and wall['diameter'] > nearer and measured[face]['normal'] == direction:
            targets.append(dict(_rim(journal, face, wall, direction, high),
                                feature=owners[0], controls=owners))
            covered.update(owners)
        nearer = max(nearer, wall['diameter'])
    require(covered == features, '指定轴端不能看清本序全部轮廓，需另核观察方向')
    return targets


def verify(row, before, after, same_frame, intermediate=()):
    require(same_frame is True, '阶梯轴需确认相同坐标系、方向和单位')
    a, old = match(row['incoming'], before)
    fixed = {k: v['coordinate'] for k, v in old.items() if 'coordinate' in v and k not in row['control']}
    b, new = match(row['outgoing'], after, changes=row['changes'], retained=fixed)
    require(a['model_digest'] != b['model_digest'] or a['config'] != b['config'], '两序模型及配置完全相同')
    from process_intermediate import verify as verify_steps
    records, snapshots = verify_steps(row, old, new, a, b, intermediate,
                                      match=match, transition=_transition)
    result = dict(status='review_only', geometry=dict(before=a, after=b, actual=records, issues=[]),
                  incoming=old, outgoing=new, view_from={}, groups=[], depths={}, chains={})
    for key in ('profile', 'changes', 'control', 'context_only', 'fixture', 'distances',
                'locate', 'clamp', 'inspect_from'):
        result[key] = row[key]
    if snapshots:
        result['intermediate'] = snapshots
    from process_axial import measure
    result['axial_paths'] = measure(row, new)
    from process_texture import bind as bind_texture
    bind_texture(result, row)
    if 'grip' in row['fixture']:
        from process_grip import measured
        result['grip'] = measured(row['fixture']['grip'], row['changes'], old, new)
    result['profile_edges'] = [
        dict(_rim(k, face, new[k], '-+'[j]+new[k]['axis'], j), feature=k)
        for k, obj in row['outgoing'].items() if obj['kind'] == 'journal'
        for j, face in enumerate(obj['ends'])]
    if any(obj['kind'] == 'od_chamfer' for obj in row['outgoing'].values()):
        from process_chamfer import bind
        bind(result)
    if 'shaft_view' in row:
        direction = new[row['shaft_view']]['normal']
        result['view_from'] = {name: direction for name in row['control']}
    from process_sleeve import bind
    bind(result, row)
    if 'highlight' in row:
        result['edge_plan'] = contour(row, new)
        if 'machined_bore' in result:
            result['edge_plan'].extend(e for e in result['through_edges'] if not e['is_exit'])
        # A complete end disc may be emphasized in profile. Projecting a whole
        # shoulder rim would also color the uncut material inside its annulus.
        result['end_edges'] = [dict(e, feature=e['face'], in_profile=True)
                               for e in result['profile_edges'] if e['face'] in row['control']
                               and row['outgoing'][e['face']]['kind'] == 'plane'
                               and 'through_edges' not in result]
        result['outline_plan'] = [dict(new[k], feature=k) for k in row['control']
                                  if row['outgoing'][k]['kind'] == 'journal']
    return result
