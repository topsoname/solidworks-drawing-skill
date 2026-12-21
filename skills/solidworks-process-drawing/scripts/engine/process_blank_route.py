"""Flat strip orientation, retained sides and one simultaneous blanking station."""
from process_chain import bounds, fields, fmt, identifier, number, pair, require
from process_projection import DIRECTIONS, _negative


def initial(stock):
    from process_sheet_route import initial as plate
    require(len(stock) == 1, '一次只核对一个条料工位')
    key, = stock
    given = stock[key]
    fields(given, ('kind', 'normal', 'feed', 'width_direction', 'ends', 'sides',
                   'skins', 'length', 'width', 'thickness'))
    spec = dict(given)
    feed = identifier(spec.pop('feed'))
    require(feed in DIRECTIONS, '送料方向应取有向主轴')
    spec.update(kind='sheet', fixed_normal=spec.pop('normal'), return_normal=_negative(feed))
    state = plate({key: spec})
    state[key]['feed'] = feed
    return state


def station(sheet, step, inspect, count):
    fields(step, ('method', 'feature', 'entry', 'along', 'across', 'edges_kept'),
           ('outer_length', 'net_area', 'ligaments'))
    refs = step['edges_kept']
    require(isinstance(refs, list) and all(s in sheet['ends']+sheet['sides'] for s in refs)
            and len(set(refs)) == len(refs), '需明确保留的条料原边，整周冲裁时填空列表')
    result = dict(entry=step['entry'], edges_kept=sorted(refs))
    if 'ligaments' in step:
        from process_ligament import limits
        result['ligaments'] = limits(step['ligaments'], count)
    for axis, names, dim in (('along', 'ends', 'length'), ('across', 'sides', 'width')):
        plan = step[axis]
        fields(plan, ('from', 'offset', 'span'))
        face = identifier(plan['from'])
        require(face in sheet[names] and face in inspect, '落料外接范围的起点或检验方向不符')
        offset, size = bounds(plan['offset']), bounds(plan['span'], True)
        stock = bounds(sheet[dim], True)
        # Span and offset are acceptance bands. Validate actual containment at the stage.
        require(offset[0] >= 0 and offset[0]+size[0] <= stock[1],
                '落料位置或跨度与条料范围不符')
        other = next(k for k in sheet[names] if k != face)
        if face in refs:
            require(offset[0] == 0, '保留起始原边时偏距必须允许零')
        if other in refs:
            farthest = size[1]+(0 if face in refs else offset[1])
            require(farthest >= stock[0], '保留另一侧原边时跨度无法到达该边')
        result[axis] = {'from': face, 'offset': pair(offset), 'span': pair(size)}
    for name in ('outer_length', 'net_area'):
        if name in step:
            result[name] = pair(bounds(step[name], True))
    # A closed path must cover each projected span in both directions.
    # Its length bounds the norm of the two total coordinate variations.
    x, y = [bounds(result[k]['span']) for k in ('along', 'across')]
    if 'outer_length' in result:
        high = bounds(result['outer_length'])[1]
        require(high**2 >= 4*(x[0]**2+y[0]**2), '整圈外周长不足以包围两向跨度，核对单位、漏边或半周长')
    if 'net_area' in result:
        low = bounds(result['net_area'])[0]
        require(low <= x[1]*y[1], '净面积大于落料的外接矩形')
    return result


def cutting(data):
    fields(data, ('basis', 'shear_mpa', 'factor'))
    strength, factor = (number(data[k]) for k in ('shear_mpa', 'factor'))
    require(strength > 0 and factor > 0, '须明确正的抗剪强度和计算系数')
    return dict(basis=identifier(data['basis']), shear_mpa=fmt(strength), factor=fmt(factor))
