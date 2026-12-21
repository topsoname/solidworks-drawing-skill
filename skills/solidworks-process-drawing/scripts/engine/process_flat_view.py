"""Read the face, axial end and profile of a single flat from saved display segments."""
from math import hypot, isfinite

from process_chain import require
from process_compare import AXES, EPS, geometry_signature
from process_projection import frames


def _covered(runs, lo, hi, tol=EPS):
    """No empty interval, overlap or gap on the requested segment."""
    intervals = sorted((min(row), max(row)) for row in runs if row)
    require(intervals and hi > lo, '预期的铣扁投影段缺失')
    last = lo
    for a, b in intervals:
        require(a < b and abs(a-last) <= tol, '铣扁投影缺段、重线或端点错误')
        last = b
    require(abs(hi-last) <= tol, '铣扁投影终点不符')


def _check(view, flat, radius, traces, scale):
    """Use physical dimensions for geometry. Tessellation never defines the cut depth."""
    require(isfinite(scale) and scale > 0, '铣扁投影比例无效')
    # A drawn interior sample may deviate by at most 0.1 mm on paper.
    # Endpoints, model edges and controlled dimensions retain their own checks.
    display = .1/scale
    length = float(flat['length'])
    k = float(flat['axis_distance'])
    half = flat['full_width']/2
    leg = length-float(flat['full_width_length'])
    r = radius-leg
    gap = float(flat['end_gap'])
    tip = flat['end_width']/2
    groups = {}
    for label, points in traces:
        require(len(points) > 1 and all(isfinite(x) and isfinite(y) for x, y in points),
                '铣扁投影数据不完整')
        groups.setdefault(label, []).append(points)

    def spans(label, check, axis):
        result = []
        for pts in groups.pop(label, []):
            require(all(check(a, b) for a, b in pts), f'{label} 轮廓位置不符')
            values = [p[axis] for p in pts]
            if view == 'profile' and label == 'curve' and gap:
                # Only the first two samples at the short flat's turning point
                # can interchange on a tessellated profile. Keep the true extremum.
                if values[-1] < values[0]:
                    values.reverse()
                if (len(values) > 2 and values[0] > values[1]
                        and max(abs(v-gap) for v in values[:2]) <= display):
                    values = values[1:]
            require(values == sorted(values) or values == sorted(values, reverse=True),
                    f'{label} 铣扁投影回折')
            result.append(values)
        return result

    def near(a, b):
        return abs(a-b) <= EPS

    if view == 'face':
        _covered(spans('return', lambda u, x: near(u, length), 1), -half, half)
        for label, x in (('left', -half), ('right', half)):
            _covered(spans(label, lambda u, t: near(t, x), 0), leg, length)
    elif view == 'end':
        _covered(spans('return', lambda v, x: near(hypot(v, x), radius) and v >= k-EPS, 1),
                 -half, half)
    else:
        _covered(spans('return', lambda u, v: near(u, length), 1), k, radius)
        _covered(spans('side', lambda u, v: near(v, k), 0), leg, length)
        opposite = spans('generator', lambda u, v: near(v, -radius), 0)
        require(any(min(run) <= leg+EPS and max(run) >= length-EPS for run in opposite),
                '对侧外圆母线没有覆盖铣扁等宽段')
        if leg:
            runs = spans('curve', lambda u, v: near(v, k) and gap-EPS <= u <= leg+EPS, 0)
            # A short flat turns back between two tessellation vertices in a profile.
            # Its analytic limit is checked in the face view with the original curve.
            require(runs and near(max(max(run) for run in runs), leg), '缺少锥面交线的轴向投影')
            start = min(min(run) for run in runs)
            require(abs(start-gap) <= (display if gap else EPS), '锥面交线与实际端部间隙不符')
            _covered(runs, start, leg)
        require(not groups, '铣扁侧向存在额外显示段')
        return dict(across=flat['across'], depth=flat['depth'], straight=flat['full_width_length'],
                    profile_gap_sample=round(start, 7) if leg else 0.)

    if leg:
        def on_curve(value, x):
            return (near(value, k) if view == 'end' else
                    abs(hypot(x, k)-r-value) <= display and gap-EPS <= value <= leg+EPS)
        runs = spans('curve', on_curve, 1)
        if tip:
            _covered([a for a in runs if max(a) < 0], -half, -tip)
            _covered([a for a in runs if min(a) > 0], tip, half)
            require(all(max(a) < 0 or min(a) > 0 for a in runs), '倒角交线跨越端部直边')
        else:
            _covered(runs, -half, half)
    if tip:
        at = k if view == 'end' else 0.
        _covered(spans('tip', lambda value, x: near(value, at), 1), -tip, tip)
    require(not groups, '铣扁面或端部存在额外显示段')
    return dict(width=flat['full_width'], end_width=flat['end_width'],
                contact=flat['end_contact'], flat_length=flat['flat_length'])

