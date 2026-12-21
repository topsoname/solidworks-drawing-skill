"""Signed hole-minus-shaft limits, using explicit evidence for each diameter."""
from re import fullmatch

from process_chain import bounds, fields, fmt, identifier, inverse, number, pair, require


def _table(row, role, nominal, deviations):
    fields(row, ('reference', 'zone', 'over', 'through'))
    source, code = identifier(row['reference']), identifier(row['zone'])
    a, b = number(row['over']), number(row['through'])
    require(0 <= a < nominal <= b, f'{code} 查表段须满足 {fmt(a)} < 公称尺寸 ≤ {fmt(b)} mm')
    hole = role == 'hole'
    require(code == (code.upper() if hole else code.lower()), '孔公差带用大写，轴公差带用小写')
    match = fullmatch(r'(CD|EF|FG|JS|ZA|ZB|ZC|[A-HJKMNPRSTUVXYZ])(01|[0-9]|1[0-8])', code.upper())
    require(match and code.isascii(), '线性尺寸公差带代号格式错误')
    letter = match[1]
    lo, hi = deviations
    require(lo < hi, '公差带宽度须为正')
    if letter == 'H':
        require((lo if hole else hi) == 0, f'{code} 的基本偏差应为零')
    elif letter in ('A', 'B', 'C', 'CD', 'D', 'E', 'EF', 'F', 'FG', 'G'):
        require(lo > 0 if hole else hi < 0, f'{code} 所给偏差方向与代号不符')
    return dict(reference=source, zone=code, over=fmt(a), through=fmt(b),
                table_values_verified=False)


def _band(spec, role, nominal):
    fields(spec, (), ('limits_mm', 'deviations_um', 'table'))
    require('limits_mm' in spec or 'deviations_um' in spec, '须明确给出极限尺寸或极限偏差')
    if 'deviations_um' in spec:
        offsets = bounds(spec['deviations_um'])
        diam = tuple(nominal+x/1000 for x in offsets)
        require(diam[0] > 0, '按偏差计算的直径应为正')
        if 'limits_mm' in spec:
            require(diam == bounds(spec['limits_mm'], True), '极限尺寸 mm 与极限偏差 μm 不一致')
    else:
        diam = bounds(spec['limits_mm'], True)
        offsets = tuple((x-nominal)*1000 for x in diam)
    item = dict(limits_mm=pair(diam), deviations_um=pair(offsets),
                tolerance_um=fmt(offsets[1]-offsets[0]),
                maximum_material_mm=fmt(diam[0 if role == 'hole' else 1]),
                least_material_mm=fmt(diam[1 if role == 'hole' else 0]))
    if 'table' in spec:
        item['table'] = _table(spec['table'], role, nominal, offsets)
    return diam, item


def _gap(hole, shaft, target):
    lo, hi = hole[0]-shaft[1], hole[1]-shaft[0]
    kind = ('line_to_line' if lo == hi == 0 else 'clearance' if lo >= 0 else
            'interference' if hi <= 0 else 'transition')
    result = dict(gap_mm=pair((lo, hi)), gap_um=pair((lo*1000, hi*1000)), kind=kind,
                  width_mm=fmt(hi-lo), feasible=True)
    if target is not None:
        a, b = target
        result.update(target_mm=pair(target), lower_margin_mm=fmt(lo-a), upper_margin_mm=fmt(b-hi),
                      width_budget_mm=fmt((b-a)-(hi-lo)), feasible=a <= lo and hi <= b)
        if not result['feasible']:
            result['reason'] = f'孔径减轴径范围 {result["gap_mm"]} mm 超出 {pair(target)} mm'
    return result


def _nominal(spec):
    value = number(spec['nominal'])
    require(value > 0, '公称尺寸应为正')
    return value


def _placement(hole, shaft, nominal, target):
    """Possible lower deviations, shifting one band with its width held fixed."""
    a, b = target
    h, s = hole[1]-hole[0], shaft[1]-shaft[0]
    if b-a < h+s:
        return None

    def deviations(lo, hi):
        return pair(((lo-nominal)*1000, (hi-nominal)*1000))

    return dict(hole=deviations(shaft[1]+a, shaft[0]+b-h),
                shaft=deviations(hole[1]-b, hole[0]-a-s))


