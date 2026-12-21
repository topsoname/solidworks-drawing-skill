"""Bind the plan to two aligned stage scans. Supports straight through bores and simple stock."""
from copy import deepcopy
from math import dist, sqrt

from process_chain import bounds, fmt, identifier, number, require
from process_compare import AXES, EPS, _compare, _read
from process_route import review, _groups


def _range_issue(value, limits, label):
    lo, hi = bounds(limits)
    # EPS is for matching only. Do not silently widen a manufacturing limit.
    x = number(value)
    if lo <= x <= hi:
        return ''
    error = f'低于下限 {fmt(lo-x)}' if x < lo else f'高于上限 {fmt(x-hi)}'
    return f'{label} 读回 {value} 不在 {limits} mm 内，{error} mm'


def _in_range(value, limits, label):
    error = _range_issue(value, limits, label)
    require(not error, error)


def _shaft_slot(name, slot, evidence):
    # Show all three linked readings, starting with the original control.
    labels = {'depth': '槽深', 'across_shaft': '对侧母线跨距', 'axis_to_floor': '轴心至槽底'}
    order = sorted(labels, key=lambda key: key != slot['original_measure'])
    issues = [_range_issue(evidence[k], slot[k], f'{name} {labels[k]}') for k in order]
    if any(issues):
        raise ValueError('，'.join(filter(None, issues)))


def _surface(planes, envelope, stations, name):
    require(name in planes, f'未指定 {name} 对应哪个模型端面')
    direction = planes[name]
    axis = direction[1]
    value = envelope[axis][int(direction.startswith('+'))]
    count = sum(k for (key, x), k in stations.items() if key == axis and abs(x-value) <= EPS)
    require(count == 1, f'{name} 外端面不唯一或不存在')
    return axis, value


def _wall(name, obj, planes, envelope, cylinders):
    require('xy' in obj, f'{name} 需要轴心坐标')
    bore = obj['kind'] == 'hole'
    if bore:
        require('thread' not in obj and ('counterbore' not in obj or obj['end'] == 'through'),
                f'{name} 螺纹或多层盲孔需逐层复核')
        require(obj['entry'] in planes, f'{name} 缺少入口面对应关系')
        axis = planes[obj['entry']][1]
    else:
        axis = obj['axis']
    xy = [float(n) for n in obj['xy']]
    side = 'inner' if bore else 'outer'
    matches = [(n, c) for n, c in enumerate(cylinders) if c['axis'] == axis and
               c['side'] == side and dist(xy, c['center']) <= EPS]
    require(len(matches) == 1, f'{name} 未能唯一匹配实际轴线和材料侧')
    n, c = matches[0]
    blind = bore and obj['end'] == 'blind'
    point = c.get('drill_point')
    require(('point_angle' in obj) == bool(point), f'{name} 计划的钻尖与孔底形状不符')
    require(blind == ('flat_bottom' in c or bool(point))
            and ('counterbore' in c) == ('counterbore' in obj),
            f'{name} 实体与计划的孔层不符')
    if not blind:
        require(all(abs(a-b) <= EPS for a, b in zip(c['span'], envelope[axis])),
                f'{name} 未覆盖指定的两端')
    if blind or 'counterbore' in c:
        profile = (point or c['flat_bottom']) if blind else c['counterbore']
        if point:
            lo, hi = bounds(obj['point_angle'])
            require(lo <= number(point['angle_deg']) <= hi, f'{name} 实测钻尖顶角超限')
        if blind and 'min_web' in obj:
            web = abs(number(profile.get('apex', profile['station'])) -
                      number(envelope[axis][int(profile['entry'][0] == '-')]))
            require(web >= number(obj['min_web']), f'{name} 实际剩余壁厚不足')
        require(profile['entry'] == planes[obj['entry']], f'{name} 入口面与实体不一致')
        target = obj if blind else obj['counterbore']
        _in_range(profile['depth'], target['depth'], name+' 有效深度')
        if not blind:
            _in_range(profile['diameter'], target['diameter'], name+' 沉孔直径')
    require(c['complete'] or 'keyseat_candidate' in c, f'{name} 的圆柱面不完整')
    _in_range(c['diameter'], obj['diameter'], name+' 直径')
    return n, c


