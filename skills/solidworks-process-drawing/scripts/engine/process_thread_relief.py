"""Check an explicitly specified annular thread relief. No thread or CNC defaults."""
from process_chain import (bounds, fields, fmt, interval_add, interval_sub, number,
                           pair, require)
from process_groove_probe import root_clearance


def _nonnegative(raw):
    limits = bounds(raw)
    require(limits[0] >= 0, '圆角半径和无效长度不能为负')
    return limits


def _distance(land, floor, external):
    delta = interval_sub(land, floor) if external else interval_sub(floor, land)
    return delta[0]/2, delta[1]/2


def _walls(groove):
    fields(groove, ('diameter', 'width', 'near_radius', 'far_radius'),
           ('near_wall', 'far_wall', 'required_depth'))
    require(('near_wall' in groove) != ('far_wall' in groove), '须指定近壁或远壁相对入口的位置，另一侧由槽宽确定')
    width = bounds(groove['width'], True)
    if 'near_wall' in groove:
        near = bounds(groove['near_wall'], True)
        far = interval_add(near, width)
    else:
        far = bounds(groove['far_wall'], True)
        near = interval_sub(far, width)
        require(near[0] > 0, '退刀槽可能越过螺纹入口')
    return near, far, width


def _rooms(profile, near, far, width):
    # Coordinates increase from the thread entry towards the shoulder.
    # When a wall is actually used as zero, its position cancels exactly.
    at = bounds(profile['at'])
    origin = profile['origin']
    require(origin in ('entry', 'near_wall', 'far_wall'), '未识别的退刀包络起算面')
    if origin == 'entry':
        return interval_sub(at, near), interval_sub(far, at)
    if origin == 'near_wall':
        return at, interval_sub(width, at)
    return interval_add(width, at), (-at[1], -at[0])


def _span(data, near, issues):
    fields(data, ('entry_loss', 'end_loss', 'minimum'))
    loss = interval_add(_nonnegative(data['entry_loss']), _nonnegative(data['end_loss']))
    span = interval_sub(near, loss)
    target = number(data['minimum'])
    require(target > 0, '需给定正的完整牙段最小长度')
    ok = span[0] >= target
    if not ok:
        issues.append('扣除入口和收尾无效段后不能保证完整牙长度')
    return dict(unusable=pair(loss), available=pair(tuple(max(0, v) for v in span)),
                minimum=fmt(target), sufficient=ok)


def thread_relief(spec):
    fields(spec, ('method', 'units', 'side', 'land_diameter', 'shoulder_diameter', 'groove',
                  'envelope', 'side_gap', 'radial_gap'), ('full_thread',))
    require(spec['method'] == 'thread_relief' and spec['units'] == 'mm', '退刀槽仅按 mm 核对')
    require(spec['side'] in ('external', 'internal'), '须明确外螺纹或内螺纹')
    external = spec['side'] == 'external'
    g, tool = spec['groove'], spec['envelope']
    near, far, width = _walls(g)
    land, shoulder = (bounds(spec[k], True) for k in ('land_diameter', 'shoulder_diameter'))
    floor = bounds(g['diameter'], True)
    depth = _distance(land, floor, external)
    far_depth = _distance(shoulder, floor, external)
    a, b = (_nonnegative(g[k]) for k in ('near_radius', 'far_radius'))
    fields(tool, ('origin', 'at', 'diameter', 'back', 'forward'))
    diam = bounds(tool['diameter'], True)
    rooms = _rooms(tool, near, far, width)
    back, forward = number(tool['back']), number(tool['forward'])
    gap, radial = number(spec['side_gap']), number(spec['radial_gap'])
    require(min(back, forward, gap, radial) >= 0, '退刀包络宽度和所需净距不能为负')
    free = _distance(diam, floor, external)
    flat = interval_sub(width, interval_add(a, b))
    out = dict(method='thread_relief', units='mm', side=spec['side'], status='hold', feasible=False,
               scope='coaxial_annular_clearance_only', released=False, applied=False, approved=False,
               near_wall=pair(near), far_wall=pair(far), width=pair(width), diameter=pair(floor),
               flat_width=pair(flat), depth=pair(depth), shoulder_depth=pair(far_depth),
               radial_clearance=pair(free), radial_gap=fmt(radial), side_gap=fmt(gap),
               origin=tool['origin'], at=pair(bounds(tool['at'])), envelope_diameter=pair(diam))
    issues = []
    if 'full_thread' in spec:
        out['full_thread'] = _span(spec['full_thread'], near, issues)
    if 'required_depth' in g:
        limits = bounds(g['required_depth'], True)
        ok = limits[0] <= depth[0] and depth[1] <= limits[1]
        out.update(required_depth=pair(limits), depth_within=ok)
        if not ok:
            issues.append('槽底直径与规定的单边槽深不一致')
    if _distance(land, diam, external)[0] <= 0:
        issues.append('最深切入包络须穿过车螺纹前的圆柱表面')
    valid = (depth[0] > 0 and far_depth[0] > 0 and depth[0] >= a[1] and far_depth[0] >= b[1]
             and flat[0] > 0)
    if not valid:
        issues.append('两壁槽深、宽度或槽根圆角不能保证直壁槽底成立')
    if free[0] <= 0 or free[0] < radial:
        issues.append('最深切入包络至槽底的径向净距不足')
    # Dilate the rectangular footprint by the two requested margins.
    # At each wall, the least radial space and largest fillet are worst.
    height = free[0]-radial
    for key, label, room, reach, radius in (
            ('near', '近', rooms[0], back, a), ('far', '远', rooms[1], forward, b)):
        space = room[0]-reach
        row = dict(distance=pair(room), reach=fmt(reach), wall_gap_lower=fmt(space),
                   root_radius=pair(radius), wall_clear=space > 0 and space >= gap, checked=False)
        if valid and height >= 0 and free[0] > 0:
            limit, ok = root_clearance(space, height, radius[1], gap)
            row.update(checked=True, gap_lower=fmt(limit), clear=ok)
            if not ok:
                issues.append(f'{label}壁或槽根的轴向净距不足')
        elif not row['wall_clear']:
            issues.append(f'{label}壁的轴向净距不足')
        out[key] = row
    if issues:
        return dict(out, reason='。'.join(issues))
    return dict(out, status='review_only', feasible=True)
