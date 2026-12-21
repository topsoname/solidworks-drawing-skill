"""Remaining material between verified pierced circles and a closed, trimmed outline."""
from itertools import combinations
from math import hypot

from process_blank_profile import planar
from process_chain import bounds, fields, fmt, identifier, number, require, sqrt_interval


def limits(data, count):
    fields(data, ('basis',), ('edge', 'outline_shift', 'between'))
    require(count and ('edge' in data or 'between' in data), '孔边距校核需要孔和对应的最小间距')
    require(('edge' in data) == ('outline_shift' in data), '须同时给出最小孔边距及轮廓偏移上界')
    result = dict(basis=identifier(data['basis']))
    for name in ('edge', 'between', 'outline_shift'):
        if name in data:
            n = number(data[name])
            require(n > 0 or (name == 'outline_shift' and n == 0), '净距须为正，轮廓偏移不能为负')
            result[name] = fmt(n)
    require('between' not in data or count >= 2, '核对孔间余料至少需要两孔')
    return result


def _sub(p, q):
    return tuple(x-y for x, y in zip(p, q))


def _dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def _cross(a, b):
    return a[0]*b[1]-a[1]*b[0]


def _length(v):
    return sqrt_interval(_dot(v, v))


def _xy(point):
    return list(map(float, point))


def _foot(center, row, pts):
    """Lower bound to the finite edge, location type and representative witnesses."""
    if 'segment' in row:
        p, q = pts
        d = _sub(q, p)
        t = min(1, max(0, _dot(d, _sub(center, p))/_dot(d, d)))
        near = tuple(x+t*y for x, y in zip(p, d))
        return _length(_sub(center, near))[0], 'line' if 0 < t < 1 else 'endpoint', [_xy(near)]
    c = pts[0]
    radius = number(row['diameter'])/2
    v = _sub(center, c)
    lo, hi = _length(v)
    if hi == 0:
        return radius, 'concentric', []
    if row['sweep'] != 360:
        _, p, q, mid = pts
        start, end = _sub(p, c), _sub(q, c)
        sign = 1 if _cross(start, _sub(mid, c)) > 0 else -1
        sides = sign*_cross(start, v), sign*_cross(v, end)
        # A reflex arc covers the union of the two half-planes.
        inside = min(sides) >= 0 if row['sweep'] <= 180 else max(sides) >= 0
        if not inside:
            values = [(_length(_sub(center, x))[0], x) for x in (p, q)]
            gap = min(value for value, _ in values)
            return gap, 'endpoint', [_xy(x) for value, x in values if value == gap]
    scale = float(radius)/hypot(*_xy(v))
    point = [float(x)+scale*float(y) for x, y in zip(c, v)]
    return max(0, lo-radius, radius-hi), 'radial', [point]


def _travel(spec, actual):
    """Offset from the inspected center, using the first end and first side."""
    deviations = []
    for key, measured in [('from_fixed', 'from_tip'), ('from_side', 'from_side')]:
        where = number(actual[measured])
        deviations.append(max(abs(limit-where) for limit in bounds(spec[key])))
    return _length(deviations)[1]


def measure(row, targets, axes, measured, plan):
    """All holes consume material even when pierced at a different station."""
    from process_sheet_route import separation

    outer, holes = [], {}
    for edge in targets:
        pts = [tuple(map(number, pt)) for pt in planar(edge, axes)]
        if edge['outer']:
            outer.append((edge, pts))
        else:
            holes[edge['feature']] = (pts[0], number(edge['diameter'])/2, edge['source'])
    output = dict(to_outline=[], between_holes=[], limits=plan or None)
    issues = []
    for key in sorted(holes):
        center, radius, source = holes[key]
        candidates = []
        for edge, pts in outer:
            distance, kind, points = _foot(center, edge, pts)
            candidates.append((distance, dict(role=edge['role'], source=edge['source'],
                                              location=kind, points=points)))
        nearest = min(x for x, _ in candidates)
        require(nearest > radius, f'{key} 孔口触及或越过落料外轮廓')
        record = dict(hole=key, source=source, model_gap=fmt(nearest-radius),
                      witnesses=[w for x, w in candidates if x == nearest])
        if 'edge' in plan:
            spec = row['outgoing'][key]
            travel = _travel(spec, measured[key])
            lower = nearest-travel-bounds(spec['diameter'])[1]/2-number(plan['outline_shift'])
            record.update(center_shift_upper=fmt(travel), lower=fmt(lower))
            if lower < number(plan['edge']):
                issues.append(f"{key} 孔边距下界 {fmt(lower)} mm 小于 {plan['edge']} mm")
        output['to_outline'].append(record)
    for i, j in combinations(sorted(holes), 2):
        a, r, sa = holes[i]
        b, s, sb = holes[j]
        gap = _length(_sub(a, b))[0]-r-s
        require(gap > 0, f'{i} 与 {j} 实际孔口相交或相切')
        d2, radii = separation(row['outgoing'][i], row['outgoing'][j])
        lower = sqrt_interval(d2)[0]-radii
        output['between_holes'].append(dict(holes=[i, j], sources=[sa, sb],
                                            model_gap=fmt(gap), lower=fmt(lower)))
        if 'between' in plan and lower < number(plan['between']):
            issues.append(f"{i} 与 {j} 孔间净距下界 {fmt(lower)} mm 小于 {plan['between']} mm")
    return output, issues