def _point_faces(report, feature, hole, axis, stop, point):
    """Reconcile face references in this scan only. Never carry indices across rebuilds."""
    pair = hole.get('physical_faces')
    require(isinstance(pair, list) and len(pair) == 2 and all(type(j) is int for j in pair)
            and len(set(pair)) == 2 and isinstance(feature.get('codes'), list)
            and all(feature['codes'].count(j) == 1 for j in pair), '未找到独立的孔壁和锥面')
    matched = [f for f in report['faces'] if f.get('j') in pair]
    require(len(matched) == 2 and {f['code'][0] for f in matched} == {4002, 4003}
            and {f.get('j') for f in matched} == set(pair)
            and all(f.get('ft') == feature['feature'] for f in matched), '锥底孔的特征和实体面不一致')
    wall, cone = sorted(matched, key=lambda f: f['code'][0])
    radial = [i for i in range(3) if i != axis]
    require(hole.get('face') == hole.get('mouth_face') == wall['j']
            and all(abs(f['props'][i]-hole['entry'][i]) <= EPS for i in radial for f in matched)
            and abs(cone['props'][axis]-stop) <= EPS
            and abs(wall['props'][6]*2-hole['diameter']) <= EPS
            and abs(cone['code'][2][axis+3*int(point['entry'][0]=='-')]-point['apex']) <= EPS,
            '记录未对应这一条轴线上的孔壁和实际钻尖')


def _check_record(report, hole, axis, high, diameter, start, stop, through, point=None):
    """Verify one physical segment. A converted candidate depth is never treated as a limit."""
    inward = [0., 0., 0.]
    inward[axis] = 1.-2*high
    direction = hole.get('axis')
    require(isinstance(direction, list) and len(direction) == 3 and dist(direction, inward) <= 1e-6,
            '进刀方向与孔轴不一致')
    require(hole.get('kind') == 'plain' and hole.get('counterbore') is None
            and not hole.get('intersections'), '孔口含未支持的附加层或相交孔')
    require(abs(number(hole.get('diameter')) - number(diameter)) <= EPS, '孔口记录与实测孔径不一致')
    length = round(abs(stop-start), 6)
    if through:
        require(hole.get('bore_through') is True and not hole.get('issues'), '通孔实际终止条件未确认')
        if hole.get('wall') is not None:
            require(abs(number(hole['wall']) - number(length)) <= EPS, '记录中的贯穿区间与实体不符')
    else:
        require(hole.get('bore_end') == 0 and hole.get('bore_through') in (None, False),
                '未证实为简单盲深')
        require(all(v == '实际钻深未独立证实，保留原向导参数及换算候选' for v in hole.get('issues', [])),
                '孔记录有未解决的其他问题')
        require(abs(number(hole.get('nominal_bore_depth')) - number(length)) <= EPS,
                '原生深度与实际孔壁区间不一致')
        if hole.get('bore_depth') is not None:
            require(abs(number(hole['bore_depth']) - number(length)) <= EPS, '孔深与实体不符')
        wizards = report.get('wizards')
        require(isinstance(wizards, list) and hole.get('feature'), '盲深缺少独立的特征参数')
        refs = [w for w in wizards if isinstance(w, dict) and w.get('feature') == hole['feature']]
        require(len(refs) == 1 and refs[0].get('EndCondition') == 0, '盲孔的原生特征不唯一或终止条件有误')
        feature = refs[0]
        prefix = 'Hole' if point else ''
        require(abs(number(feature.get(prefix+'Diameter'))-number(diameter)) <= EPS and
                abs(number(feature.get(prefix+'Depth'))-number(length)) <= EPS, '孔特征参数与实测端点冲突')
        if point:
            require(feature.get('Type') == 22 and feature.get('type') == 'HoleWzd'
                    and feature.get('point_angle_deg') == point['angle_deg']
                    and not hole.get('issues') and hole.get('bore_through') is False
                    and hole.get('bore_depth') is not None, '锥底孔的原生参数与实体不一致')
            _point_faces(report, feature, hole, axis, stop, point)
    if not through or 'segments' in hole:
        segments = hole.get('segments')
        require(isinstance(segments, list) and len(segments) == 1, '缺少独立的孔壁段')
        seg = segments[0]
        require(isinstance(seg, dict) and seg.get('full') is True
                and abs(number(seg.get('diameter'))-number(diameter)) <= EPS
                and abs(number(seg.get('length'))-number(length)) <= EPS, '孔壁段和实测区间不符')
        if point:
            require(seg.get('face') == hole['face'] and seg.get('feature') == hole['feature']
                    and seg.get('role') == 'drill', '孔壁段引用的钻孔特征不一致')
        points = seg.get('endpoints')
        tip = list(hole['entry'])
        tip[axis] = stop
        require(isinstance(points, list) and len(points) == 2 and
                all(isinstance(p, list) and len(p) == 3 for p in points)
                and dist(points[0], hole['entry']) <= EPS and dist(points[1], tip) <= EPS,
                '孔壁段端点与真实孔口不一致')


