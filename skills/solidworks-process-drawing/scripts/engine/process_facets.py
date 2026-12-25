"""Closed straight-edged solids from a single, read-only SOLIDWORKS scan."""
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import combinations
from math import dist, isclose, sqrt

from process_chain import fields, number, require
from process_contours import cycle, region_of, rings, vertices
from process_screen import _covers, _split
from process_compare import EPS, _read, _vector, geometry_signature


def _faces(records):
    # A face number is local to this live scan. Persist the geometry instead.
    by_id = {f['j']: geometry_signature([f]) for f in records}
    require(len(by_id) == len(set(by_id.values())) == len(records), '平面特征重复或身份不唯一')
    return by_id


def _intersection(ends, faces, proof):
    """Accept an SPCURVE only on the unique common line of two planar faces."""
    fields(proof, ('kind', 'points'))
    pts = proof['points']
    require(proof['kind'] == 3006 and isinstance(pts, list) and len(pts) == 9,
            '平面交线缺少完整的有限边记录')
    a, b = ends
    direction = [y-x for x, y in zip(a, b)]
    length = dist(a, b)
    u, v = [_vector(f['props'], 3) for f in faces]
    require(length > 1e-6 and all(abs(dot(n, n)-1) < 1e-6 for n in (u, v))
            and 1-abs(dot(u, v)) > 1e-8 and all(abs(dot(n, direction)) <= 1e-6 for n in (u, v)),
            '非平行两面的方向与交线不符')
    require(all(dist(p, _vector(q, 3)) <= 1e-6 for p, q in zip(ends, (pts[0], pts[-1]))),
            '交线两端与有限边不对应')
    prior = None
    for p in pts:
        offset = [x-y for x, y in zip(_vector(p, 3), a)]
        t = dot(direction, offset)/(length*length)
        point = [x+t*d for x, d in zip(a, direction)]
        require(dist(p, point) <= 1e-6 and (prior is None or t > prior),
                '交线采样偏离或沿有限边回折')
        prior = t


def facets(doc, scan, api):
    """Omit this optional trace if the model or a COM edge is unsupported."""
    if not scan.faces or any(f['code'][0] != 4001 for f in scan.faces):
        return {}
    try:
        bodies = doc.GetBodies2(0, False) or ()
        if len(bodies) not in (1, 2):
            return {}
        lookup = _faces(scan.faces)
        records = {lookup[f['j']]: f for f in scan.faces}
        groups = [_edges(body, api, scan, lookup, records) for body in bodies]
        if not all(groups):
            return {}
        if len(groups) == 1:
            return dict(planar_edges=groups[0])
        return dict(planar_bodies=sorted(groups, key=lambda rows: sorted(
            {k for row in rows for k in row['faces']})))
    except (TypeError, AttributeError, IndexError, KeyError, ValueError):
        pass
    except Exception as exc:
        if type(exc).__name__ not in ('com_error', 'COMError'):
            raise
    return {}


def _edges(body, api, scan, lookup, records):
    rows = []
    for edge in api.call(body.GetEdges):
        curve = api.call(edge.GetCurve)
        kind = api.call(curve.Identity)
        if kind != 3006 and (kind != 3001 or not api.call(curve.IsLine)):
            return []
        p = api.call(edge.GetCurveParams3)
        ends = sorted(api.vector(api.call(point), 7) for point in (p.StartPoint, p.EndPoint))
        adj = sorted(lookup[j] for j in scan.adj(edge))
        lo, hi = api.call(p.UMinValue), api.call(p.UMaxValue)
        length = curve.GetLength3(lo, hi)*1000
        if len(set(adj)) != 2 or len(adj) != 2 or not isclose(dist(*ends), length, abs_tol=1e-6):
            return []
        row = dict(ends=ends, faces=adj, length_mm=round(length, 8))
        if kind == 3006:
            require(lo < hi, '平面交线参数范围无效')
            pts = [api.vector(edge.Evaluate2(lo+(hi-lo)*i/8, 0)[:3], 8) for i in range(9)]
            if dist(pts[-1], ends[0]) < dist(pts[0], ends[0]):
                pts.reverse()
            row['intersection'] = dict(kind=kind, points=pts)
            _intersection(ends, [records[k] for k in adj], row['intersection'])
        rows.append(row)
    return sorted(rows, key=lambda r: r['ends'])


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def normal(points):
    # Twice the oriented area vector. Inner contours have opposite winding.
    return tuple(sum(a[i]*b[j]-a[j]*b[i] for a, b in cycle(points))
                 for i, j in ((1, 2), (2, 0), (0, 1)))


