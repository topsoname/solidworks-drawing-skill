"""One-direction setup variation on ideal V blocks and plain round pins, in mm."""
from decimal import Decimal, localcontext
from fractions import Fraction

from process_chain import bounds, fields, fmt, identifier, number, pair, require


def _sin(deg):
    """Keep the small angle itself for nearly orthogonal projections."""
    with localcontext() as ctx:
        ctx.prec = 55
        pi = Decimal('3.141592653589793238462643383279502884197169399375105821')
        x = pi*deg.numerator/(180*deg.denominator)
        term = value = x
        for n in range(2, 62, 2):  # |x| <= pi/2
            term *= -x*x/(n*(n+1))
            value += term
        return Fraction(value)


def _projection(angle):
    require(0 <= angle <= 180, '量取方向与位移方向的夹角须在 0 至 180 度之间')
    exact = {0: 1, 60: Fraction(1, 2), 90: 0, 120: Fraction(-1, 2), 180: -1}
    if angle in exact:
        return Fraction(exact[angle]), True
    return _sin(90-angle), False


def _vee(angle, included):
    require(0 < included < 180, 'V 形块夹角无效')
    # Projection normal to either support face. The lower tangent is stationary.
    if abs(angle - 90) == included/2:
        return Fraction(1 if angle < 90 else -1), True
    c, exact = _projection(angle)
    if c == 0:
        return c, True
    if included == 60:
        return 2*c, exact
    return c/_sin(included/2), False


def _cylinder(state, key):
    body = state.get(key, {})
    require(body.get('kind') in ('shaft', 'hole'), f'{key} 需为前序完整圆柱')
    if body['kind'] == 'hole':
        require(body['end'] == 'through' and not {'thread', 'counterbore'}.intersection(body)
                and not any(item.get('bore') == key for item in state.values()),
                f'{key} 不是已核实的单层定位通孔')
    return body, bounds(body['diameter'], True)


def _axis(body, planes):
    direction = planes.get(body.get('entry'))
    return direction[1] if direction else body.get('axis')


def single(spec, state, locate, controls, planes, pins=None):
    fields(spec, ('work', 'on', 'locator', 'datum', 'point'),
           ('included_deg', 'direction_deg', 'pin_diameter', 'axis_span', 'max_variation',
            'max_axis_offset'))
    work, on, ref = map(identifier, (spec['work'], spec['on'], spec['datum']))
    require(work in controls, f'{work} 不属于本序加工要素')
    require(on in locate and on not in controls, f'{on} 未用作本序来料定位')
    require(ref not in controls, f'{ref} 本序加工后需另列尺寸链')
    base, diam = _cylinder(state, on)
    datum, other = _cylinder(state, ref)
    point = identifier(spec['point'])
    require(point in ('axis', 'minus', 'plus'), '请区分轴线、负向或正向母线')
    sign = {'axis': 0, 'minus': -1, 'plus': 1}[point]
    same = on == ref
    require(same == ('axis_span' not in spec), '异轴需声明相对轴位全变动量，同轴同一要素不重复计入')
    extra = Fraction(0)
    if not same:
        primary = _axis(base, planes)
        require(primary and primary == _axis(datum, planes), '两轴须确认平行且投影方向一致')
        extra = number(spec['axis_span'])
        require(extra >= 0, '相对轴位全变动量不能为负')

    kind = identifier(spec['locator'])
    result = dict(work=work, on=on, datum=ref, point=point, locator=kind, units='mm')
    pin = (Fraction(0), Fraction(0))
    if kind == 'vee':
        require(base['kind'] == 'shaft' and 'pin_diameter' not in spec,
                'V 形块仅适用于已指定的外圆')
        require('max_axis_offset' not in spec, '圆销轴线偏移限值不适用于 V 形块')
        angle = number(spec.get('direction_deg'))
        included = spec.get('included_deg')
        # Independent included-angle limits are about one fixed bisector.
        # At fixed diameter the projected ordinate is monotone in the angle.
        interval = isinstance(included, (tuple, list))
        angles = bounds(included, True) if interval else [number(included)]
        coeffs = [_vee(angle, v) for v in angles]
        projections = [v for v, _ in coeffs]
        exact = all(flag for _, flag in coeffs)
        result.update(included_deg=pair(angles) if interval else fmt(angles[0]),
                      direction_deg=fmt(angle))
    else:
        require(kind in ('free_pin', 'seated_pin') and base['kind'] == 'hole'
                and 'included_deg' not in spec, '单销定位须指定任意边接触或固定方向接触')
        pin = bounds(spec.get('pin_diameter'), True)
        if pins and on in (pins['round'], pins['diamond']):
            require(on == pins['round'] and kind == 'free_pin' and 'fit' in pins
                    and pin == bounds(pins['fit']['round_diameter']),
                    '不能把削边销当作圆销或混用不一致的配合条件')
        clearance = diam[0]-pin[1], diam[1]-pin[0]
        require(clearance[0] >= 0, '定位孔与销可能过盈')
        result['diametral_gap'] = pair(clearance)
        if kind == 'free_pin':
            require('direction_deg' not in spec, '任意边接触不能指定固定贴靠方向')
            projections, exact = [-1, 1], True
        else:
            angle = number(spec.get('direction_deg'))
            coeff, exact = _projection(angle)
            projections = [coeff]
            result['direction_deg'] = fmt(angle)

    # D is shared by both terms for a tangent on the locating surface.
    # Do not split it into two independent errors, even when their signs differ.
    values = [(k*(d-p) + (sign*d if same else 0))/2
              for k in projections for d in diam for p in pin]
    movement = max(values) - min(values)
    independent = abs(sign)*(other[1]-other[0])/2 if not same else Fraction(0)
    span = movement + independent + extra
    def display(value):
        return fmt(value) if exact else format(float(value), '.13g')

    result.update(shared_diameter=same, projected_variation=display(movement),
                  other_radius_variation=fmt(independent), relative_axis_variation=fmt(extra),
                  variation=display(span), estimated_trig=not exact,
                  scope='radial_translation_only')
    def enforce(key, value, label):
        if key not in spec:
            return
        limit = number(spec[key])
        require(limit >= 0, '定位误差限值不能为负')
        if not exact:
            require(abs(limit-value) > max(abs(value), 1)*Fraction(1, 10**12),
                    '三角投影在判定边界，需用更高精度复核')
        require(value <= limit, f'{work} 的{label} {display(value)} mm 超出本序限值 {fmt(limit)} mm')
        result[key] = fmt(limit)

    if kind != 'vee':
        # Signed displacement of the hole axis relative to the pin. This
        # excludes other-axis and tangent contributions to the work dimension.
        offsets = [k*(d-p)/2 for k in projections for d in diam for p in pin]
        lo, hi = min(offsets), max(offsets)
        peak = max(abs(lo), abs(hi))
        result['axis_projection'] = dict(minimum=display(lo), maximum=display(hi),
                                         peak_abs=display(peak), span=display(hi-lo))
        enforce('max_axis_offset', peak, '圆销处轴线最大绝对偏移')
    enforce('max_variation', span, '定位误差')
    return result


def check(items, state, locate, controls, planes, pins):
    require(isinstance(items, dict) and items, '定位误差需按检查项名称提供')
    result = {}
    for key, spec in items.items():
        try:
            result[identifier(key)] = single(spec, state, locate, controls, planes, pins)
        except ValueError as exc:
            raise ValueError(f'{key} · {exc}') from exc
    return result