def _mouths(report, plane, wall, envelope):
    axis = AXES.index(plane[1])
    high = int(plane[0] == '+')
    outer = envelope[plane[1]][high]
    end = wall['span'][1-high]
    step = wall.get('counterbore')
    tip = wall.get('drill_point')
    blind = 'flat_bottom' in wall or bool(tip)
    layers = [(step['station'] if step else outer, end, wall['diameter'], not blind)]
    if step:
        layers.append((outer, step['station'], step['diameter'], False))
    count = 0
    for start, stop, diameter, through in layers:
        match = []
        for record in report['holes']:
            point = record.get('entry')
            if not isinstance(point, list) or len(point) != 3:
                continue
            other = [point[i] for i in range(3) if i != axis]
            if dist(other, wall['center']) <= EPS and abs(point[axis]-start) <= EPS:
                match.append(record)
        if not match:
            continue
        require(len(match) == 1, '同一层有多个孔口记录')
        _check_record(report, match[0], axis, high, diameter, start, stop, through, tip)
        count += 1
    require(count == len(layers) or not count and not step and not blind,
            '盲孔或台肩缺少对应的原生孔记录')
    return 'record' if count else 'route_only'


def _match(state, planes, report):
    info, stations, cylinders = _read(report)
    env = info['envelope']
    result, used, keyed = {}, set(), {}
    # Each supported blank has six box faces or two sleeve ends. A verified straight
    # through keyseat contributes its floor and two side walls. Extra pockets must not pass.
    ends = 2 if any(x['kind'] == 'shaft' for x in state.values()) else 6
    slots = sum(x['kind'] == 'keyseat' for x in state.values())
    floors = sum((x.get('end') == 'blind' and 'point_angle' not in x) or 'counterbore' in x
                 for x in state.values())
    require(sum(stations.values()) == ends + 3*slots + floors, '出现额外或缺失的平面，需核对槽或局部台阶')
    for name, obj in state.items():
        if obj['kind'] == 'plane':
            axis, x = _surface(planes, env, stations, name)
            result[name] = dict(end=planes[name], coordinate=x)
            if 'from' in obj:
                ref_axis, ref_x = _surface(planes, env, stations, obj['from'])
                require(axis == ref_axis, '两平面不平行')
                distance = abs(number(x)-number(ref_x))
                lo, hi = bounds(obj['size'])
                require(lo <= distance <= hi, f'{name} 平面间距超出范围')
        if obj['kind'] in ('shaft', 'hole'):
            n, wall = _wall(name, obj, planes, env, cylinders)
            require(n not in used, f'{name} 重复占用同一圆柱面')
            used.add(n)
            record = dict(diameter=wall['diameter'], center=wall['center'], axis=wall['axis'])
            if obj['kind'] == 'hole':
                record['entry_evidence'] = _mouths(report, planes[obj['entry']], wall, env)
                for key in ('flat_bottom', 'drill_point', 'counterbore'):
                    if key in wall:
                        record[key] = wall[key]
            if 'keyseat_candidate' in wall:
                keyed[name] = wall['keyseat_candidate']
            result[name] = record
    require(len(used) == len(cylinders), '有计划以外的圆柱，检查后序孔是否提前出现')
    for name, slot in state.items():
        if slot['kind'] != 'keyseat':
            continue
        evidence = keyed.pop(slot.get('shaft', slot.get('bore')), None)
        require(evidence and evidence['direction'] == slot['direction'], f'{name} 的实际槽向或轮廓不符')
        _in_range(evidence['width'], slot['width'], name+' 槽宽')
        if 'shaft' in slot:
            _shaft_slot(name, slot, evidence)
            shaft = slot['shaft']
            if 'vee_setting' in slot and state[shaft]['diameter'] == slot['at_diameter']:
                from process_vee import verify_floor
                verify_floor(name, slot['vee_setting'], result[shaft]['diameter'],
                             evidence['axis_to_floor'])
        else:
            _in_range(evidence['across_bore'], slot['across_bore'], name+' 跨孔尺寸')
        result[name] = evidence
    require(not keyed, '模型有未列入本序或来料的键槽')
    return result


