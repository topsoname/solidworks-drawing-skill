"""Connected positive-area regions of contact between two opposed planar faces."""
from collections import Counter, defaultdict
from fractions import Fraction

from process_chain import fmt, pair, require, sqrt_interval
from process_contours import cycle, transform
from process_edge_projection import coords
from process_facets import dot
from process_material import _det, _fan, _integral6
from process_screen import _covers, _split, add_edges, cells


def _components(parts):
    """Join adjacent strips only across a common side of positive length."""
    ends = defaultdict(list)
    neighbors = defaultdict(set)
    for i, (a, b, c, d) in enumerate(parts):
        for lo, hi, j in ends[a[0]]:
            if max(a[1], lo) < min(d[1], hi):
                neighbors[i].add(j)
                neighbors[j].add(i)
        ends[b[0]].append((b[1], c[1], i))
    unseen = set(range(len(parts)))
    while unseen:
        todo = [min(unseen)]
        group = []
        while todo:
            i = todo.pop()
            if i in unseen:
                unseen.remove(i)
                group.append(parts[i])
                todo.extend(neighbors[i])
        yield group


def _boundary(group):
    # Cancel shared edges even where the neighboring strip has extra vertices.
    edges = [tuple(sorted((p, q))) for poly in group for p, q in cycle(poly) if p != q]
    cuts = _split(edges)
    uses = Counter(span for edge in edges for span in zip(cuts[edge], cuts[edge][1:]))
    require(max(uses.values()) <= 2, '接触分区内有重边')
    graph = defaultdict(set)
    for (a, b), count in uses.items():
        if count == 1:
            graph[a].add(b)
            graph[b].add(a)
    # Remaining collinear degree-two vertices are strip boundaries, not corners.
    for p in sorted(graph):
        if len(graph[p]) == 2:
            a, b = sorted(graph[p])
            if a < p < b and not _det(a, p, b):
                graph[a].remove(p)
                graph[b].remove(p)
                graph[a].add(b)
                graph[b].add(a)
                del graph[p]
    require(graph and all(len(v) % 2 == 0 for v in graph.values()), '接触区域边界未闭合')
    return sorted((a, b) for a, adjacent in graph.items() for b in adjacent if a < b)


def _moments(group):
    area = sum(_det(*tri) for poly in group for tri in _fan(poly))/2
    require(area > 0, '接触分区面积无效')
    center = tuple(sum(_integral6(poly, f) for poly in group)/(6*area)
                   for f in ((1, 0, 0), (0, 1, 0)))
    return area, center


def _location(q, boundary, group):
    if any(p <= q <= r and not _det(p, r, q) for p, r in boundary):
        return 'boundary'
    return 'inside' if any(_covers(q, poly) for poly in group) else 'outside'


def regions(first, second, expected):
    """Use the same scale and plane as the independently integrated contact area."""
    (n, offset), axis, _, _ = first
    require(first[0] == second[0] and abs(n[axis]) == 1, '接触面没有相同的投影平面')
    i, j = (axis+1) % 3, (axis+2) % 3

    def spatial(p):
        h = (offset-n[i]*p[0]-n[j]*p[1])/n[axis]
        point = [None]*3
        point[i], point[j], point[axis] = p[0], p[1], h
        return tuple(point)

    def measures(area, center, rim, group):
        return dict(area_mm2=pair(sqrt_interval(area**2*dot(n, n))),
                    centroid_mm=list(map(fmt, spatial(center))),
                    centroid_location=_location(center, rim, group))

    edges = defaultdict(set)
    for idx, surface in enumerate((first, second)):
        add_edges(edges, idx, transform(surface[3], lambda p: (p[i], p[j])))
    parts = [poly for poly, owners in cells(edges) if len(owners) == 2]
    require(parts, '接触面未能分区')
    area, center = _moments(parts)
    require(area == expected, '接触分区总面积与贴合面积不符')
    footprints = []
    rim = []
    total = Fraction(0)
    for group in _components(parts):
        segments = _boundary(group)
        a, c = _moments(group)
        total += a
        rim.extend(segments)
        lines = sorted(tuple(sorted(map(spatial, edge))) for edge in segments)
        footprints.append(dict(measures(a, c, segments, group), fraction=fmt(a/area),
                               boundary_mm=[coords(line) for line in lines]))
    require(total == area, '接触分区面积合计不符')
    return dict(measures(area, center, rim, parts), regions=footprints)
