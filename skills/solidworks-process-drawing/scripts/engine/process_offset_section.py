"""Trace a sectional depth back to a particular leg of an offset cutting plane.

The solid is a constant-thickness plate minus flat-bottomed or through
removals from one side. Interior test results are negative, zero for an
edge and positive outside. All decisions use exact rational comparisons.
"""
from process_chain import bounds, fields, fmt, identifier, number, require


def _xy(value):
    require(isinstance(value, (list, tuple)) and len(value) == 2, '需要平面坐标或方向分量')
    return tuple(map(number, value))


def _positive(value):
    x = number(value)
    require(x > 0, '板厚和轮廓尺寸须为正')
    return x


def _diff(p, q):
    return p[0]-q[0], p[1]-q[1]


def _dot(p, q):
    return p[0]*q[0]+p[1]*q[1]


def _cross(p, q):
    return p[0]*q[1]-p[1]*q[0]


def _sq(v):
    return _dot(v, v)


def _slot(p, axis, w):
    # The segment from one end centre to the other, capped by two semicircles.
    t = min(1, max(0, _dot(p, axis)/_sq(axis)))
    return _sq(_diff(p, (t*axis[0], t*axis[1])))-w*w


def _curved(p, a, b, radius, w):
    # Counterclockwise sweep with centre at the origin. Only points in
    # this sector can project onto the interior of the path.
    left, right = _cross(a, p) >= 0, _cross(p, b) >= 0
    sector = (left and right) if _cross(a, b) >= 0 else (left or right)
    if sector:
        return max((radius-w)**2-_sq(p), _sq(p)-(radius+w)**2)

    # Otherwise the nearest point is a path end. Compare the two squared
    # distances to w^2 without rounding either normalised direction.
    def cap(ray):
        projection = _dot(p, ray)
        if projection <= 0:
            return 1
        return (_sq(p)+radius**2-w*w)**2*_sq(ray)-4*radius**2*projection**2

    return min(cap(a), cap(b))


def _footprint(feature):
    kind = feature.get('shape') if isinstance(feature, dict) else None
    base = ('shape', 'depth_mm')
    if kind == 'circle':
        fields(feature, base+('center_mm', 'diameter_mm'))
        c = _xy(feature['center_mm'])
        r = _positive(feature['diameter_mm'])/2
        return lambda q: _sq(_diff(q, c))-r*r
    if kind == 'box':
        fields(feature, base+('center_mm', 'length_mm', 'width_mm', 'direction'))
        c, u = _xy(feature['center_mm']), _xy(feature['direction'])
        require(_sq(u) > 0, '矩形长边方向不能为零')
        ll = _positive(feature['length_mm'])**2*_sq(u)
        ww = _positive(feature['width_mm'])**2*_sq(u)
        return lambda q: max(4*_dot(_diff(q, c), u)**2-ll, 4*_cross(_diff(q, c), u)**2-ww)
    if kind == 'slot':
        fields(feature, base+('first_mm', 'last_mm', 'width_mm'))
        c = _xy(feature['first_mm'])
        axis = _diff(_xy(feature['last_mm']), c)
        w = _positive(feature['width_mm'])/2
        require(_sq(axis) > 0, '直槽两端圆心不能重合')
        return lambda q: _slot(_diff(q, c), axis, w)
    require(kind == 'arc_slot', '仅支持直圆孔、尖角矩形腔和两端半圆的直槽或圆弧槽')
    fields(feature, base+('center_mm', 'radius_mm', 'start_ray', 'end_ray', 'width_mm'))
    c = _xy(feature['center_mm'])
    a, b = _xy(feature['start_ray']), _xy(feature['end_ray'])
    radius, w = _positive(feature['radius_mm']), _positive(feature['width_mm'])/2
    require(radius > w, '弧槽中心线半径须大于半槽宽')
    require(_cross(a, b) != 0 or _dot(a, b) < 0, '起止方向不能为零或同向')
    return lambda q: _curved(_diff(q, c), a, b, radius, w)


def _depth(value, stock):
    if value == 'through':
        return stock
    mm = _positive(value)
    require(mm < stock, '盲深须小于板厚，通孔或通槽需明确 through')
    return mm


def _legs(items):
    require(isinstance(items, list) and len(items) >= 2, '阶梯剖至少给出两个平行剖切段')
    end = last = None
    result = []
    for item in items:
        fields(item, ('x_mm', 'y_mm'))
        start, finish = bounds(item['x_mm'])
        y = number(item['y_mm'])
        require(start < finish and (end is None or start == end), '剖切段须按横坐标递增且首尾接续')
        require(y != last, '同一直线上的相邻剖切段请合并')
        result.append((start, finish, y))
        end, last = finish, y
    return result


def _contacts(x, y, features):
    inside, edges = {}, {}
    for key, (depth, locate) in features.items():
        sign = locate((x, y))
        if sign < 0:
            inside[key] = depth
        elif sign == 0:
            edges[key] = depth
    floor = max(inside.values(), default=0)
    owners = sorted(k for k, value in inside.items() if value == floor)
    return inside, edges, floor, owners


