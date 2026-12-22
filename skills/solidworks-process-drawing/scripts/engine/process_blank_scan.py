"""Read straight and circular trim edges on the two opposite skins of a flat blank."""
from math import cos, dist, isfinite, pi, sin

from process_chain import require
from process_compare import AXES, EPS, _axis, geometry_signature


def split(faces, i):
    """Require one skin on either side and every other face across the full thickness."""
    caps, walls = {}, []
    low = min(f['code'][2][i] for f in faces)
    high = max(f['code'][2][i+3] for f in faces)
    for face in faces:
        kind, _, span = face['code']
        props = face.get('props')
        a, b = span[i], span[i+3]
        if kind == 4001 and _axis(props) == i:
            side = int(props[i] > 0)
            limit = (low, high)[side]
            require(side not in caps and max(abs(a-limit), abs(b-limit)) <= EPS, '端面有多层或缺口')
            caps[side] = face
        else:
            require((kind == 4001 and abs(props[i]) <= 1e-7)
                    or (kind == 4002 and _axis(props[3:6]) == i), '轮廓侧壁不垂直于板面')
            require(abs(a-low) <= EPS and abs(b-high) <= EPS, '侧壁未贯穿整个板厚')
            walls.append(face)
    require(len(caps) == 2 and walls and high-low > EPS, '板料需要两块完整板面及贯穿侧壁')
    return caps, walls


def _midpoint(edge, point, end, circle, angle):
    """Use the actual edge. Its parameter origin can differ from that of GetCurve."""
    o, axis = circle[:3], circle[3:6]
    a = [x-y for x, y in zip(point, o)]
    b = [axis[j-2]*a[j-1]-axis[j-1]*a[j-2] for j in range(3)]
    choices = []
    for sign in (1, -1):
        # On a sweep >= 240 degrees both candidate midpoints may lie on the
        # trimmed edge. Only the right direction also reaches the other end.
        finish = [x+u*cos(angle)+sign*v*sin(angle) for x, u, v in zip(o, a, b)]
        if dist(finish, end) > 1e-8:
            continue
        p = [x+u*cos(angle/2)+sign*v*sin(angle/2) for x, u, v in zip(o, a, b)]
        on_edge = edge.GetClosestPointOn(*p)[:3]
        if dist(p, on_edge) <= 1e-8:
            choices.append(on_edge)
    require(len(choices) == 1 or (choices and abs(angle-2*pi) < 1e-8), '无法唯一核实圆弧中点')
    return choices[0]


def rim(edge, api):
    cv = api.call(edge.GetCurve)
    data = api.call(edge.GetCurveParams3)
    kind = api.call(cv.Identity)
    require(kind in (3001, 3002), '需要原生直线或圆弧')
    lo, hi = api.call(data.UMinValue), api.call(data.UMaxValue)
    p, q = api.call(data.StartPoint), api.call(data.EndPoint)
    require(isfinite(lo) and isfinite(hi) and lo < hi, '边参数无效')
    result = dict(ends=[api.vector(pt, 8) for pt in (p, q)],
                  length=round(cv.GetLength3(lo, hi)*1000, 8))
    if kind == 3002:
        circle = api.call(cv.CircleParams)
        result['mid'] = api.vector(_midpoint(edge, p, q, circle, hi-lo), 8)
    return result


def _skin(face, index, scan, api, windows=False):
    loops = list(api.call(face.GetLoops) or [])
    require(sum(bool(api.call(loop.IsOuter)) for loop in loops) == 1, '需有唯一外环')
    rows = []
    for loop in loops:
        outer = bool(api.call(loop.IsOuter))
        edges = list(api.call(loop.GetEdges) or [])
        # Only the roughing survey can opt in to four-sided through openings.
        window = windows and not outer and len(edges) == 4
        require(edges and (outer or len(edges) == 1 or window), '未支持的内孔边界')
        members = []
        for edge in edges:
            ids = scan.adj(edge)
            require(len(set(ids)) == len(ids) == 2 and min(ids) >= 0 and index in ids, '边缺少两侧实际面')
            adjacent = geometry_signature([scan.faces[j] for j in ids])
            row = dict(faces=adjacent, outer=outer, **rim(edge, api))
            if window:
                wall = scan.faces[next(j for j in ids if j != index)]
                require(wall['code'][0] == 4001 and 'mid' not in row, '矩形内环需要直边与平面侧壁')
                members.append(geometry_signature([wall]))
            rows.append(row)
        if window:
            for row in rows[-4:]:
                row['inner_walls'] = sorted(members)
    return sorted(rows, key=lambda row: row['faces'])


def contours(doc, scan, api, *, windows=False):
    """Cap and side-wall evidence for blanking or roughing. Other parts stay inspectable."""
    if any(f['code'][0] not in (4001, 4002) for f in scan.faces):
        return {}
    choices = []
    for i in range(3):
        try:
            caps, _ = split(scan.faces, i)
            choices.append((i, caps))
        except ValueError:
            continue
    if not choices:
        return {}
    bodies = doc.GetBodies2(0, False) or ()
    if len(bodies) != 1:
        return {}
    result = {}
    try:
        lookup = {scan.matchf(face): face for face in api.call(bodies[0].GetFaces)}
        for i, caps in choices:
            for side, record in caps.items():
                index = record['j']
                result['-+'[side]+AXES[i]] = _skin(lookup[index], index, scan, api, windows)
    except (TypeError, AttributeError, IndexError, KeyError, ValueError):
        return {}
    except Exception as exc:
        if type(exc).__name__ not in ('com_error', 'COMError'):
            raise
        return {}
    return dict(strip_contours=result)
