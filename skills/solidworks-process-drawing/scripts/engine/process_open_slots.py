"""Open-ended slots of a through-cut plate, from the real trim edges on both skins."""
from math import dist

from process_chain import require
from process_compare import AXES, EPS, _axis


def _near(x, y):
    return abs(x-y) <= EPS


def _touching(point, segments):
    """Return actual adjoining segments with their opposite endpoints."""
    for key, pair in segments.items():
        for index in (0, 1):
            if dist(point, pair[index]) <= EPS:
                yield key, pair[1-index]


def _bounds(segments, axes):
    coords = [p for seg in segments.values() for p in seg]
    require(coords, '未找到外轮廓直边')
    return {i: [min(p[i] for p in coords), max(p[i] for p in coords)] for i in axes}


def _mouth(wall, point, sign, direction, across, depth, bounds, lines, walls):
    """Follow a real tangent, optional bevel and the end flat of this arm."""
    def onward(from_point, previous):
        candidates = [(k, p) for k, p in _touching(from_point, lines) if k != previous]
        require(len(candidates) == 1, '槽口没有接到唯一板边')
        return candidates[0]

    flat, end = onward(point, wall)
    rise = direction*(end[depth]-point[depth])
    bevel = None
    if abs(rise) > EPS:
        require(rise > 0 and _near(sign*(end[across]-point[across]), rise),
                '槽口非等腿 45° 倒角')
        bevel, point = flat, end
        flat, end = onward(point, bevel)
    stop = point[depth]
    require(_near(end[depth], stop) and (end[across]-point[across])*sign > EPS
            and _near(walls[flat]['props'][depth], direction), '槽口端面方向不符')
    limit = bounds[depth][int(direction > 0)]
    if _near(stop, limit):
        return bevel, None
    # A short free arm must run all the way out to the lateral rim. An
    # unrelated internal step must not be treated as an arm length.
    lateral = bounds[across][int(sign > 0)]
    reach = (lateral-end[across])*sign
    side, other = onward(end, flat)
    corner = None
    if abs(reach) > EPS:
        require(reach > 0 and _near(other[across], lateral) and
                _near(direction*(end[depth]-other[depth]), reach), '槽臂短端没有连到外侧板边')
        corner, end = side, other
        side, other = onward(end, corner)
    require(_near(other[across], lateral) and _near(walls[side]['props'][across], sign)
            and direction*(end[depth]-other[depth]) > EPS, '短臂的板外侧边不连续')
    back = bounds[depth][int(direction < 0)]
    return bevel, dict(flat=flat, side=side, corner=corner, station=stop,
                       sign=sign, ends=[stop, back], length=round(abs(back-stop), 6))


def _slot(row, key, shapes, bounds, walls):
    axes = sorted(bounds)
    arc = walls[key]
    require(arc['rev'] is True and abs(row['sweep']-180) < .0001, '槽底需要内侧半圆实边')
    left, right = row['endpoints']
    center, mid = row['center'], row['arc_mid']
    r = row['diameter']/2
    across = _axis([a-b for a, b in zip(right, left)])
    require(across in axes, '槽口方向与板边不平行')
    depth = next(i for i in axes if i != across)
    direction = 1 if mid[depth] < center[depth] else -1
    end = bounds[depth][int(direction > 0)]
    require(_near(mid[across], center[across]) and _near(mid[depth], center[depth]-direction*r)
            and (end-center[depth])*direction > EPS, '无法核实槽口开向')
    ends = sorted((left, right), key=lambda p: p[across])
    sides, bevels, runs, arms = [], [], [], []
    for sign, point in zip((-1, 1), ends):
        require(_near(point[depth], center[depth]) and
                _near(point[across], center[across]+sign*r), '槽底直径与两壁间距不符')
        adjacent = list(_touching(point, shapes))
        require(len(adjacent) == 1, '槽底未连接唯一侧壁')
        wall, outer = adjacent[0]
        normal = walls[wall]['props']
        run = (outer[depth]-center[depth])*direction
        require(_near(outer[across], point[across]) and run > EPS and
                _axis(normal) == across and _near(normal[across], -sign),
                '实测直壁与半圆不相切或材料侧不符')
        sides.append(wall)
        runs.append(round(run, 6))
        bevel, arm = _mouth(wall, outer, sign, direction, across, depth, bounds, shapes, walls)
        if bevel is not None:
            bevels.append(bevel)
        if arm is not None:
            arms.append(arm)
    return dict(arc=key, sides=sides, lips=bevels, runs=runs, center=center, arms=arms,
                radius=round(r, 6), width=round(2*r, 6), across=across, depth=depth,
                opening=('-' if direction < 0 else '+')+AXES[depth],
                center_to_mouth=round(abs(end-center[depth]), 6))


def openings(stock):
    """Return all independent dimensions needed for a row of open slots."""
    front = stock['front']
    lines = {k: v['segment'] for k, v in front.items() if 'segment' in v and v['outer']}
    bounds = _bounds(lines, stock['axes'])
    slots = [_slot(row, key, lines, bounds, stock['walls']) for key, row in front.items()
             if row['outer'] and 'arc_mid' in row]
    require(slots and len({q['opening'] for q in slots}) == 1, '需有同向开口槽')
    across, depth = slots[0]['across'], slots[0]['depth']
    slots.sort(key=lambda v: v['center'][across])
    require(all(_near(s['center'][depth], slots[0]['center'][depth]) for s in slots),
            '槽底中心不在同一直线上')
    for a, b in zip(slots, slots[1:]):
        require(b['center'][across]-a['center'][across] > a['radius']+b['radius']+EPS,
                '相邻槽底重叠')
    arms = [a for slot in slots for a in slot.pop('arms')]
    short = {a['flat']: a for a in arms}
    corners = {a['corner'] for a in arms if a['corner'] is not None}
    require(len(short) == len(arms), '短臂端面不唯一')
    sides = [k for slot in slots for k in slot['sides']]
    lips = [k for slot in slots for k in slot['lips']]
    require(len(set(sides+lips)) == len(sides+lips), '多槽共用同一段材料边')
    flats, chamfers = {}, {}
    for key, (a, b) in lines.items():
        if key in sides:
            continue
        u, v = abs(a[across]-b[across]), abs(a[depth]-b[depth])
        if min(u, v) < EPS:
            axis = across if u < v else depth
            require(key in short or any(_near(a[axis], x) for x in bounds[axis]),
                    '存在未登记的内部台阶')
            flats[key] = (axis, a[axis])
            continue
        require(_near(u, v), '外轮廓有非 45° 斜边')
        if key not in lips and key not in corners:
            require(any(_near(p[across], x) and _near(q[depth], y)
                        for p, q in ((a, b), (b, a))
                        for x in bounds[across] for y in bounds[depth]), '斜边不在外角或槽口')
        chamfers[key] = round(u, 6)
    require(set(lips) <= set(chamfers), '存在未识别的槽口倒角')
    for axis, values in bounds.items():
        for level in values:
            require(any(axis == j and _near(x, level) for j, x in flats.values()),
                    '无法量取最大外形')
    return dict(slots=slots, arms=arms, across=across, depth=depth, bounds=bounds, flats=flats,
                chamfers=chamfers, mouth_count=len(lips), corner_count=len(chamfers)-len(lips))
