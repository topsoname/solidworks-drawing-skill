"""Axial engagement of a flat-bearing screw at a specified manufacturing stage."""
from process_chain import (bounds, fields, fmt, identifier, interval_add, interval_sub, number,
                           pair, require)
from process_route import review


def _nonnegative(raw):
    limits = bounds(raw)
    require(limits[0] >= 0, '长度或损失量不能为负')
    return limits


def _seat(spec, result):
    require(isinstance(spec, dict), '须给出实际承压面')
    if 'route' not in spec:
        fields(spec, ('depth', 'back_height'))
        result['source'] = 'direct'
        return _nonnegative(spec['depth']), bounds(spec['back_height'], True)
    fields(spec, ('route', 'operation', 'hole'))
    op, key = identifier(spec['operation']), identifier(spec['hole'])
    result.update(source='route', operation=op, hole=key)
    report = review(spec['route'])
    if report['status'] != 'review_only':
        result.update(reason=report['reason'], failed=report.get('failed'))
        return None
    rows = {row['id']: row for row in report['operations']}
    require(op in rows, '未找到要核对的工序')
    row = rows[op]
    hole = row['outgoing'].get(key, {})
    require(hole.get('kind') == 'hole' and hole.get('end') == 'through' and 'counterbore' in hole,
            '本序须已有通底孔及平底沉孔')
    layer = hole['counterbore']
    depth = bounds(layer['depth'], True)
    result['entry'] = hole['entry']
    if 'height_control' in layer:
        # Compensated depth is correlated with thickness. Re-subtracting
        # independent extremes would count the same thickness twice.
        result.update(control=layer['height_control']['mode'], back=layer['height_control']['back'])
        return depth, bounds(layer['back_height'], True)
    span = row['depths'][key]['counterbore'].get('wall')
    require(span, '入口控深还须有本序相对两端的板厚')
    height = interval_sub(bounds(span, True), depth)
    require(height[0] > 0, '不能保证台肩至背面的剩余厚度为正')
    result['control'] = 'entry_depth'
    return depth, height


def _engagement(length, loss, start, grip, first, last):
    # Coordinate zero is the tapped face. The complete external interval
    # is [start-grip, length-grip-loss]. Grip cancels on that interval.
    terms = dict(external=length[0]-loss[1]-start[1],
                 internal=last[0]-first[1],
                 tip_to_entry=length[0]-grip[1]-loss[1]-first[1],
                 end_to_runout=last[0]+grip[0]-start[1])
    limit = min(terms.values())
    return max(0, limit), [k for k, v in terms.items() if v == limit]


def screw_seat(data):
    fields(data, ('method', 'basis', 'seat', 'screw', 'mate', 'required'), ('approach',))
    require(data['method'] == 'screw_seat', '承压面核对方式不符')
    result = dict(method='screw_seat', units='mm', basis=identifier(data['basis']),
                  scope='axial_fit_only', status='hold', approved=False, applied=False, released=False)
    measured = _seat(data['seat'], result)
    if measured is None:
        return result
    depth, height = measured
    screw, mate, required = data['screw'], data['mate'], data['required']
    fields(screw, ('under_head', 'head_height', 'washer', 'first_full', 'tip_loss'))
    fields(mate, ('first_full', 'last_full', 'max_insertion'))
    fields(required, ('engagement', 'setback'), ('recess',))
    length, head = (bounds(screw[k], True) for k in ('under_head', 'head_height'))
    washer, start, loss = (_nonnegative(screw[k]) for k in ('washer', 'first_full', 'tip_loss'))
    first, last = _nonnegative(mate['first_full']), bounds(mate['last_full'], True)
    stop = number(mate['max_insertion'])
    target, setback = number(required['engagement']), number(required['setback'])
    require(last[0] > first[1] and length[0] > loss[1]+start[1], '须保证内、外螺纹完整牙段为正')
    require(stop > 0 and target > 0 and setback >= 0, '旋入上限和啮合要求须为正，退让要求须非负')
    grip = interval_add(height, washer)
    penetration = interval_sub(length, grip)
    recess = interval_sub(depth, interval_add(washer, head))
    reserve = interval_sub(grip, start)
    engagement, governing = _engagement(length, loss, start, grip, first, last)
    issues = []
    if reserve[0] < setback:
        issues.append('runout_at_entry')
    if engagement < target:
        issues.append('short_engagement')
    if penetration[1] > stop:
        issues.append('too_deep')
    if 'recess' in required:
        lo, hi = bounds(required['recess'])
        if not lo <= recess[0] <= recess[1] <= hi:
            issues.append('head_level')
        result['required_recess'] = pair((lo, hi))

    # Hold all non-length parameters fixed for this interval, including the
    # start of the first full thread measured from the underside of the head.
    low = max(grip[1]+loss[1]+first[1], start[1]+loss[1])+target
    high = grip[0]+stop
    if 'approach' in data:
        spec = data['approach']
        fields(spec, ('space', 'gap'))
        space, gap = bounds(spec['space'], True), number(spec['gap'])
        require(gap > 0, '轴向直装须给出正的最小净距')
        room = interval_sub(space, interval_add(length, head))
        if room[0] < gap:
            issues.append('insertion_space')
        result['approach'] = dict(room=pair(room), required=fmt(gap))
        high = min(high, space[0]-head[1]-gap)
    fixed_ok = (reserve[0] >= setback and last[0]-first[1] >= target
                and last[0]+grip[0]-start[1] >= target and 'head_level' not in issues)
    window = pair((low, high)) if fixed_ok and low <= high else None
    if not issues:
        result['status'] = 'review_only'
    return dict(result, depth=pair(depth), back_height=pair(height), grip=pair(grip),
                under_head=pair(length), head_recess=pair(recess), penetration=pair(penetration),
                max_insertion=fmt(stop), setback=pair(reserve), required_setback=fmt(setback),
                engagement_lower=fmt(engagement), required_engagement=fmt(target),
                governing=governing, length_window=window, issues=issues)
