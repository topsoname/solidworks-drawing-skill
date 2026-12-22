"""Compare local blind-hole dimensions to tool end coordinates in one axial datum."""
from process_chain import bounds, fields, fmt, identifier, number, pair, require
from process_point import point_height_lower, point_height_upper, point_heights
from process_tapping import check as check_tap


def _axis(span, sign):
    return span if sign == 1 else (-span[1], -span[0])


def _station(origin, sign, local, window, observed):
    """Use the entry coordinate exactly once. An envelope is not a guaranteed setting."""
    lo, hi = origin
    envelope = lo+local[0], hi+local[1]
    # A constant end position must be deep enough for the furthest entry
    # but shallow enough for the nearest. Do not assume the entry is probed.
    a, b = hi+window[0], lo+window[1]
    result = dict(tip_depth_envelope=pair(local), tip_coordinate_envelope=pair(_axis(envelope, sign)),
                  common_coordinate_window=pair(_axis((a, b), sign)) if a <= b else None)
    if observed is not None:
        first, last = _axis(observed, sign)
        result.update(observed=pair(observed), observed_from_entry=pair((first-hi, last-lo)),
                      within=a <= first and last <= b)
    return result


def _pilot(spec, wall):
    fields(spec, ('diameter', 'depth', 'point_angle', 'min_web'))
    h, H = point_heights(spec['diameter'], spec['point_angle'])
    a, b = bounds(spec['depth'], True)
    minimum = number(spec['min_web'])
    require(minimum > 0, '需给出正的最小底厚')
    web = wall[0]-b-H
    info = dict(full_depth=pair((a, b)), point_height=pair((h, H)), min_web=fmt(minimum),
                web_lower=fmt(web), web_sufficient=web >= minimum)
    return (a+h, b+H), (a+H, min(b+h, wall[0]-minimum)), info


def _chamfer(spec, pilot):
    # The width is radial and measured from the drilled wall, before tapping.
    fields(spec, ('radial', 'included_angle', 'flat_diameter', 'cutting_diameter'))
    d, D = bounds(pilot['diameter'], True)
    w, W = bounds(spec['radial'], True)
    f, F = bounds(spec['flat_diameter'])
    a, A = bounds(spec['included_angle'], True)
    tool, _ = bounds(spec['cutting_diameter'], True)
    require(0 <= f <= F < d, '倒角刀平尖直径须非负且能进入底孔')
    require(A < 180, '倒角刀顶角须小于 180 度')
    mouth = d+2*w, D+2*W
    require(tool >= mouth[1], '倒角刀切削直径不能覆盖规定孔口')
    local = (point_height_lower((mouth[0]-F)/2, A), point_height_upper((mouth[1]-f)/2, a))
    low = point_height_upper((D-f)/2+w, a)
    high = point_height_lower((d-F)/2+W, A)
    require(local[1] < bounds(pilot['depth'], True)[0], '倒角刀端可能进入底孔锥部')
    return local, (low, high), dict(radial=pair((w, W)), mouth_diameter=pair(mouth),
                                   axial_on_wall=pair((point_height_lower(w, A),
                                                       point_height_upper(W, a))))


def _tap(spec, pilot, entry, wall):
    fields(spec, ('size', 'depth', 'travel'))
    depth = bounds(spec['depth'], True)
    travel = spec['travel']
    require(isinstance(travel, dict) and 'tip_from_entry' not in travel,
            '请用 observed.tap 给出工序基准下的丝锥端坐标')
    hole = dict(entry=entry, end='blind', depth=pilot['depth'],
                thread=dict(end='partial', size=identifier(spec['size']), depth=spec['depth']))
    row = check_tap(travel, hole, wall)
    a, b = bounds(row['tip_to_full'])
    # Keep the unrestricted geometric relation distinct from the permitted
    # interval, which also enforces clearance from the full-diameter end.
    local = depth[0]+a, depth[1]+b
    return local, bounds(row['tip_window']), dict(full_thread_end=pair(depth), travel=row)


