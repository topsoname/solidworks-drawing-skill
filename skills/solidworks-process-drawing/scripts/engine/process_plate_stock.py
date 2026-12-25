"""Nominal outward shifts of verified straight, strictly convex through walls."""
from fractions import Fraction
from math import ceil, floor, isclose
from typing import NamedTuple

from drawing_delivery import identity
from process_chain import (fields, fmt, identifier, interval_add, interval_sub, number, pair,
                           require, sqrt_interval)
from process_compare import AXES, EPS
from process_taper import enclose


class _Wall(NamedTuple):
    key: str
    start: tuple
    vector: tuple
    squared: Fraction
    length: tuple
    stock: Fraction


def signature(model, section):
    """Bind the captured edge-to-wall map and openings to this scan, ignoring edge sense."""
    profile = section['straight_outline']
    walls = sorted((w['key'], sorted(w['ends_mm']), w['normal']) for w in profile['walls'])
    holes = sorted(section['round_openings'], key=lambda h: h['key'])
    evidence = [model['geometry_signature'], section['axis'], profile['axes'], walls, holes]
    if section.get('rectangular_openings'):
        evidence.append(sorted(section['rectangular_openings'], key=lambda h: h['key']))
    return identity(evidence)


def _sub(a, b):
    return a[0]-b[0], a[1]-b[1]


def _cross(a, b):
    return a[0]*b[1]-a[1]*b[0]


def _dot(a, b):
    return a[0]*b[0]+a[1]*b[1]


def _point(values):
    require(isinstance(values, list) and len(values) == 2, '断面需要两维坐标')
    return tuple(map(number, values))


def _read(model, section, stocks):
    axes = [k for k in AXES if k != section['axis']]
    profile = section.get('straight_outline')
    require(isinstance(profile, dict) and profile.get('axes') == axes,
            '逐面留量需要同一方向的完整直边外环，请核对零件及 rough 详单')
    rows = profile.get('walls')
    require(isinstance(rows, list) and 3 <= len(rows) == section['outer_segments']
            and isinstance(stocks, dict), '逐面列出所有直边的法向余量')
    outgoing, keys = {}, set()
    for row in rows:
        fields(row, ('key', 'ends_mm', 'normal'))
        k = identifier(row['key'])
        require(k in stocks and k not in keys, '缺少侧壁余量或重复侧壁')
        keys.add(k)
        s = number(stocks[k])
        require(s >= 0, '外侧壁法向余量不能为负')
        ends = row['ends_mm']
        require(isinstance(ends, list) and len(ends) == 2, '缺少直边两端')
        p, q = map(_point, ends)
        n, v = _point(row['normal']), _sub(q, p)
        squared = _dot(v, v)
        require(squared > number(EPS)**2 and abs(_dot(n, n)-1) <= number('0.000001')
                and abs(_dot(v, n)) <= number(EPS) and _cross(n, v) != 0,
                '侧壁法向或直边长度无效')
        if _cross(n, v) < 0:
            p, q, v = q, p, _sub(p, q)
        require(p not in outgoing, '侧壁外法向或直边接续冲突')
        outgoing[p] = (_Wall(k, p, v, squared, sqrt_interval(squared), s), q)
    require(set(stocks) == keys, '多余或不匹配的侧壁余量')
    require(section.get('outline_signature') == signature(model, section),
            '侧壁与端点、孔口或采集来源不符，请重新核实')
    first = p = min(outgoing)
    walls = []
    while outgoing:
        require(p in outgoing, '直边未闭合或存在多个外环')
        w, p = outgoing.pop(p)
        walls.append(w)
    require(p == first, '直边端点没有闭合')
    area = Fraction(0)
    for w in walls:
        # A local left turn alone can accept a winding or self-intersecting loop.
        offsets = [_cross(w.vector, _sub(t.start, w.start)) for t in walls]
        require(min(offsets) == 0 and offsets.count(0) == 2,
                '要求严格凸外环，凹口、共线分段或交叉需单独核实')
        area += _cross(w.start, w.vector)/2
    require(isclose(float(area), section['gross_area_mm2'], abs_tol=.0001, rel_tol=1e-6),
            '直边面积与采集截面不符')
    for j, axis in enumerate(axes):
        coords = [w.start[j] for w in walls]
        limits = model['envelope_mm'][axis]
        require(isinstance(limits, list) and len(limits) == 2 and
                all(abs(a-number(b)) <= number(EPS)
                    for a, b in zip((min(coords), max(coords)), limits)), '直边偏离模型范围')
    return axes, walls, area