def _depth_views(state, measured, controls):
    """Rank the two side projections by overlap of parallel bores in model mm."""
    hints = {}
    peers = [key for key, obj in state.items() if obj['kind'] == 'hole']
    for name in controls:
        wall = measured[name]
        if not {'flat_bottom', 'drill_point', 'counterbore'}.intersection(wall):
            continue
        axial = wall['axis']
        radial = [a for a in AXES if a != axial]
        projections = {}
        unresolved = any(measured[k]['axis'] != axial for k in peers)
        for index, view in enumerate(radial):
            # Looking along this axis leaves the *other* radial coordinate on paper.
            gaps = {}
            for key in peers:
                other = measured[key]
                if key == name or other['axis'] != axial:
                    continue
                delta = abs(wall['center'][1-index]-other['center'][1-index])
                widths = [item.get('counterbore', item)['diameter'] for item in (wall, other)]
                gaps[key] = round(delta - sum(widths)/2, 6)
            projections['+'+view] = dict(overlap=sorted(k for k, g in gaps.items() if g <= EPS),
                                        min_gap=min(gaps.values(), default=None))

        def priority(direction):
            value = projections[direction]
            return len(value['overlap']), -(value['min_gap'] or 0.)

        best = min(projections, key=priority)
        hints[name] = dict(preferred=best, projections=projections,
                           needs_review=unresolved or bool(projections[best]['overlap']))
    return hints


def _shaft_envelope(key, state, measured, envelope):
    """A through slot clips one radial extremum to the chord at its mouth."""
    wall = measured[key]
    radius = wall['diameter']/2
    radial = [axis for axis in AXES if axis != wall['axis']]
    limits = {axis: [center-radius, center+radius] for axis, center in zip(radial, wall['center'])}
    for name, obj in state.items():
        if obj.get('shaft') != key:
            continue
        slot = measured[name]
        axis = slot['direction'][1]
        sign = 1 if slot['direction'][0] == '+' else -1
        chord = sqrt(radius**2-(slot['width']/2)**2)
        limits[axis][int(sign > 0)] = wall['center'][radial.index(axis)] + sign*chord
    for axis in radial:
        require(all(abs(a-b) <= EPS for a, b in zip(envelope[axis], limits[axis])),
                f'{key} 外圆或槽口与外形范围不一致')
    return radial


def _record_count(rows):
    return sum(1 + int('counterbore' in row) for row in rows.values()
               if row.get('entry_evidence') == 'record')


def _deposits(row, result):
    """Only offer individually verified material additions to the model comparison."""
    keys = {}
    for name, methods in row['control'].items():
        if methods != ['coat']:
            continue
        a, b = result['incoming'][name], result['outgoing'][name]
        require(a['center'] == b['center'] and a['axis'] == b['axis'],
                f'{name} 涂覆前后轴线不一致')
        require(a.get('entry_evidence') == b.get('entry_evidence'), f'{name} 涂覆后入口记录改变')
        obj = row['outgoing'][name]
        outside = obj['kind'] == 'shaft'
        amount = (number(b['diameter'])-number(a['diameter']))*(1 if outside else -1)/2
        lo, hi = bounds(obj['coating']['as_applied'], True)
        require(lo <= amount <= hi, f'{name} 实体半径变化未落在指定层厚范围内')
        key = (a['axis'], 'outer' if outside else 'inner', *a['center'])
        require(key not in keys, '同一圆柱重复涂覆')
        keys[key] = name
    return keys


def stage(route, stage_id, before, after, *, same_frame, intermediate=(), for_tap=None):
    """An evidence check only. Never turn a review result into manufacturing approval."""
    name = identifier(stage_id)
    plan = review(route)
    supply = {'parting': plan['parting']} if 'parting' in plan else {}
    row = next((item for item in plan['operations'] if item['id'] == name), None)
    if row is None:
        return dict(stage=name, units='mm', status='hold', released=False,
                    reason=plan.get('reason', '工序不存在'), **supply)
    op = next(item for item in route['operations'] if item['id'] == name)
    result = verify_stage(route.get('planes'), op, row, before, after, same_frame=same_frame,
                          intermediate=intermediate)
    if for_tap is not None and result['status'] == 'review_only':
        from process_tap_pilot import link
        try:
            result = link(plan, row, route, result, for_tap)
        except ValueError as exc:
            result.update(status='hold', reason=str(exc))
    return dict(result, **supply)


