"""Minimum radial stock for re-boring a straight, possibly inclined pilot.

All stations and vectors are in the coordinate system of the fixed target
axis. A cylinder cut obliquely by a normal plane of that axis is an ellipse.
The two end ellipses are translates, and intermediate sections interpolate
between corresponding points. A disk containing both contains the whole span.
"""
from fractions import Fraction
from math import ceil, floor
from operator import ge, gt

from process_chain import bounds, fields, fmt, number, pair, require, sqrt_interval


def _vector(raw):
    require(isinstance(raw, list) and len(raw) == 2, '每个截面须给出同向坐标系内的两个偏移分量')
    return tuple(map(number, raw))


def _square(v):
    return sum(x*x for x in v)


def _fits(a, b, x, y, radius, strict=False):
    """Is this entire ellipse inside a disk? a,b and x,y are SQUARED
    semiaxes and squared centre components in the ellipse's own frame.
    """
    above = gt if strict else ge
    if radius < 0:
        return False
    # A circle, or the centre aligned with the long axis.
    if a == b or y == 0:
        g = radius**2-a-x-y
        return g >= 0 and above(g*g, 4*a*(x+y))
    d = a-b
    # Complete the square for both components on the unit circle.
    # Farthest distance squared = min over t>=0 of
    #   a+x+y + t + a*x/t + b*y/(t+d).
    # The bound is attained when (sqrt(a*x)/t, sqrt(b*y)/(t+d))
    # has norm 1. At t=0, x must vanish and the free major coordinate
    # supplies the rest of the norm.
    if not x:
        if b*y <= d*d:
            return above(radius**2, a+y+b*y/d)
        g = radius**2-b-y
        return g >= 0 and above(g*g, 4*b*y)

    # For t>0 multiply the comparison by t(t+d). The resulting cubic
    # t^3 - k*t^2 + q*t + m is positive at zero and at infinity.
    # A nonpositive value exists iff the positive local minimum is <= 0.
    h = radius**2-a-x-y
    if h <= 0:
        return False
    k, q, m = h-d, a*x+b*y-h*d, a*x*d
    delta = k*k-3*q
    if delta <= 0 or (k <= 0 and q >= 0):
        return False
    # At t = (k+sqrt(delta))/3 compare without rounding the radical.
    c = 27*m+9*k*q-2*k**3
    return c <= 0 or above(4*delta**3, c*c)


def _reach(a, b, x, y, limits):
    """Enclose the farthest radius; keep decision thresholds outside
    a nonzero display interval whenever the farthest point is irrational.
    """
    if a == b or not y:
        first, last = sqrt_interval(a), sqrt_interval(x+y)
        if first[0] == first[1] and last[0] == last[1]:
            return first[0]+last[0], first[0]+last[0]
    # Bounds from inscribed and circumscribed circles about this centre.
    low, high = sqrt_interval(x+y)
    low += sqrt_interval(b)[0]
    high += sqrt_interval(a)[1]
    scale = 10**12
    while True:
        left, right = floor(low*scale), ceil(high*scale)
        while left < right:
            mid = (left+right)//2
            if _fits(a, b, x, y, Fraction(mid, scale)):
                right = mid
            else:
                left = mid+1
        high = Fraction(right, scale)
        low = high-Fraction(1, scale)
        if not _fits(a, b, x, y, high, strict=True):
            return high, high
        crossing = [v for v in limits if low <= v <= high]
        if not crossing:
            return low, high
        for val in crossing:
            if _fits(a, b, x, y, val) and not _fits(a, b, x, y, val, strict=True):
                return val, val
        scale *= 10**12


def _section(offset, delta, drift2, a, b, target, shift, minimum):
    center2 = _square(offset)
    x = sum(u*v for u, v in zip(offset, delta))**2/drift2 if drift2 else center2
    y = center2-x
    edge = target-shift
    needed = edge-minimum
    lo, hi = _reach(a, b, x, y, (edge, needed))
    return dict(center_mm=pair(offset), axis_distance_mm=pair(sqrt_interval(center2)),
                farthest_radius_mm=pair((lo, hi)), least_stock_mm=pair((edge-hi, edge-lo)),
                required_diameter_mm=pair((2*(lo+shift+minimum), 2*(hi+shift+minimum))),
                inside_target=_fits(a, b, x, y, edge), sufficient=_fits(a, b, x, y, needed))


def bore_cleanup(plan):
    fields(plan, ('kind', 'units', 'length_mm', 'entry_mm', 'exit_mm', 'normal_diameter_mm',
                  'target_diameter_mm', 'rigid_shift_mm', 'minimum_mm'))
    require(plan['kind'] == 'bore_cleanup' and plan['units'] == 'mm', '纠偏镗孔只按 mm 核对')
    length, shift, minimum = (number(plan[k]) for k in ('length_mm', 'rigid_shift_mm', 'minimum_mm'))
    require(length > 0 and minimum > 0 and shift >= 0, '保留孔长和所需单边余量须为正，整体偏移界不能为负')
    entry, end = (_vector(plan[k]) for k in ('entry_mm', 'exit_mm'))
    normal, target = (bounds(plan[k], True) for k in ('normal_diameter_mm', 'target_diameter_mm'))
    delta = tuple(v-u for u, v in zip(entry, end))
    drift2 = _square(delta)
    # Normal diameter is measured perpendicular to the pilot's own axis.
    # In a plane normal to the target, the ellipse's long axis follows delta.
    b = (normal[1]/2)**2
    a = b*(1+drift2/length**2)
    issues = []
    result = dict(kind='bore_cleanup', units='mm', scope='straight_cylindrical_pilot',
                  status='hold', feasible=False, released=False, approved=False, applied=False,
                  length_mm=fmt(length), rigid_shift_mm=fmt(shift), minimum_mm=fmt(minimum),
                  normal_diameter_mm=pair(normal), target_diameter_mm=pair(target),
                  drift_mm=pair(delta), major_radius_mm=pair(sqrt_interval(a)),
                  minor_radius_mm=fmt(normal[1]/2))
    for name, center, label in (('entry', entry, '入口'), ('exit', end, '出口')):
        row = _section(center, delta, drift2, a, b, target[0]/2, shift, minimum)
        result[name] = row
        if not row['inside_target']:
            issues.append(label+'预孔可能超出目标孔轮廓')
        elif not row['sufficient']:
            issues.append(label+'不能保证规定的单边余量')

    # The component normal to delta is constant. Farthest distance
    # increases with the absolute parallel component by mirror symmetry.
    first, last = _square(entry), _square(end)
    worst = 'entry' if first >= last else 'exit'
    result['governing'] = 'both' if first == last else worst
    for key in ('least_stock_mm', 'required_diameter_mm'):
        result[key] = result[worst][key]
    if issues:
        return dict(result, reason='。'.join(issues))
    return dict(result, status='review_only', feasible=True)