def _key(row):
    return row['kind'], tuple(row['faces']), tuple(tuple(p) for p in row['ends'])


def _sources(proof, rows):
    ref = proof['flat_edges']
    targets = [ref['base'], ref['return_arc'], *ref['sides'], *ref['curves']]
    if ref['end']:
        targets.append(ref['end'])
    labels = ['base', 'return', 'left', 'right'] + ['curve']*len(ref['curves']) + ['tip']
    actual = {_key(r): r for r in rows}
    require(len(rows) == len(actual) and all(actual.get(_key(r)) == r for r in targets),
            '铣扁边端点、交线或相邻面在复开后改变')
    return {_key(r): label for r, label in zip(targets, labels)}


def _records(api, view, key, scan, sources, family, flat, wall, origin, frame):
    from process_edges import _display, _faces, _segments
    xf, pos = view.ModelToViewTransform.ArrayData, view.Position
    shift = [(pos[i]-xf[9+i])*1000/xf[12] for i in (0, 1)]
    axis = wall['axis']
    y = flat['normal'][1]
    t = next(a for a in AXES if a not in (axis, y))
    center = dict(zip([a for a in AXES if a != axis], wall['center']))
    v_sign = 1 if flat['normal'][0] == '+' else -1
    z_sign = 1 if origin['normal'][0] == '+' else -1
    ids = flat['faces']

    def local(xy):
        p = {d[1]: (1 if d[0] == '+' else -1)*(v*1000+dx)
             for v, dx, d in zip(xy, shift, frame[:2])}
        u = z_sign*(origin['coordinate']-p.get(axis, 0))
        v = v_sign*(p.get(y, 0)-center[y])
        x = p.get(t, 0)-center[t]
        return (u, x) if family == 'face' else (v, x) if family == 'end' else (u, v)

    for e, kind, color, style, _, weight, raw in _segments(*_display(api, view, key)):
        require(color != 255 and weight != 3, f'{key} 铣扁视图出现未经确认的突出边')
        if e is None or not hasattr(e, 'GetCurveParams3'):
            if family == 'profile' and not style and kind == 0 and len(raw) == 6:
                pts = [local(raw[n:n+2]) for n in (0, 3)]
                if all(abs(v+wall['diameter']/2) <= EPS for _, v in pts):
                    yield 'generator', pts
            continue
        adjacent = _faces(scan, scan.adj(e))
        tokens = tuple(sorted(geometry_signature([f]) for f in adjacent))
        if not set(tokens).intersection([ids['step'], ids['plane']]):
            continue
        cp = api.call(e.GetCurveParams3)
        ends = tuple(sorted(tuple(api.vector(api.call(p), 8)) for p in (cp.StartPoint, cp.EndPoint)))
        source = api.call(api.call(e.GetCurve).Identity), tokens, ends
        label = sources.get(source)
        require(label and (style, weight) == (0, 1), f'{key} 铣扁显示边或实虚性未能对应')
        if family == 'profile' and label in ('left', 'right'):
            label = 'side'
        # In the face view a coincident return chord may be suppressed by
        # the nearer cylindrical arc. Only the front arc is the visible boundary.
        yield label, [local(raw[n:n+2]) for n in range(0, len(raw), 3)]


def readback(api, views, proof, roles, scan):
    from process_flat_trace import trace
    rows = trace(views['F'].ReferencedDocument, scan, api).get('end_flat_edges', [])
    sources = _sources(proof, rows)
    plan = proof['flat_views']
    flat = proof['outgoing'][plan['feature']]
    origin = proof['outgoing'][plan['end']]
    wall = proof['outgoing'][flat['source']]
    basis = frames(proof['fixture'].get('setup_view'))
    face, end = roles[plan['feature']], roles[plan['end']]
    side = next((k for k in ('F', 'R', 'U', 'L', 'D') if k in views and
                 basis[k][2][1] not in (wall['axis'], flat['normal'][1])), None)
    require(side and face in views and end in views and basis[face][2] == flat['normal']
            and basis[end][2] == origin['normal'], '铣扁须能核实正对平面、轴端和侧向的投影')
    result = {}
    for key, family in ((face, 'face'), (end, 'end'), (side, 'profile')):
        rows = _records(api, views[key], key, scan, sources, family, flat, wall, origin, basis[key])
        check = _check(family, flat, wall['diameter']/2, rows,
                       views[key].ModelToViewTransform.ArrayData[12])
        result[key] = dict(end_flat=dict(view=family, feature=plan['feature'], **check))
    return result
