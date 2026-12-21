"""Bind the plan to two aligned stage scans. Supports straight through bores and simple stock."""
from copy import deepcopy
from math import dist

from process_chain import bounds, identifier, number, require
from process_compare import AXES, EPS, _read, compare
from process_route import review, _groups


def _in_range(value, limits, label):
    lo, hi = bounds(limits)
    # EPS is for matching only. Do not silently widen a manufacturing limit.
    require(lo <= number(value) <= hi, f'{label} 读回 {value} 不在 {limits} mm 内')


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
        require(obj['end'] == 'through' and not {'thread', 'counterbore'}.intersection(obj),
                f'{name} 盲孔或复合层需逐层复核')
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
    require(all(abs(a-b) <= EPS for a, b in zip(c['span'], envelope[axis])),
            f'{name} 未覆盖指定的两端')
    require(c['complete'] or 'keyseat_candidate' in c, f'{name} 的圆柱面不完整')
    _in_range(c['diameter'], obj['diameter'], name+' 直径')
    return n, c


def _mouths(report, obj, plane, wall, envelope):
    """A full wall does not establish the process direction. Check hole evidence separately."""
    axis = AXES.index(plane[1])
    high = int(plane[0] == '+')
    expected = envelope[plane[1]][high]
    match = []
    for record in report['holes']:
        point = record.get('entry')
        if not isinstance(point, list) or len(point) != 3:
            continue
        other = [point[i] for i in range(3) if i != axis]
        if dist(other, wall['center']) <= EPS and abs(point[axis]-expected) <= EPS:
            match.append(record)
    if not match:
        return 'route_only'
    require(len(match) == 1, '入口有多个孔记录')
    hole = match[0]
    require(hole.get('bore_through') is True and hole.get('kind') == 'plain',
            '孔口记录与单层通孔不一致')
    direction = hole.get('axis')
    expected_axis = [0., 0., 0.]
    expected_axis[axis] = 1.-2*high
    require(isinstance(direction, list) and len(direction) == 3 and dist(direction, expected_axis) <= 1e-6,
            '进刀方向与孔轴不一致')
    require(hole.get('diameter') is not None, '孔记录无直径')
    _in_range(hole['diameter'], obj['diameter'], '孔口记录直径')
    return 'record'


def _match(state, planes, report):
    info, stations, cylinders = _read(report)
    env = info['envelope']
    result, used, keyed = {}, set(), {}
    # Each supported blank has six box faces or two sleeve ends. A verified straight
    # through keyseat contributes its floor and two side walls. Extra pockets must not pass.
    ends = 2 if any(x['kind'] == 'shaft' for x in state.values()) else 6
    slots = sum(x['kind'] == 'keyseat' for x in state.values())
    require(sum(stations.values()) == ends + 3*slots, '出现额外或缺失的平面，需核对槽或局部台阶')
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
                record['entry_evidence'] = _mouths(report, obj, planes[obj['entry']], wall, env)
            if 'keyseat_candidate' in wall:
                keyed[name] = wall['keyseat_candidate']
            result[name] = record
    require(len(used) == len(cylinders), '有计划以外的圆柱，检查后序孔是否提前出现')
    for name, slot in state.items():
        if slot['kind'] != 'keyseat':
            continue
        evidence = keyed.pop(slot['bore'], None)
        require(evidence and evidence['direction'] == slot['direction'], f'{name} 的实际槽向或轮廓不符')
        _in_range(evidence['width'], slot['width'], name+' 槽宽')
        _in_range(evidence['across_bore'], slot['across_bore'], name+' 跨孔尺寸')
        result[name] = evidence
    require(not keyed, '模型有未列入本序或来料的键槽')
    return result


def stage(route, stage_id, before, after, *, same_frame):
    """An evidence check only. Never turn a review result into manufacturing approval."""
    name = identifier(stage_id)
    plan = review(route)
    result = dict(stage=name, units='mm', status='hold', released=False)
    try:
        row = next((item for item in plan['operations'] if item['id'] == name), None)
        require(row is not None, plan.get('reason', '工序不存在'))
        require('planes' in route, '需提供平面与模型端面的对应关系')
        planes = route['planes']
        delta = compare(before, after, same_frame=same_frame)
        result['geometry'] = delta
        require(not delta['issues'], '、'.join(delta['issues']))
        require(delta['before']['model_digest'] != delta['after']['model_digest']
                or delta['before']['config'] != delta['after']['config'], '两序模型及配置完全相同')
        result['incoming'] = _match(row['incoming'], planes, before)
        result['outgoing'] = _match(row['outgoing'], planes, after)
        require(sum(x.get('entry_evidence') == 'record' for x in result['incoming'].values())
                == len(before['holes']), '来料有未对应的孔口记录')
        require(sum(x.get('entry_evidence') == 'record' for x in result['outgoing'].values())
                == len(after['holes']), '本序有未对应的孔口记录')
        shifted = set()
        for axis, change in delta['envelope_changes'].items():
            for i, (x, y) in enumerate(zip(change['before'], change['after'])):
                if abs(x-y) > EPS:
                    shifted.add(('-+'[i])+axis)
        expected = {planes[k] for k, methods in row['control'].items() if 'face' in methods}
        for key, methods in row['control'].items():
            if not set(methods).intersection(('turn', 'grind_od')):
                continue
            # Turning changes both radial extrema, not either end face.
            for side in ('incoming', 'outgoing'):
                wall = result[side][key]
                envelope = delta['before' if side == 'incoming' else 'after']['envelope']
                radial = [axis for axis in AXES if axis != wall['axis']]
                for axis, center in zip(radial, wall['center']):
                    radius = wall['diameter'] / 2
                    require(all(abs(a-b) <= EPS for a, b in
                                zip(envelope[axis], (center-radius, center+radius))),
                            f'{key} 外圆与外形范围不一致')
                    expected.update(('-'+axis, '+'+axis))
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
            changed = set(row['control'].get(feature, [])) & {'bore', 'ream', 'grind_od', 'turn'}
            if changed:
                require(abs(b['diameter']-a['diameter']) > EPS, f'{feature} 没有可辨认的改径')
            else:
                require(a == b, f'{feature} 非本序改径或移心，不应改变')
        actual = deepcopy(row['outgoing'])
        for key, obj in actual.items():
            if 'xy' in obj:
                obj['xy'] = result['outgoing'][key]['center']
        op = next(item for item in route['operations'] if item['id'] == name)
        groups = _groups(op.get('groups', []), actual, row['control'])
        require(all(a['circle']['uniform'] == b['circle']['uniform'] for a, b in zip(groups, row['groups'])),
                '实测分度与本序计划不一致')
        view_from = {}
        for key in row['control']:
            obj = row['outgoing'][key]
            if obj['kind'] == 'plane':
                view_from[key] = planes[key]
            if obj['kind'] == 'keyseat':
                obj = row['outgoing'][obj['bore']]
            if obj['kind'] == 'hole':
                view_from[key] = planes[obj['entry']]
        result.update(status='review_only', control=row['control'], context_only=row['context_only'],
                      view_from=view_from,
                      changes=row['changes'], depths=row['depths'],
                      groups=groups, chains=row['chains'], fixture=row['fixture'],
                      locate=row['locate'], clamp=row['clamp'], inspect_from=row['inspect_from'])
    except ValueError as exc:
        result['reason'] = str(exc)
    return result
