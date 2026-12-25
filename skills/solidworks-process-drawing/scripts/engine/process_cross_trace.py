"""Only the bounded edges belonging to two crossed bores on a rectangular blank."""
from math import dist, isfinite

from process_chain import require
from process_compare import EPS, _axis, geometry_signature


def candidate(faces):
    if not 8 <= len(faces) <= 10:
        return False
    wall = [f for f in faces if f['code'][0] == 4002 and f.get('rev') is True]
    if len(wall) != len(faces)-6 or sum(f['code'][0] == 4001 for f in faces) != 6:
        return False
    axes = {_axis(f['props'][3:6]) for f in wall}
    return len(axes) == 2 and None not in axes


def sample(edge, cp, api, walls):
    # The edge and the underlying ellipse can have different parameter origins.
    lo, hi = api.call(cp.UMinValue), api.call(cp.UMaxValue)
    require(isfinite(lo) and isfinite(hi) and lo < hi, '相贯边参数范围无效')
    ends = [api.vector(api.call(p), 8) for p in (cp.StartPoint, cp.EndPoint)]
    def at(u):
        return api.vector(edge.Evaluate2(u, 0)[:3], 8)

    params = [lo+(hi-lo)*i/32 for i in range(33)]
    points = [at(u) for u in params]
    # A sampling grid can step over the vertex of a very tight curve.
    # Intersect the bounded edge with the plane through the smaller axis.
    small, large = sorted(walls, key=lambda p: p[6])
    axis = _axis(large[3:6])
    if small[6] < large[6]:
        target = small[axis]
        for i in range(31, -1, -1):
            left, right = params[i:i+2]
            fl = points[i][axis]-target
            fr = points[i+1][axis]-target
            if fl*fr >= 0 or min(abs(fl), abs(fr)) < 1e-7:
                continue
            for _ in range(32):
                mid = (left+right)/2
                p = at(mid)
                fm = p[axis]-target
                if abs(fm) < 1e-7:
                    break
                if fl*fm < 0:
                    right = mid
                else:
                    left = mid
            require(abs(fm) < 1e-7, '相贯边在轴截面处未收敛')
            points.insert(i+1, p)
    if dist(ends[0], points[0]) > EPS:
        points.reverse()
    require(all(dist(x, y) <= EPS for x, y in zip(ends, (points[0], points[-1]))),
            '相贯边采样与实体两端不符')
    return dict(ends=ends, points=points)


def _read_edges(body, scan, api):
    lookup = {f['j']: f for f in scan.faces}
    keys = {k: geometry_signature([f]) for k, f in lookup.items()}
    require(len(set(keys.values())) == len(scan.faces), '相邻面无法唯一识别')
    rims, seams = [], []
    for edge in api.call(body.GetEdges):
        i, j = sorted(scan.adj(edge), key=lambda f: lookup[f]['code'][0])
        if lookup[j]['code'][0] == 4001:
            continue
        require(i != j, '孔壁的相邻面不明确')
        curve = api.call(edge.GetCurve)
        kind = api.call(curve.Identity)
        cp = api.call(edge.GetCurveParams3)
        if lookup[i]['code'][0] == 4001:
            require(kind == 3002, '需要完整圆孔口')
            rims.append(dict(plane=keys[i], wall=keys[j], circle=api.vector(api.call(curve.CircleParams), 8),
                             sweep=abs(api.call(cp.UMaxValue)-api.call(cp.UMinValue))))
        else:
            data = sample(edge, cp, api, [lookup[i]['props'], lookup[j]['props']])
            seams.append(dict(walls=sorted((keys[i], keys[j])), curve=kind, **data))
    if seams and len(rims) in (3, 4):
        return dict(crossed_bores=dict(rims=rims, seams=seams))
    return {}


def traces(doc, scan, api):
    """Optional scan. Other work can use the regular inventory without this evidence."""
    try:
        if candidate(scan.faces):
            bodies = doc.GetBodies2(0, False) or ()
            if len(bodies) == 1:
                return _read_edges(bodies[0], scan, api)
    except (TypeError, AttributeError, IndexError, KeyError, ValueError):
        pass
    except Exception as exc:
        if type(exc).__name__ not in ('com_error', 'COMError'):
            raise
    return {}
