"""Blind radial bores on one transverse row of a coaxial ring (mm)."""
from fractions import Fraction
from math import floor

from process_chain import bounds, fields, fmt, number, pair, require, sqrt_interval
from process_location import _projection
from process_point import point_height_lower, point_heights


def _limits(data):
    names = ('bore', 'ends', 'between', 'straight')
    fields(data, (), names)
    values = {k: number(data.get(k, 0)) for k in names}
    require(min(values.values()) >= 0, '最小净距和最短完整孔壁不得为负')
    return values


def _adjacent(pitch, apex, shoulder, radius, angle):
    # Reflect the nearest allowed hole about the angle bisector. On the
    # meridian facing its neighbor, the support toward that plane is
    # linear over the cone. Its endpoints are the apex and the lip.
    sin, exact_s = _projection(90-pitch/2)
    cos, exact_c = _projection(pitch/2)
    pad = Fraction(1, 10**40)
    sine = sin if exact_s else max(Fraction(0), sin-pad)
    cosine = cos if exact_c else min(Fraction(1), cos+pad)
    tip = 2*apex*sine
    lip = 2*(shoulder*sine-radius*cosine)
    if pitch > angle:
        which, value = 'tip', tip
    elif pitch < angle:
        which, value = 'shoulder', lip
    else:
        which, value = 'flank', max(tip, lip)
    if which == 'tip' and exact_s:
        return which, value
    scale = 10**15
    return which, Fraction(floor(value*scale), scale)


def radial_blind(data):
    fields(data, ('method', 'units', 'outside_diameter', 'inside_diameter', 'length',
                  'from_end', 'diameter', 'point_angle', 'depth', 'depth_to',
                  'equal_count', 'max_pitch_loss_deg'), ('minimum',))
    require(data['method'] == 'radial_blind' and data['units'] == 'mm',
            '径向盲孔仅支持毫米制')
    count = data['equal_count']
    require(type(count) is int and count >= 2, '等分孔数须为不小于 2 的整数')
    loss = number(data['max_pitch_loss_deg'])
    nominal = Fraction(360, count)
    require(0 <= loss < nominal, '相邻工位夹角减小量须非负且小于名义分度角')
    pitch = nominal-loss
    outer = bounds(data['outside_diameter'], True)
    inner = bounds(data['inside_diameter'], True)
    length = bounds(data['length'], True)
    along = bounds(data['from_end'], True)
    size = bounds(data['diameter'], True)
    angles = bounds(data['point_angle'], True)
    depth = bounds(data['depth'], True)
    limits = _limits(data.get('minimum', {}))
    R, B, r = outer[0]/2, inner[1]/2, size[1]/2
    require(R > B and R > r, '须有正的环壁厚度，且孔径小于环件外径')
    h, H = point_heights(data['diameter'], data['point_angle'])
    control = data['depth_to']
    require(control in ('full', 'tip'), '孔深须明确量至完整直径或钻尖')
    if control == 'full':
        full = depth
        tip = depth[0]+h, depth[1]+H
        shoulder = R-depth[1]
        angle = angles[0]
    else:
        tip = depth
        full = depth[0]-H, depth[1]-h
        # For fixed tip depth a wider point moves the shoulder inward.
        # Its height must be evaluated at the SAME radius as the lip.
        shoulder = R-depth[1]+point_height_lower(r, angles[1])
        angle = angles[1]
    apex = R-tip[1]
    # The two farthest transverse edges of the mouth meet the stock
    # later than the tangent plane, shortening the complete cylinder.
    sag = R-sqrt_interval(R*R-r*r)[0]
    straight = full[0]-sag
    checks, issues = {}, []

    def check(key, lower, limit):
        sufficient = lower > 0 and lower >= limit
        checks[key] = dict(lower=fmt(lower), minimum=fmt(limit), sufficient=sufficient)
        if not sufficient:
            issues.append(key)

    check('bore', apex-B, limits['bore'])
    check('near_end', along[0]-r, limits['ends'])
    check('far_end', length[0]-along[1]-r, limits['ends'])
    check('straight', straight, limits['straight'])
    if apex > 0 and straight > 0:
        governs, web = _adjacent(pitch, apex, shoulder, r, angle)
        check('between', web, limits['between'])
        checks['between']['governing'] = governs
    else:
        checks['between'] = dict(status='not_evaluated')
    return dict(method='radial_blind', units='mm', scope='single_row_concentric_ring',
                equal_count=count, pitch_deg=fmt(nominal), least_pitch_deg=fmt(pitch),
                depth_to=control, full_depth=pair(full), tip_depth=pair(tip),
                point_height=pair((h, H)), mouth_setback_upper=fmt(sag),
                checks=checks, issues=issues, feasible=not issues,
                status='hold' if issues else 'review_only',
                approved=False, applied=False, released=False)