def _cycles(edges):
    neighbors = defaultdict(set)
    for a, b in edges:
        neighbors[a].add(b)
        neighbors[b].add(a)
    require(len(edges) >= 3 and all(len(v) == 2 for v in neighbors.values())
            and len(edges) == len(neighbors), '平面边界有开口、重边或分叉')
    unvisited = set(neighbors)
    while unvisited:
        first = min(unvisited)
        points = [first]
        unvisited.remove(first)
        nxt = min(neighbors[first])
        while nxt != first:
            require(nxt in unvisited, '平面边界未闭合')
            points.append(nxt)
            unvisited.remove(nxt)
            nxt, = neighbors[nxt] - {points[-2]}
        yield tuple(points)


def _nested(rims, axis):
    """The largest ring must enclose all others. No touches, islands or crossings."""
    contours = [tuple(p[:axis]+p[axis+1:] for p in ring) for ring in rims]
    segments = [tuple(sorted(edge)) for contour in contours for edge in cycle(contour)]
    require(len({p for contour in contours for p in contour}) == len(segments)
            and all(len(points) == 2 for points in _split(segments).values()),
            '同一实面轮廓交叉、回折或相切')
    outer, *holes = contours
    for i, hole in enumerate(holes):
        require(_covers(hole[0], outer) and not any(_covers(hole[0], other)
                for j, other in enumerate(holes) if j != i), '平面内环越界或互相嵌套')


def _loop(edges, face):
    # Use an axis on which an area projects without collapsing. Normalize
    # winding on the original points, before any rounded vertex is recovered.
    outward = face['props']
    axis = max(range(3), key=lambda j: abs(outward[j]))
    rims = sorted(_cycles(edges), key=lambda r: -abs(normal(r)[axis]))
    _nested(rims, axis)
    ordered = []
    for i, ring in enumerate(rims):
        side = dot(normal(ring), outward)
        require(side != 0, '实面轮廓面积为零或朝向不明')
        ordered.append(ring if (side > 0) == (i == 0) else ring[::-1])
    region = region_of(ordered)
    n = normal(region)
    size = sqrt(dot(n, n))
    _, area, box = face['code']
    require(size > 0 and isclose(size/2, area, rel_tol=1e-7, abs_tol=.00003), '边界面积与实面不符')
    require(all(abs(dot(n, p)-dot(n, ordered[0][0])) <= size*1e-6 for p in vertices(region)),
            '边端点不共面')
    require(all(box[i]-EPS <= p[i] <= box[i+3]+EPS for p in vertices(region) for i in range(3)),
            '边端点离开相邻实面范围')
    require(dist(tuple(x/size for x in n), outward) < 1e-6, '实面方向与轮廓法向不符')
    return region


def _connected(graph):
    seen = set()
    todo = [min(graph)]
    while todo:
        p = todo.pop()
        if p not in seen:
            seen.add(p)
            todo.extend(graph[p]-seen)
    return len(seen) == len(graph)


def _manifold(edges, loops):
    # Each vertex must have a single fan of incident faces. Two closed fans
    # that merely touch at one vertex do not form a machinable solid.
    links = defaultdict(lambda: defaultdict(set))
    adjacent = defaultdict(set)
    for edge, (a, b) in edges.items():
        adjacent[a].add(b)
        adjacent[b].add(a)
        for p in edge:
            links[p][a].add(b)
            links[p][b].add(a)
    require(all(_connected(link) for link in links.values()), '实体顶点的相邻面不连通')
    # A perforated face contributes 1 minus the number of inner rings.
    chi = len(links)-len(edges)+sum(2-len(rings(face)) for face in loops.values())
    # The rims of a window are connected through the faces, not through
    # extra model edges. Test connectivity in the face adjacency graph.
    require(_connected(adjacent) and chi <= 2 and chi % 2 == 0, '需要单一连通闭合实体')


def _cross(a, b):
    return tuple(a[i-2]*b[i-1]-a[i-1]*b[i-2] for i in range(3))


def _plane_ratio(face):
    raw = face['props']
    scale = max(map(abs, raw))
    if not scale:
        return
    unit = [x/scale for x in raw]
    exact = tuple(Fraction(x).limit_denominator(10000) for x in unit)
    if all(bool(x) == bool(y) and abs(float(x)-y) < 1e-13 for x, y in zip(exact, unit)):
        return exact