def limits(spec):
    fields(spec, ('method', 'nominal', 'hole', 'shaft'), ('target_mm', 'reported_gap_mm'))
    require(spec['method'] == 'limits', '直径配合计算方式无效')
    nominal = _nominal(spec)
    hole, h = _band(spec['hole'], 'hole', nominal)
    shaft, s = _band(spec['shaft'], 'shaft', nominal)
    target = bounds(spec['target_mm']) if 'target_mm' in spec else None
    result = _gap(hole, shaft, target)
    if target is not None:
        result['permitted_lower_deviations_um'] = _placement(hole, shaft, nominal, target)
    if 'reported_gap_mm' in spec:
        data = spec['reported_gap_mm']
        require(isinstance(data, (list, tuple)) and len(data) == 2, '请按所报顺序给出孔轴差最小值、最大值')
        lower, upper = map(number, data)
        given = pair((lower, upper))
        result['reported_gap_mm'] = given
        if given != result['gap_mm']:
            error = '所报最小孔轴差大于最大值' if lower > upper else '所报孔轴差与极限尺寸复算不一致'
            result.update(feasible=False, reason=f'{error}，所报 {given} mm，复算 {result["gap_mm"]} mm')
    return dict(result, nominal=fmt(nominal), units='mm', method='limits',
                status='review_only' if result['feasible'] else 'hold',
                released=False, scope='diameters_only', hole=h, shaft=s)


def _check(spec, state, controls):
    fields(spec, ('feature', 'nominal'), ('shaft', 'hole', 'target_mm'))
    name = identifier(spec['feature'])
    body = state.get(name, {})
    role = body.get('kind')
    require(role in ('shaft', 'hole') and name in controls, '配合检查须对应本序加工的圆柱直径')
    require(not {'counterbore', 'thread'}.intersection(body), '复合孔和螺纹配合需另核作用段与测量直径')
    mate = 'shaft' if role == 'hole' else 'hole'
    require(mate in spec, '缺少配对件的直径依据')
    nominal = _nominal(spec)
    work = bounds(body['diameter'], True)
    external, other = _band(spec[mate], mate, nominal)
    target = bounds(spec['target_mm']) if 'target_mm' in spec else None
    hole, shaft = (work, external) if role == 'hole' else (external, work)
    check = _gap(hole, shaft, target)
    require(check['feasible'], check.get('reason', '配合超差'))
    report = dict(feature=name, work_role=role, nominal=fmt(nominal), work_limits_mm=pair(work),
                  mate_role=mate, mate=other, result=check, scope='diameters_only')
    if target is not None:
        # Solve for one work diameter that fits every member of the mate range.
        sign = 1 if role == 'hole' else -1
        rest = (-external[1], -external[0]) if sign == 1 else external
        allowed, _ = inverse(number(sign), rest, target)
        report['permitted_work_mm'] = pair(allowed)
        report['permitted_lower_deviation_um'] = _placement(hole, shaft, nominal, target)[role]
    if role in spec:
        declared, item = _band(spec[role], role, nominal)
        require(declared[0] <= work[0] and work[1] <= declared[1],
                f'{name} 工序直径 {pair(work)} 超出指定的 {pair(declared)} mm')
        design = _gap(declared, external, target) if role == 'hole' else _gap(external, declared, target)
        require(design['feasible'], '指定配合在全公差带内不能保证目标孔轴差')
        report.update(declared_work=item, declared_fit=design)
    return report


def plan(items, state, controls):
    require(isinstance(items, dict) and items, '请按配合名称给出检查项目')
    results = {}
    for name, spec in items.items():
        try:
            results[identifier(name)] = _check(spec, state, controls)
        except ValueError as err:
            raise ValueError(f'{name} · {err}') from err
    return results


def readback(items, measured):
    results = {}
    for key, plan in items.items():
        name = plan['feature']
        diameter = number(measured[name]['diameter'])
        work = diameter, diameter
        external = bounds(plan['mate']['limits_mm'])
        target = plan['result'].get('target_mm')
        hole, shaft = (work, external) if plan['work_role'] == 'hole' else (external, work)
        actual = _gap(hole, shaft, bounds(target) if target else None)
        require(actual['feasible'], f'{key} 读回直径不能满足目标孔轴差')
        results[key] = dict(plan, model_diameter_mm=fmt(diameter), model_fit=actual,
                            mate_measured=False)
    return results
