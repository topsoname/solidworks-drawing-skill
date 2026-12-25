"""Exact overlap of single-shell solids on the recorded planar vertices, in one frame."""
from collections import defaultdict
from fractions import Fraction

from process_chain import fmt, pair, require, sqrt_interval
from process_facets import dot, normal
from process_contours import cycle, rings, vertices


def _det(a, b, p):
    return (b[0]-a[0])*(p[1]-a[1]) - (b[1]-a[1])*(p[0]-a[0])


def _fan(loop):
    for q, r in zip(loop[1:], loop[2:]):
        yield loop[0], q, r


def _triangles(loop, axis):
    # Signed fans cover a concave footprint once and cancel outside it.
    for contour in rings(loop):
        poly = [(p[(axis+1) % 3], p[(axis+2) % 3]) for p in contour]
        for a, b, c in _fan(poly):
            d = _det(a, b, c)
            if d:
                yield (1, (a, b, c)) if d > 0 else (-1, (a, c, b))


def _trim(poly, evaluate):
    """Clip a convex polygon by a linear half plane. A touch has zero area."""
    out = []
    a = poly[-1]
    u = evaluate(a)
    for b in poly:
        v = evaluate(b)
        if u*v < 0:
            out.append(tuple(x+(y-x)*u/(u-v) for x, y in zip(a, b)))
        if v >= 0:
            out.append(b)
        a, u = b, v
    return out


def _pieces(a, b):
    for sign1, left in a:
        for sign2, right in b:
            if any(max(x) <= min(y) or max(y) <= min(x) for x, y in zip(zip(*left), zip(*right))):
                continue
            poly = left
            for u, v in cycle(right):
                poly = _trim(poly, lambda p: _det(u, v, p))
                if len(poly) < 3:
                    break
            else:
                yield sign1*sign2, poly


def _height(plane, p):
    return plane[0]*p[0]+plane[1]*p[1]+plane[2]


def _integral6(poly, plane):
    # The mean height of an affine function on a triangle is its mean vertex height.
    return sum(_det(*tri)*sum(_height(plane, q) for q in tri) for tri in _fan(poly))


def _minimum6(poly, a, b):
    delta = tuple(x-y for x, y in zip(a, b))
    values = [_height(delta, p) for p in poly]
    if max(values) <= 0:
        return _integral6(poly, a)
    if min(values) >= 0:
        return _integral6(poly, b)
    left = _trim(poly, lambda p: -_height(delta, p))
    right = _trim(poly, lambda p: _height(delta, p))
    return _integral6(left, a) + _integral6(right, b)

def _surface(loop):
    n = normal(loop)
    axis = max(range(3), key=lambda k: abs(n[k]))
    area2 = abs(n[axis])
    direction = tuple(x/area2 for x in n)
    offset = dot(direction, rings(loop)[0][0])
    require(all(dot(direction, p) == offset for p in vertices(loop)),
            '读回顶点在记录精度下不严格共面，暂不判定材料差异')
    return (direction, offset), axis, area2, loop


def _layers(surfaces, axis):
    i, j = (axis+1) % 3, (axis+2) % 3
    for (n, offset), _, _, loop in surfaces.values():
        if n[axis]:
            plane = -n[i]/n[axis], -n[j]/n[axis], offset/n[axis]
            yield plane, list(_triangles(loop, axis))


def _overlap(a, b, axis):
    # Along almost every ray, the indicator of the solid equals the sum of
    # signed half-lines below its face hits. The intersection multiplies
    # those indicators. The common lower datum cancels for closed shells.
    upper = list(_layers(b, axis))
    integral = Fraction(0)
    for pa, fa in _layers(a, axis):
        for pb, fb in upper:
            integral += sum(sign*_minimum6(poly, pa, pb) for sign, poly in _pieces(fa, fb))
    return integral/6


def _coverage(surfaces, other):
    planes = defaultdict(list)
    for name, (plane, axis, _, loop) in other.items():
        planes[plane].append((name, list(_triangles(loop, axis))))
    result = {}
    for name, (plane, axis, area, loop) in sorted(surfaces.items()):
        source = list(_triangles(loop, axis))
        portions = {}
        for key, target in sorted(planes[plane]):
            common = sum(sign*_det(*tri) for sign, poly in _pieces(source, target)
                         for tri in _fan(poly))
            require(common >= 0, '同向共面交叠区域无效')
            if common:
                portions[key] = common/area
        shared = sum(portions.values(), Fraction(0))
        require(shared <= 1, '同面保留范围有重叠')
        n, offset = plane
        result[name] = dict(normal_ratio=list(map(fmt, n)), offset_mm=fmt(offset),
                            area_mm2=pair(sqrt_interval(area*area*dot(n, n)/4)),
                            common_fraction=fmt(shared),
                            by_face={k: fmt(f) for k, f in portions.items()})
    return result


def _volume(surfaces):
    return sum(area * plane[1] for plane, _, area, _ in surfaces.values()) / 6


def describe(shapes):
    """Material occupancy and same-facing surface overlap, never a cutting prescription."""
    counts = [dict(vertices=len({p for e in edges for p in e}), edges=len(edges), faces=len(loops))
              for _, edges, loops in shapes]
    try:
        surfaces = [{key: _surface(loop) for key, loop in loops.items()} for _, _, loops in shapes]
        volumes = [_volume(s) for s in surfaces]
        for row, volume in zip(counts, volumes):
            row['volume_mm3'] = fmt(volume)
        result = dict(solids=counts, status='review_only', released=False)
        if len(shapes) == 1:
            return result
        a, b = surfaces
        # Prefer the axis with the fewest pairs of projected triangles.
        def cost(axis):
            def count(s):
                return sum(len(ring)-2 for (n, _), _, _, loop in s.values() if n[axis]
                           for ring in rings(loop))
            return count(a)*count(b)
        shared = _overlap(a, b, min(range(3), key=cost))
        require(0 <= shared <= min(volumes), '实体共有体积越界')
        return dict(result, common_mm3=fmt(shared), removed_mm3=fmt(volumes[0]-shared),
                    added_mm3=fmt(volumes[1]-shared), before_faces=_coverage(a, b),
                    after_faces=_coverage(b, a))
    except ValueError as exc:
        return dict(solids=counts, status='hold', released=False, reason=str(exc))
