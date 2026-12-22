"""Terminal clearance of a centered rectangular internal keyway in a circular recess."""
from process_chain import (bounds, fields, fmt, identifier, interval_add, interval_sub,
                           number, pair, require, sqrt_interval)
from process_groove_probe import root_clearance


def _slot(slot):
    choices = ('across_bore', 'depth', 'axis_to_floor')
    fields(slot, ('bore_diameter', 'width'), choices)
    chosen = [key for key in choices if key in slot]
    require(len(chosen) == 1, '槽底须按跨孔、理论径向深度或轴线至槽底距离中的一项确定')
    kind = chosen[0]
    diameter = bounds(slot['bore_diameter'], True)
    radius = tuple(d/2 for d in diameter)
    width = bounds(slot['width'], True)
    require(width[1] < diameter[0], '仅核对宽度小于内孔直径的居中直槽')
    value = bounds(slot[kind], True)
    if kind == 'across_bore':
        floor = interval_sub(value, radius)
        depth = interval_sub(value, diameter)
    elif kind == 'depth':
        floor = interval_add(value, radius)
        depth = value
    else:
        floor = value
        depth = interval_sub(value, radius)
    require(depth[0] > 0, '槽底须越过内孔的理论母线')
    half = tuple(w/2 for w in width)
    corner = tuple(sqrt_interval(f*f+b*b)[i] for i, (f, b) in enumerate(zip(floor, half)))
    return diameter, floor, corner, dict(basis=kind, width=pair(width), bore_diameter=pair(diameter),
                                         depth=pair(depth), axis_to_floor=pair(floor),
                                         corner_radius=pair(corner))


def _radius(value):
    limits = bounds(value)
    require(limits[0] >= 0, '槽根圆角不能为负')
    return limits


def _room(space, radius, height, gap):
    row = dict(wall_gap_lower=fmt(space), root_radius=pair(radius), checked=False)
    if height is not None:
        low, clear = root_clearance(space, height, radius[1], gap)
        row.update(checked=True, gap_lower=fmt(low), clear=clear)
    return row


def keyway_exit(data):
    fields(data, ('method', 'units', 'basis', 'slot', 'exit', 'envelope', 'side_gap', 'radial_gap'))
    require(data['method'] == 'keyway_exit' and data['units'] == 'mm', '键槽出口仅按 mm 核对')
    bore, floor, corner, slot = _slot(data['slot'])
    relief, envelope = data['exit'], data['envelope']
    require(isinstance(relief, dict) and relief.get('kind') in ('open_bore', 'annular'),
            '需说明是开口扩孔还是环形退刀槽')
    ring = relief['kind'] == 'annular'
    extra = ('width', 'shoulder_diameter', 'far_radius') if ring else ()
    fields(relief, ('kind', 'diameter', 'near_radius', 'max_offset', *extra))
    diameter = bounds(relief['diameter'], True)
    near = _radius(relief['near_radius'])
    offset = number(relief['max_offset'])
    fields(envelope, ('at', 'back', 'forward'))
    at = bounds(envelope['at'])
    back, forward = number(envelope['back']), number(envelope['forward'])
    gap, radial = number(data['side_gap']), number(data['radial_gap'])
    require(min(offset, back, forward, gap, radial) >= 0, '偏移、包络长度与净距须非负')
    # The offset can point directly at the most distant corner. The same
    # shift is not applied again to the keyway floor or either wall.
    free = (diameter[0]/2-corner[1]-offset, diameter[1]/2-corner[0]+offset)
    issues = []
    result = dict(method='keyway_exit', units='mm', basis=identifier(data['basis']),
                  scope='terminal_rectangular_envelope', status='hold', feasible=False,
                  released=False, applied=False, approved=False, slot=slot, exit_kind=relief['kind'],
                  exit_diameter=pair(diameter), max_offset=fmt(offset), radial_gap=fmt(radial),
                  side_gap=fmt(gap), radial_clearance=pair(free), issues=issues,
                  center_clearance_lower=fmt(diameter[0]/2-floor[1]-offset),
                  terminal_span=pair((at[0]-back, at[1]+forward)))
    walls = [('near', at[0]-back, near)]
    rise = (diameter[0]-bore[1])/2-offset
    if rise <= 0 or rise < near[1]:
        issues.append('invalid_near_wall')
    if ring:
        width = bounds(relief['width'], True)
        far = _radius(relief['far_radius'])
        shoulder = bounds(relief['shoulder_diameter'], True)
        rise = (diameter[0]-shoulder[1])/2-offset
        if rise <= 0 or rise < far[1]:
            issues.append('invalid_far_wall')
        flat_width = interval_sub(width, interval_add(near, far))
        if flat_width[0] <= 0:
            issues.append('no_flat_bottom')
        result.update(width=pair(width), flat_width=pair(flat_width), shoulder_diameter=pair(shoulder))
        walls.append(('far', width[0]-at[1]-forward, far))
    if free[0] <= 0 or free[0] < radial:
        issues.append('insufficient_corner_clearance')
    # Reduce the floor radius by the required radial margin. The extremal
    # corner then determines axial clearance to each tangent root quadrant.
    height = None if issues else free[0]-radial
    for side, space, radius in walls:
        room = _room(space, radius, height, gap)
        result[side] = room
        if space <= 0 or space < gap:
            issues.append(side+'_wall')
        elif room.get('clear') is False:
            issues.append(side+'_root')
    if issues:
        return dict(result, reason='键槽末端退让范围或圆角净距待复核')
    return dict(result, feasible=True, status='review_only')
