"""Verify the two openings and the hidden intersection in the saved native views."""
from collections import defaultdict
from math import atan2, dist, hypot, isfinite, pi, sqrt

from process_chain import require
from process_compare import AXES, EPS, _axis, geometry_signature
from process_cross import detect
from process_cross_trace import traces
from process_edges import _display, _faces, _segments
from process_projection import frames
from turret_scan import _projector


def _type(api, edge):
    if edge is not None and hasattr(edge, 'GetCurve'):
        curve = api.call(edge.GetCurve)
        if curve is not None:
            return api.call(curve.Identity)


def _records(api, view, key, scan):
    for edge, kind, color, style, _, weight, xyz in _segments(
            *_display(api, view, key), ellipse=lambda e: _type(api, e) == 3003):
        adjacent = []
        if edge is not None and hasattr(edge, 'GetCurveParams3'):
            adjacent = _faces(scan, scan.adj(edge))
        yield edge, adjacent, kind, color, style, weight, xyz


def _mouth(api, edge, faces, side, shape):
    if len(faces) != 2 or sorted(f['code'][0] for f in faces) != [4001, 4002]:
        return None
    i = AXES.index(side[1])
    cap, wall = sorted(faces, key=lambda f: f['code'][0])
    if _axis(cap['props']) != i or cap['props'][i]*(1 if side[0] == '+' else -1) <= 0:
        return None
    cut = shape['bores'][side[1]]
    points = cut['center']
    target = [points[d] if d in points else shape['envelope'][d][int(side[0] == '+')] for d in AXES]
    curve = api.call(edge.GetCurve)
    cp = api.call(edge.GetCurveParams3)
    require(_axis(wall['props'][3:6]) == i and wall['rev'] and api.call(curve.Identity) == 3002
            and abs(abs(api.call(cp.UMaxValue)-api.call(cp.UMinValue))-2*pi) < 1e-6,
            '实际孔口不完整或未关联指定孔壁')
    c = api.vector(api.call(curve.CircleParams), 8)
    require(_axis(c[3:6]) == i and dist(c[:3], target) <= EPS and abs(c[6]-cut['radius']) < 1e-6,
            '无法核实交叉孔的实际进刀面、轴心和直径')
    return c


def apply(api, doc, views, scan, plan, roles):
    from association_guard import select
    if not plan['highlight']:
        return
    key = roles[plan['feature']]
    view = views[key]
    hits = [edge for edge, adj, *_ in _records(api, view, key, scan)
            if _mouth(api, edge, adj, plan['entry'], plan['shape']) is not None]
    require(len(hits) == 1, '本序交叉孔的入口圆边不唯一')
    try:
        for change, value in ((doc.SetLineColor, 255), (doc.SetLineWidth, 3)):
            doc.ClearSelection2(True)
            select(doc, view, hits[0])
            change(value)
    finally:
        doc.ClearSelection2(True)


def _center(shape):
    center = {}
    for bore in shape['bores'].values():
        center.update(bore['center'])
    return [center[d]/1000 for d in AXES]


def _relative(raw, view, basis, origin):
    xf = view.ModelToViewTransform.ArrayData
    center = _projector(xf)(origin)
    delta = [(v*1000-a)/xf[12] for v, a in zip(view.Position, center)]
    result = []
    for i in range(0, len(raw), 3):
        point = {side[1]: (raw[i+j]*1000+delta[j])*(1 if side[0] == '+' else -1)
                 for j, side in enumerate(basis[:2])}
        result.append(point)
    return result


def _sign(points):
    return '+' if max(points, key=abs) > 0 else '-'


def _branch(shape, points):
    info = shape['projection']
    a = _sign([p[info['small_axis']] for p in points])
    b = _sign([p[info['large_axis']] for p in points]) if info['kind'] == 'diagonals' else ''
    return a+b


def _branches(shape, seams):
    expected = defaultdict(set)
    origin = _center(shape)
    for seam in seams:
        pts = [{k: x-1000*y for k, x, y in zip(AXES, p, origin)} for p in seam['points']]
        expected[_branch(shape, pts)].add(tuple(sorted(seam['walls'])))
    return expected


