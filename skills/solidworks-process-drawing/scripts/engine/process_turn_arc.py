"""Check stock against a circular arc in the axial section of a turned surface."""
from process_chain import (bounds, fields, fmt, interval_sub, number, pair,
                           require, sqrt_interval)


def _peak(r1, r2, length, radius):
    """Highest point of the upper minor arc. Heights may be signed."""
    delta = r2-r1
    chord_sq = length**2+delta**2
    # Center = midpoint + (delta, -length) * q. Keep q squared until
    # after scaling to avoid magnifying roundoff for long or shallow arcs.
    q2 = (4*radius**2-chord_sq)/(4*chord_sq)
    if 4*delta**2*q2 >= length**2:
        x = length if delta > 0 else 0
        return (max(r1, r2),)*2, (x, x)
    a, b = sqrt_interval(delta**2*q2)
    shift = (a, b) if delta >= 0 else (-b, -a)
    x = tuple(length/2+s for s in shift)
    low, high = sqrt_interval(length**2*q2)
    z = (r1+r2)/2+radius
    return (z-high, z-low), x


def _extents(plan):
    same = 'end_diameter_mm' in plan
    if same:
        left = right = bounds(plan['end_diameter_mm'], True)
    else:
        left = bounds(plan['left_diameter_mm'], True)
        right = bounds(plan['right_diameter_mm'], True)
    length = bounds(plan['span_mm'], True)
    radius = bounds(plan['radius_mm'], True)
    direction = plan['bulge']
    require(direction in ('outward', 'inward'), '明确轴截面圆弧向大径或小径一侧鼓出')
    # A graph over the axial coordinate needs L^2 + delta^2 <= 2 R L.
    # The difference is convex in L, so testing both length ends suffices.
    dy = 0 if same else max(map(abs, interval_sub(left, right)))/2
    require(all(L**2+dy**2 <= 2*radius[0]*L for L in length),
            '圆弧条件不足或轴向回折，须复核半径、跨距与两端直径')

    # On the upper branch, the maximum increases with either endpoint
    # and the span, and decreases with radius. Where the vertex falls
    # outside the interval, just the higher endpoint controls. Reflect
    # heights for the lower branch.
    outward = direction == 'outward'
    a, b = (left[1]/2, right[1]/2) if outward else (-left[0]/2, -right[0]/2)
    apex, station = _peak(a, b, length[1], radius[0])
    if outward:
        limits = min(left[0], right[0])/2, apex[1]
    else:
        limits = -apex[1], max(left[1], right[1])/2
        apex = -apex[1], -apex[0]
    require(limits[0] > 0, '凹弧可能到达或越过轴线')
    witness = dict(span_mm=fmt(length[1]), radius_mm=fmt(radius[0]),
                   left_diameter_mm=fmt(abs(2*a)), right_diameter_mm=fmt(abs(2*b)),
                   from_left_mm=pair(station), diameter_mm=pair(d*2 for d in apex))
    return limits, witness


def turn_arc(plan):
    ends = ('end_diameter_mm',) if 'end_diameter_mm' in plan else (
        'left_diameter_mm', 'right_diameter_mm')
    fields(plan, ('kind', 'units', 'surface', 'bulge', 'span_mm', 'radius_mm',
                  'source_diameter_mm', 'max_axis_shift_mm', 'radial_stock_mm')+ends)
    require(plan['kind'] == 'turn_arc' and plan['units'] == 'mm', '车削圆弧用毫米核对')
    require(plan['surface'] in ('outer', 'inner'), '明确外圆或内孔')
    profile, witness = _extents(plan)
    source = bounds(plan['source_diameter_mm'], True)
    shift = number(plan['max_axis_shift_mm'])
    require(0 <= shift < source[0]/2, '轴线偏移须非负且小于来料最小半径')
    lo, hi = bounds(plan['radial_stock_mm'])
    require(lo >= 0, '单边径向留量不能为负')
    supply = source[0]/2-shift, source[1]/2+shift
    outside = plan['surface'] == 'outer'
    stock = interval_sub(supply, profile) if outside else interval_sub(profile, supply)
    issues = []
    if stock[0] < lo:
        issues.append('stock_min')
    if stock[1] > hi:
        issues.append('stock_max')
    return dict(kind='turn_arc', units='mm', scope='one_arc_radial_stock',
                surface=plan['surface'], bulge=plan['bulge'],
                profile_diameter_mm=pair(2*x for x in profile), limiting_arc=witness,
                source_radius_mm=pair(supply), radial_stock_mm=pair(stock),
                feasible=not issues, issues=issues, status='hold' if issues else 'review_only',
                applied=False, approved=False, released=False)
