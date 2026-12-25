"""Ideal sine-bar geometry with equal rollers and independent length intervals."""
from fractions import Fraction

from process_chain import bounds, fields, fmt, number, pair, require, sqrt_interval
from process_point import _cot_half
from process_taper import enclose, slopes


def _sin_sq(angle):
    """Enclose sin² directly in the monotone quadrant, exact at rational special values."""
    exact = {0: Fraction(0), 30: Fraction(1, 4), 45: Fraction(1, 2), 60: Fraction(3, 4)}
    if angle in exact:
        return exact[angle], exact[angle]
    lo, hi = _cot_half(2 * angle)
    return 1 / (1 + hi*hi), 1 / (1 + lo*lo)


def _ratio(value):
    require(isinstance(value, (list, tuple)) and len(value) == 2, '比值须给出分子与分母')
    a, b = map(number, value)
    require(a > 0 and b > 0, '比值的两项须为正')
    return a / b


def _setting(data, result):
    base = ('method', 'reference', 'roller_spacing_mm')
    check = ('stack_difference_mm', 'max_error_mm')
    ref = data['reference']
    if ref == 'setting_angle':
        fields(data, (*base, 'angle_deg'), check)
        a, b = bounds(data['angle_deg'])
        require(0 <= a <= b < 90, '正弦规与平台夹角应在 0° 至 90° 之间，不含 90°')
        result['angle_deg'] = pair((a, b))
        return _sin_sq(a)[0], _sin_sq(b)[1]

    if ref == 'plane_slope':
        fields(data, (*base, 'slope_ratio'), check)
        a = b = _ratio(data['slope_ratio'])
        result['slope'] = fmt(a)
    else:
        require(ref in ('cone_axis', 'cone_generator'), '须明确正弦规相对斜面、轴线或母线的摆放方式')
        if 'taper_ratio' in data:
            fields(data, (*base, 'taper_ratio'), check)
            a = b = _ratio(data['taper_ratio']) / 2
        else:
            dims = ('large_diameter_mm', 'small_diameter_mm', 'axial_length_mm')
            fields(data, (*base, *dims), check)
            a, b = slopes(*(bounds(data[k], True) for k in dims))
        result['diameter_taper'] = pair((2*a, 2*b))
        if ref == 'cone_generator':
            # Resting on one generator, indicating the other. Use the INCLUDED angle.
            require(b < 1, '按相对母线测量时全锥角须小于 90°')
            return (2*a / (1 + a*a))**2, (2*b / (1 + b*b))**2
    return a*a / (1 + a*a), b*b / (1 + b*b)


def sine_bar(data):
    """Return a height difference. Never infer a fixture from the drawing's taper."""
    require('reference' in data, '请明确正弦规的测量布置')
    result = dict(method='sine_bar', reference=data['reference'], units='mm', status='review_only',
                  released=False, contact_verified=False, equal_rollers_assumed=True)
    low, high = _setting(data, result)
    left, right = bounds(data['roller_spacing_mm'], True)
    result['roller_spacing_mm'] = pair((left, right))
    squared = left*left*low, right*right*high
    lo, hi = sqrt_interval(squared[0])[0], sqrt_interval(squared[1])[1]
    result['height_difference_mm'] = enclose((lo, hi))
    if 'stack_difference_mm' not in data:
        require('max_error_mm' not in data, '核实高度差误差需提供实际垫块高度差')
        return result
    a, b = bounds(data['stack_difference_mm'])
    require(0 <= a and b < left, '两端垫块高差不可为负，且必须小于滚柱中心距')
    result['stack_difference_mm'] = pair((a, b))
    result['stack_error_mm'] = enclose((a - hi, b - lo))
    if 'max_error_mm' in data:
        limit = number(data['max_error_mm'])
        require(limit >= 0, '允许的绝对高差误差不可为负')
        # Compare squares before formatting so a rounded height cannot mask a miss.
        within = max(0, b - limit)**2 <= squared[0] and squared[1] <= (a + limit)**2
        result.update(max_error_mm=fmt(limit), within_height_budget=within)
        if not within:
            result['status'] = 'hold'
    return result
