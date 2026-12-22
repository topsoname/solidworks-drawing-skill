"""Material for regular flats or a rounded rectangle cut from one round section."""
from fractions import Fraction
from math import isqrt

from process_chain import bounds, fields, fmt, number, pair, require, sqrt_interval


def _fits(diameter, required_squared, nested2=0):
    """Compare against sqrt(required_squared + sqrt(nested2)) exactly."""
    if diameter < 0:
        return False
    gap = diameter**2-required_squared
    return gap >= 0 and gap**2 >= nested2


def _grid(required_squared, loss, step, nested2=0):
    """Ceil the diameter to a grid, including shifted regular hexagons."""
    # Flooring the two terms loses less than two squared grid units.
    # After the square root and the loss floor, at most three steps remain.
    approx = required_squared//step**2 + isqrt(nested2//step**4)
    start = loss//step + isqrt(approx)
    for k in range(start, start+4):
        if _fits(k*step-loss, required_squared, nested2):
            return fmt(k*step)
    raise ArithmeticError('直径步距计算失败')


def _stock(plan):
    ideal = 'ideal_diameter_mm' in plan
    require(ideal != ('radius_bounds_mm' in plan), '来料须选理想直径或同轴全周半径界限')
    if ideal:
        return bounds(plan['ideal_diameter_mm'], True)
    lo, hi = bounds(plan['radius_bounds_mm'], True)
    return 2*lo, 2*hi


def _rectangle(plan, diameter, offset, reserve, step):
    """A rectangle with four equal tangent rounds, including the sharp case."""
    require(plan['sides'] == 4, '矩形截面须为四边')
    across = plan['across_mm']
    spec = plan['coverage']
    axes = ('X', 'Y')
    fields(across, axes)
    fields(spec, ('corner_radius_mm', 'center_mm'))
    fields(spec['center_mm'], axes)
    size = {a: bounds(across[a], True) for a in axes}
    center = {a: bounds(spec['center_mm'][a]) for a in axes}
    r, upper = bounds(spec['corner_radius_mm'])
    require(0 <= r and 2*upper <= min(size[a][0] for a in axes),
            '四角半径须非负，最大圆角直径不得超过最小边长')

    # A smaller fillet contains every larger fillet for fixed outside
    # dimensions. The farthest point is on the ray from the stock axis
    # through the most distant corner center, continued by one radius.
    reach = {a: size[a][1]/2+max(map(abs, center[a])) for a in axes}
    complete2 = 4*sum(v*v for v in reach.values())
    core2 = 4*sum((v-r)**2 for v in reach.values())
    loss = 2*(offset+reserve)
    extra = loss+2*r
    available = diameter[0]-loss
    issues = []
    if not _fits(diameter[0]-extra, core2):
        issues.append(dict(kind='insufficient_coverage'))
    d0, d1 = sqrt_interval(core2)
    stock = diameter[0]/2-offset-r
    return dict(kind='flats', units='mm', sides=4, scope='rectangular_section_only',
                across_mm={a: pair(size[a]) for a in axes}, envelope_diameter_mm=pair(diameter),
                coverage=dict(mode='rectangle', corner_radius_mm=pair((r, upper)),
                              center_mm={a: pair(center[a]) for a in axes}),
                max_offset_mm=fmt(offset), radial_reserve_mm=fmt(reserve),
                available_diameter_mm=fmt(max(0, available)),
                sharp_covered=_fits(available, complete2),
                least_radial_stock_mm=pair((stock-d1/2, stock-d0/2)),
                required_lower_mm=pair((extra+d0, extra+d1)),
                on_grid_mm=_grid(core2, extra, step) if step is not None else None,
                issues=issues, status='hold' if issues else 'review_only',
                approved=False, released=False, applied=False)


