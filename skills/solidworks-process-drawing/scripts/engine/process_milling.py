"""Peripheral slab milling of one full rectangular face in a known axial setup."""
from fractions import Fraction
from math import ceil, dist, floor

from process_chain import bounds, fields, fmt, identifier, number, pair, require, sqrt_interval
from process_compare import AXES, EPS, _axis
from process_projection import DIRECTIONS, frames


def plan(spec, changes, planes, locate, clamp):
    fields(spec, ('feed', 'cutter_diameter', 'cutter_width', 'max_center_offset',
                  'obstacles', 'min_gap'), ('overtravel', 'table_feed'))
    require(len(changes) == 1 and changes[0]['method'] == 'face',
            '当前周铣核对需一序加工一个完整平面')
    change = changes[0]
    work, base = change['feature'], change['result']['from']
    normal, feed = planes.get(work), identifier(spec['feed'])
    require(normal and base in locate and planes.get(base) == ('-' if normal[0] == '+' else '+')+normal[1],
            '铣面需以相对的定位面为统一高度起点')
    require(feed in DIRECTIONS and normal[1] != feed[1], '进给方向应平行被铣平面')
    require('stock' in change, '缺少本序切深范围')
    lo, hi = bounds(change['stock'], True)
    small, large = bounds(spec['cutter_diameter'], True)
    width = bounds(spec['cutter_width'], True)
    offset = number(spec['max_center_offset'])
    require(offset >= 0 and width[0] > 2*offset, '横向对中偏差不能保证覆盖')
    require(2*hi <= small, '超出单次周铣小于或等于刀具半径的切深范围')
    # For a <= D/2, a*(D-a) increases with a and D.
    enter = sqrt_interval(lo*(small-lo))[0], sqrt_interval(hi*(large-hi))[1]
    finished = bounds(change['result']['size'], True)
    gap = number(spec['min_gap'])
    require(gap >= 0, '刀具与装夹件间隙限值不能为负')
    obstacles = spec['obstacles']
    require(isinstance(obstacles, dict) and obstacles, '缺少装夹件最高点范围')
    required = set(locate+clamp)-{base}
    require(required <= set(obstacles), f'装夹件高度未覆盖 {sorted(required-set(obstacles))}')
    clearances = {}
    for key, limits in obstacles.items():
        require(identifier(key) != work, '加工面与装夹件不能同名')
        low, high = bounds(limits)
        require(low >= 0, f'{key} 最高点须从同一定位面量起')
        available = finished[0]-high, finished[1]-low
        require(available[0] > 0 and available[0] >= gap,
                f'{key} 至铣后平面最小间隙 {fmt(available[0])} mm 不足')
        clearances[key] = dict(height=pair((low, high)), gap=pair(available))
    across = next(k for k in AXES if k not in (feed[1], normal[1]))
    travel = {}
    if 'overtravel' in spec:
        beyond = spec['overtravel']
        if beyond == 'equal_entry':
            travel['overtravel'] = beyond
        else:
            extra = bounds(beyond)
            require(extra[0] >= 0, '超越量不能为负')
            travel['overtravel'] = pair(extra)
    if 'table_feed' in spec:
        require('overtravel' in spec, '估算进给时间需明确超越量')
        travel['table_feed'] = pair(bounds(spec['table_feed'], True))
    return dict(feature=work, base=base, normal=normal, feed=feed, across=across, **travel,
                cutter_width=pair(width), cutter_diameter=pair((small, large)),
                max_center_offset=fmt(offset), min_gap=fmt(gap), obstacles=clearances,
                entry_distance=pair(enter), radial_depth=pair((lo, hi)),
                scope='rectangular_face_single_pass', released=False)


def _corner(envelope, fixed):
    box = []
    for side in (0, 1):
        for axis in AXES:
            box.append(envelope[axis][fixed.get(axis, side)])
    return box


def _support(face, direction, bounds_box):
    axis = AXES.index(direction[1])
    kind, area, box = face['code']
    if kind != 4001 or _axis(face['props']) != axis:
        return False
    sign = 1 if direction[0] == '+' else -1
    if sign*face['props'][axis] <= 0 or any(abs(a-b) > EPS for a, b in zip(box, bounds_box)):
        return False
    a, b = [box[i+3]-box[i] for i in range(3) if i != axis]
    return a > 0 and b > 0 and abs(area-a*b) <= max(.0001, 2*(a+b)*EPS)


def block(report, envelope):
    """All six outward faces must reach their actual adjacent boundaries."""
    faces = report['faces']
    require(len(faces) == 6 and not report['holes'] and not report.get('wizards'),
            '周铣整面核对目前仅支持无孔无槽的长方体')
    for direction in DIRECTIONS:
        box = _corner(envelope, {direction[1]: int(direction[0] == '+')})
        require(sum(_support(f, direction, box) for f in faces) == 1,
                f'{direction} 未找到完整矩形外端面')


def _span(box, axis):
    lo, hi = map(number, box[axis])
    return hi-lo


