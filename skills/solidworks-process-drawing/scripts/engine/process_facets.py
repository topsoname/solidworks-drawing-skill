"""Closed straight-edged solids from a single, read-only SOLIDWORKS scan."""
from collections import Counter, defaultdict
from math import dist, isclose, sqrt

from process_chain import fields, number, require
from process_compare import EPS, _read, _vector, geometry_signature


def _faces(records):
    # A face number is local to this live scan. Persist the geometry instead.
    by_id = {f['j']: geometry_signature([f]) for f in records}
    require(len(by_id) == len(set(by_id.values())) == len(records), '平面特征重复或身份不唯一')
    return by_id


def facets(doc, scan, api):
    """Omit this optional trace if the model or a COM edge is unsupported."""
    if not scan.faces or any(f['code'][0] != 4001 for f in scan.faces):
        return {}
    try:
        bodies = doc.GetBodies2(0, False) or ()
        if len(bodies) != 1:
            return {}
        lookup = _faces(scan.faces)
        rows = []
        for edge in api.call(bodies[0].GetEdges):
            curve = api.call(edge.GetCurve)
            if api.call(curve.Identity) != 3001 or not api.call(curve.IsLine):
                return {}
            p = api.call(edge.GetCurveParams3)
            ends = sorted(api.vector(api.call(point), 7) for point in (p.StartPoint, p.EndPoint))
            adj = sorted(lookup[j] for j in scan.adj(edge))
            length = curve.GetLength3(api.call(p.UMinValue), api.call(p.UMaxValue))*1000
            if len(set(adj)) != 2 or len(adj) != 2 or not isclose(dist(*ends), length, abs_tol=1e-6):
                return {}
            rows.append(dict(ends=ends, faces=adj, length_mm=round(length, 8)))
        if rows:
            return dict(planar_edges=sorted(rows, key=lambda r: r['ends']))
    except (TypeError, AttributeError, IndexError, KeyError, ValueError):
        pass
    except Exception as exc:
        if type(exc).__name__ not in ('com_error', 'COMError'):
            raise
    return {}


def cycle(points):
    return zip(points, points[1:]+points[:1])


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def normal(points):
    # Twice the oriented area vector. Valid for a simple concave loop too.
    return tuple(sum(a[i]*b[j]-a[j]*b[i] for a, b in cycle(points))
                 for i, j in ((1, 2), (2, 0), (0, 1)))


def _loop(edges, face):
    neighbors = defaultdict(set)
    for a, b in edges:
        neighbors[a].add(b)
        neighbors[b].add(a)
    require(len(edges) >= 3 and all(len(v) == 2 for v in neighbors.values()), '平面边界有开口或分叉')
    points = [min(neighbors)]
    nxt = min(neighbors[points[0]])
    while nxt != points[0]:
        require(len(points) < len(edges), '平面边界未闭合')
        points.append(nxt)
        nxt, = neighbors[nxt] - {points[-2]}
    require(len(points) == len(edges), '暂只接受每面一条闭环的实体')
    n = normal(points)
    size = sqrt(dot(n, n))
    _, area, box = face['code']
    require(size > 0 and isclose(size/2, area, rel_tol=1e-7, abs_tol=.00003), '边界面积与实面不符')
    require(all(abs(dot(n, p)-dot(n, points[0])) <= size*1e-6 for p in points),
            '边端点不共面')
    require(all(box[i]-EPS <= p[i] <= box[i+3]+EPS for p in points for i in range(3)),
            '边端点离开相邻实面范围')
    if dot(n, face['props']) < 0:
        points.reverse()
        n = tuple(-x for x in n)
    require(dist(tuple(x/size for x in n), face['props']) < 1e-6, '实面方向与轮廓法向不符')
    return tuple(points)


def shell(report):
    """Check the source, incidence, metric data and winding before projection."""
    info, _, _ = _read(report)
    faces = report['faces']
    require(all(f['code'][0] == 4001 for f in faces) and not info['source_issues']
            and not report['holes'], '只接受无待查项的单实体全平面读回')
    rows = report.get('planar_edges')
    require(isinstance(rows, list) and rows, '请用当前 inspect 重新提取单实体直边和相邻面')
    require(all(type(f.get('j')) is int and f['j'] >= 0 for f in faces), '缺少扫描面号')
    lookup = _faces(faces)
    specs = {lookup[f['j']]: f for f in faces}
    sides = defaultdict(list)
    edges = {}
    graph = defaultdict(set)
    for item in rows:
        fields(item, ('ends', 'length_mm', 'faces'))
        pair, adj = item['ends'], item['faces']
        require(isinstance(adj, list) and len(adj) == 2 and adj[0] != adj[1]
                and all(isinstance(k, str) and k in specs for k in adj), '实体边的两侧面不唯一')
        require(isinstance(pair, list) and len(pair) == 2, '实体边缺少两端')
        a, b = sorted(tuple(map(number, _vector(p, 3))) for p in pair)
        require(a != b and (a, b) not in edges and number(item['length_mm']) > 0
                and isclose(dist(a, b), float(item['length_mm']), abs_tol=1e-6), '实体边重复或弦长不符')
        graph[a].add(b)
        graph[b].add(a)
        edges[a, b] = tuple(sorted(adj))
        for key in adj:
            sides[key].append((a, b))
    loops = {k: _loop(sides[k], f) for k, f in specs.items()}
    directions = Counter(e for loop in loops.values() for e in cycle(loop))
    require(all(directions[a, b] == directions[b, a] == 1 for a, b in edges),
            '共边两侧面朝向不一致')
    seen = set()
    todo = [min(graph)]
    while todo:
        p = todo.pop()
        if p not in seen:
            seen.add(p)
            todo.extend(graph[p]-seen)
    require(len(seen) == len(graph) and len(graph)+len(loops) == len(edges)+2,
            '需要单连通闭合实体')
    volume6 = sum(dot(normal(loop), loop[0]) for loop in loops.values())
    require(volume6 > 0, '外法向或实体体积无效')
    return info, edges, loops
