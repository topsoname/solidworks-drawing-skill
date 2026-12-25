"""Compare two round-ended arc slots referred to the same angular datum."""
from fractions import Fraction

from process_chain import bounds, fields, fmt, interval_add, interval_sub, number, pair, require, sqrt_interval
from process_location import _projection


def _slot(part):
    fields(part, ('radius_mm', 'width_mm', 'start_deg', 'end_deg', 'depth_mm'))
    radius = bounds(part['radius_mm'], True)
    half = tuple(w/2 for w in bounds(part['width_mm'], True))
    require(half[1] < radius[0], '最大槽半宽须小于最小中弧半径')
    start, end = bounds(part['start_deg']), bounds(part['end_deg'])
    require(start[1] < end[0], '圆头中心角按同一方向展开，起点须在终点之前')
    return radius, half, start, end, bounds(part['depth_mm'], True)


def _separation(a, b, angle):
    """Upper bound on endpoint distance for two independently varying radii."""
    # Work with sin(angle/2) for a small separation. Preserve exact chord
    # factors at special angles so equality against a limit is accepted.
    factor = {0: 0, 60: 1, 90: 2, 120: 3, 180: 4}.get(angle)
    if factor is None:
        sine, exact = _projection(90-angle/2)
        upper = sine if exact else min(1, sine+Fraction(1, 10**40))
        factor = 4*upper**2
    # Squared distance is convex in each radius individually.
    d2 = max((x-y)**2+x*y*factor for x in a for y in b)
    return sqrt_interval(d2)[1]


def _band(values):
    span = bounds(values)
    require(span[0] >= 0, '规定余量不能为负')
    return span


def arc_slot(plan):
    fields(plan, ('kind', 'units', 'rough', 'finish', 'entry_stock_mm',
                  'max_center_shift_mm', 'wall_stock_mm', 'bottom_stock_mm'))
    require(plan['kind'] == 'arc_slot' and plan['units'] == 'mm', '圆弧槽复核使用毫米')
    r, h, a, b, depth = _slot(plan['rough'])
    R, H, A, B, final = _slot(plan['finish'])
    require(max(a[1], A[1]) < min(b[0], B[0]), '粗、精中弧须有确定的公共角度范围')
    require(max(b[1], B[1])-min(a[0], A[0]) <= 180, '两条中弧的共同覆盖范围不得超出半圆')
    shift = number(plan['max_center_shift_mm'])
    require(shift >= 0, '两序圆心相对平移上限须非负')
    entry = _band(plan['entry_stock_mm'])
    wall, floor = _band(plan['wall_stock_mm']), _band(plan['bottom_stock_mm'])
    step = interval_sub(H, h)
    dr = interval_sub(r, R)
    bottom = interval_sub(interval_add(final, entry), depth)
    remaining = interval_sub(depth, entry)

    # Each slot is a union of closed disks centered on its circular arc.
    # Bound rough + minimum stock inside finish, then, independently,
    # finish inside rough + maximum stock. A shortened end is not an overcut.
    details, limits = {}, []
    for key, over, short in (('start', A[1]-a[0], a[1]-A[0]),
                             ('end', b[1]-B[0], B[1]-b[0])):
        over, short = max(0, over), max(0, short)
        low = step[0]-shift-_separation(r, R, over)
        high = step[1]+shift+_separation(r, R, short)
        details[key] = dict(overrun_deg=fmt(over), shortfall_deg=fmt(short),
                            lower_mm=fmt(low), upper_mm=fmt(high))
        limits.append((low, high))
    lower = min(x for x, _ in limits)
    upper = max(y for _, y in limits)
    issues = []
    if lower < wall[0]:
        issues.append('wall_min')
    if upper > wall[1]:
        issues.append('wall_max')
    if remaining[0] <= 0:
        issues.append('slot_lost')
    if bottom[0] < floor[0] or bottom[1] > floor[1]:
        issues.append('bottom')
    return dict(kind='arc_slot', units='mm', scope='plan_envelope_and_floor',
                coaxial_inner_mm=pair(interval_add(step, dr)),
                coaxial_outer_mm=pair(interval_sub(step, dr)),
                ends=details, wall_bounds_mm=pair((lower, upper)),
                bottom_stock_mm=pair(bottom), depth_after_facing_mm=pair(remaining),
                feasible=not issues, issues=issues, status='hold' if issues else 'review_only',
                applied=False, approved=False, released=False)
