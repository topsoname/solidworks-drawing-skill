"""Rectangular OD grooves between two retained lands. Dimensions come from physical flanks."""
from process_chain import bounds, fields, fmt, identifier, number, pair, require


def control_face(change):
    """Separate the actual positioning dimension from the order of physical flanks."""
    if 'far_shoulder' not in change:
        return change.get('shoulder', change['feature'])
    near, far = change['shoulder'], change['far_shoulder']
    face = change.get('position_face', near)
    require(face in (near, far) and near != far, '槽定位终点须为该槽指定的近壁或远壁')
    return face


def cut(bar, name, step, term):
    from process_route import _allowance
    fields(step, ('method', 'feature', 'source', 'retain', 'land', 'near', 'far', 'from',
                  'size', 'width', 'diameter', 'max_offset'), ('allowance', 'to'))
    source, keep, land, near, far, ref = (identifier(step[k]) for k in
                                        ('source', 'retain', 'land', 'near', 'far', 'from'))
    require(source in bar.journals, '外圆槽需要已有轴段')
    i = bar.journals.index(source)
    left, right = bar.faces[i:i+2]
    require(keep in (left, right), '需指定原轴段保留在哪一端')
    require(ref in bar.faces, '车槽定位需引用现有端面或轴肩')
    created = {name, land, near, far}
    require(len(created) == 4 and not created.intersection(bar.faces+bar.journals+[bar.bore]),
            '槽底、两侧壁和分出的原外圆不能重名')
    target = identifier(step.get('to', near))
    require(target in (near, far), '槽定位终点须为该槽指定的近壁或远壁')
    # A datum may lie beyond the stock segment, including the previous groove flank.
    forwards = bar.faces.index(ref) <= i
    bar.faces[i+1:i+1] = [near, far] if forwards else [far, near]
    bar.journals[i:i+1] = [source, name, land] if keep == left else [land, name, source]
    position = bar._write_station(target, step, term)
    if 'to' in step:
        position['position_face'] = target
    token = term+'.width'
    bar.ranges[token] = bounds(step['width'], True)
    other = near if target == far else far
    bar.position[other] = bar.position[target].copy()
    # The width runs from near to far. Locating far reverses its coefficient
    # only for the dependent near wall, never for the controlled dimension.
    bar.position[other][token] = (1 if forwards else -1) * (1 if target == near else -1)
    # Both pieces are the same uncut OD including its prior offset history.
    bar.diameters[land] = bar.diameters[source]
    bar.offsets[land] = dict(bar.offsets[source])
    stock = _allowance(pair(bar.diameters[source]), step['diameter'], step, False)
    bar.diameters[name] = bounds(step['diameter'], True)
    bar.offsets[name] = dict(bar.offsets[source])
    bar.offsets[name][term] = number(step['max_offset'])
    transfer = {}
    moved = []
    for key, bevel in bar.chamfers.items():
        if bevel['source'] == source and bevel['end'] != keep:
            bevel['source'] = land
            moved.append(key)
    if moved:
        transfer['carried_chamfers'] = moved
    return dict(source=source, retain=keep, land=land, shoulder=near, far_shoulder=far,
                width_term=token, width=pair(bar.ranges[token]),
                direction=('+' if forwards else '-')+bar.axis, **position, **stock, **transfer)


def measure(change, prior, outgoing, record):
    near, far = change['shoulder'], change['far_shoulder']
    source, land = change['source'], change['land']
    original = prior[source]
    for name in (source, land):
        wall = outgoing[name]
        require(all(wall[key] == original[key] for key in ('axis', 'diameter', 'center')),
                f'{name} 车槽后保留外圆直径或轴心发生变化')
    sign = 1 if change['direction'][0] == '+' else -1
    x, y, z = (number(outgoing[k]['coordinate']) for k in (near, far, change['reference']))
    width = sign*(y-x)
    lo, hi = bounds(change['width'], True)
    to = control_face(change)
    require(lo <= width <= hi and record['face'] == to and
            sign*((x if to == near else y)-z) == number(record['size']),
            f'{near} 至 {far} 槽宽或轴向起算方向不符')
    record.update(far_shoulder=far, width=fmt(width), direction=change['direction'],
                  original_od=fmt(number(original['diameter'])), lands=[source, land])
