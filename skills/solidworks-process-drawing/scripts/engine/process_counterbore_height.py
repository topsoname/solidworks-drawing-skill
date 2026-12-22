"""Relate an entry depth to a counterbore shoulder measured from the other end."""
from collections import defaultdict
from fractions import Fraction

from process_chain import (bounds, fields, fmt, identifier, interval_add, interval_sub,
                           number, pair, require, spread)


def shoulder(step, hole, planes, thickness):
    """Cutting error is actual depth minus commanded depth. No error is inferred."""
    back = identifier(step['from'])
    entry = hole['entry']
    require(hole['end'] == 'through', '背面控肩高仅用于通底孔上的单层沉孔')
    require(thickness and back in planes and entry in planes and back != entry
            and planes[entry][1] == planes[back][1] and planes[entry][0] != planes[back][0],
            '沉孔入口与背面须有已知的当前厚度和相反外法向')
    target = bounds(step['back_height'], True)
    require(('depth' in step) != ('compensation' in step),
            '从入口独立控深与逐件量厚补偿须选一种')
    # C=T-H. To guarantee C across the batch, the *same* H must work
    # for both extremes of T, rather than taking the union of two ranges.
    low, high = thickness[1]-target[1], thickness[0]-target[0]
    require(high > 0, '最薄来料无法兼顾最小肩高和正切深')
    fixed = pair((max(0, low), high)) if low <= high else None
    details = dict(back=back, thickness=pair(thickness), required=pair(target),
                   fixed_depth_window=fixed, zero_depth_excluded=True)
    if 'depth' in step:
        depth = bounds(step['depth'], True)
        require(fixed is not None, '厚度波动大于肩高公差，无法用统一入口深度保证肩高')
        height = interval_sub(thickness, depth)
        require(low <= depth[0] and depth[1] <= high,
                f'入口独立控深超限，需满足 {fixed} mm 且切深为正')
        details.update(mode='fixed_depth')
    else:
        spec = step['compensation']
        fields(spec, ('setting', 'reading_error', 'depth_error'))
        setting = number(spec['setting'])
        reading = bounds(spec['reading_error'])
        cutting = bounds(spec['depth_error'])
        require(setting > 0, '逐件补偿的肩高设定须为正')
        error = interval_add(reading, cutting)
        # H = (T + reading_error) - setting + depth_error. The very
        # same T cancels when evaluating C, including at tolerance edges.
        height = interval_sub((setting, setting), error)
        depth = interval_sub(thickness, height)
        require(thickness[0]+reading[0] > setting and depth[0] > 0,
                '指令或实际沉孔深度不能保证为正')
        require(target[0] <= height[0] and height[1] <= target[1],
                f'量厚与切深偏差合成后肩高 {pair(height)} mm 超限')
        details.update(mode='compensated', setting=fmt(setting), reading_error=pair(reading),
                       depth_error=pair(cutting))
    return dict(depth=pair(depth), back_height=pair(height), height_control=details)


def remaining(name, body, span):
    proof = body['height_control']
    require(span and pair(span) == proof['thickness'],
            f'{name} 的背面或入口已改变，须重新核对台肩高度')
    return dict(wall=pair(span), min_clearance=body['back_height'][0],
                back_height=body['back_height'], height_control=proof)


def verify_height(name, layer, profile, back, entrance):
    """Check the actual station at both ends. Do not accept independent marginals."""
    a, b, station = map(number, (entrance, back, profile['station']))
    height = abs(station-b)
    depth = abs(station-a)
    require(min(a, b) < station < max(a, b) and round(depth, 6) == number(profile['depth']),
            f'{name} 的台肩位置与入口深度不符')
    d0, d1 = bounds(layer['depth'], True)
    require(d0 <= depth <= d1, f'{name} 轴向实测沉孔深度超限')
    lo, hi = bounds(layer['back_height'], True)
    require(lo <= height <= hi, f'{name} 实测背面至台肩高度 {fmt(height)} mm 超限')
    return dict(back=layer['height_control']['back'], back_coordinate=back,
                back_height=fmt(height), actual_thickness=fmt(abs(a-b)))


def reduce_chain(coefficients, sources, before, after, records):
    """Keep one physical thickness and one independent control per shoulder."""
    rest = dict(coefficients)
    groups = {}
    for link, (phase, name, measure) in sources.items():
        if measure not in ('counterbore_depth', 'counterbore_back_height'):
            continue
        obj = (before if phase == 'incoming' else after)[name]
        body = obj['counterbore']
        proof = body.get('height_control')
        if not proof:
            continue
        sides = tuple(sorted((obj['entry'], proof['back'])))
        groups.setdefault(sides, []).append((link, name, measure, body))

    low = high = Fraction(0)
    for sides, readings in groups.items():
        wall = bounds(readings[0][3]['height_control']['thickness'])
        factors = defaultdict(Fraction)
        thickness = Fraction(0)
        inputs = {}
        used = []
        for link, name, measure, body in readings:
            proof = body['height_control']
            require(bounds(proof['thickness']) == wall, '同一沉孔两端间距已改变')
            k = rest.pop(link)
            used.append(link)
            primary = 'depth' if proof['mode'] == 'fixed_depth' else 'back_height'
            inputs[name] = bounds(body[primary])
            if measure == 'counterbore_'+primary:
                factors[name] += k
            else:
                # The dependent reading is exactly wall minus primary.
                thickness += k
                factors[name] -= k
        for link, (phase, name, measure) in sources.items():
            if measure != 'size' or name not in sides:
                continue
            face = (before if phase == 'incoming' else after)[name]
            if face['from'] in sides and bounds(face['size']) == wall:
                thickness += rest.pop(link)
                used.append(link)
        a, b = spread(factors, inputs)
        t0, t1 = sorted(x*thickness for x in wall)
        low, high = low+a+t0, high+b+t1
        records.append(dict(planes=list(sides), links=used, wall_factor=fmt(thickness),
                            control_factors={k: fmt(v) for k, v in factors.items()},
                            contribution=pair((a+t0, b+t1))))
    return rest, (low, high)