def _check_holes(walls, holes, axes):
    seen = []
    for h in holes:
        fields(h['center'], axes)
        c = tuple(number(h['center'][k]) for k in axes)
        r = number(h['diameter'])/2
        for w in walls:
            side = _cross(w.vector, _sub(c, w.start))
            require(side > 0 and side**2 > r**2*w.squared, '成品圆孔碰到或超出外轮廓')
        for other, radius in seen:
            v = _sub(c, other)
            require(_dot(v, v) > (r+radius)**2, '成品圆孔相交或相切')
        seen.append((c, r))


def _scale(a, k):
    x, y = a[0]*k, a[1]*k
    return (x, y) if k >= 0 else (y, x)


def _shifted_corner(prev, wall):
    """Solve the two offset support equations relative to the original common vertex."""
    a, b = prev.vector, wall.vector
    det = _cross(a, b)
    require(det > 0, '相邻侧壁方向无效')
    result = []
    for j, value in enumerate(wall.start):
        shift = interval_sub(_scale(wall.length, wall.stock*a[j]/det),
                             _scale(prev.length, prev.stock*b[j]/det))
        result.append(enclose(interval_add((value, value), shift)))
    return result


def _extension(wall, adjacent):
    """Signed growth of this finite side past its old endpoint, along its own tangent."""
    den = abs(_cross(wall.vector, adjacent.vector))
    d = wall.stock*_dot(wall.vector, adjacent.vector)/den
    product = sqrt_interval(wall.squared*adjacent.squared)
    return interval_sub(_scale(product, adjacent.stock/den), (d, d))


def _foot(length, left, right):
    # Only the shared projected part supports the specified finite normal distance.
    if min(left[0], right[0]) >= 0:
        return 'full', None
    if length[1]+min(left[1], right[1]) <= 0:
        return 'no_span', None
    scale = 10**12
    lo = ceil(max(0, -left[0])*scale)
    hi = floor((length[0]+min(0, right[0]))*scale)
    if hi <= lo:
        return 'unresolved', None
    return 'partial', pair((Fraction(lo, scale), Fraction(hi, scale)))


def _widths(walls):
    result = []
    for i, w in enumerate(walls):
        for other in walls[i+1:]:
            if _cross(w.vector, other.vector) != 0 or _dot(w.vector, other.vector) >= 0:
                continue
            gap = _cross(w.vector, _sub(other.start, w.start))
            width = sqrt_interval(gap**2/w.squared)
            increase = w.stock+other.stock
            result.append(dict(keys=[w.key, other.key], finish_mm=enclose(width),
                               rough_mm=enclose(interval_add(width, (increase, increase))),
                               total_stock_mm=fmt(increase),
                               shift_toward_first_mm=fmt((w.stock-other.stock)/2)))
    return result


def offset_outline(model, section, plan):
    fields(plan, ('normal_stock_mm',))
    axes, walls, area = _read(model, section, plan['normal_stock_mm'])
    _check_holes(walls, section['round_openings'], axes)
    sides, added = [], (Fraction(0), Fraction(0))
    for i, w in enumerate(walls):
        prev, following = walls[i-1], walls[(i+1) % len(walls)]
        left, right = _extension(w, prev), _extension(w, following)
        length = interval_add(w.length, interval_add(left, right))
        # The ordered normals go round exactly once. Positive signed lengths retain
        # this support polygon throughout the linear offset from finish to rough.
        require(length[0] > 0, '留量使侧壁消失或方向反转，需重核粗轮廓 '+w.key)
        coverage, foot = _foot(w.length, left, right)
        row = dict(key=w.key, finish_start_mm=pair(w.start), normal_stock_mm=fmt(w.stock),
                   rough_start_mm=_shifted_corner(prev, w), finish_length_mm=enclose(w.length),
                   rough_length_mm=enclose(length), normal_coverage=coverage)
        if foot is not None:
            row['normal_foot_finish_mm'] = foot
        sides.append(row)
        # dA/dt = sum(stock_i * length_i(t)), with affine lengths and fixed normals.
        added = interval_add(added, _scale(interval_add(w.length, length), w.stock/2))
    limited = [s['key'] for s in sides if s['normal_coverage'] != 'full']
    result = dict(method='normal_stock', axes=axes, walls=sides, plane_widths=_widths(walls),
                  limited_normal_coverage=limited,
                  gross_area_mm2=enclose(interval_add((area, area), added)),
                  added_area_mm2=enclose(added))
    return result, sum(added)/2
