"""Match each axial station to a single side of an annulus, preserving prior cuts."""
from process_chain import bounds, fmt, number, pair, require
from process_compare import _read, geometry_signature
from process_ring import changes, scan
from process_ring_travel import chord, travel


def _check(x, limits, label):
    lo, hi = bounds(limits)
    require(lo <= x <= hi, f'{label} {fmt(x)} mm 超出 {limits}')
    return fmt(x)


def _match(state, report):
    info = _read(report)[0]
    shape, patches = scan(report, info)
    key, = [k for k, v in state.items() if v['kind'] == 'ring']
    blank = state[key]
    require(shape['axis'] == blank['axis'], '来料环件轴向不符')
    ends = list(map(number, shape['ends']))
    outer, inner = (2*number(shape[k]) for k in ('outer', 'inner'))
    stock = dict(kind='ring', center=shape['center'], axis=shape['axis'],
                 ends=dict(zip(blank['ends'], shape['ends'])),
                 outside_diameter=_check(outer, blank['outside_diameter'], '来料外径'),
                 inside_diameter=_check(inner, blank['inside_diameter'], '来料内径'),
                 length=_check(ends[1]-ends[0], blank['length'], '环长'))
    features = {key: stock}
    expected = {v['side']: k for k, v in state.items() if k != key}
    require(set(expected) == set(shape['cuts']), '径向孔进刀侧不符，或存在漏加工、提前加工')
    for side, name in expected.items():
        spec, cut = state[name], shape['cuts'][side]
        diameter = 2*number(cut['radius'])
        origin = spec['along']['from']
        distance = abs(number(cut['station'])-number(stock['ends'][origin]))
        stop, _ = chord((outer, outer), (inner, inner), (diameter, diameter))
        features[name] = dict(kind='radial', section='ring', side=side, station=cut['station'],
                              axis=shape['axis'], end='to_bore', entry_evidence='route_only',
                              diameter=_check(diameter, spec['diameter'], '径向孔径'),
                              along={'from': origin, 'size': _check(distance, spec['along']['size'], '轴向孔位')},
                              center_wall=fmt((outer-inner)/2), full_exit_from_tangent=pair(stop))
    return info, features, shape, patches


def verify(row, before, after, same_frame, op):
    require(same_frame is True, '需确认环件前后模型处于同一坐标系和单位')
    a, old, prior, _ = _match(row['incoming'], before)
    b, new, shape, patches = _match(row['outgoing'], after)
    require(a['model_digest'] != b['model_digest'] or a['config'] != b['config'], '前后模型与配置相同')
    additions = changes(prior, shape)
    change, = row['changes']
    name = change['feature']
    item = new[name]
    side = item['side']
    require(set(additions) == {side}, '应只增加指定一侧的径向孔')
    step = dict(item, method=change['method'], method_source='route', feature=name)
    if 'index_station' in change:
        step['index_station'] = change['index_station']
    if 'radial_travel' in change:
        radii = [number(shape[k])*2 for k in ('outer', 'inner')]
        stock, = (v for v in new.values() if v['kind'] == 'ring')
        stations = {end: (abs(number(z)-number(item['station'])),)*2 for end, z in stock['ends'].items()}
        step['radial_travel'] = travel(op['steps'][0]['breakthrough'], bounds(row['outgoing'][name]['diameter']),
                                       (radii[0],)*2, (radii[1],)*2, stations=stations)
    result = dict(status='review_only', geometry=dict(before=a, after=b, actual=[step], issues=[]),
                  incoming=old, outgoing=new, view_from={name: side})
    for label in ('profile', 'fixture', 'control', 'changes', 'locate', 'clamp', 'inspect_from',
                  'context_only', 'groups', 'chains', 'depths'):
        result[label] = row[label]
    sig = {k: geometry_signature([patches[k], patches[side]]) for k in ('outer', 'inner')}
    record = dict(feature=name, shape=shape, side=side, surfaces=sig,
                  end=next(v['ends'].index(item['along']['from']) for v in row['incoming'].values()
                           if v['kind'] == 'ring'), highlight=bool(row.get('highlight')))
    result['ring_views'] = record
    return result
