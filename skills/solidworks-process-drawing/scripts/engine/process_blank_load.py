"""Line integrals on a planar press contour. All points are in the same two coordinates."""
from math import cos, dist, fsum, isfinite, pi, sin

from process_chain import require
from process_compare import EPS


def _cross(a, b):
    return a[0]*b[1]-a[1]*b[0]


def _sub(a, b):
    return a[0]-b[0], a[1]-b[1]


def _piece(row, points, tolerance):
    """Length, first-moment centroid and signed circular segment area."""
    if 'segment' in row:
        p, q = points
        length = dist(p, q)
        require(length > tolerance, '直线边退化')
        return length, [(x+y)/2 for x, y in zip(p, q)], (p, q, 0.)
    c = points[0]
    radius = dist(c, points[1])
    require(radius > tolerance, '圆弧半径退化')
    if row['sweep'] == 360:
        return 2*pi*radius, c, None
    _, p, q, mid = points
    theta = row['sweep']*pi/180
    require(0 < theta < 2*pi and max(abs(dist(pt, c)-radius) for pt in (mid, q)) <= tolerance,
            '圆弧范围或半径不符')
    u, v = _sub(p, c), _sub(mid, c)
    sign = 1 if _cross(u, v) > 0 else -1
    s, z = sign*sin(theta/2), cos(theta/2)
    for a, b in ((p, mid), (mid, q)):
        x, y = _sub(a, c)
        require(dist((c[0]+x*z-y*s, c[1]+x*s+y*z), b) <= tolerance, '弧中点或圆弧走向不符')
    ratio = 2*sin(theta/2)/theta
    centroid = [x+y*ratio for x, y in zip(c, v)]
    return radius*theta, centroid, (p, q, sign*radius**2*(theta-sin(theta))/2)


def _enclosed(pieces, tolerance):
    """Join by endpoint incidence, independent of native edge order and parameter sense."""
    require(pieces and all(p is not None for p in pieces), '外环必须为一条闭线')
    start, end, sector = pieces[0]
    values = [sector]
    remaining = pieces[1:]
    while remaining:
        require(dist(start, end) > tolerance, '外环提前闭合或有多条外环')
        hits = [(i, k) for i, edge in enumerate(remaining)
                for k, pt in enumerate(edge[:2]) if dist(end, pt) <= tolerance]
        require(len(hits) == 1, '外环不接续或有多个接点')
        i, k = hits[0]
        arc = remaining.pop(i)
        other = arc[1-k]
        values.extend([_cross(_sub(end, start), _sub(other, start))/2, arc[2]*(-1 if k else 1)])
        end = other
    require(dist(start, end) <= tolerance, '外环未封闭')
    return abs(fsum(values))


def totals(targets, seen, tolerance=EPS):
    """Treat round slugs as negative area, positive cutting load only in their piercing station."""
    lengths, centers, outer, holes, items = [], [], [], [], []
    gross = None
    for row in targets:
        label = row['role']
        require(label in seen, '缺少实际冲裁边 '+label)
        length, center, piece = _piece(row, seen[label], tolerance)
        require(abs(row['length']-length) <= 4*tolerance, '实际刃长与几何不符 '+label)
        items.append((row['source'], length))
        if row['source'] in ('pierce', 'prior'):
            require(piece is None, '冲孔须为完整圆孔')
            holes.append(length**2/(4*pi))
        elif piece is None:
            require(gross is None, '只允许一个外环')
            gross = length**2/(4*pi)
        else:
            outer.append(piece)
        if row['source'] in ('blank', 'pierce'):
            lengths.append(length)
            centers.append(center)
    if gross is None:
        gross = _enclosed(outer, tolerance)
    else:
        require(not outer, '落料轮廓同时存在多个外环')
    area, length = gross-fsum(holes), fsum(lengths)
    require(area > 0 and length > tolerance, '剩余材料或剪切长度不足')
    mean = [fsum(p[i]*w for p, w in zip(centers, lengths))/length for i in range(2)]
    require(all(isfinite(x) for x in (area, length, *mean)), '轮廓积分无效')
    pieces = {k: fsum(v for t, v in items if t == k) for k in ('blank', 'kept', 'pierce', 'prior')}
    return dict(gross_area=gross, net_area=area, outer_length=pieces['blank']+pieces['kept'],
                length=length, pressure_center=mean, lengths=pieces)


def force(length, thickness, cutting):
    if cutting is None:
        return {}
    value = float(length)*float(thickness)*float(cutting['shear_mpa'])*float(cutting['factor'])
    require(isfinite(value) and value > 0, '请复查剪切力参数与单位')
    return dict(cutting=cutting, shear_force_n=round(value, 6))
