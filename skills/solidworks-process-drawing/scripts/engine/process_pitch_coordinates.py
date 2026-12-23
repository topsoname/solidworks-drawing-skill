"""Verify the printed Cartesian displacement of a pair of hole centres (mm)."""
from process_chain import bounds, fields, fmt, identifier, number, pair, require, sqrt_interval
from process_point import _cot_half


def _left(angle):
    """Enclose a positive multiple of the normal to the left of this directed ray."""
    theta = angle % 360
    sign = 1 if theta < 180 else -1
    a = theta % 180
    if a == 0:
        return 0, (sign, sign)
    if a == 90:
        return -sign, (0, 0)
    lo, hi = _cot_half(2*min(a, 180-a))
    return -sign, ((lo, hi) if (a < 90) == (sign > 0) else (-hi, -lo))


def _sector(angles):
    lo, hi = angles
    require(hi-lo <= 180, '须按逆时针连续展开，方向区间不能超过半圈')
    # Interior to the left of the first ray and to the right of the last one.
    sides = [_left(lo), _left(hi+180)]
    if lo == hi:
        sides.append(_left(lo-90))  # exclude the antipodal ray at zero width
    return sides


def _inside(x, y, sides):
    for a, factors in sides:
        if min(a*x[0], a*x[1])+min(k*b for k in factors for b in y) < 0:
            return False
    return True


def _extremes(interval):
    a, b = interval
    near = min(max(0, a), b)
    far = a if abs(a) >= abs(b) else b
    return near, far


def _check(x, y, squared, sides):
    a, b = _extremes(x)
    c, d = _extremes(y)
    distance = a*a+c*c, b*b+d*d
    issues = []
    if distance[0] < squared[0]:
        issues.append('pitch_low')
    if distance[1] > squared[1]:
        issues.append('pitch_high')
    if sides and (not distance[0] or not _inside(x, y, sides)):
        issues.append('direction')
    return issues, distance, (a, c), (b, d)


def _distance(squared):
    return pair((sqrt_interval(squared[0])[0], sqrt_interval(squared[1])[1]))


def _symmetric(cx, cy, target, sides, step):
    require(step > 0, '对称半宽步距须为正')
    squared = tuple(r*r for r in target)

    def trial(count):
        w = step*count
        return _check((cx-w, cx+w), (cy-w, cy+w), squared, sides)

    issues = trial(0)[0]
    if issues:
        return dict(step=fmt(step), feasible=False, nominal_issues=issues)
    # Nested boxes only grow. Any half-width above the outer radius must fail.
    low, high = 0, target[1]//step+1
    while low+1 < high:
        mid = (low+high)//2
        if trial(mid)[0]:
            high = mid
        else:
            low = mid
    return dict(step=fmt(step), feasible=True, half_width=fmt(low*step), zero_only=low == 0,
                pitch=_distance(trial(low)[1]), next_width=fmt(high*step),
                next_issues=trial(high)[0])


def pitch_coordinates(data):
    fields(data, ('method', 'basis', 'units', 'nominal', 'x_deviations', 'y_deviations', 'target'),
           ('direction_deg', 'equal_step'))
    require(data['method'] == 'pitch_coordinates' and data['units'] == 'mm', '仅支持毫米')
    raw = data['nominal']
    require(isinstance(raw, (list, tuple)) and len(raw) == 2, '给出图面上的有向坐标差 [X,Y]')
    cx, cy = map(number, raw)
    x = tuple(cx+v for v in bounds(data['x_deviations']))
    y = tuple(cy+v for v in bounds(data['y_deviations']))
    target = bounds(data['target'], True)
    angles = bounds(data['direction_deg']) if 'direction_deg' in data else None
    sides = _sector(angles) if angles is not None else []
    issues, distance, near, far = _check(x, y, tuple(r*r for r in target), sides)
    labels = dict(pitch_low='最小孔距不足', pitch_high='最大孔距超限',
                  direction='不能保证孔心连线的有向角')
    report = dict(method='pitch_coordinates', basis=identifier(data['basis']), units='mm',
                  scope='independent_relative_coordinates', nominal=pair((cx, cy)),
                  x_limits=pair(x), y_limits=pair(y), target=pair(target),
                  nearest=pair(near), farthest=pair(far), squared_pitch=pair(distance),
                  pitch=_distance(distance), direction_checked=bool(sides),
                  issues=issues, reason='，'.join(labels[k] for k in issues),
                  status='hold' if issues else 'review_only',
                  approved=False, applied=False, released=False)
    if sides:
        report['direction_deg'] = pair(angles)
    if 'equal_step' in data:
        report['equal_symmetric'] = _symmetric(cx, cy, target, sides, number(data['equal_step']))
    return report
