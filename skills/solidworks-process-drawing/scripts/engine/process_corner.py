"""Rectangular stock supported on two perpendicular lands. X right, Z up, mm."""
from fractions import Fraction
from math import ceil, floor

from process_chain import (bounds, fields, fmt, number, pair, require, sqrt_interval,
                           interval_add as add, interval_mul as mul, interval_sub as sub)
from process_sine_bar import _sin_sq
from process_taper import enclose


def _sin(angle):
    lo, hi = _sin_sq(angle)
    return sqrt_interval(lo)[0], sqrt_interval(hi)[1]


def _point(raw):
    require(isinstance(raw, list) and len(raw) == 2, '直段端点应给出 [X, Z]')
    return tuple(map(number, raw))


def _land(data):
    fields(data, ('land_mm', 'length_mm'))
    pts = data['land_mm']
    require(isinstance(pts, list) and len(pts) == 2, '每个支承只给一段连续直线的两端')
    return [_point(p) for p in pts], bounds(data['length_mm'], positive=True)


def _local(left, right):
    """Rebase both lines near the theoretical corner to cancel common translations.

    The nominal intersection is only a coordinate origin. Both measured endpoints
    on each land are still checked against the specified angle and readout bounds.
    """
    (x, z), (x1, z1) = left
    (y, h), (y1, h1) = right
    dx, dz, dy, dh = x1-x, z1-z, y1-y, h1-h
    det = dx*dh-dz*dy
    require(det != 0, '支承直段退化或平行')
    t = ((y-x)*dh-(h-z)*dy)/det
    x0, z0 = x+t*dx, z+t*dz
    return (x0, z0), [[(i-x0, j-z0) for i, j in pts] for pts in (left, right)]


def _project(point, direction, error):
    # Readout error is a square in X,Z, not a radial error along the land.
    (x, z), (u, v) = point, direction
    if u == v or u == (-v[1], -v[0]):
        # Keep cancellation at 45 degrees, including exact zero offsets.
        q = x+z if u == v else x-z
        return mul((q-2*error, q+2*error), u)
    return add(mul((x-error, x+error), u), mul((z-error, z+error), v))


def _line(pts, normal, error):
    a, b = [_project(p, normal, error) for p in pts]
    lo, hi = max(a[0], b[0]), min(a[1], b[1])
    require(lo <= hi, '同一承托面的两个端点与给定角度不相容')
    return lo, hi


def _span(pts, direction, origin, length, error):
    # Guaranteed straight overlap. Neither an extrapolated corner nor the
    # relief arc is a contact. The work can be shorter than the fixture.
    near, far = sorted(sub(_project(p, direction, error), origin) for p in pts)
    require(near[0] >= 0 and near[1] < far[0], '承托直段跨过理论交点或方向、长度不明')
    end = min(far[0], length[0])
    require(end > near[1], '支承直线与矩形料没有可核实的搭接')
    scale = 10**12
    start = Fraction(ceil(near[1]*scale), scale)
    end = Fraction(floor(end*scale), scale)
    require(end > start, '搭接长度不足以按当前计算精度给出下限')
    return dict(near_mm=enclose(near), far_mm=enclose(far),
                overlap_from_corner_mm=pair((start, end)),
                guaranteed_overlap_mm=fmt(end-start))


def _flat(cut, factor):
    return enclose((cut[0]/factor[1], cut[1]/factor[0]))


def corner(plan):
    """One 2-D section. Other stock dimensions and fixture clearances need separate checks."""
    fields(plan, ('kind', 'units', 'right_slope_deg', 'coordinate_error_mm', 'base_z_mm',
                  'left', 'right', 'cut_mm', 'finish'), ('mark_window_mm',))
    require(plan['kind'] == 'corner' and plan['units'] == 'mm', '需要直角料方案，单位 mm')
    angle = number(plan['right_slope_deg'])
    error = number(plan['coordinate_error_mm'])
    require(0 < angle < 90 and error >= 0, '请核对右斜面相对水平夹角和坐标读数误差')
    s, c = _sin(angle), _sin(90-angle)
    require(min(s[0], c[0]) > 0, '角度过于接近水平或竖直，不能核算')
    u, v = (c, s), ((-s[1], -s[0]), c)
    base = bounds(plan['base_z_mm'])
    left, lsize = _land(plan['left'])
    right, rsize = _land(plan['right'])
    (x0, z0), (left, right) = _local(left, right)
    # u and v are the two unit vectors pointing up the right and left land.
    # In this orthogonal frame, each line fixes one coordinate of the virtual corner.
    a, b = _line(left, u, error), _line(right, v, error)
    x = add((x0, x0), sub(mul(c, a), mul(s, b)))
    z = add((z0, z0), add(mul(s, a), mul(c, b)))
    height = sub(z, base)
    require(height[0] >= 0, '两承托面的理论交点低于所给底面')
    contact = dict(left=_span(left, v, b, lsize, error), right=_span(right, u, a, rsize, error))
    rise_left, rise_right = mul(c, lsize), mul(s, rsize)
    projected = add(rise_left, rise_right)
    cuts = plan['cut_mm']
    fields(cuts, ('top', 'opposite'))
    top, bottom = (bounds(cuts[k], positive=True) for k in ('top', 'opposite'))
    require(max(top[1], bottom[1]) < min(rise_left[0], rise_right[0]),
            '横切已到达相邻角点，不能沿用两角各切一个端面的算法')
    mark = sub(add(height, projected), top)
    rough = sub(sub(projected, top), bottom)
    finish = plan['finish']
    fields(finish, ('across_mm', 'center_offset_mm', 'minimum_stock_mm'))
    width = bounds(finish['across_mm'], positive=True)
    shift = bounds(finish['center_offset_mm'])
    minimum = finish['minimum_stock_mm']
    fields(minimum, ('top', 'opposite'))
    # Both roughing cuts start from the original sharp corners. Finish centre
    # offset is positive toward the top corner, measured from the blank centre.
    half = tuple(q/2 for q in sub(projected, width))
    remaining = {'top': sub(sub(half, shift), top),
                 'opposite': sub(add(half, shift), bottom)}
    factor = mul(s, c) if angle != 45 else (Fraction(1, 2),)*2
    issues = []
    result = dict(kind='corner', scope='rectangular_section', status='review_only',
                  released=False, approved=False, right_slope_deg=fmt(angle),
                  corner_xz_mm=[enclose(x), enclose(z)], height_above_base_mm=enclose(height),
                  support=contact, projected_mm=enclose(projected), top_mark_mm=enclose(mark),
                  rough_across_mm=enclose(rough), finish_across_mm=pair(width),
                  total_remaining_mm=enclose(sub(rough, width)),
                  flats_mm=dict(top=_flat(top, factor), opposite=_flat(bottom, factor)),
                  remaining_mm={key: enclose(value) for key, value in remaining.items()},
                  issues=issues)
    for key, value in remaining.items():
        required = number(minimum[key])
        require(required >= 0, '每面最小留量不得为负')
        if value[0] < required:
            issues.append(dict(reason='insufficient_stock', side=key, required_mm=fmt(required)))
    if 'mark_window_mm' in plan:
        lo, hi = bounds(plan['mark_window_mm'])
        result['mark_window_mm'] = pair((lo, hi))
        if mark[0] < lo or mark[1] > hi:
            issues.append(dict(reason='mark_outside_window'))
    if issues:
        result['status'] = 'hold'
    return result