def check_projection(shape, expected, spans, scale):
    """Check displayed curve coverage. This tolerance only concerns tessellation."""
    info = shape['projection']
    small, large = info['small_axis'], info['large_axis']
    bores = shape['bores']
    r, R = bores[small]['radius'], bores[large]['radius']
    require(isfinite(scale) and scale > 0 and R >= r > 0, '相贯视图比例或半径不符')
    limit = min(.2/scale, r*.02)
    equal = info['kind'] == 'diagonals'
    intervals = defaultdict(list)
    closest = {}
    offset = (R-r)*(R+r)
    for ids, line in spans:
        require(len(line) >= 2, '相贯线显示段缺点')
        branch = _branch(shape, line)
        require(branch in expected and ids in expected[branch], '投影相贯边与真实孔壁或方向不对应')
        x = [p[small] for p in line]
        y = [p[large] for p in line]
        closest[branch] = min(closest.get(branch, R), min(map(abs, x)))
        chords = [((u+w)/2, (v+z)/2) for u, w, v, z in zip(x, x[1:], y, y[1:])]
        for u, v in list(zip(x, y))+chords:
            require(u*(1 if branch[0] == '+' else -1) >= -EPS and abs(v) <= r+limit
                    and abs(abs(u)-sqrt(offset+v*v)) < (EPS if equal else limit),
                    '投影相贯线偏离两孔真实交线')
        intervals[branch].append((min(y), max(y)))
    require(intervals.keys() == expected.keys() and intervals, '相贯线缺少对应分支')
    for branch, ranges in intervals.items():
        require(abs(closest[branch]-sqrt(offset)) < (EPS if equal else limit),
                '缺少相贯线在轴截面附近的转折')
        lo, hi = (-r, r) if not equal else ((0, r) if branch[1] == '+' else (-r, 0))
        stop = lo
        for a, b in sorted(ranges):
            require(a <= stop+limit and lo-limit <= a <= b <= hi+limit, '相贯投影有断开或跨区线段')
            stop = max(stop, b)
        require(stop >= hi-limit, '相贯线没有到达孔壁')
    return dict(kind=info['kind'], branches=sorted(intervals), vertex_offset_mm=info['vertex_offset_mm'])



def _circle(points, radius, scale):
    from process_cross import _sweep
    xy = [tuple(p.values()) for p in points]
    require(len(xy) >= 5 and all(abs(hypot(*p)-radius) < min(.2/scale, radius*.02) for p in xy)
            and dist(xy[0], xy[-1]) < EPS
            and abs(_sweep([atan2(y, x) for x, y in xy])-2*pi) < 1e-5,
            '孔口的显示圆不完整或错心')


def _seam(api, edge, shape, origin, pts):
    if shape['projection']['kind'] == 'diagonals':
        cp = api.call(edge.GetCurveParams3)
        u = (api.call(cp.UMinValue)+api.call(cp.UMaxValue))/2
        mid = edge.Evaluate2(u, 0)[:3]
        actual = {k: 1000*(x-o) for k, x, o in zip(AXES, mid, origin)}
        require(_type(api, edge) == 3003 and _branch(shape, [actual]) == _branch(shape, pts),
                '半椭圆投影与实际所在分支不符')


def readback(api, views, proof, roles, scan):
    plan = proof['cross_views']
    shape = plan['shape']
    origin = _center(shape)
    basis = frames(proof['fixture']['setup_view'])
    target = roles[plan['feature']]
    require(basis[target][2] == plan['entry'], '本序孔口视向与进刀面不符')
    trace = traces(views['F'].ReferencedDocument, scan, api).get('crossed_bores')
    require(detect(scan.faces, trace, shape['envelope']) == shape,
            '复核时的交叉孔或相贯边与工序依据不一致')
    expected = _branches(shape, trace['seams'])
    result = {key: {} for key in views}
    checked, profile = set(), False
    for key, view in views.items():
        side = basis[key][2]
        scale = view.ModelToViewTransform.ArrayData[12]
        along = side[1] == shape['projection']['along']
        aperture = not along and side in shape['bores'][side[1]]['openings']
        spans, seen = [], False
        for edge, adj, kind, color, style, weight, raw in _records(api, view, key, scan):
            circle = _mouth(api, edge, adj, side, shape) if aperture else None
            marked = color == 255 or weight == 3
            if marked:
                require(plan['highlight'] and key == target and circle is not None
                        and color == 255 and weight == 3, '交叉孔粗线错指或颜色和线宽不符')
            if circle is not None:
                require(not seen and kind == 1 and style == 0 and marked == (plan['highlight'] and key == target),
                        '孔口未按本序计划显示或重复')
                _circle(_relative(raw, view, basis[key], origin), circle[6], scale)
                seen = True
                checked.add(side[1])
                result[key]['cross_mouth'] = dict(side=side, diameter=round(2*circle[6], 8),
                                                  faces=geometry_signature(adj))
                if marked:
                    result[key]['machined_edges'] = [
                        dict(feature=plan['feature'], role='mouth', entry=side, view=key,
                             faces=geometry_signature(adj), color=int(color), line_weight=int(weight))]
            if along and len(adj) == 2 and all(f['code'][0] == 4002 for f in adj):
                require(kind == 0 and style == 1 and weight == 0, '内部相贯边应显示为细虚线')
                pts = _relative(raw, view, basis[key], origin)
                require(len(pts) >= 2, '相贯线没有显示段')
                _seam(api, edge, shape, origin, pts)
                spans.append((tuple(sorted(geometry_signature([f]) for f in adj)), pts))
        require(not aperture or seen, '未读回正对孔口的圆边')
        if along:
            result[key]['cross_projection'] = check_projection(shape, expected, spans, scale)
            profile = True
    require(profile and checked == set(shape['bores']), '需同时核实两个孔的孔口及相贯投影')
    return result
