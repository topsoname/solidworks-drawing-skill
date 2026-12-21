"""Internal taper metrology. Positive depth points into the work from the specified end."""
from fractions import Fraction

from process_ball_gauge import _ball
from process_chain import bounds, fields, identifier, pair, require, sqrt_interval
from process_taper import angles, enclose


def _add(a, b):
    return a[0]+b[0], a[1]+b[1]


def _sub(a, b):
    return a[0]-b[1], a[1]-b[0]


def _mul(a, b):
    values = [x*y for x in a for y in b]
    return min(values), max(values)


def _scale(interval, factor):
    return interval[0]*factor, interval[1]*factor


def _common(a, b):
    low, high = max(a[0], b[0]), min(a[1], b[1])
    require(low <= high, '两次读数反算同一端径不相容')
    return low, high


def _collect(length, stations, slope, evidence):
    # Everything here is expressed FROM THE LARGE END, even for a probe
    # referenced to the small end. Contacts are displaced from sphere centres.
    (large, small, contact), (other_large, other_small, other_contact) = stations
    require(all(0 < a <= b < length[0] for a, b in (contact, other_contact)),
            '球面切点可能落在端口或超出实际锥壁')
    large, small = _common(large, other_large), _common(small, other_small)
    require(small[0] > 0, '锥孔可能提前收尖')
    evidence.update(contact_depths_from_large=[enclose(contact), enclose(other_contact)],
                    large_diameter=enclose(large), small_diameter=enclose(small))
    return large, small, slope, evidence


def seated(large_ball, small_ball, length, correction):
    """Independent seats, both pole readings from the same large-end plane."""
    d, x, z = _ball(large_ball, correction)
    e, y, w = _ball(small_ball, correction)
    gap = _sub(y, x)
    dr = _scale(_sub(d, e), Fraction(1, 2))
    require(dr[0] > 0 and gap[0] > 2*dr[1], '球径或球顶次序无效，不能保证半角介于 0 和 90 度')
    # The shared zero drops out. sin(alpha) = dr / (gap - dr).
    sine = dr[0]/(gap[1]-dr[0]), dr[1]/(gap[0]-dr[1])
    secant = (1/sqrt_interval(1-sine[0]**2)[1], 1/sqrt_interval(1-sine[1]**2)[0])
    slope = _mul(sine, secant)

    def station(diameter, center):
        r = _scale(diameter, Fraction(1, 2))

        def at(offset):
            return _scale(_mul(_add(r, _mul(offset, sine)), secant), 2)

        return at(center), at(_sub(center, length)), _add(center, _mul(r, sine))

    stations = [station(d, z), station(e, w)]
    evidence = dict(ball_diameters=[pair(d), pair(e)], center_depths=[pair(z), pair(w)],
                    center_difference=pair(_sub(gap, dr)), sin_half=enclose(sine))
    return _collect(length, stations, slope, evidence)


def traces(probe_diameter, near, far, length, correction, from_large):
    """Uncompensated diametral paths of a spherical probe in two normal sections."""
    probe = bounds(probe_diameter, True)

    def read(item):
        fields(item, ('depth', 'path_diameter'))
        return bounds(item['depth']), bounds(item['path_diameter'], True)

    x, a = read(near)
    y, b = read(far)
    delta = _sub(y, x)
    spread = _sub(a, b) if from_large else _sub(b, a)
    require(delta[0] > 0 and spread[0] > 0, '测球中心轨迹的次序或孔径变化方向与起算端不符')
    slope = spread[0]/(2*delta[1]), spread[1]/(2*delta[0])
    secant = sqrt_interval(1+slope[0]**2)[0], sqrt_interval(1+slope[1]**2)[1]
    # Compensate along the surface normal. At a fixed axial station the
    # diameter correction is probe_diameter * sec(alpha), not probe_diameter.
    offset = _mul(probe, secant)
    sine = slope[0]/sqrt_interval(1+slope[0]**2)[1], slope[1]/sqrt_interval(1+slope[1]**2)[0]
    shift = _scale(_mul(probe, sine), Fraction(1, 2))
    depths = [_add(h, correction) for h in (x, y)]
    require(0 <= depths[0][0] and depths[1][1] <= length[0], '测球中心截面超出两端')
    stations = []
    for depth, path in zip(depths, (a, b)):
        to_large, to_small = depth, _sub(length, depth)
        if not from_large:
            to_large, to_small = to_small, to_large
        nominal = _add(path, offset)
        stations.append((_add(nominal, _scale(_mul(to_large, slope), 2)),
                         _sub(nominal, _scale(_mul(to_small, slope), 2)), _add(to_large, shift)))
    evidence = dict(probe_diameter=pair(probe), path_diameters=[pair(a), pair(b)],
                    center_depths=[pair(d) for d in depths], diameter_compensation=enclose(offset))
    return _collect(length, stations, slope, evidence)


def check(spec, state, controls, planes, inspect_from):
    common = ('feature', 'from', 'method')
    fields(spec, common, ('zero_correction', 'large', 'small', 'probe_diameter', 'near', 'far'))
    name, origin = identifier(spec['feature']), identifier(spec['from'])
    obj = state.get(name, {})
    require(controls.get(name) == ['taper_bore'] and obj.get('kind') == 'taper', '须指定本序锥孔')
    require(origin in inspect_from and origin in (obj['entry'], obj['exit']), '锥孔读数需指定检验端')
    from_large = origin == obj['entry']
    length = bounds(obj['length'], True)
    zero = bounds(spec.get('zero_correction', [0, 0]))
    if spec['method'] == 'successive_balls':
        fields(spec, (*common, 'large', 'small'), ('zero_correction',))
        require(from_large, '先后落座的量球必须从大端测量')
        result = seated(spec['large'], spec['small'], length, zero)
    else:
        require(spec['method'] == 'probe_centers', '需指定先后量球或未补偿的测球中心轨迹')
        fields(spec, (*common, 'probe_diameter', 'near', 'far'), ('zero_correction',))
        result = traces(spec['probe_diameter'], spec['near'], spec['far'], length, zero, from_large)
    large, small, slope, observed = result
    for k, values in [('large_diameter', large), ('small_diameter', small)]:
        lo, hi = bounds(obj[k])
        require(lo <= values[0] and values[1] <= hi, f'{name} 锥孔反算 {k} 超出本序范围')
    return dict(feature=name, datum=origin, end=planes[origin], method=spec['method'],
                zero_correction=pair(zero), inferred=observed, angles=angles(slope, obj['angle']),
                contact_verified=False, access_verified=False, released=False)
