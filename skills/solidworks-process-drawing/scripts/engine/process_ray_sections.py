"""Exact areas and material lengths along parallel sight lines in a planar solid."""
from collections import defaultdict
from fractions import Fraction

from process_chain import fmt, require
from process_contours import cycle, transform, vertices
from process_facets import dot
from process_material import _det, _fan, _height, _integral6, _volume
from process_projection import vector
from process_screen import _split


def _cells(edges):
    """Between consecutive crossings the order of every boundary is fixed."""
    xs = sorted({x for cuts in _split(edges).values() for x, _ in cuts})
    for left, right in zip(xs, xs[1:]):
        events = defaultdict(set)
        for ((a, b), (c, d)), members in edges.items():
            if a <= left and right <= c:
                slope = (d-b)/(c-a)
                # Several collinear edges can cover the same open strip.
                y = (b+slope*(left-a), b+slope*(right-a))
                events[y].symmetric_difference_update(members)
        inside = set()
        for low, high in sorted(events, key=sum):
            if inside:
                require(lo <= low and hi <= high and (lo, hi) != (low, high),
                        '投影轮廓在分区内仍有交叉')
                yield ((left, lo), (right, hi), (right, high), (left, low)), inside
            inside.symmetric_difference_update(events[low, high])
            lo, hi = low, high
        require(not inside, '投影截线未闭合')


def _planes(surfaces, axis, eye):
    # Project along eye onto the coordinate plane perpendicular to axis.
    # eye[axis] == 1. This shear preserves volume and all area ratios in a face.
    i, j = (axis+1) % 3, (axis+2) % 3
    planes, areas, edges = {}, {}, defaultdict(set)
    for key, ((n, offset), _, scale, loop) in surfaces.items():
        forward = dot(n, eye)
        if not forward:
            continue
        planes[key] = -n[i]/forward, -n[j]/forward, offset/forward
        areas[key] = scale*forward/2
        boundary = transform(loop, lambda p: (p[i]-p[axis]*eye[i], p[j]-p[axis]*eye[j]))
        for a, b in cycle(boundary):
            require(a != b, '投影实面有退化边')
            if a[0] != b[0]:
                edges[tuple(sorted((a, b)))].symmetric_difference_update((key,))
    return planes, areas, edges


def _order(poly, inside, planes, areas):
    """Depth is affine. Verify orientation and ordering over the entire cell."""
    mid = tuple(sum(t)/4 for t in zip(*poly))
    keys = sorted(inside, key=lambda k: _height(planes[k], mid))
    require(len(keys) % 2 == 0 and all((areas[k] > 0) == bool(i % 2)
                                      for i, k in enumerate(keys)), '入射与出射面次序不符')
    for a, b in zip(keys, keys[1:]):
        lower, upper = planes[a], planes[b]
        require(_height(lower, mid) < _height(upper, mid) and
                all(_height(lower, p) <= _height(upper, p) for p in poly),
                '投影分区内实面交叉或重合')
    return keys


def _fractions(parts, area):
    return {k: fmt(a / area) for k, a in sorted(parts.items())}


def _sweep(surfaces, axis, eye):
    planes, areas, edges = _planes(surfaces, axis, eye)
    coverage = defaultdict(Fraction)
    shadows = defaultdict(lambda: defaultdict(Fraction))
    nearest = defaultdict(lambda: defaultdict(Fraction))
    layers = defaultdict(Fraction)
    volume6 = gaps6 = Fraction(0)
    for poly, inside in _cells(edges):
        keys = _order(poly, inside, planes, areas)
        area = sum(_det(*tri) for tri in _fan(poly))/2
        layers[len(keys)//2] += area
        # From each direction count every overlapping front face, but credit
        # the covered part to the closest face exactly once.
        for row in (keys[::2], keys[::-2]):
            for i, target in enumerate(row):
                coverage[target] += area
                for other in row[:i]:
                    shadows[target][other] += area
                if i:
                    nearest[target][row[0]] += area
        hits = [_integral6(poly, planes[k]) for k in keys]
        material = sum(hits[1::2])-sum(hits[::2])
        volume6 += material
        gaps6 += hits[-1]-hits[0]-material
    require(volume6 > 0 and gaps6 >= 0 and volume6/6 == _volume(surfaces),
            '逐层积分与实体体积不符')
    faces = {}
    for key, signed in areas.items():
        area = abs(signed)
        covered = sum(nearest[key].values(), Fraction(0))
        require(coverage[key] == area and 0 <= covered <= area, '遮挡分区与实面投影面积不符')
        faces[key] = dict(unobstructed=not covered, blocked_by=_fractions(shadows[key], area),
                          frontmost_by=_fractions(nearest[key], area),
                          visible_fraction=fmt(1-covered/area))
    # The sheared screen is a metric drawing plane only in a principal view.
    summary = None
    if sum(bool(a) for a in eye) == 1:
        summary = dict(footprint_mm2=fmt(sum(layers.values())),
                       layers=[dict(intervals=n, area_mm2=fmt(a)) for n, a in sorted(layers.items())],
                       material_mm3=fmt(volume6/6), between_mm3=fmt(gaps6/6))
    return faces, summary


class RayMap:
    """Reuse a single partition for parallel and opposite view directions."""

    def __init__(self, surfaces):
        self.surfaces = surfaces
        self.maps = {}

    def _cast(self, eye):
        axis = max(range(3), key=lambda k: abs(eye[k]))
        direction = tuple(Fraction(x)/eye[axis] for x in eye)
        if direction not in self.maps:
            self.maps[direction] = _sweep(self.surfaces, axis, direction)
        return self.maps[direction]

    def face(self, name, eye):
        (normal, offset), _, _, _ = self.surfaces[name]
        require(dot(normal, eye) > 0, '观察方向应朝向被查面的外侧')
        # A supporting plane has no solid in its outward half-space. Avoid
        # constructing a separate auxiliary arrangement for each convex facet.
        if normal == eye and sum(bool(a) for a in eye) > 1 and all(
                dot(normal, p) <= offset for _, _, _, loop in self.surfaces.values() for p in vertices(loop)):
            return dict(unobstructed=True, blocked_by={}, frontmost_by={}, visible_fraction='1')
        return self._cast(eye)[0][name]

    def principal(self, axes):
        return [dict(views=[a, b], **self._cast(vector(axes[a][2]))[1])
                for a, b in (('F', 'B'), ('R', 'L'), ('U', 'D'))]
