"""Re-read the selected radial mouth and both end rims in actual sheet coordinates."""
from math import dist, hypot, isfinite

from process_chain import require
from process_compare import AXES, EPS, geometry_signature
from process_ring_trace import check, sample, traces


def _candidates(api, view, role, scan):
    from process_edges import _attributes, _display, _faces
    for edge, color, weight in _attributes(*_display(api, view, role)):
        identity = None
        if edge is not None and hasattr(edge, 'GetCurveParams3'):
            pair = _faces(scan, scan.adj(edge))
            if pair:
                identity = geometry_signature(pair)
        yield edge, identity, color, weight


def _mouth(api, edge, plan):
    shape = plan['shape']
    points = sample(edge, api.call, api.vector)
    check(points, shape, shape['cuts'][plan['side']], shape['outer'])
    return points


def apply(api, doc, views, scan, plan):
    """Restrict any display change to the current, outward intersection."""
    from association_guard import select
    if not plan['highlight']:
        return
    targets = [edge for edge, identity, _, _ in _candidates(api, views['F'], 'F', scan)
               if identity == plan['surfaces']['outer']]
    require(len(targets) == 1, '本序外圆相贯边在正视图中不唯一')
    _mouth(api, targets[0], plan)
    try:
        for change, value in ((doc.SetLineColor, 255), (doc.SetLineWidth, 3)):
            doc.ClearSelection2(True)
            select(doc, views['F'], targets[0])
            change(value)
    finally:
        doc.ClearSelection2(True)


def measure(plan, points, ends, scale):
    """Fit a projected circle through three spread-out points and verify the rest."""
    require(isfinite(scale) and scale > 0 and len(points) >= 17 and set(ends) == {0, 1},
            '径向孔或两端面的投影不完整')
    tolerance = 3*EPS*scale+5.e-6
    require(dist(points[0], points[-1]) <= tolerance, '径向孔的正视投影未闭合')
    a = points[0]
    b = max(points, key=lambda p: dist(a, p))
    dx, dy = b[0]-a[0], b[1]-a[1]
    c = max(points, key=lambda p: abs(dx*(p[1]-a[1])-dy*(p[0]-a[0])))
    u, v = c[0]-a[0], c[1]-a[1]
    det = 2*(dx*v-dy*u)
    require(abs(det) > tolerance**2, '相贯线正视投影退化')
    s, t = dx*dx+dy*dy, u*u+v*v
    x = a[0]+(s*v-t*dy)/det
    y = a[1]+(t*dx-s*u)/det
    r = hypot(a[0]-x, a[1]-y)
    shape = plan['shape']
    cut = shape['cuts'][plan['side']]
    require(abs(r-scale*cut['radius']) <= tolerance and
            all(abs(hypot(p[0]-x, p[1]-y)-r) <= tolerance for p in points), '径向孔投影圆径不符')
    for i, (ex, ey) in ends.items():
        distance = abs(shape['ends'][i]-cut['station'])
        require(abs(ex-x) <= tolerance and abs(abs(ey-y)-distance*scale) <= tolerance,
                '径向孔投影的轴线或轴向起算位置不符')
    require((ends[0][1]-y)*(ends[1][1]-y) < 0, '两端面投影须在孔心两侧')
    along = abs(y-ends[plan['end']][1])/scale
    return dict(center_on_sheet_mm=[round(x, 5), round(y, 5)], diameter=round(2*r/scale, 5),
                along=round(along, 5), side=plan['side'])


def _rim(api, edge, expected, shape, project):
    circle = api.vector(api.call(api.call(edge.GetCurve).CircleParams), 7)
    require(len(circle) == 7 and dist(circle[:3], expected[:3]) <= EPS
            and abs(circle[6]-expected[6]) <= EPS and abs(circle[3+AXES.index(shape['axis'])]) > 999.99,
            '图中端面圆边的实际中心、方向或半径不符')
    return project([v/1000 for v in circle[:3]])[:2], circle[6]


def readback(api, views, proof, roles, scan):
    from turret_scan import _projector
    plan = proof['ring_views']
    shape = plan['shape']
    cut = shape['cuts'][plan['side']]
    require(set(views) == {'F', 'U'} and roles == {plan['feature']: 'F'}, '环件缺少孔口正视或轴端投影')
    active = traces(views['F'].ReferencedDocument, scan, api)
    for surface, sig in plan['surfaces'].items():
        rows = [v for v in active.get('ring_traces', []) if v['faces'] == sig]
        require(len(rows) == 1, '径向孔的内外相贯边不可唯一重取')
        check(rows[0]['points'], shape, cut, shape[surface])
    rims = {v['faces']: v['circle'] for v in active.get('ring_rims', [])}
    require(len(rims) == 4, '真实环件端面边不完整')
    result = {'F': {}, 'U': {}}
    marked = []
    ends, profile = {}, {}
    points = []
    z = AXES.index(shape['axis'])
    for role, view in views.items():
        matrix = view.ModelToViewTransform.ArrayData
        project = _projector(matrix)
        if role == 'F':
            scale = matrix[12]
        for edge, sig, color, weight in _candidates(api, view, role, scan):
            target = role == 'F' and sig == plan['surfaces']['outer']
            styled = color == 255 or weight == 3
            highlight = target and plan['highlight']
            require(styled == highlight and (not styled or (color == 255 and weight == 3)),
                    '径向孔显示颜色或线宽不符，或突出到前序孔边')
            if target:
                require(not points, '正视图孔口投影不唯一')
                xyz = _mouth(api, edge, plan)
                points = [project([v/1000 for v in p])[:2] for p in xyz]
                if highlight:
                    marked.append(dict(feature=plan['feature'], role='outer_intersection', side=plan['side']))
            if sig not in rims:
                continue
            circle = rims[sig]
            point, radius = _rim(api, edge, circle, shape, project)
            name, = [k for k in ('inner', 'outer') if abs(radius-shape[k]) <= EPS]
            i, = [j for j, v in enumerate(shape['ends']) if abs(v-circle[z]) <= EPS]
            if role == 'F' and name == 'outer':
                require(i not in ends or dist(ends[i], point) <= EPS, '端面投影起算位置不唯一')
                ends[i] = point
            elif role == 'U':
                near = int(proof['fixture']['setup_view']['up'][0] == '+')
                require(i == near, '环件端视图取到了对侧圆边')
                require(name not in profile or profile[name][0] == point, '内外圆投影不唯一')
                profile[name] = point, radius
    require(set(profile) == {'inner', 'outer'} and dist(profile['inner'][0], profile['outer'][0]) <= EPS,
            '轴端投影缺少同心内外圆')
    result['F']['radial_mouth'] = measure(plan, points, ends, scale)
    result['U']['ring_end'] = dict(center_on_sheet_mm=profile['outer'][0],
                                    inside_diameter=round(2*profile['inner'][1], 5),
                                    outside_diameter=round(2*profile['outer'][1], 5))
    if marked:
        result['F']['machined_edges'] = marked
    return result
