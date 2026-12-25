"""Check prismatic reliefs against a fixed blank and every registered cutting state."""
from process_chain import bounds, fmt, number, pair, require
from process_compare import _read
from process_intermediate import verify as verify_steps
from process_panel import changes, scan


def _check(value, limits, label):
    lo, hi = bounds(limits)
    require(lo <= value <= hi, f'{label} 实测 {fmt(value)} mm 超出 {limits}')


def _locate(shape, limits, planes, envelope):
    require(shape['form'] == limits['form'] and shape.get('normal') == limits['normal'],
            '实际保留侧、底面范围或加工侧与工序声明不符')
    for name in ('depth', 'web'):
        _check(number(shape[name]), limits[name], {'depth': '深度', 'web': '底厚'}[name])
    if 'radius' in limits:
        _check(number(shape['radius']), limits['radius'], '内圆角')
    require(set(shape['spans']) == set(limits['dimensions']), '侧壁方向与计划不一致')
    dimensions = {}
    for axis, spec in limits['dimensions'].items():
        a, b = map(number, envelope[axis])
        x, y = map(number, shape['spans'][axis])
        width = y-x
        distances = x-a, b-y
        high = int(planes[spec['origin']][0] == '+')
        shift = (distances[high]-distances[1-high])/2
        position = dict(origin_side=high)
        if 'wall_positions' in spec:
            near, far = distances[high], distances[high]+width
            _check(near, spec['wall_positions'][0], axis+' 向近壁位置')
            _check(far, spec['wall_positions'][1], axis+' 向远壁位置')
            position.update(wall_positions=pair((near, far)))
            if 'opposite_margin' in spec:
                _check(distances[1-high], spec['opposite_margin'], axis+' 向对侧边距')
                position['opposite_margin'] = fmt(distances[1-high])
        elif 'margin' in spec:
            _check(distances[high], spec['margin'], axis+' 向单边定位')
        elif 'near_from_center' in spec:
            near = distances[high]-(b-a)/2
            _check(near, spec['near_from_center'], axis+' 向中点到近壁')
            position['near_from_center'] = fmt(near)
        else:
            _check(shift, spec['center_shift'], axis+' 向中心偏移')
        _check(width, spec['width'], axis+' 向宽度')
        _check(shift, spec['center_range'], axis+' 向两壁中点')
        if 'median_check' in spec:
            _check(shift, spec['median_check']['available'], axis+' 向中面偏移')
        for d, interval in zip(distances, spec['margins']):
            _check(d, interval, axis+' 向边距')
        dimensions[axis] = dict(origin=spec['origin'], width=fmt(width),
                                margins=pair(distances), center_shift=fmt(shift), **position)
    return dict(shape, dimensions=dimensions)


def _match(planes, state, report):
    info = _read(report)[0]
    shape, patches = scan(report, info)
    env = info['envelope']
    measured = {k: dict(end=v, coordinate=env[v[1]][int(v[0] == '+')]) for k, v in planes.items()}
    for name, obj in state.items():
        if obj['kind'] == 'panel':
            measured[name] = _locate(shape, obj, planes, env)
        elif 'from' in obj:
            a, b = measured[name]['coordinate'], measured[obj['from']]['coordinate']
            _check(abs(number(a)-number(b)), obj['size'], name+' 料厚或外形')
    require(bool(patches) == (len(measured) > len(planes)), '方料上存在未声明或提前出现的切除区')
    return info, measured, patches


def _transition(row, before, after):
    step, = row['changes']
    name = step['feature']
    require(all(before[k] == after[k] for k in before if k != name), '未指定的板料外表面发生变化')
    original = before.get(name, dict(form='block'))
    finished = after[name]
    delta = changes(original, finished)
    require(number(delta['depth']) > 0 or any(number(t) for sides in delta['walls'].values() for t in sides)
            or number(delta.get('radius_change', 0)) != 0, '本步没有实际切除')
    actual = dict(feature=name, method=step['method'], method_source='route',
                  form=finished['form'], depth=finished['depth'], web=finished['web'],
                  dimensions=finished['dimensions'], removed=delta)
    tool = step.get('tool', {})
    if 'radius' in finished:
        actual['radius'] = finished['radius']
    if 'swept_width' in tool:
        # Both directions of a pocket were finished with the same cutter.
        # Separate width checks can admit two mutually exclusive diameters.
        low, high = bounds(tool['diameter'])
        for axis, limits in tool['swept_width'].items():
            width = number(finished['dimensions'][axis]['width'])
            _check(width, limits, axis+' 向刀心间距反算宽度')
            a, b = bounds(tool['center_spacing'][axis])
            possible = (a-width, b-width) if finished['form'] == 'land' else (width-b, width-a)
            low, high = max(low, possible[0]), min(high, possible[1])
            require(low <= high, '各方向实测宽度与同一把刀的实际刀心间距不能同时成立')
        actual['compatible_diameter'] = pair((low, high))
    return [actual]


def verify(planes, row, before, after, same_frame, intermediate):
    require(same_frame is True, '台阶、槽或型腔需先确认相同坐标系、方向和单位')
    a, old, _ = _match(planes, row['incoming'], before)
    b, new, patches = _match(planes, row['outgoing'], after)
    require(a['model_digest'] != b['model_digest'] or a['config'] != b['config'], '前后模型与配置相同')

    def match(state, report):
        return _match(planes, state, report)[:2]

    records, steps = verify_steps(row, old, new, a, b, intermediate,
                                  match=match, transition=_transition)
    key, = row['control']
    result = dict(status='review_only', geometry=dict(before=a, after=b, actual=records, issues=[]),
                  incoming=old, outgoing=new, view_from={key: new[key]['normal']})
    for label in ('profile', 'fixture', 'control', 'changes', 'locate', 'clamp', 'inspect_from',
                  'context_only', 'groups', 'chains', 'depths'):
        result[label] = row[label]
    if steps:
        result['intermediate'] = steps
    from process_panel_view import bind
    bind(result, row, patches)
    return result
