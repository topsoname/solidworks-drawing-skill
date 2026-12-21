"""Measure two separate lug bores and carry their base datum through final facing."""
from process_chain import bounds, fmt, number, pair, require, sqrt_interval
from process_compare import _read
from process_fork import _sign, blank, changes, scan


def _check(n, band, label):
    low, high = bounds(band)
    require(low <= n <= high, f'{label} {fmt(n)} mm 超出 {band}')
    return fmt(n)


def _size(values):
    return number(values[1])-number(values[0])


def _match(state, report):
    info = _read(report)[0]
    require(not info['source_issues'] and not info['unsupported_faces'], '原始报告或表面仍待核实')
    key, = [k for k, v in state.items() if v['kind'] == 'fork_stock']
    spec = state[key]
    x, y, z = spec['length_axis'], spec['width_axis'], spec['height_axis']
    stock = dict(kind='fork_stock', section='fork', length_axis=x, width_axis=y, height_axis=z)
    for k, axis in [('length', x[1]), ('width', y), ('height', z[1])]:
        stock[k] = _check(_size(info['envelope'][axis]), spec[k], f'外形 {axis}')
    features = {key: stock}
    if 'deck' not in spec:
        return info, features, *blank(report, info)
    shape, patches = scan(report, info)
    require((x, y, z) == (shape['length'], shape['width_axis'], shape['height']), '叉形件定向与实际面不符')
    stock['deck'] = _check(number(shape['deck'])-number(shape['bottom']), spec['deck'], '底板厚度')
    stock['lug_length'] = _check(number(shape['end'])-number(shape['shoulder']), spec['lug_length'], '耳板长度')
    stock['walls'] = {side: _check(_size(item['span']), spec['walls'][side], f'{side} 厚度')
                      for side, item in shape['lugs'].items()}
    rounded = sorted(k for k, v in shape['lugs'].items() if v['tangent'] < shape['top'])
    require(rounded == sorted(spec['rounded']), '耳板圆头的侧别或加工时序不符')
    stock.update(rounded=rounded, bottom_coordinate=fmt(number(shape['bottom'])*_sign(z)))
    ports = {v['port']: k for k, v in state.items() if k != key}
    missing = sorted(ports.keys()-shape['bores'].keys())
    early = sorted(shape['bores'].keys()-ports.keys())
    require(not missing and not early, '，'.join(s for s in (
        f'缺少孔壁 {missing}' if missing else '', f'提前或额外开孔 {early}' if early else '') if s))
    for port, name in ports.items():
        wall, obj = shape['bores'][port], state[name]
        entry = z if port == 'pad' else port
        require(wall.get('entry', entry) == entry, f'{name} 实际入口与计划侧别不符')
        center = wall['center']
        along = number(shape['end'])-_sign(x)*number(center[x[1]])
        if port == 'pad':
            dim = 'from_low_side'
            value = number(center[y])-number(shape['across'][0])
        else:
            dim = 'from_bottom'
            value = _sign(z)*number(center[z[1]])-number(shape['bottom'])
        features[name] = dict(kind='fork_bore', section='fork', port=port, entry=entry, axis=wall['axis'],
                              center=center, span=wall['span'], wall_mm=fmt(_size(wall['span'])),
                              entry_evidence='record' if 'entry' in wall else 'route_only',
                              diameter=_check(number(wall['diameter']), obj['diameter'], name+' 孔径'),
                              from_end=_check(along, obj['from_end'], name+' 距端面'),
                              **{dim: _check(value, obj[dim], name+' 距侧面' if port == 'pad' else name+' 孔高')})
    return info, features, shape, patches


def verify(row, before, after, same_frame):
    require(same_frame is True, '需确认叉形件坐标、方向和单位相同')
    a, old, prior, _ = _match(row['incoming'], before)
    b, new, shape, patches = _match(row['outgoing'], after)
    require((a['model_digest'], a['config']) != (b['model_digest'], b['config']), '前后模型及配置相同')
    change, = row['changes']
    name = change['feature']
    expected = {k: change[k] for k in ('cut', 'port') if k in change}
    require(changes(prior, shape) == [expected], '前后几何变化不只对应本序加工')
    step = dict(new[name], feature=name, method=change['method'], method_source='route')
    if change['cut'] == 'face_bottom':
        shift = number(shape['bottom'])-number(prior['bottom'])
        step['removed_mm'] = _check(shift, change['remove'], '铣底余量')
        step['shifted_heights'] = {}
        for key in change['shifted_heights']:
            first, last = old[key]['from_bottom'], new[key]['from_bottom']
            require(number(first)-number(last) == shift, '底面变化与耳孔高度不一致')
            step['shifted_heights'][key] = dict(before=first, after=last)
        for key, item in new.items():
            if item.get('port') == 'pad':
                require(number(old[key]['wall_mm'])-number(item['wall_mm']) == shift, '底孔区间未随铣底缩短')
                step['pad_wall_mm'] = dict(before=old[key]['wall_mm'], after=item['wall_mm'])
    pair_centers = [v['center'] for k, v in shape['bores'].items() if k != 'pad']
    if len(pair_centers) == 2:
        left, right = pair_centers
        sq = sum((number(left[k])-number(right[k]))**2 for k in left)
        step['axis_offset_mm'] = pair(sqrt_interval(sq))
        if 'max_axis_offset' in change:
            require(sq <= number(change['max_axis_offset'])**2, '两耳孔心实测偏移超限')
    result = dict(status='review_only', geometry=dict(before=a, after=b, actual=[step], issues=[]),
                  incoming=old, outgoing=new, view_from={name: change['entry']})
    for k in ('profile', 'fixture', 'control', 'changes', 'locate', 'clamp', 'inspect_from',
              'context_only', 'groups', 'chains', 'depths'):
        result[k] = row[k]
    from process_fork_view import bind
    bind(result, row, shape, patches)
    return result