def _same_chord(region, y1, y2):
    """Sufficient conditions for identical horizontal cuts of the same shape."""
    kind = region['shape']
    if kind == 'circle':
        return y1+y2 == 2*_xy(region['center_mm'])[1]
    if kind == 'box':
        return 0 in _xy(region['direction'])
    if kind == 'slot':
        a, b = _xy(region['first_mm']), _xy(region['last_mm'])
        if a[1] == b[1]:
            return y1+y2 == 2*a[1]
        if a[0] == b[0]:
            low, high = sorted((a[1], b[1]))
            return y1+y2 == low+high or (low <= y1 <= high and low <= y2 <= high)
    return False


def _half_extent(region, x, y):
    """Projected half-width on a supported horizontal symmetry cut."""
    kind = region['shape']
    if kind == 'slot':
        a, b = _xy(region['first_mm']), _xy(region['last_mm'])
        if a[0]+b[0] == 2*x and a[1]+b[1] == 2*y and 0 in _diff(a, b):
            return abs(a[0]-b[0])/2+number(region['width_mm'])/2
    elif _xy(region['center_mm']) == (x, y):
        if kind == 'circle':
            return number(region['diameter_mm'])/2
        if kind == 'box':
            dx, dy = _xy(region['direction'])
            if not dy:
                return number(region['length_mm'])/2
            if not dx:
                return number(region['width_mm'])/2
    return None


def _turn(left, right, features, regions):
    begin, x, before = left
    _, end, after = right
    a, ae, az, first = _contacts(x, before, features)
    b, be, bz, last = _contacts(x, after, features)
    row = dict(x_mm=fmt(x), before_y_mm=fmt(before), after_y_mm=fmt(after),
               before=first, after=last, edges=sorted(set(ae) | set(be)))
    if any(z >= az for z in ae.values()) or any(z >= bz for z in be.values()):
        return dict(row, finding='edge_at_turn', hold=True)
    if len(first) > 1 or len(last) > 1:
        return dict(row, finding='shared_depth', hold=True)
    if first == last:
        if not first:
            return dict(row, finding='clear', hold=False)
        if _same_chord(regions[first[0]], before, after):
            return dict(row, finding='same_cut', hold=False)
        return dict(row, finding='check_chord', hold=True)
    if not first or not last or first[0] in b or last[0] in a:
        return dict(row, finding='incomplete_feature', hold=True)
    # Two distinct features can share a projected centreline, even though
    # they are not coaxial in the solid. Do not approve the drawing itself.
    left_span = _half_extent(regions[first[0]], x, before)
    right_span = _half_extent(regions[last[0]], x, after)
    if left_span is None or right_span is None:
        return dict(row, finding='unproven_halves', hold=True)
    if x-left_span <= begin or x+right_span >= end:
        return dict(row, finding='check_half_span', hold=True)
    return dict(row, finding='shared_axis_candidate', hold=False,
                left_end_mm=fmt(x-left_span), right_end_mm=fmt(x+right_span))


def _station(reading, legs, features, stock):
    fields(reading, ('x_mm', 'feature', 'depth_mm'))
    x, name = number(reading['x_mm']), identifier(reading['feature'])
    require(name in features, f'未列出要素 {name}')
    wanted = _depth(reading['depth_mm'], stock)
    require(legs[0][0] <= x <= legs[-1][1], '读数位置超出剖切范围')
    row = dict(x_mm=fmt(x), feature=name, claimed_depth_mm=fmt(wanted),
               claimed_through=wanted == stock)
    hit = [(i, y) for i, (a, b, y) in enumerate(legs, 1) if a < x < b]
    if not hit:
        return dict(row, issues=['trace_endpoint'])
    leg, y = hit[0]
    inside, edges, floor, owners = _contacts(x, y, features)
    row.update(leg=leg, y_mm=fmt(y), inside=sorted(inside), boundary=sorted(edges))
    if name in edges or any(z >= floor for z in edges.values()):
        return dict(row, issues=['profile_edge'])
    issues = []
    if name not in inside:
        issues.append('not_cut')
    elif name not in owners:
        issues.append('masked')
    if len(owners) > 1:
        issues.append('shared_depth')
    if wanted != floor:
        issues.append('depth')
    return dict(row, controlling=owners, depth_mm=fmt(floor),
                through=floor == stock, remaining_mm=fmt(stock-floor), issues=issues)


def offset_section(data):
    fields(data, ('method', 'units', 'thickness_mm', 'legs', 'features', 'readings'))
    require(data['method'] == 'offset_section' and data['units'] == 'mm', '阶梯剖按毫米复核')
    stock = _positive(data['thickness_mm'])
    legs = _legs(data['legs'])
    regions = data['features']
    require(isinstance(regions, dict) and regions, '须给出影响剖面深度的本序要素')
    features = {}
    for key, region in regions.items():
        test = _footprint(region)
        features[identifier(key)] = _depth(region['depth_mm'], stock), test
    checks = data['readings']
    require(isinstance(checks, list) and checks, '至少提供一处待核的剖面读数')
    rows = [_station(reading, legs, features, stock) for reading in checks]
    unresolved = [i for i, row in enumerate(rows, 1) if row['issues']]
    turns = [_turn(a, b, features, regions) for a, b in zip(legs, legs[1:])]
    held = bool(unresolved) or any(turn['hold'] for turn in turns)
    return dict(method='offset_section', units='mm', scope='specified_stations_and_turns',
                readings=rows, unresolved=unresolved, turns=turns,
                status='hold' if held else 'review_only', released=False,
                applied=False, approved=False)