def _finish(spec, lo, hi, ratio, available):
    """Project each full finished flat onto the aligned rough plane.

    The datum shift is a disk. Its support on the tangent and on the
    normal occurs in separate configurations, so do not combine those
    extremes as one displacement in a radius calculation.
    """
    fields(spec, ('finish_across_mm', 'max_shift_mm', 'side_stock_mm'))
    small, large = bounds(spec['finish_across_mm'], True)
    shift = number(spec['max_shift_mm'])
    limits = bounds(spec['side_stock_mm'])
    require(shift >= 0 and limits[0] >= 0, '换装偏移上限和单边留量均须非负')
    gap = (lo-large)/2-shift, (hi-small)/2+shift
    issues = []
    if gap[0] < limits[0]:
        issues.append(dict(kind='short_side_stock'))
    if gap[1] > limits[1]:
        issues.append(dict(kind='excess_side_stock'))

    # Required centred length L = large*sqrt(ratio) + 2*shift.
    # L <= lo*sqrt(ratio) and hi^2 + L^2 <= available^2.
    possible = lo >= large and ratio*(lo-large)**2 >= 4*shift**2
    span = pair([v+2*shift for v in sqrt_interval(ratio*large**2)])
    base2 = hi**2+ratio*large**2+4*shift**2
    nested2 = ratio*(4*shift*large)**2
    corners = gap[0] >= 0 and _fits(available-2*shift, (1+ratio)*large**2)
    detail = dict(mode='finish_faces', finish_across_mm=pair((small, large)),
                  max_shift_mm=fmt(shift), side_stock_mm=pair(limits),
                  plane_gap_mm=pair(gap), required_centered_length_mm=span,
                  finish_corners_covered=corners)
    return detail, possible, base2, nested2, issues


def flats(plan):
    fields(plan, ('kind', 'units', 'sides', 'across_mm', 'max_offset_mm',
                  'radial_reserve_mm', 'coverage'),
           ('ideal_diameter_mm', 'radius_bounds_mm', 'diameter_step_mm'))
    require(plan['kind'] == 'flats' and plan['units'] == 'mm', '仅支持毫米制四边和六边截面')
    sides = plan['sides']
    require(type(sides) is int and sides in (4, 6), '仅支持四边截面和正六边形')
    diameter = _stock(plan)
    offset, reserve = number(plan['max_offset_mm']), number(plan['radial_reserve_mm'])
    require(min(offset, reserve) >= 0, '偏心上限和径向预留均须非负')
    step = None
    if 'diameter_step_mm' in plan:
        step = number(plan['diameter_step_mm'])
        require(step > 0, '直径步距须为正值')

    if isinstance(plan['across_mm'], dict):
        return _rectangle(plan, diameter, offset, reserve, step)
    lo, hi = bounds(plan['across_mm'], True)
    # In a centered polygon each side squared is AF^2 times tan(pi/n)^2.
    # The diameter covering a centered segment L on a flat is sqrt(AF^2 + L^2).
    ratio = Fraction(1, 3) if sides == 6 else Fraction(1)
    complete2 = (1+ratio)*hi**2
    shortest2 = ratio*lo**2
    loss = 2*(offset+reserve)
    available = diameter[0]-loss
    chord2 = max(Fraction(0), max(Fraction(0), available)**2-hi**2)
    length2 = min(chord2, shortest2)
    full = _fits(available, complete2)

    coverage = plan['coverage']
    issues = []
    possible = True
    nested2 = 0
    if coverage == 'sharp':
        required2 = complete2
        detail = dict(mode='sharp')
    elif isinstance(coverage, dict) and 'finish_across_mm' in coverage:
        detail, possible, required2, nested2, issues = _finish(coverage, lo, hi, ratio, available)
    else:
        fields(coverage, ('centered_length_mm',))
        length = number(coverage['centered_length_mm'])
        require(length > 0, '需给定每个平面正中的连续直段长度')
        required2 = hi**2+length**2
        detail = dict(mode='centered', centered_length_mm=fmt(length))
        possible = length**2 <= shortest2
    if not possible:
        issues.append(dict(kind='longer_than_flat'))
    if not _fits(available, required2, nested2):
        issues.append(dict(kind='insufficient_coverage'))
    lower = grid = None
    if possible:
        a, b = sqrt_interval(nested2)
        lower = pair((loss+sqrt_interval(required2+a)[0], loss+sqrt_interval(required2+b)[1]))
        if step is not None:
            grid = _grid(required2, loss, step, nested2)
    return dict(kind='flats', units='mm', sides=sides, scope='regular_section_only',
                across_mm=pair((lo, hi)), envelope_diameter_mm=pair(diameter),
                max_offset_mm=fmt(offset), radial_reserve_mm=fmt(reserve), coverage=detail,
                available_diameter_mm=fmt(max(0, available)),
                centered_length_bound_mm=pair(sqrt_interval(length2)),
                sharp_covered=full, required_lower_mm=lower, on_grid_mm=grid,
                issues=issues, status='hold' if issues else 'review_only',
                approved=False, released=False, applied=False)
