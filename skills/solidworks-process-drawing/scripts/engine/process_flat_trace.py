"""Finite boundary evidence on one flat, its return and the remaining turned surfaces."""
from process_compare import _axis, geometry_signature


def candidate(faces):
    walls = [f for f in faces if f['code'][0] == 4002]
    if not walls or not all(f['code'][0] in (4001, 4002, 4003) for f in faces):
        return False
    axes = {_axis(f['props'][3:6]) for f in walls}
    if len(axes) != 1 or None in axes:
        return False
    normals = [_axis(f['props']) for f in faces if f['code'][0] == 4001]
    return None not in normals and sum(k not in axes for k in normals) == 1


def trace(doc, scan, api):
    """Only collect these edges on a cylinder with a single off-axis plane."""
    from process_taper_stage import circle
    try:
        if not candidate(scan.faces):
            return {}
        bodies = doc.GetBodies2(0, False)
        if not bodies or len(bodies) != 1:
            return {}
        lookup = {f['j']: f for f in scan.faces}
        rows = []
        for edge in api.call(bodies[0].GetEdges):
            faces = [lookup[i] for i in scan.adj(edge)]
            if len(faces) != 2 or faces[0] is faces[1]:
                return {}
            adj = sorted(geometry_signature([f]) for f in faces)
            curve = api.call(edge.GetCurve)
            kind = api.call(curve.Identity)
            p = api.call(edge.GetCurveParams3)
            lo, hi = api.call(p.UMinValue), api.call(p.UMaxValue)
            ends = sorted(api.vector(api.call(q), 8) for q in (p.StartPoint, p.EndPoint))
            length = curve.GetLength3(lo, hi)*1000
            if lo >= hi or length <= 0:
                return {}
            row = dict(faces=adj, kind=kind, ends=ends, length=round(length, 9))
            if kind == 3002:
                row['circle'] = circle(edge, faces, api)
            elif kind != 3001:
                row['samples'] = [api.vector(edge.Evaluate2(lo+(hi-lo)*i/8, 0)[:3], 8)
                                  for i in range(9)]
            rows.append(row)
        if rows:
            return dict(end_flat_edges=sorted(rows, key=lambda r: (r['ends'], r['faces'])))
    except (TypeError, AttributeError, IndexError, KeyError, ValueError, ArithmeticError):
        pass
    except Exception as exc:
        if type(exc).__name__ not in ('com_error', 'COMError'):
            raise
    return {}