def verify_stage(planes, op, row, before, after, *, same_frame, intermediate=()):
    """Use the same checks for a single operation and a complete ordered run."""
    name = row['id']
    result = dict(stage=name, units='mm', status='hold', released=False)
    try:
        if row.get('profile') == 'panel':
            from process_panel_stage import verify
            result.update(verify(planes, row, before, after, same_frame, intermediate))
            return result
        require(row.get('profile') == 'bar' or intermediate in ((), []), '此类工序暂不接收中间读回')
        if row.get('profile') == 'cross':
            from process_cross_stage import verify
            result.update(verify(planes, row, before, after, same_frame))
            return result
        if row.get('profile') == 'ring':
            from process_ring_stage import verify
            result.update(verify(row, before, after, same_frame, op))
            return result
        if row.get('profile') == 'fork':
            from process_fork_stage import verify
            result.update(verify(row, before, after, same_frame))
            return result
        if row.get('profile') == 'blank':
            from process_blank_stage import verify
            result.update(verify(row, before, after, same_frame))
            return result
        if row.get('profile') == 'sheet':
            from process_sheet_stage import verify
            result.update(verify(row, before, after, same_frame))
            return result
        if row.get('profile') == 'angle':
            from process_angle_stage import verify
            result.update(verify(row, before, after, same_frame, op))
            return result
        if row.get('profile') == 'taper':
            from process_taper_stage import verify
            result.update(verify(planes, op, row, before, after, same_frame))
            return result
        if row.get('profile') == 'end_flat':
            from process_flat_stage import verify
            result.update(verify(row, before, after, same_frame))
            return result
        if row.get('profile') == 'bar':
            from process_turning_stage import verify
            result.update(verify(row, before, after, same_frame, intermediate))
            return result
        require(planes, '需提供平面与模型端面的对应关系')
        from process_removal import verify as verify_stock
        require(same_frame is True, '需要先确认相同的坐标系、方向和单位')
        result['incoming'] = _match(row['incoming'], planes, before)
        result['outgoing'] = _match(row['outgoing'], planes, after)
        deposits = _deposits(row, result)
        records, corrections = verify_stock(row, result['incoming'], result['outgoing'])
        delta = _compare(before, after, same_frame=same_frame, deposits=deposits,
                         corrections=corrections)
        if records:
            delta['actual'] = records
        result['geometry'] = delta
        require(not delta['issues'], '、'.join(delta['issues']))
        require(delta['before']['model_digest'] != delta['after']['model_digest']
                or delta['before']['config'] != delta['after']['config'], '两序模型及配置完全相同')
        require(_record_count(result['incoming'])
                == len(before['holes']), '来料有未对应的孔口记录')
        require(_record_count(result['outgoing'])
                == len(after['holes']), '本序有未对应的孔口记录')
        shifted = set()
        for axis, change in delta['envelope_changes'].items():
            for i, (x, y) in enumerate(zip(change['before'], change['after'])):
                if abs(x-y) > EPS:
                    shifted.add(('-+'[i])+axis)
        expected = {planes[k] for k, methods in row['control'].items() if 'face' in methods}
        for key, obj in row['outgoing'].items():
            if obj['kind'] != 'shaft':
                continue
            # An unrelated inside cut need not span the whole stock envelope.
            if key not in row['control'] and not any(
                    row['outgoing'][k].get('shaft') == key for k in row['control']):
                continue
            for side, scan in (('incoming', 'before'), ('outgoing', 'after')):
                radial = _shaft_envelope(key, row[side], result[side], delta[scan]['envelope'])
            if key in row['control']:
                for axis in radial:
                    expected.update(('-'+axis, '+'+axis))
            for controlled in row['control']:
                slot = row['outgoing'][controlled]
                if slot.get('shaft') == key:
                    expected.add(slot['direction'])
        require(shifted == expected, '外形变化与计划加工面不一致')
        for feature, a in result['incoming'].items():
            b = result['outgoing'][feature]
            if 'axis_to_floor' in a:
                # A later bore cut changes the span to the opposite bore wall.
                # It does not recut the slot floor or the two parallel sides.
                require(a['direction'] == b['direction'] and abs(a['width'] - b['width']) <= EPS
                        and abs(a['axis_to_floor'] - b['axis_to_floor']) <= EPS,
                        f'{feature} 槽底或侧壁出现计划以外的变化')
            if 'diameter' not in a:
                continue
            changed = set(row['control'].get(feature, [])) & {'bore', 'ream', 'grind_id', 'grind_od', 'turn', 'coat'}
            if changed:
                require(abs(b['diameter']-a['diameter']) > EPS, f'{feature} 没有可辨认的改径')
            else:
                remaining = dict(b)
                if 'counterbore' in row['control'].get(feature, []):
                    remaining.pop('counterbore', None)
                require(a == remaining, f'{feature} 非本序改径或移心，不应改变')
        actual = deepcopy(row['outgoing'])
        for key, obj in actual.items():
            if 'xy' in obj:
                obj['xy'] = result['outgoing'][key]['center']
        groups = _groups(op.get('groups', []), actual, row['control'], planes)
        require(all(a['circle']['uniform'] == b['circle']['uniform'] for a, b in zip(groups, row['groups'])),
                '实测分度与本序计划不一致')
        for actual_group, planned in zip(groups, row['groups']):
            if 'indexing' in planned:
                require([s['feature'] for s in actual_group['indexing']['stations']] ==
                        [s['feature'] for s in planned['indexing']['stations']],
                        '实测圆周孔顺序与计划不同')
        view_from = {}
        for key in row['control']:
            obj = row['outgoing'][key]
            if obj['kind'] == 'plane':
                view_from[key] = planes[key]
            if obj['kind'] == 'shaft' and 'shaft_view' in row:
                view_from[key] = planes[row['shaft_view']]
            if obj['kind'] == 'keyseat' and 'shaft' in obj:
                if 'shaft_view' in row:
                    view_from[key] = planes[row['shaft_view']]
            elif obj['kind'] == 'keyseat':
                obj = row['outgoing'][obj['bore']]
            if obj['kind'] == 'hole':
                view_from[key] = planes[obj['entry']]
        from process_texture import bind as bind_texture
        bind_texture(result, row)
        if 'diameter_fits' in row['fixture']:
            from process_diameter_fit import readback as read_fits
            result['diameter_fits'] = read_fits(row['fixture']['diameter_fits'], result['outgoing'])
        if 'surface_measurements' in row['fixture']:
            from process_surface import bind as bind_measurements
            result['surface_measurements'] = bind_measurements(
                row, after, delta['after']['envelope'], result['outgoing'])
        if 'slab' in row['fixture']:
            from process_milling import bind
            result.update(bind(row, before, after, delta))
        elif 'highlight' in row:
            from process_edges import edge_plan
            result['edge_plan'] = edge_plan(row, result['outgoing'], view_from, delta['after']['envelope'])
        if 'hole_coordinates' in op:
            import process_coordinates
            checked = process_coordinates.check(op['hole_coordinates'], actual, row['control'], planes)
            result['hole_coordinates'] = checked
            result['coordinate_edges'] = process_coordinates.bind(
                row, result['outgoing'], checked, delta['after']['envelope'])
        if 'ball_gauge' in op or any('breakthrough' in c for c in row['changes']):
            from process_through import bind
            result.update(bind(row, op, result['outgoing'], view_from, delta['after']['envelope']))
        if any('indexing' in g for g in groups):
            from process_index_view import index_edges
            result['index_edges'] = index_edges(row, result['outgoing'], view_from,
                                                delta['after']['envelope'])
        hints = _depth_views(row['outgoing'], result['outgoing'], row['control'])
        if hints:
            result['depth_views'] = hints
        if any('bind' in x for x in row['chains'].values()):
            from process_measurements import measure_chains
            result['measured_chains'] = measure_chains(op, row, result)
        result.update(status='review_only', control=row['control'], context_only=row['context_only'],
                      view_from=view_from,
                      changes=row['changes'], depths=row['depths'],
                      groups=groups, chains=row['chains'], fixture=row['fixture'],
                      locate=row['locate'], clamp=row['clamp'], inspect_from=row['inspect_from'])
    except ValueError as exc:
        result['reason'] = str(exc)
    return result
