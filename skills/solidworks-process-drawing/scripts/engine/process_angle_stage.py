"""Match a cut-to-length angle to its declared section and local entry surface."""
from process_angle import changes, scan
from process_chain import bounds, fmt, number, pair, require
from process_compare import _read


def _check(value, limits, label):
    a, b = bounds(limits)
    require(a <= value <= b, f'{label} 实测 {fmt(value)} mm 超出 {limits}')
    return fmt(value)


def _stock(spec, shape, env):
    x = shape['width_axis']
    require(x == spec['width_axis'], '下料方向与实际截面不符')
    width = _check(number(env[x][1])-number(env[x][0]), spec['width'], '下料宽度')
    require(('root_radius' in spec) == ('root_radius' in shape), '角形料内根圆角与来料声明不符')
    root = {}
    if 'root_radius' in shape:
        root['root_radius'] = _check(number(shape['root_radius']), spec['root_radius'], '内根半径')
    planes = dict(zip(spec['sides'], env[x]))
    legs = {}
    for z, leg in shape['legs'].items():
        plan = spec['legs'][z]
        y, = shape['legs'].keys()-{z}
        other = shape['legs'][y]
        require(plan['normal'] == leg['normal'], '翼板方向与型材实面不符')
        tip = env[y][other['high']]
        length = _check(abs(number(tip)-number(other['outer'])), plan['length'], z+' 翼全长')
        thick = _check(number(leg['thickness']), plan['thickness'], z+' 翼厚度')
        planes.update({plan['inner']: leg['inner'], plan['outer']: leg['outer'], plan['tip']: tip})
        legs[z] = dict(length=length, thickness=thick, normal=leg['normal'])
        if root:
            legs[z].update(tangent=other['tangent'], tip=tip)
    return dict(planes=planes, width=width, width_axis=x, legs=legs, ends=env[x], **root)


def _item(spec, cut, stock, cuts):
    z, x = spec['axis'], stock['width_axis']
    y, = stock['legs'].keys()-{z}
    planes = stock['planes']
    actual = dict(cut, thickness=stock['legs'][z]['thickness'], section='angle',
                  width_axis=x, width=stock['width'])
    if cut['kind'] == 'bore':
        require(cut.get('entry', spec['normal']) == spec['normal'], '钻孔实际入口与进刀面相反')
        actual.update(diameter=_check(2*number(cut['radius']), spec['diameter'], '通孔直径'),
                      entry_evidence='record' if 'entry' in cut else 'route_only')
    else:
        _check(number(cut['radius']), spec['radius'], '缺口或外圆角半径')
    for label, axis in (('across', x), ('along', y)):
        if label in spec:
            reference = spec[label]['from']
            value = abs(number(cut['center'][axis])-number(planes[reference]))
            actual[label] = {'from': reference, 'size': _check(value, spec[label]['size'],
                                                               axis+' 向中心位置')}
    if 'root_radius' in stock:
        leg = stock['legs'][z]
        station = cut['center'][y] if cut['kind'] == 'bore' else leg['tip']
        gap = abs(number(station)-number(leg['tangent']))-number(cut['radius'])
        require(gap > 0, '加工轮廓进入内根过渡区')
        actual.update(root_radius=stock['root_radius'], root_clearance_mm=fmt(gap))
    if cut['kind'] == 'notch':
        axis_position = number(cut['center'][x])
        radius = number(cut['radius'])
        # The width is oriented by the two named cut ends, never by the
        # smallest and largest coordinate across unrelated directions.
        lo, hi = map(number, stock['ends'])
        corner = number(cuts.get(z+'.corners', {}).get('radius', 0))
        actual['remaining_mm'] = pair((axis_position-radius-lo-corner, hi-axis_position-radius-corner))
    return actual


def _match(state, report):
    info = _read(report)[0]
    shape, patches = scan(report, info)
    key, = [k for k, item in state.items() if item['kind'] == 'angle']
    stock = _stock(state[key], shape, info['envelope'])
    measured = {key: stock}
    recipe = {v['axis']+'.'+v['form']: name for name, v in state.items() if name != key}
    require(set(recipe) == set(shape['cuts']), '角形料存在漏加工、额外加工或提前加工')
    for tag, name in recipe.items():
        measured[name] = _item(state[name], shape['cuts'][tag], stock, shape['cuts'])
    return info, measured, shape, patches


def verify(row, before, after, same_frame, op):
    require(same_frame is True, '需先确认角形料前后模型使用相同坐标系和单位')
    a, old, prior, _ = _match(row['incoming'], before)
    b, new, shape, patches = _match(row['outgoing'], after)
    require(a['model_digest'] != b['model_digest'] or a['config'] != b['config'], '前后模型与配置相同')
    require(a['envelope'] == b['envelope'], '下料或外形与局部加工同时变化')
    additions = changes(prior, shape)
    change, = row['changes']
    name = change['feature']
    spec = row['outgoing'][name]
    require(set(additions) == {spec['axis']+'.'+spec['form']}, '实体变化与本序加工不一致')
    step = dict(new[name], method=change['method'], method_source='route', feature=name,
                side_area_mm2=shape['side_area_mm2'])
    if 'guide' in change:
        from process_angle_guide import guidance
        key, = [k for k, v in row['incoming'].items() if v['kind'] == 'angle']
        step['guide'] = guidance(op['steps'][0]['guide'], spec, row['incoming'][key],
                                 measured=new[key], hole=new[name])
    result = dict(status='review_only', geometry=dict(before=a, after=b, actual=[step], issues=[]),
                  incoming=old, outgoing=new, view_from={name: spec['normal']})
    for label in ('profile', 'fixture', 'control', 'changes', 'locate', 'clamp', 'inspect_from',
                  'context_only', 'groups', 'chains', 'depths'):
        result[label] = row[label]
    from process_angle_view import bind
    bind(result, row, shape, patches)
    return result
