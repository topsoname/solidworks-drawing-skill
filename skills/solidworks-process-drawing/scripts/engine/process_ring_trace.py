"""Read actual intersections of perpendicular cylinders from a SOLIDWORKS ring."""
from math import atan2, dist, hypot, isfinite, pi

from process_chain import require
from process_compare import AXES, EPS, _vector, geometry_signature


def sample(edge, call, vector):
    """Sample the bounded intersection edge, including both native endpoints."""
    cp = call(edge.GetCurveParams3)
    curve = call(edge.GetCurve)
    require(cp is not None and curve is not None, '径向孔没有可读的真实相贯边')
    lo, hi = call(cp.UMinValue), call(cp.UMaxValue)
    require(isfinite(lo) and isfinite(hi) and hi > lo, '径向孔相贯边参数区间无效')
    points = [vector(curve.Evaluate2(lo+(hi-lo)*i/32, 0)[:3], 7) for i in range(33)]
    a, b = (vector(call(v), 7) for v in (cp.StartPoint, cp.EndPoint))
    require(min(max(dist(a, p), dist(b, q)) for p, q in
                [(points[0], points[-1]), (points[-1], points[0])]) <= EPS, '曲线与真实截取端点不符')
    return points


def traces(doc, scan, api):
    """Only add evidence on a plain ring cut by transverse cylinders."""
    from process_ring import candidate
    if not candidate(scan.faces, include_stock=True):
        return {}
    bodies = doc.GetBodies2(0, False) or ()
    if len(bodies) != 1:
        return {}
    rows, ends = [], []
    for edge in api.call(bodies[0].GetEdges) or ():
        ids = scan.adj(edge)
        if len(ids) != 2 or min(ids) < 0 or ids[0] == ids[1]:
            return {}
        pair = [scan.faces[i] for i in ids]
        if {f['code'][0] for f in pair} == {4001, 4002}:
            curve = api.call(edge.GetCurve)
            if curve is None or api.call(curve.Identity) != 3002:
                return {}
            cp = api.call(edge.GetCurveParams3)
            circle = api.vector(api.call(curve.CircleParams), 7)
            sweep = abs(api.call(cp.UMaxValue)-api.call(cp.UMinValue))
            ends.append(dict(faces=geometry_signature(pair), circle=circle, sweep=sweep))
        elif all(f['code'][0] == 4002 for f in pair):
            try:
                points = sample(edge, api.call, api.vector)
            except Exception as exc:
                if type(exc).__name__ not in ('com_error', 'COMError', 'AttributeError', 'TypeError', 'ValueError'):
                    raise
                return {}
            rows.append(dict(faces=geometry_signature(pair), points=points))
        else:
            return {}
    return dict(ring_traces=rows, ring_rims=ends) if len(ends) == 4 else {}


def check(points, stock, cut, radius):
    """A full turn on the correct side must lie on both, not just one cylinder."""
    require(isinstance(points, list) and 17 <= len(points) <= 257, '相贯线采样不足或无效')
    z = stock['axis']
    direction = cut['side']
    x = direction[1]
    y, = set(AXES)-{z, x}
    center = stock['center']
    sweep = []
    for point in points:
        p = dict(zip(AXES, _vector(point, 3)))
        u = p[x]-center[x]
        v = p[y]-center[y]
        w = p[z]-cut['station']
        require((u if direction[0] == '+' else -u) > EPS, '相贯线位于环件的另一侧')
        require(abs(hypot(u, v)-radius) <= EPS and abs(hypot(v, w)-cut['radius']) <= EPS,
                '相贯线未同时落在环壁和孔壁上')
        sweep.append(atan2(w, v))
    delta = [(b-a+pi) % (2*pi)-pi for a, b in zip(sweep, sweep[1:])]
    require(dist(points[0], points[-1]) <= EPS and max(map(abs, delta)) < pi/3
            and all(t*delta[0] > 0 for t in delta) and abs(abs(sum(delta))-2*pi) < 1.e-5,
            '相贯边未沿同一孔完整闭合一圈')