def measured(spec, old, new):
    normal, feed, across = spec['normal'], spec['feed'], spec['across']
    face = normal[1]
    active = int(normal[0] == '+')
    require(old[face][1-active] == new[face][1-active]
            and all(old[k] == new[k] for k in AXES if k != face), '周铣时非本序边界变动')
    height = _span(new, face)
    depth = _span(old, face)-height
    low, high = bounds(spec['radial_depth'])
    require(low <= depth <= high, '实测周铣切深超限')
    width = _span(new, across)
    tool = bounds(spec['cutter_width'])[0]
    coverage = (tool-width)/2-number(spec['max_center_offset'])
    require(coverage >= 0, f'刀宽与对中误差不能覆盖横向尺寸 {fmt(width)} mm')
    span = _span(new, feed[1])
    dmin, dmax = bounds(spec['cutter_diameter'])
    entry = sqrt_interval(depth*(dmin-depth))[0], sqrt_interval(depth*(dmax-depth))[1]
    gaps = {name: fmt(height-bounds(v['height'])[1]) for name, v in spec['obstacles'].items()}
    require(all(number(x) > 0 and number(x) >= number(spec['min_gap']) for x in gaps.values()),
            '实测铣后高度与夹具间隙矛盾')
    ends = new[feed[1]]
    travel = {}
    if 'overtravel' in spec:
        beyond = entry if spec['overtravel'] == 'equal_entry' else bounds(spec['overtravel'])
        distance = [span+a+b for a, b in zip(entry, beyond)]
        travel.update(overtravel=pair(beyond), total_travel=pair(distance))
        if 'table_feed' in spec:
            slow, fast = bounds(spec['table_feed'])
            tick = Fraction(1, 10**9)
            travel['feed_seconds'] = pair((floor(60*distance[0]/fast/tick)*tick,
                                           ceil(60*distance[1]/slow/tick)*tick))
    return dict(width=fmt(width), side_margin=fmt(coverage), length=fmt(span), height=fmt(height), **travel,
                depth=fmt(depth), gaps=gaps, entry_distance=pair(entry),
                to_far_tangent=pair([span+x for x in entry]),
                entry_station=ends[int(feed[0] == '-')], exit_station=ends[int(feed[0] == '+')])


def boundary(target, surface, other):
    return (_support(surface, target['entry'], target['work_box'])
            and _support(other, target['neighbor'], target['side_box']))


def bind(row, old, new, geometry):
    """Join both full blocks to the declared locator and the one machined face."""
    spec = row['fixture']['slab']
    before, after = [geometry[key]['envelope'] for key in ('before', 'after')]
    block(old, before)
    block(new, after)
    output = dict(spec, actual=measured(spec, before, after))
    result = dict(slab=output)
    direction = spec['normal']
    axis = direction[1]
    fixed = {axis: int(direction[0] == '+')}
    targets = []
    for neighbor in DIRECTIONS:
        if neighbor[1] == axis:
            continue
        side = {neighbor[1]: int(neighbor[0] == '+')}
        line = _corner(after, {**fixed, **side})
        targets.append(dict(feature=spec['feature'], entry=direction, role='face_border',
                            neighbor=neighbor, segment=[line[:3], line[3:]],
                            work_box=_corner(after, fixed), side_box=_corner(after, side)))
    basis = frames(row['fixture'].get('setup_view'))
    profile = next(k for k in ('F', 'R', 'U') if basis[k][2][1] == spec['across'])
    edge, = [e for e in targets if e['neighbor'] == basis[profile][2]]
    # Only the supported feed/height section is used for a thickness check.
    lower = ('-' if direction[0] == '+' else '+')+axis
    other = {axis: 1-fixed[axis]}
    side = {edge['neighbor'][1]: int(edge['neighbor'][0] == '+')}
    line = _corner(after, {**other, **side})
    rest = dict(edge, entry=lower, feature=spec['base'], work_box=_corner(after, other),
                segment=[line[:3], line[3:]])
    result.update(plate_profile=profile, plate_references=dict(work=edge, base=rest))
    if 'highlight' in row:
        result.update(edge_plan=targets, end_edges=[dict(edge, in_profile=True)])
    return result


def projected(target, shape, project, scale):
    expected = [project([x/1000 for x in p])[:2] for p in target['segment']]
    actual = [shape[2:4], shape[4:6]]
    aligned = [pair for pair in (actual, actual[::-1])
               if all(dist(p, q) <= EPS*scale+4e-6 for p, q in zip(pair, expected))]
    require(len(aligned) == 1, '铣面实边端点投影与模型不符或方向不唯一')
    return aligned[0]


def capture(refs, shape, adjacent, project, scale, found):
    from process_edges import matches
    from process_compare import geometry_signature
    for label, target in refs.items():
        if matches(target, shape, adjacent):
            item = dict(feature=target['feature'], faces=geometry_signature(adjacent),
                        xy_mm=projected(target, shape, project, scale))
            require(label not in found or found[label] == item, '铣面投影存在多个来源')
            found[label] = item


def on_paper(spec, scale, found):
    require(set(found) == {'work', 'base'}, '纵向图未找全铣面和支承面可见实边')
    height = float(spec['actual']['height'])*scale
    length = float(spec['actual']['length'])*scale
    a, b = found['work']['xy_mm'], found['base']['xy_mm']
    epsilon = 2*EPS*scale+4e-6
    require(all(abs(dist(*edge)-length) <= epsilon for edge in (a, b))
            and all(abs(dist(p, q)-height) <= epsilon for p, q in zip(a, b)),
            '铣面投影长度或支承至铣面高度不符')
    start, stop = a if spec['feed'][0] == '+' else a[::-1]
    return dict(found, entry_xy_mm=start, exit_xy_mm=stop,
                length_mm=round(dist(*a), 6), height_mm=round(dist(a[0], b[0]), 6))