def _intersection_point(planes):
    for (a, d), (b, e), (c, f) in combinations(planes, 3):
        u, v, w = _cross(b, c), _cross(c, a), _cross(a, b)
        det = dot(a, u)
        if abs(det) < Fraction(1, 1000):
            continue
        p = tuple((d*x+e*y+f*z)/det for x, y, z in zip(u, v, w))
        if all(dot(n, p) == offset for n, offset in planes):
            return p
        return


def _reconstruct(loops, specs):
    """Recover an isolated rounded vertex from independent planes, never from proximity."""
    incident = defaultdict(list)
    candidates = set()
    for key, loop in loops.items():
        n = _plane_ratio(specs[key])
        offsets = Counter(dot(n, p) for p in vertices(loop)) if n else {}
        for p in vertices(loop):
            incident[p].append(key)
            if len(offsets) == 2 and offsets[dot(n, p)] == 1:
                candidates.add(p)
    result = {}
    for p in candidates:
        if any(round(x, 7) != x for x in p):
            continue
        planes = []
        for key in incident[p]:
            n = _plane_ratio(specs[key])
            # Each incident face needs at least two other independent readings.
            if n is None or any(q in candidates and q != p for q in vertices(loops[key])):
                break
            offsets = {dot(n, q) for q in vertices(loops[key]) if q != p}
            if len(offsets) != 1:
                break
            planes.append((n, offsets.pop()))
        else:
            pt = _intersection_point(planes)
            if pt and pt != p and all(abs(x-y) < Fraction(1, 20000000) for x, y in zip(pt, p)):
                result[p] = pt
    return result


def shell(report):
    """Check the source, incidence, metric data and winding before projection."""
    info, _, _ = _read(report)
    faces = report['faces']
    require(all(f['code'][0] == 4001 for f in faces) and not info['source_issues']
            and not report['holes'], '只接受无待查项的单实体全平面读回')
    return info, *boundaries(faces, report.get('planar_edges'))


def boundaries(faces, rows):
    """The same topology and metrics must hold in a saved report and in the live part."""
    require(faces and all(f['code'][0] == 4001 for f in faces), '需要全平面实体')
    require(isinstance(rows, list) and rows, '请用当前 inspect 重新提取单实体直边和相邻面')
    require(all(type(f.get('j')) is int and f['j'] >= 0 for f in faces), '缺少扫描面号')
    lookup = _faces(faces)
    specs = {lookup[f['j']]: f for f in faces}
    sides = defaultdict(list)
    edges = {}
    for item in rows:
        fields(item, ('ends', 'length_mm', 'faces'), ('intersection',))
        pair, adj = item['ends'], item['faces']
        require(isinstance(adj, list) and len(adj) == 2 and adj[0] != adj[1]
                and all(isinstance(k, str) and k in specs for k in adj), '实体边的两侧面不唯一')
        require(isinstance(pair, list) and len(pair) == 2, '实体边缺少两端')
        a, b = sorted(tuple(map(number, _vector(p, 3))) for p in pair)
        require(a != b and (a, b) not in edges and number(item['length_mm']) > 0
                and isclose(dist(a, b), float(item['length_mm']), abs_tol=1e-6), '实体边重复或弦长不符')
        if 'intersection' in item:
            _intersection(sorted(pair), [specs[k] for k in adj], item['intersection'])
        edges[a, b] = tuple(sorted(adj))
        for key in adj:
            sides[key].append((a, b))
    loops = {k: _loop(sides[k], f) for k, f in specs.items()}
    directions = Counter(e for loop in loops.values() for e in cycle(loop))
    require(all(directions[a, b] == directions[b, a] == 1 for a, b in edges),
            '共边两侧面朝向不一致')
    _manifold(edges, loops)
    changes = _reconstruct(loops, specs)
    if changes:
        def restored(pair):
            return tuple(sorted(changes.get(p, p) for p in pair))
        points = {p for edge in edges for p in edge}
        require(len({changes.get(p, p) for p in points}) == len(points), '交点复算后顶点重合')
        edges = {restored(edge): adj for edge, adj in edges.items()}
        original = loops
        loops = {k: _loop([restored(e) for e in sides[k]], f) for k, f in specs.items()}
        require(all(dot(normal(v), normal(loops[k])) > 0 for k, v in original.items()), '交点复算后朝向改变')
    volume6 = sum(dot(normal(loop), rings(loop)[0][0]) for loop in loops.values())
    require(volume6 > 0, '外法向或实体体积无效')
    return edges, loops
