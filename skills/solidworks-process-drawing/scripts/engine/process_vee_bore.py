"""Fixed-height boring of parallel cylinders supported by the outside diameter in a V."""
from math import ceil, floor

from process_chain import bounds, fields, fmt, number, pair, require, sqrt_interval
from process_vee import _angles, _centers


def _window(centers, errors, lateral, cap):
    """Enclose each endpoint of the allowable nominal height interval."""
    if cap < lateral:
        return None
    low, high = centers
    a, b = sqrt_interval(cap*cap-lateral*lateral)
    return ((high[0]-errors[0]-b, high[1]-errors[0]-a),
            (low[0]-errors[1]+a, low[1]-errors[1]+b))


def _intersect(windows, step=None):
    if None in windows:
        return dict(state='infeasible', reason='radial_budget', permitted_mm=None)
    lo = max(w[0][1] for w in windows)
    hi = min(w[1][0] for w in windows)
    outer_lo = max(w[0][0] for w in windows)
    outer_hi = min(w[1][1] for w in windows)
    if step is not None:
        lo, hi = ceil(lo/step)*step, floor(hi/step)*step
        outer_lo, outer_hi = ceil(outer_lo/step)*step, floor(outer_hi/step)*step
    if lo <= hi:
        return dict(state='available', permitted_mm=pair((lo, hi)))
    if outer_lo > outer_hi:
        return dict(state='infeasible', reason='no_grid_point' if step else 'disjoint',
                    permitted_mm=None)
    return dict(state='boundary_review', permitted_mm=None)


def _offset(centers, errors, lateral, height):
    # Extremal signed differences of height + error - centre ordinate.
    low, high = centers
    left = height+errors[0]
    right = height+errors[1]
    inner = max(high[0]-left, right-low[1], 0)
    outer = max(high[1]-left, right-low[0])
    return (sqrt_interval(lateral*lateral+inner*inner)[0],
            sqrt_interval(lateral*lateral+outer*outer)[1])


def vee_bore(plan):
    fields(plan, ('kind', 'units', 'outer_diameter_mm', 'bore_diameter_mm',
                  'included_deg', 'min_wall_mm', 'lateral_mm', 'height_error_mm'),
           ('coaxial_diameter_mm', 'height_mm', 'height_step_mm'))
    require(plan['kind'] == 'vee_bore' and plan['units'] == 'mm', '对称 V 形块镗孔，单位 mm')
    diam = bounds(plan['outer_diameter_mm'], True)
    bore = bounds(plan['bore_diameter_mm'], True)
    angles = _angles(plan['included_deg'])
    require(0 < angles[0] <= angles[1] < 180, 'V 形块夹角无效')
    wall = number(plan['min_wall_mm'])
    require(wall > 0, '最小壁厚须为正')
    shift = bounds(plan['lateral_mm'])
    x = max(map(abs, shift))
    errors = bounds(plan['height_error_mm'])
    height = number(plan['height_mm']) if 'height_mm' in plan else None
    step = number(plan['height_step_mm']) if 'height_step_mm' in plan else None
    zone = number(plan['coaxial_diameter_mm']) if 'coaxial_diameter_mm' in plan else None
    require(step is None or step > 0, '调刀高度分度值须为正')
    require(zone is None or zone >= 0, '同轴公差带直径不得为负')

    cases, limits, extra, issues = [], [], [], []
    # For fixed angle and errors, the offset is the norm of an affine function
    # of the radius. Remaining wall is concave in radius. Check the endpoints
    # with each radius supplying BOTH the wall and the support ordinate.
    for d in sorted(set(diam)):
        centers = [_centers((d, d), (a, a)) for a in reversed(angles)]
        stock = (d-bore[1])/2
        cap = stock-wall
        width = _window(centers, errors, x, cap)
        limits.append(width)
        case = dict(outer_diameter_mm=fmt(d), axis_height_mm=pair((centers[0][0], centers[1][1])),
                    wall_offset_budget_mm=fmt(cap), wall_window=_intersect([width]))
        if zone is not None:
            span = _window(centers, errors, x, zone/2)
            case['coaxial_window'] = _intersect([span])
            extra.append(span)
        if height is not None:
            a, b = _offset(centers, errors, x, height)
            case.update(worst_offset_mm=pair((a, b)), least_wall_mm=pair((stock-b, stock-a)))
        cases.append(case)

    result = dict(kind='vee_bore', scope='ideal_parallel_cylinders', approved=False, released=False,
                  units='mm', outer_diameter_mm=pair(diam), bore_diameter_mm=pair(bore),
                  included_deg=pair(angles), min_wall_mm=fmt(wall), lateral_mm=pair(shift),
                  height_error_mm=pair(errors), cases=cases, wall_window=_intersect(limits),
                  issues=issues)
    if zone is not None:
        result.update(coaxial_diameter_mm=fmt(zone), coaxial_window=_intersect(extra))
        limits.extend(extra)

    result['common_window'] = window = _intersect(limits)
    if step is not None:
        result['height_step_mm'] = fmt(step)
        if window['state'] != 'infeasible':
            window = _intersect(limits, step)
        result['grid_window'] = window
    if window['state'] != 'available':
        issues.append(dict(reason=window.get('reason', 'boundary_review')))
    if height is not None:
        result['height_mm'] = fmt(height)
        result['actual_height_mm'] = pair((height+errors[0], height+errors[1]))
        if step is not None and height % step:
            issues.append(dict(reason='off_grid'))
        if any(w is None or height < w[0][0] or height > w[1][1] for w in limits):
            issues.append(dict(reason='height_outside_window'))
        elif any(height < w[0][1] or height > w[1][0] for w in limits):
            issues.append(dict(reason='height_boundary_review'))
    result['status'] = 'hold' if issues else 'review_only'
    return result