def _temporary(spec, origin, sign, wall, parts, measured, issues):
    """An entire temporary bore is removed by a later parallel face cut."""
    fields(spec, ('route', 'created', 'uses', 'removed', 'min_cleanup'), ('depth', 'cut_at'))
    route, uses = spec['route'], spec['uses']
    for rows in (route, uses):
        require(isinstance(rows, list) and rows and all(identifier(x) for x in rows)
                and len(rows) == len(set(rows)), '工艺孔路线和使用工序均须有序且无重复')
    order = {name: i for i, name in enumerate(route)}
    first, last = identifier(spec['created']), identifier(spec['removed'])
    required = [first, *uses, last]
    require(all(x in order for x in required), '制孔、使用和去除工序都要列入路线')
    valid_order = all(order[a] < order[b] for a, b in zip(required, required[1:]))
    if not valid_order:
        issues.append('工艺孔的使用工序须按顺序位于制孔和去除之间')

    margin = number(spec['min_cleanup'])
    require(margin > 0, '需明确后续切面超过最深刀痕的正余量')
    require(('cut_at' in spec) != ('depth' in spec), '后续切面只给孔口起算深度或原基准坐标之一')
    if 'cut_at' in spec:
        plane = _axis(bounds(spec['cut_at']), sign)
        depth = plane[0]-origin[1], plane[1]-origin[0]
        basis = 'cut_at'
    else:
        depth = bounds(spec['depth'], True)
        plane = origin[0]+depth[0], origin[1]+depth[1]
        basis = 'depth'
    # Planned local depths share the entry. For measured stops use absolute
    # coordinates on the same datum, so the entry offset cancels when possible.
    deepest = max(local[1] for local, _, _ in parts.values())
    cleanup = depth[0]-deepest
    remaining = wall[0]-depth[1]
    observed = {key: plane[0]-_axis(bounds(span), sign)[1] for key, span in measured.items()}
    if cleanup < margin:
        issues.append('按工序极限不能保证完全去除工艺孔并留足切净量')
    if remaining <= 0:
        issues.append('去除工艺孔后不能保证该处仍有材料')
    if any(value < margin for value in observed.values()):
        issues.append('记录的刀端超过后序可切净范围')
    result = dict(basis=basis, created=first, uses=uses, removed=last, order_ok=valid_order,
                  depth=pair(depth), cut_at=pair(_axis(plane, sign)), min_cleanup=fmt(margin),
                  required_depth_min=fmt(deepest+margin), cleanup_lower=fmt(cleanup),
                  remaining_lower=fmt(remaining), observed_cleanup_lower={k: fmt(v) for k, v in observed.items()},
                  scope='axial_only', coverage_verified=False, contact_verified=False)
    if valid_order:
        result['retain_after'] = route[order[first]:order[last]]
    return result


def blind_stops(spec):
    fields(spec, ('method', 'units', 'datum', 'entry', 'entry_at', 'feed', 'wall', 'pilot'),
           ('chamfer', 'tap', 'observed', 'temporary'))
    require(spec['method'] == 'blind_stops' and spec['units'] == 'mm', '按 mm 核对盲孔刀端')
    datum, entry = identifier(spec['datum']), identifier(spec['entry'])
    feed = spec['feed']
    require(feed in ('-X', '+X', '-Y', '+Y', '-Z', '+Z'), '请明确有符号的进刀方向')
    sign = 1 if feed[0] == '+' else -1
    position, wall = bounds(spec['entry_at']), bounds(spec['wall'], True)
    require(datum != entry or position == (0, 0), '孔口本身为坐标零面时不应再计入台阶差')
    origin = _axis(position, sign)
    pilot = spec['pilot']
    parts = {'pilot': _pilot(pilot, wall)}
    if 'chamfer' in spec:
        parts['chamfer'] = _chamfer(spec['chamfer'], pilot)
    if 'tap' in spec:
        parts['tap'] = _tap(spec['tap'], pilot, entry, wall)
        if 'chamfer' in parts:
            require(bounds(spec['tap']['depth'], True)[0] >
                    bounds(parts['chamfer'][2]['axial_on_wall'])[1],
                    '倒角可能越过所给的完整牙型终点')
    measured = spec.get('observed', {})
    fields(measured, (), tuple(parts))
    require('observed' not in spec or measured, '给出实测坐标时需指明工步')
    issues, results = [], {}
    for key, (local, window, info) in parts.items():
        reading = bounds(measured[key]) if key in measured else None
        row = _station(origin, sign, local, window, reading)
        row.update(info)
        if row.get('web_sufficient') is False:
            issues.append('按底孔公差范围不能保证最小底厚')
        if row['common_coordinate_window'] is None:
            issues.append(f'{key} 按独立极限未能确认统一刀端坐标')
        elif row.get('within') is False:
            issues.append(f'{key} 给出的刀端坐标不能保证孔口起算的要求')
        results[key] = row
    extra = {}
    if 'temporary' in spec:
        extra['temporary'] = _temporary(spec['temporary'], origin, sign, wall, parts, measured, issues)
    return dict(method='blind_stops', scope='fixed_axial_stops_only', units='mm',
                datum=datum, entry=entry, feed=feed, entry_at=pair(position), wall=pair(wall),
                stops=results, unobserved=[key for key in parts if key not in measured],
                status='hold' if issues else 'review_only', reason='，'.join(issues),
                approved=False, released=False, **extra)
