"""Exact 2D line intersections and closed polygon containment on the image plane."""
from collections import defaultdict
from itertools import combinations

from process_chain import require
from process_contours import cycle


def _sub(q, p):
    return tuple(a-b for a, b in zip(q, p))


def _cross(r, s):
    return r[0]*s[1]-r[1]*s[0]


def _covers(q, contour):
    """Even-odd rule with a closed boundary. The point can be on a front edge."""
    inside = False
    for a, b in cycle(contour):
        side = _cross(_sub(b, a), _sub(q, a))
        if not side and all(min(l, r) <= x <= max(l, r) for l, x, r in zip(a, q, b)):
            return True
        if (a[1] > q[1]) != (b[1] > q[1]) and (side > 0) == (b[1] > a[1]):
            inside = not inside
    return inside


def _split(segments):
    """Cut both projections at every crossing and at both ends of each overlap."""
    cuts = {line: set(line) for line in segments}
    for ab, cd in combinations(cuts, 2):
        a, b = ab
        c, d = cd
        if b < c or d < a or max(a[1], b[1]) < min(c[1], d[1]) or max(c[1], d[1]) < min(a[1], b[1]):
            continue
        r, s, diff = _sub(b, a), _sub(d, c), _sub(c, a)
        det = _cross(r, s)
        if not det:
            if not _cross(diff, r):
                cuts[ab].update(q for q in cd if a <= q <= b)
                cuts[cd].update(q for q in ab if c <= q <= d)
        else:
            t, u = _cross(diff, s)/det, _cross(diff, r)/det
            if 0 <= t <= 1 and 0 <= u <= 1:
                q = tuple(x+t*y for x, y in zip(a, r))
                cuts[ab].add(q)
                cuts[cd].add(q)
    return {line: sorted(values) for line, values in cuts.items()}


def add_edges(edges, key, boundary):
    for a, b in cycle(boundary):
        require(a != b, '投影实面有退化边')
        if a[0] != b[0]:
            edges[tuple(sorted((a, b)))].symmetric_difference_update((key,))


def cells(edges):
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
                yield ((left, lo), (right, hi), (right, high), (left, low)), frozenset(inside)
            inside.symmetric_difference_update(events[low, high])
            lo, hi = low, high
        require(not inside, '投影截线未闭合')
