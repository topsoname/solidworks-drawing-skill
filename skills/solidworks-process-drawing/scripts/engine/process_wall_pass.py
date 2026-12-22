"""Check two finite traces of each straight wall against explicit in-plane cutter paths."""
from process_chain import bounds, fields, fmt, identifier, number, pair, require, sqrt_interval


def _distance2(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    x, y = p[0]-a[0], p[1]-a[1]
    t = max(0, min(1, (x*dx + y*dy)/(dx*dx + dy*dy)))
    return (x-t*dx)**2 + (y-t*dy)**2


def _nearest(a, b, span, height):
    """Exact minimum squared distance between the finite trace and a path segment."""
    if a[1] != b[1]:
        t = (height-a[1])/(b[1]-a[1])
        if 0 <= t <= 1 and span[0] <= a[0]+t*(b[0]-a[0]) <= span[1]:
            return 0
    left, right = (span[0], height), (span[1], height)
    return min(_distance2(p, u, v) for p, u, v in
               ((left, a, b), (right, a, b), (a, left, right), (b, left, right)))


def _outward(a, b, margin):
    """Keep only centres guaranteed to stay on the removal side of the reach line."""
    if a[1] > b[1]:
        a, b = b, a
    if b[1] < margin:
        return None
    if a[1] < margin:
        f = (margin-a[1])/(b[1]-a[1])
        a = (a[0]+f*(b[0]-a[0]), margin)
    return a, b


def _reach(a, b, radius, margin):
    """Inner intervals of a swept disc on y=0, including both round end caps."""
    clipped = _outward(a, b, margin)
    if not clipped:
        return
    a, b = clipped
    if a[1] > radius:
        return
    for x, y in (a, b):
        if y <= radius:
            reach = sqrt_interval(radius**2-y**2)[0]
            yield x-reach, x+reach
    x, y = a
    dx, dy = b[0]-x, b[1]-y
    if not dx:  # the lower cap already covers every point of this vertical leg
        return
    if not dy:
        yield tuple(sorted((x, b[0])))
        return
    # Orthogonal projection on the infinite line must lie on the finite segment.
    length2 = dx*dx+dy*dy
    p, q = sorted((x+y*dy/dx, x+(length2+y*dy)/dx))
    middle = x-y*dx/dy
    half = sqrt_interval(radius**2*length2/(dy*dy))[0]
    lo, hi = max(p, middle-half), min(q, middle+half)
    if lo <= hi:
        yield lo, hi


def _merge(intervals, span):
    covered, gaps = [], []
    stop = span[0]
    for left, right in sorted(intervals):
        left, right = max(left, span[0]), min(right, span[1])
        if left > right:
            continue
        if left > stop:
            gaps.append(pair((stop, left)))
        stop = max(right, stop)
        if covered and left <= covered[-1][1]:
            covered[-1] = (covered[-1][0], stop)
        else:
            covered.append((left, stop))
    if stop < span[1]:
        gaps.append(pair((stop, span[1])))
    return list(map(pair, covered)), gaps


def _wall(spec, legs, radii, offset):
    fields(spec, ('normal', 'plane', 'span', 'stock'))
    normal = identifier(spec['normal'])
    require(normal in ('+X', '-X', '+Y', '-Y'), '指定直壁朝向去料侧的轴向法线')
    index = 0 if normal[1] == 'X' else 1
    sign = 1 if normal[0] == '+' else -1
    plane, span, stock = number(spec['plane']), bounds(spec['span']), bounds(spec['stock'])
    require(span[0] < span[1] and stock[0] >= 0, '直壁须有长度且留量不能为负')

    def local(point):
        return point[1-index], sign*(point[index]-plane)-stock[1]

    nearest, ties, intervals, contributors = None, [], [], []
    for i, j, start, end in legs:
        a, b = local(start), local(end)
        d2 = _nearest(a, b, span, stock[0]-stock[1])
        if nearest is None or d2 < nearest:
            nearest, ties = d2, []
        if d2 == nearest:
            ties.append([i, j])
        pieces = list(_reach(a, b, radii[0]-offset, offset))
        intervals.extend(pieces)
        if any(max(left, span[0]) < min(right, span[1]) for left, right in pieces):
            contributors.append([i, j])
    covered, gaps = _merge(intervals, span)
    issues = []
    if nearest < (radii[1]+offset)**2:
        issues.append('keep_at_risk')
    if gaps:
        issues.append('reach_unverified')
    return dict(normal=normal, plane=fmt(plane), span=pair(span), stock=pair(stock),
                keep=fmt(plane+sign*stock[0]), reach=fmt(plane+sign*stock[1]),
                nearest=dict(segments=ties, distance=pair(sqrt_interval(nearest))),
                contributors=contributors, covered=covered, unverified=gaps, issues=issues)


def _legs(paths):
    require(isinstance(paths, list) and paths, '缺少该截面的实际切削轨迹')
    legs = []
    for i, path in enumerate(paths, 1):
        require(isinstance(path, list) and len(path) >= 2, '每条轨迹至少两个刀心')
        last = None
        for j, point in enumerate(path):
            require(isinstance(point, list) and len(point) == 2, '刀心须给 X、Y 两个坐标')
            p = tuple(map(number, point))
            if last is not None:
                require(p != last, '同一路径内相邻刀心不能重合')
                legs.append((i, j, last, p))
            last = p
    return legs


def wall_pass(data):
    """No connections between paths. Coordinates already include cutter compensation."""
    fields(data, ('method', 'basis', 'at_z', 'diameter', 'max_offset', 'paths', 'walls'))
    require(data['method'] == 'wall_pass', '直壁轨迹核对方式无效')
    basis, height = identifier(data['basis']), number(data['at_z'])
    radii = tuple(d/2 for d in bounds(data['diameter'], True))
    offset = number(data['max_offset'])
    require(0 <= offset < radii[0], '刀心最大径向偏移须非负并小于最小半径')
    legs = _legs(data['paths'])
    require(isinstance(data['walls'], dict) and data['walls'], '须明确所核直壁')
    walls = {identifier(key): _wall(spec, legs, radii, offset)
             for key, spec in data['walls'].items()}
    unresolved = [key for key, row in walls.items() if row['issues']]
    return dict(method='wall_pass', units='mm', basis=basis, at_z=fmt(height),
                scope='specified_traces', radii=pair(radii), max_offset=fmt(offset),
                walls=walls, unresolved=unresolved, applied=False, approved=False,
                released=False, status='hold' if unresolved else 'review_only')
