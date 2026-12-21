"""Round anti-rotation pin on an independently centred part. Ideal planar geometry."""
from fractions import Fraction

from process_chain import bounds, fields, fmt, identifier, number, pair, require
from process_location import _sin


def _sine_squared(work, pin, clearance):
    """Maximum sin² of the one-sided angle. All candidates use rational arithmetic."""
    c2 = clearance**2
    best = Fraction(0)
    # At contact cos(a) = (w²+p²-c²)/(2wp). Scaling w and p down
    # together only enlarges the angle, so a maximum lies on an edge.
    # For fixed w the minimum cosine is at p² = w²-c², or an endpoint.
    for fixed, free in ((work, pin), (pin, work)):
        for x in fixed:
            if free[0]**2 <= x*x-c2 <= free[1]**2:
                best = max(best, c2/(x*x))
            for y in free:
                if abs(x-y) <= clearance:
                    best = max(best, 1-((x*x+y*y-c2)/(2*x*y))**2)
    return best


def _angle_bounds(squared):
    """Enclose acute rotation in arcmin. Keep a guard for the 55-digit sine."""
    if 4*squared in (0, 1, 2, 3):
        deg = {0: 0, 1: 30, 2: 45, 3: 60}[4*squared]
        return deg*60, deg*60
    scale = 10**9
    lo, hi = 0, 5400*scale
    while hi-lo > 1:
        mid = (hi+lo)//2
        delta = _sin(Fraction(mid, scale*60))**2 - squared
        if abs(delta) < Fraction(1, 10**46):
            lo, hi = mid-1, mid+1
            break
        if delta < 0:
            lo = mid
        else:
            hi = mid
    return Fraction(lo, scale), Fraction(hi, scale)


def locate(spec, hole, shaft, *, blocked=False):
    fields(spec, ('mode', 'work_radius_mm', 'pin_radius_mm', 'datum_error_arcmin'),
           ('allowed_error_arcmin', 'max_span_arcmin'))
    mode = identifier(spec['mode'])
    require(mode in ('fixed_round', 'radial_slide'), '仅支持独立精确定心后的固定圆销或理想径向滑动圆销')
    work, pin = (bounds(spec[k], True) for k in ('work_radius_mm', 'pin_radius_mm'))
    datum = bounds(spec['datum_error_arcmin'])
    allowed = bounds(spec['allowed_error_arcmin']) if 'allowed_error_arcmin' in spec else None
    span = number(spec['max_span_arcmin']) if 'max_span_arcmin' in spec else None
    require(span is None or span >= 0, '角度全变动量限额不能为负')
    if blocked:
        return dict(status='blocked', reason='孔销配合依据待核')
    # For fixed pins every pair of pitch radii must fit. A slide can reach
    # whichever point on its radial travel is closest to this particular hole.
    a, b = work
    u, v = pin
    mismatch = max(b-u, v-a) if mode == 'fixed_round' else max(0, u-a, b-v)
    low, high = (hole[0]-shaft[1])/2, (hole[1]-shaft[0])/2
    result = dict(mode=mode, work_radius_mm=pair(work), pin_radius_mm=pair(pin),
                  datum_error_arcmin=pair(datum), radial_clearance_mm=pair((low, high)),
                  worst_radial_mismatch_mm=fmt(mismatch), seating_margin_mm=fmt(low-mismatch),
                  seating_guaranteed=low >= mismatch,
                  scope='ideal_round_pin_independent_exact_centering')
    if allowed is not None:
        result['allowed_error_arcmin'] = pair(allowed)
    if span is not None:
        result['max_span_arcmin'] = fmt(span)
    if low < mismatch:
        reason = '孔销配合可能过盈' if low < 0 else '最小单边间隙不足以容纳最大径向错位'
        return dict(result, feasible=False, reason=f'{reason}，不能保证全范围装入')
    require(high < min(a, u), '间隙过大，超出角向定位模型范围')
    lower, upper = _angle_bounds(_sine_squared(work, pin, high))
    errors = datum[0]-upper, datum[1]+upper
    width = errors[1]-errors[0]
    result.update(one_side_bounds_arcmin=pair((lower, upper)), play_span_arcmin=fmt(2*upper),
                  error_envelope_arcmin=pair(errors), total_span_arcmin=fmt(width))
    problems = []
    if allowed is not None:
        margins = errors[0]-allowed[0], allowed[1]-errors[1]
        result['margins_arcmin'] = pair(margins)
        if min(margins) < 0:
            problems.append('角向误差包络未能落入指定区间')
    if span is not None:
        result['span_margin_arcmin'] = fmt(span-width)
        if width > span:
            problems.append('角向全变动量上界超过指定限额')
    if problems:
        return dict(result, feasible=False, reason='，'.join(problems))
    return dict(result, feasible=True)
