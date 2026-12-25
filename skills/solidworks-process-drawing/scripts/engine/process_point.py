"""Conical drill geometry. Full-diameter depth always excludes the point."""
from fractions import Fraction
from functools import lru_cache
from math import ceil, floor

from process_chain import PI_INTERVAL, bounds, fmt, number, pair, require

# Enclose pi and each alternating series with rational bounds. This keeps a
# small positive residual from appearing due to rounding a point height down.
_PI_LO, _PI_HI = PI_INTERVAL
_SCALE = 10**9


def _tangent(x):
    """Lower and upper bounds for tan(x), with 0 < x <= pi/4."""
    s, c = term_s, term_c = x, Fraction(1)
    for n in range(2, 27, 2):
        term_s *= -x*x / (n*(n+1))
        term_c *= -x*x / (n*(n-1))
        s += term_s
        c += term_c
    # The last added terms are both negative. The preceding sums are upper bounds.
    return s/(c-term_c), (s-term_s)/c


@lru_cache(maxsize=256)
def _cot_half(included):
    require(0 < included < 180, '钻尖顶角必须在 0 和 180 度之间')
    if included == 90:
        return Fraction(1), Fraction(1)
    ratio = min(included, 180-included)/360
    low = _tangent(ratio*_PI_LO)[0]
    high = _tangent(ratio*_PI_HI)[1]
    return (1/high, 1/low) if included < 90 else (low, high)


def point_height_lower(radius, included):
    """Lower bound on the axial setback from the apex at a given radius."""
    require(radius >= 0, '钻尖径向距离不能为负')
    return Fraction(floor(radius*_cot_half(included)[0]*_SCALE), _SCALE)


def point_height_upper(radius, included):
    """Outward bound at a remaining radial distance from the cone rim, in mm."""
    require(radius >= 0, '钻尖有效半径不能为负')
    return Fraction(ceil(radius*_cot_half(included)[1]*_SCALE), _SCALE)


def point_heights(diameter, included):
    d0, d1 = bounds(diameter, True)
    a0, a1 = bounds(included, True)
    h0 = point_height_lower(d0/2, a1)
    h1 = point_height_upper(d1/2, a0)
    return h0, h1


def point_limits(body):
    """Enclose the tip for independent diameter, included angle and full-depth limits."""
    h0, h1 = point_heights(body['diameter'], body['point_angle'])
    z0, z1 = bounds(body['depth'], True)
    return dict(point_height=pair((h0, h1)), apex_depth=pair((z0+h0, z1+h1)))


def clearance(name, layer, body, span):
    details = {}
    total = bounds(body['depth'], True)
    if 'point_angle' in body:
        details = point_limits(body)
        total = bounds(details['apex_depth'], True)
    if span is None:
        require('min_web' not in body, f'{name} 未知壁厚，无法核对指定的最小剩余壁厚')
        return dict(status='wall_unknown', **details)
    delta = span[0] - total[1]
    tip = '含钻尖' if details else ''
    require(delta > 0, f'{name} 的 {layer} {tip}深度可能贯穿最小壁厚 {fmt(span[0])} mm')
    if 'min_web' in body:
        require(delta >= number(body['min_web']), f'{name} 未保证指定的最小剩余壁厚')
    return dict(wall=pair(span), min_clearance=fmt(delta), **details)
