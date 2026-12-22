"""Material for a regular square or hexagon cut from one round section."""
from fractions import Fraction
from math import isqrt

from process_chain import bounds, fields, fmt, number, pair, require, sqrt_interval


def _fits(diameter, required_squared):
    return diameter >= 0 and diameter**2 >= required_squared


def _grid(required_squared, loss, step):
    """Round loss + sqrt(required_squared) up to a diameter grid using exact tests."""
    start = loss//step + isqrt(required_squared//(step*step))
    for k in range(start, start+3):
        if _fits(k*step-loss, required_squared):
            return fmt(k*step)
    raise ArithmeticError('直径步距计算失败')


def _stock(plan):
    ideal = 'ideal_diameter_mm' in plan
    require(ideal != ('radius_bounds_mm' in plan), '来料须选理想直径或同轴全周半径界限')
    if ideal:
        return bounds(plan['ideal_diameter_mm'], True)
    lo, hi = bounds(plan['radius_bounds_mm'], True)
    return 2*lo, 2*hi


def flats(plan):
    fields(plan, ('kind', 'units', 'sides', 'across_mm', 'max_offset_mm',
                  'radial_reserve_mm', 'coverage'),
           ('ideal_diameter_mm', 'radius_bounds_mm', 'diameter_step_mm'))
    require(plan['kind'] == 'flats' and plan['units'] == 'mm', '仅支持毫米制四方和六方')
    sides = plan['sides']
    require(type(sides) is int and sides in (4, 6), '仅支持正四边形和正六边形')
    diameter = _stock(plan)
    lo, hi = bounds(plan['across_mm'], True)
    offset, reserve = number(plan['max_offset_mm']), number(plan['radial_reserve_mm'])
    require(min(offset, reserve) >= 0, '偏心上限和径向预留均须非负')
    step = None
    if 'diameter_step_mm' in plan:
        step = number(plan['diameter_step_mm'])
        require(step > 0, '直径步距须为正值')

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
    if coverage == 'sharp':
        required2 = complete2
        detail = dict(mode='sharp')
    else:
        fields(coverage, ('centered_length_mm',))
        length = number(coverage['centered_length_mm'])
        require(length > 0, '需给定每个平面正中的连续直段长度')
        required2 = hi**2+length**2
        detail = dict(mode='centered', centered_length_mm=fmt(length))
        possible = length**2 <= shortest2
        if not possible:
            issues.append(dict(kind='longer_than_flat'))
    if not _fits(available, required2):
        issues.append(dict(kind='insufficient_coverage'))
    lower = grid = None
    if possible:
        lower = pair([loss+x for x in sqrt_interval(required2)])
        if step is not None:
            grid = _grid(required2, loss, step)
    return dict(kind='flats', units='mm', sides=sides, scope='regular_section_only',
                across_mm=pair((lo, hi)), envelope_diameter_mm=pair(diameter),
                max_offset_mm=fmt(offset), radial_reserve_mm=fmt(reserve), coverage=detail,
                available_diameter_mm=fmt(max(0, available)),
                centered_length_bound_mm=pair(sqrt_interval(length2)),
                sharp_covered=full, required_lower_mm=lower, on_grid_mm=grid,
                issues=issues, status='hold' if issues else 'review_only',
                approved=False, released=False, applied=False)
