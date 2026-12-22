"""Two equal rollers on one support plane at symmetric dovetail flanks."""
from fractions import Fraction
from itertools import product
from math import ceil, floor

from process_chain import bounds, fields, interval_add, interval_sub, pair, require, sqrt_interval
from process_point import _cot_half


def _span(values):
    values = tuple(values)
    return min(values), max(values)


def _band(raw):
    lo, hi = bounds(raw)
    require(0 <= lo < hi, '可接触区须按非负起点和较大终点给出')
    return lo, hi


def _display(span):
    scale = 10**12
    return pair((Fraction(floor(span[0]*scale), scale), Fraction(ceil(span[1]*scale), scale)))


def _correction(tangent, diameter, height):
    """K = W + sign * [d + (d-y)t + y/t] with t=cot(included/2)."""
    # The support angle moves both the roller and the specified section.
    # Do not independently maximize these displacements. At fixed t the
    # expression is affine in d and y. At fixed d and y it is convex in t.
    limits = []
    lo, hi = tangent
    for d, y in product(diameter, height):
        limits.extend(d+(d-y)*t+y/t for t in tangent)
        if d > y and lo*lo <= y/(d-y) <= hi*hi:
            limits.append(d+2*sqrt_interval(y*(d-y))[0])
    return min(limits), max(limits)


def _combine(value, adjustment, sign):
    return interval_add(value, adjustment) if sign > 0 else interval_sub(value, adjustment)


def dovetail(data, finding):
    fields(data, ('method', 'units', 'setup', 'angle_deg', 'roller_diameter_mm',
                  'support_run_mm', 'flank_height_mm', 'width_height_mm',
                  'given', 'value_mm', 'target_mm'), ('opposite_plane_mm',))
    require(data['method'] == 'dovetail' and data['units'] == 'mm', '燕尾量棒复测使用毫米')
    mode = data['setup']
    require(mode in ('slot_floor', 'slot_bridge', 'rail_base'), '须明确燕尾槽底、槽口托板或外燕尾基面')
    given = data['given']
    require(given in ('width', 'reading'), '给定截面宽度或量棒读数')
    value = bounds(data['value_mm'], True)
    target = bounds(data['target_mm'], True)
    angles = bounds(data['angle_deg'], True)
    require(angles[1] < 90, '斜面与支承面的锐角须小于 90 度')
    diameter = bounds(data['roller_diameter_mm'], True)
    height = bounds(data['width_height_mm'])
    require(height[0] >= 0, '截面从量棒支承面向滚柱一侧量取')
    support = _band(data['support_run_mm'])
    flank = _band(data['flank_height_mm'])
    if mode == 'slot_bridge':
        angles = 180-angles[1], 180-angles[0]
    t = _cot_half(angles[1])[0], _cot_half(angles[0])[1]
    sign = 1 if mode == 'rail_base' else -1
    # x is the contact distance along the support from the virtual corner,
    # z is the normal distance from the support to the flank contact.
    x = tuple(d*u/2 for d, u in zip(diameter, t))
    z = tuple(3*d/4 if angle == 60 else d/4 if angle == 120 else d*u*u/(1+u*u)
              for d, u, angle in zip(diameter, t, reversed(angles)))
    issues = []
    if not support[0] < x[0] <= x[1] < support[1]:
        issues.append('support_contact')
    if not flank[0] < z[0] <= z[1] < flank[1]:
        issues.append('flank_contact')
    require(mode != 'slot_bridge' or 'opposite_plane_mm' in data, '托板量法须给出至槽底的净高')
    if 'opposite_plane_mm' in data:
        clearance = bounds(data['opposite_plane_mm'], True)[0]
        require(flank[1] <= clearance, '有效斜面高度不可超过对面的最小净高')
        if clearance <= diameter[1]:
            issues.append('opposite_plane')

    delta = _correction(t, diameter, height)
    inferred = _combine(value, delta, sign if given == 'width' else -sign)
    # The usable flank and its virtual intersection with the support must
    # have positive widths, including both edges of the stated flank.
    ends = (0, flank[1])
    if given == 'width':
        widths = _combine(value, _span((z-y)*(u-1/u) for z, y, u in product(ends, height, t)), sign)
        reading = inferred
    else:
        widths = _combine(value, _correction(t, diameter, ends), -sign)
        reading = value
    if widths[0] <= 0 or (given == 'reading' and inferred[0] <= 0):
        issues.append('invalid_width')
    if reading[0] <= 0:
        issues.append('rollers_touch')
    result = dict(method='dovetail', setup=mode, units='mm', given=given,
                  calculated='reading' if given == 'width' else 'width',
                  support_contact_mm=_display(x), flank_contact_height_mm=_display(z),
                  contact_verified=False, target=pair(target), issues=issues,
                  status='hold', applied=False, approved=False, released=False)
    if issues:
        return dict(result, finding='unverified_geometry')
    decision = finding(inferred, target)
    if decision == 'within_target':
        result['status'] = 'review_only'
    return dict(result, closed=_display(inferred), finding=decision)
