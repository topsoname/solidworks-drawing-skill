"""Centered shaft keyseat set from the apex of a symmetric V block (mm)."""
from fractions import Fraction
from math import ceil, floor

from process_chain import bounds, fields, fmt, inverse, number, pair, require
from process_location import _vee


def _angles(value):
    return bounds(value, True) if isinstance(value, (tuple, list)) else (number(value),)*2


def _axis(diameter, angle):
    k, exact = _vee(Fraction(0), angle)
    y = k*diameter/2
    return y, 0 if exact else abs(y)*Fraction(1, 10**40)


def _centers(diam, angles):
    """Outward bounds for D / (2 sin(alpha / 2))."""
    edges = []
    for d, angle, down in ((diam[0], angles[1], True), (diam[1], angles[0], False)):
        center, pad = _axis(d, angle)
        if pad:
            # Leave guard digits around the 55-place sine, then enclose the
            # ordinate in decimals. Do not round an admissible setting outward.
            scale = 10**15
            center = Fraction(floor((center-pad)*scale) if down
                              else ceil((center+pad)*scale), scale)
        edges.append(center)
    return tuple(edges)


def _height(metric, other, target, height):
    # depth = upper - H, across_shaft = H - lower
    sign = -1 if metric == 'depth' else 1
    allowed, _ = inverse(Fraction(sign), other, target)
    require(allowed, '外径与夹角的组合已用尽槽尺寸公差，不能保证 V 形块对刀高度')
    require(allowed[0] <= height[0] and height[1] <= allowed[1],
            f'槽尺寸超限，V 形块顶点至槽底的对刀高度须落入 {pair(allowed)} mm')
    return pair(allowed)


def setting(spec, direction, diam, metric, target):
    fields(spec, ('opening', 'included_deg', 'height'))
    require(spec['opening'] == direction, '槽向必须与 V 形块开口的对称线同向')
    angles = _angles(spec['included_deg'])
    height = bounds(spec['height'], True)
    h0, h1 = height
    a, b = (d/2 for d in diam)
    lo, hi = _centers(diam, angles)
    # The cylinder supporting the V also supplies both tangent references.
    # Their ordinates both increase with D, even for the lower tangent.
    upper, lower = (lo+a, hi+b), (lo-a, hi-b)
    other = upper if metric == 'depth' else (-lower[1], -lower[0])
    permit = _height(metric, other, target, height)
    setup = dict(opening=direction, included_deg=pair(angles), height=pair(height),
                 axis_height=pair((lo, hi)), target_measure=metric, target=pair(target),
                 permitted_height=permit, scope='ideal_centered_vee')
    depth = upper[0]-h1, upper[1]-h0
    span = h0-lower[1], h1-lower[0]
    return setup, depth, span, (h0-hi, h1-lo)


def after_cut(name, slot, metric, target, diameter, offset):
    """The original V fixes the floor. Later turning cannot reset its height."""
    spec = slot['vee_setting']
    lo, hi = bounds(spec['axis_height'])
    a, b = (d/2 for d in bounds(diameter, True))
    other = (a+lo, b+hi) if metric == 'depth' else (a-hi, b-lo)
    permit = _height(metric, (other[0]-offset, other[1]+offset), target, bounds(spec['height']))
    return dict(feature=name, target_measure=metric, target=pair(target), result=slot[metric],
                permitted_height=permit, specified_height=spec['height'],
                max_radial_shift=fmt(offset), at_diameter=slot['at_diameter'])


def verify_floor(name, spec, diameter, actual):
    """Readback on the original OD must satisfy the setting for this diameter."""
    d = number(diameter)
    lower, upper = bounds(spec['included_deg'])
    lo, p = _axis(d, upper)
    hi, q = _axis(d, lower)
    a, b = bounds(spec['height'])
    # A setting is possible only if the two ranges intersect. Do not
    # accept a match solely because of decimal enclosure in the report.
    require(a-hi+q <= number(actual) <= b-lo-p,
            f'{name} 实测外径与槽底位置不能同时满足 V 形块对刀高度')


def check_support(op, shaft, state, planes, spec):
    """Only the back of the cylinder is available for V contact during milling."""
    require(shaft in op['locate'] and shaft not in op['clamp'],
            'V 形块须在本序定位外圆上，外圆夹紧处与铣槽的干涉需另核')
    body = state[shaft]
    axis = body['axis']
    for key in op['locate']:
        if key != shaft:
            require(key in planes and planes[key][1] == axis,
                    '另有径向定位，不能单按 V 形块对刀')
    if 'restraint' in op:
        opening = spec['opening']
        radial = [k for k in 'XYZ' if k != axis]
        along = radial.index(opening[1])
        back = -1 if opening[0] == '+' else 1
        sides = set()
        # Nominal contact coordinates can contain irrational trigonometric
        # components. This guard is only for direction and shape consistency.
        relative = Fraction(1, 10**12)
        reference = None
        for contact in op['restraint']['contacts']:
            if contact['on'] != shaft:
                continue
            at = [number(contact['at']['XYZ'.index(k)])-number(center)
                  for k, center in zip(radial, body['xy'])]
            normal = [number(contact['normal']['XYZ'.index(k)]) for k in radial]
            require(back*at[along] > 0 and at[1-along] and
                    not number(contact['normal']['XYZ'.index(axis)]),
                    'V 形块外圆接触须在槽口背侧，法向须垂直轴线')
            r0, r1 = bounds(body['diameter'])
            r2 = at[0]**2+at[1]**2
            cross = at[0]*normal[1] - at[1]*normal[0]
            require(cross**2 <= relative**2 * r2 * sum(x*x for x in normal),
                    'V 形块接触法向须通过外圆轴心')
            require(r0**2 <= (4+relative)*r2 and (4-relative)*r2 <= r1**2,
                    'V 形块接触点超出外圆实体范围')
            expected = (r2, at[along]**2)
            if reference:
                require(all(abs(x-y) <= relative*r2 for x, y in zip(reference, expected)),
                        '两侧须为同一外圆的对称接触')
            reference = expected
            # Contact radius along the opening is R sin(alpha/2).
            y0, y1 = _centers((2*abs(at[along]),)*2, bounds(spec['included_deg']))
            require(y0**2 <= r2*(1+relative) and r2*(1-relative) <= y1**2,
                    'V 形块接触方位与夹角不符')
            sides.add(at[1-along] > 0)
        require(len(sides) == 2, 'V 形块需有两侧接触')


def check_angles(slot, errors):
    for error in errors.values():
        if error['on'] == slot['shaft']:
            require(error['locator'] == 'vee' and
                    _angles(error['included_deg']) == bounds(slot['vee_setting']['included_deg']),
                    '同一外圆的对刀与定位误差所用 V 形块夹角不一致')
