"""Verified sharp-cornered rectangular openings in a straight prismatic plate."""
from itertools import product
from math import pi

from drawing_delivery import identity
from process_chain import fields, fmt, identifier, number, pair, require
from process_compare import AXES, EPS


def _rectangle(segments, walls, axis):
    axes = [a for a in AXES if a != axis]
    limits = {}
    for a in axes:
        j = AXES.index(a)
        values = sorted({number(p[j]) for points in segments.values() for p in points})
        require(len(values) == 2 and values[1]-values[0] > number(EPS), '内环并非沿主轴的矩形')
        limits[a] = values
    faces = {}
    for key, points in segments.items():
        fixed = [a for a in axes if points[0][AXES.index(a)] == points[1][AXES.index(a)]]
        require(len(fixed) == 1, '内环有斜边或零长边')
        a, = fixed
        j = AXES.index(a)
        side = int(number(points[0][j]) == limits[a][1])
        tag = '-+'[side]+a
        # The outward normal of the solid must point into the opening.
        n = walls[key]['props']
        require(tag not in faces and abs(n[j]-(1-2*side)) <= 1e-7
                and all(abs(n[i]) <= 1e-7 for i in range(3) if i != j),
                '矩形孔壁方位重复或法向不符')
        faces[tag] = key
    return dict(key=identity(sorted(segments)), axis=axis, walls=faces,
                center={a: fmt((lo+hi)/2) for a, (lo, hi) in limits.items()},
                size_mm={a: fmt(hi-lo) for a, (lo, hi) in limits.items()})


def collect(table, walls, axis):
    groups = {}
    for key, edge in table.items():
        if 'inner_walls' in edge:
            group = tuple(edge['inner_walls'])
            groups.setdefault(group, {})[key] = edge['segment']
    items = []
    for group, segments in sorted(groups.items()):
        require(len(segments) == 4 and sorted(segments) == list(group), '矩形孔缺边或跨内环拼接')
        items.append(_rectangle(segments, walls, axis))
    return items


def area(item):
    x, y = map(number, item['size_mm'].values())
    return x*y


def _box(item, axis, axes, seen):
    fields(item, ('axis', 'key', 'center', 'size_mm', 'walls'))
    for k in ('center', 'size_mm'):
        fields(item[k], axes)
    fields(item['walls'], [s+a for a in axes for s in '-+'])
    keys = {identifier(k) for k in item['walls'].values()}
    require(item['axis'] == axis and len(keys) == 4 and seen.isdisjoint(keys)
            and item['key'] == identity(sorted(keys)), '矩形孔或侧壁标识不符')
    seen.update(keys)
    box = []
    for a in axes:
        c, half = number(item['center'][a]), number(item['size_mm'][a])/2
        require(half > 0, '矩形通孔边长须为正')
        box.append((c-half, c+half))
    return box


def check(model, section):
    """Verify the same strict convex boundary for kept and expanded stock."""
    from process_plate_stock import _check_holes, _cross, _read, _sub
    profile = section.get('straight_outline')
    require(isinstance(profile, dict) and isinstance(profile.get('walls'), list),
            '带矩形通孔的板件需要完整的直边凸外环')
    keys = {identifier(w.get('key')) for w in profile['walls'] if isinstance(w, dict)}
    axes, walls, _ = _read(model, section, dict.fromkeys(keys, 0))
    holes = section['round_openings']
    _check_holes(walls, holes, axes)
    keys.update(h['key'] for h in holes)
    boxes = []
    for item in section['rectangular_openings']:
        box = _box(item, section['axis'], axes, keys)
        for p in product(*box):
            require(all(_cross(w.vector, _sub(p, w.start)) > 0 for w in walls),
                    '成品矩形孔碰到或超出板件外环')
        for other in boxes:
            require(any(b < c or d < a for (a, b), (c, d) in zip(box, other)),
                    '成品矩形孔相交或相切')
        for hole in holes:
            distance2 = 0
            for axis, (a, b) in zip(axes, box):
                x = number(hole['center'][axis])
                distance2 += max(0, a-x, x-b)**2
            require(distance2 > (number(hole['diameter'])/2)**2, '成品圆孔与矩形孔相交或相切')
        boxes.append(box)


def plan(item, action):
    row = dict(key=item['key'], center=item['center'], finished_shape='rectangle',
               finished_size_mm=item['size_mm'])
    if action in ('keep', 'defer'):
        return dict(row, method=action), (0 if action == 'keep' else float(area(item)))
    fields(action, ('rough_diameter_mm', 'max_offset_mm'), ('shift_mm',))
    d = number(action['rough_diameter_mm'])
    delta = number(action['max_offset_mm'])
    require(d > 0 and delta >= 0, '穿丝孔直径须为正，径向偏移上界不能为负')
    sizes = item['size_mm']
    shift = action.get('shift_mm', dict.fromkeys(sizes, 0))
    fields(shift, tuple(sizes))
    center, stock = {}, {}
    for a, side in sizes.items():
        v = number(shift[a])
        center[a] = fmt(number(item['center'][a])+v)
        for sign, k in (('-', 1), ('+', -1)):
            gap = (number(side)-d)/2+k*v
            require(gap > delta, f'穿丝孔未保证 {sign+a} 侧留量')
            stock[sign+a] = pair((gap-delta, gap+delta))
    row.update(method='pilot', rough_shape='circle', rough_diameter_mm=fmt(d),
               pilot_center_mm=center, max_offset_mm=fmt(delta), stock_to_sides_mm=stock)
    return row, float(area(item))-pi*float(d*d)/4
