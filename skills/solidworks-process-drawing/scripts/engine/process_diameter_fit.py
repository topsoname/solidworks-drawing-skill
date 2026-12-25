"""Signed diameter and parallel width differences from explicitly identified limits."""
from re import fullmatch

from process_chain import bounds, fields, fmt, identifier, inverse, number, pair, require


def _table(row, role, nominal, deviations, *, lookup=False, size_name='直径'):
    fields(row, ('reference', 'zone'), ('over', 'through'))
    source, code = identifier(row['reference']), identifier(row['zone'])
    result = dict(reference=source, zone=code, table_values_verified=False)
    a = b = None
    if not lookup or 'over' in row or 'through' in row:
        require('over' in row and 'through' in row, '查表尺寸段需同时给出 over 和 through')
        a, b = number(row['over']), number(row['through'])
        require(0 <= a < nominal <= b, f'{code} 查表段须满足 {fmt(a)} < 公称尺寸 ≤ {fmt(b)} mm')
        result.update(over=fmt(a), through=fmt(b))
    hole = role == 'hole'
    require(code == (code.upper() if hole else code.lower()), '内尺寸（孔、槽宽）公差带用大写，外尺寸（轴、键宽）用小写')
    match = fullmatch(r'(CD|EF|FG|JS|ZA|ZB|ZC|[A-HJKMNPRSTUVXYZ])(01|[0-9]|1[0-8])', code.upper())
    require(match and code.isascii(), '线性尺寸公差带代号格式错误')
    if deviations is not None:
        letter = match[1]
        lo, hi = deviations
        require(lo < hi, '公差带宽度须为正')
        if letter == 'H':
            require((lo if hole else hi) == 0, f'{code} 的基本偏差应为零')
        elif letter in ('A', 'B', 'C', 'CD', 'D', 'E', 'EF', 'F', 'FG', 'G'):
            require(lo > 0 if hole else hi < 0, f'{code} 所给偏差方向与代号不符')
    from process_fit_table import verify
    result.update(verify(source, code, nominal, a, b, deviations, size_name=size_name))
    return result


def _band(spec, role, nominal, *, size_name='直径'):
    fields(spec, (), ('limits_mm', 'deviations_um', 'table'))
    require('limits_mm' in spec or 'deviations_um' in spec, '须明确给出极限尺寸或极限偏差')
    if 'deviations_um' in spec:
        offsets = bounds(spec['deviations_um'])
        diam = tuple(nominal+x/1000 for x in offsets)
        require(diam[0] > 0, f'按偏差计算的{size_name}应为正')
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
        table = _table(spec['table'], role, nominal, offsets, lookup=True, size_name=size_name)
        require('over' in table or table.get('check') in ('matched', 'conflict'),
                '未核实的表值须给出原查表段 over 和 through')
        item['table'] = table
    return diam, item


def _member(spec, role, nominal):
    """Use a specified table only when the drawing supplies no numeric endpoints."""
    fields(spec, (), ('limits_mm', 'deviations_um', 'table'))
    if 'limits_mm' in spec or 'deviations_um' in spec:
        return _band(spec, role, nominal)
    require('table' in spec, '须给出尺寸极限、极限偏差或明确版次和代号')
    check = _check_linear_zone(spec, role, nominal)
    label = '孔' if role == 'hole' else '轴'
    table = check['table']
    if not check['feasible']:
        return None, dict(table=table, reason=label+' '+table['zone']+'，'+check['reason'])
    # Table offsets can contain half microns. Keep the original base size exact.
    limits, detail = _band(dict(deviations_um=table['expected_deviations_um']), role, nominal)
    return limits, dict(detail, table=table, from_table=True)


def _require_member(spec, role, nominal):
    limits, detail = _member(spec, role, nominal)
    if limits is None:
        raise ValueError(detail['reason'])
    if detail.get('table', {}).get('check') == 'conflict':
        raise ValueError(detail['table']['reason'])
    return limits, detail


def _gap(hole, shaft, target):
    return _difference(hole[0]-shaft[1], hole[1]-shaft[0], target)


def _difference(lo, hi, target):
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


def _thermal(data, hole, shaft):
    from process_fit_temperature import envelope
    report, span, target = envelope(data, hole, shaft)
    report.update(_difference(*span, target))
    if not report['feasible']:
        report['reason'] = '指定温度下' + report['reason']
    return report


def _nominal(spec):
    value = number(spec['nominal'])
    require(value > 0, '公称尺寸应为正')
    return value


def _check_linear_zone(row, role, nominal, *, size_name='直径'):
    given = {k: row[k] for k in ('limits_mm', 'deviations_um') if k in row}
    output, deviations = {}, None
    if given:
        limits, item = _band(given, role, nominal, size_name=size_name)
        deviations = tuple((x-nominal)*1000 for x in limits)
        output['supplied'] = item
    table = _table(row['table'], role, nominal, deviations, lookup=True, size_name=size_name)
    ok = table.get('check') in ('matched', 'reference_only')
    if not ok:
        output['reason'] = table.get('reason', '所给版本、尺寸段或代号未核表，需单独确认')
    return dict(output, table=table, feasible=ok, status='review_only' if ok else 'hold')


def zone(spec):
    """Read one specified diameter without inventing a mate or changing a supplied limit."""
    fields(spec, ('method', 'role', 'nominal', 'table'), ('limits_mm', 'deviations_um'))
    role = spec['role']
    require(spec['method'] == 'zone' and role in ('hole', 'shaft'), '明确核对孔或轴公差带')
    nominal = _nominal(spec)
    return dict(_check_linear_zone(spec, role, nominal), method='zone', role=role,
                nominal=fmt(nominal), units='mm', scope='single_diameter', released=False)


def _key_product_width(reference, nominal, code):
    """Check the named product separately from the tolerance code supplied by the caller."""
    result = dict(reference=identifier(reference), scope='ordinary_key_width_only',
                  given_zone=code, nominal=fmt(nominal))
    if not fullmatch(r'GB\s*/\s*T\s*1096\s*[-—–－]\s*2003(?:\s*表\s*1)?', reference):
        return dict(result, check='unverified',
                    reason='未核实该产品和版次的键宽，不能套用 GB/T 1096-2003')
    # GB/T 1096-2003, table 1 including the continuation. No selection from shaft size.
    widths = (2, 3, 4, 5, 6, 8, 10, 12, 14, 16, 18, 20, 22,
              25, 28, 32, 36, 40, 45, 50, 56, 63, 70, 80, 90, 100)
    if nominal not in widths:
        return dict(result, check='conflict', reason='给定键宽不在 GB/T 1096-2003 表 1 的公称宽度系列')
    if code != 'h8':
        return dict(result, check='conflict', expected_zone='h8',
                    reason=f'GB/T 1096-2003 表 1 的键宽为 h8，给定 {code}，需核对版次与原图')
    return dict(result, check='matched', expected_zone='h8')


def key_width(spec):
    """Widths between parallel faces. Both slots have internal size, even on a shaft."""
    names = ('key', 'shaft_slot', 'hub_slot')
    fields(spec, ('method', 'nominal'), names)
    require(spec['method'] == 'key_width', '需要平键或槽宽核对')
    nominal = _nominal(spec)
    parts, verified, differences = {}, {}, {}
    reasons = []
    for name in names:
        if name not in spec:
            continue
        row = spec[name]
        optional = ('limits_mm', 'deviations_um')
        fields(row, ('table',), optional+('product_reference',) if name == 'key' else optional)
        role = 'shaft' if name == 'key' else 'hole'
        item = parts[name] = _check_linear_zone(row, role, nominal, size_name='宽度')
        item['size_type'] = 'external' if name == 'key' else 'internal'
        if 'product_reference' in row:
            product = _key_product_width(row['product_reference'], nominal, row['table']['zone'])
            item['product'] = product
            if product['check'] != 'matched':
                why = [item['reason']] if item.get('reason') else []
                item.update(feasible=False, status='hold', reason='，'.join(why+[product['reason']]))
        if item['feasible']:
            verified[name] = bounds(item['table']['expected_limits_mm'], True)
        else:
            reasons.append(f"{name} {item['reason']}")
    require(parts, '至少提供键宽、轴槽宽、轮毂槽宽中的一项')
    if 'key' in verified:
        for name in ('shaft_slot', 'hub_slot'):
            if name in verified:
                gap = _gap(verified[name], verified['key'], None)
                differences[name] = {k: gap[k] for k in ('gap_mm', 'gap_um', 'kind')}
    return dict(method='key_width', scope='parallel_widths_only', units='mm',
                nominal=fmt(nominal), parts=parts, slot_minus_key=differences,
                feasible=not reasons, reason='，'.join(reasons),
                status='hold' if reasons else 'review_only', approved=False, released=False)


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


def _sample_check(data, role, work, external, target):
    from process_samples import screen
    require(isinstance(data, dict) and data.get('role') == role and role in ('shaft', 'hole'),
            '抽样须明确指定与本序一致的孔或轴 role')
    report = screen({k: v for k, v in data.items() if k != 'role'}, work, diameter=True)
    observed = bounds(report['observed_mm'])
    h, s = (observed, external) if role == 'hole' else (external, observed)
    report.update(role=role, mate_measured=False, observed_fit=_gap(h, s, target))
    if not report['observed_fit']['feasible']:
        report['issues'].append('observed_fit')
        report['status'] = 'hold'
    if report['issues']:
        reasons = []
        for issue in report['issues']:
            if issue == 'outside_spec':
                row = report['outside_spec'][0]
                reasons.append(f'第{row["group"]}组第{row["member"]}件 {row["value_mm"]} mm 超出直径范围')
            elif issue == 'reported_mismatch':
                row = report['reported']['mismatches'][0]
                reasons.append(f'第{row["index"]}组 {row["field"]} 与原始读数不符')
            elif issue == 'reported_limits_mismatch':
                row = report['reported_limits']['mismatches'][0]
                why = '上下限顺序相反' if row['reason'] == 'reversed_limits' else '数值或舍入待核'
                reasons.append(f'原表 {row["field"]} 控制限{why}')
            elif issue == 'zero_mean_std':
                reasons.append('平均标准差为零，无法估算组内波动')
            elif issue == 'zero_mean_range':
                reasons.append('平均极差为零，无法估算组内波动')
            elif issue == 'observed_fit':
                reasons.append(report['observed_fit']['reason'])
            elif issue == 'zone_sensitive':
                event = report['screening'][issue][0]
                reasons.append(f'第{event["end"]}组连续点判异接近计算边界')
            elif issue == 'zone_events':
                event = report['screening'][issue][0]
                reasons.append(f'第{event["end"]}组触发连续点判异，窗口{event["window"]}组')
            else:
                label = dict(std_signals='标准差越界', std_sensitive='标准差图系数精度影响结论',
                             mean_signals='均值或单值越界', range_signals='极差越界',
                             mean_sensitive='均值图系数取整影响结论', range_sensitive='极差表值影响结论')
                reasons.append(f'{label[issue]}，组号 {report["screening"][issue]}')
        report['reason'] = '，'.join(reasons)
    return report


def limits(spec):
    fields(spec, ('method', 'nominal', 'hole', 'shaft'), ('target_mm', 'reported_gap_mm', 'samples', 'angular_locator', 'thermal'))
    require(spec['method'] == 'limits', '直径配合计算方式无效')
    nominal = _nominal(spec)
    hole, h = _member(spec['hole'], 'hole', nominal)
    shaft, s = _member(spec['shaft'], 'shaft', nominal)
    target = bounds(spec['target_mm']) if 'target_mm' in spec else None
    if hole is None or shaft is None:
        reasons = [m.get('reason') or m.get('table', {}).get('reason') for m in (h, s)]
        return dict(method='limits', nominal=fmt(nominal), units='mm', hole=h, shaft=s,
                    feasible=False, status='hold', released=False, scope='unresolved_diameters',
                    reason='，'.join(filter(None, reasons)))
    result = _gap(hole, shaft, target)
    if h.get('from_table') or s.get('from_table'):
        result['gap_basis'] = 'table_limits' if h.get('from_table') and s.get('from_table') else 'mixed_limits'
    result['gap_terms_um'] = dict(minimum=[h['deviations_um'][0], s['deviations_um'][1]],
                                  maximum=[h['deviations_um'][1], s['deviations_um'][0]])
    if 'samples' in spec or 'reported_gap_mm' in spec:
        result['calculated_fit_feasible'] = result['feasible']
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
            message = f'{error}，所报 {given} mm，复算 {result["gap_mm"]} mm'
            result.update(feasible=False, reason='，'.join(filter(None, (result.get('reason'), message))))
    if 'samples' in spec:
        data = spec['samples']
        require(isinstance(data, dict), '需给出孔或轴的抽样记录')
        role = data.get('role')
        work, external = (hole, shaft) if role == 'hole' else (shaft, hole)
        check = result['samples'] = _sample_check(data, role, work, external, target)
        if check['status'] == 'hold':
            result['feasible'] = False
            result['reason'] = '，'.join(filter(None, (result.get('reason'), check['reason'])))
    tables = [item.get('table', {}) for item in (h, s)]
    conflicts = [t['reason'] for t in tables if t.get('check') == 'conflict']
    if conflicts:
        result.setdefault('gap_basis', 'supplied_limits')
        result.update(feasible=False,
                      reason='，'.join(filter(None, [result.get('reason'), *conflicts])))
        if all('expected_deviations_um' in t for t in tables):
            (a, b), (c, d) = [bounds(t['expected_deviations_um']) for t in tables]
            result['reference_gap_um'] = pair((a-d, b-c))
    scope = 'diameters_only'
    if 'thermal' in spec:
        hot = result['thermal'] = _thermal(spec['thermal'], hole, shaft)
        if not hot['feasible']:
            result.update(feasible=False, reason='，'.join(filter(None, [result.get('reason'), hot['reason']])))
    if 'angular_locator' in spec:
        from process_angular_pin import locate
        check = result['angular_locator'] = locate(spec['angular_locator'], hole, shaft,
                                                   blocked=not result['feasible'])
        if result['feasible']:
            scope = 'diameters_and_ideal_angular_locator'
            if not check['feasible']:
                result.update(feasible=False, reason=check['reason'])
    return dict(result, nominal=fmt(nominal), units='mm', method='limits',
                status='review_only' if result['feasible'] else 'hold',
                released=False, scope=scope, hole=h, shaft=s)


def _check(spec, state, controls):
    fields(spec, ('feature', 'nominal'), ('shaft', 'hole', 'target_mm', 'samples', 'thermal'))
    name = identifier(spec['feature'])
    body = state.get(name, {})
    role = body.get('kind')
    require(role in ('shaft', 'hole') and name in controls, '配合检查须对应本序加工的圆柱直径')
    require(not {'counterbore', 'thread'}.intersection(body), '复合孔和螺纹配合需另核作用段与测量直径')
    mate = 'shaft' if role == 'hole' else 'hole'
    require(mate in spec, '缺少配对件的直径依据')
    nominal = _nominal(spec)
    work = bounds(body['diameter'], True)
    external, other = _require_member(spec[mate], mate, nominal)
    target = bounds(spec['target_mm']) if 'target_mm' in spec else None
    hole, shaft = (work, external) if role == 'hole' else (external, work)
    check = _gap(hole, shaft, target)
    require(check['feasible'], check.get('reason', '配合超差'))
    report = dict(feature=name, work_role=role, nominal=fmt(nominal), work_limits_mm=pair(work),
                  mate_role=mate, mate=other, result=check, scope='diameters_only')
    if 'thermal' in spec:
        hot = report['thermal'] = _thermal(spec['thermal'], hole, shaft)
        require(hot['feasible'], hot.get('reason', '工况配合待核'))
    if target is not None:
        # Solve for one work diameter that fits every member of the mate range.
        sign = 1 if role == 'hole' else -1
        rest = (-external[1], -external[0]) if sign == 1 else external
        allowed, _ = inverse(number(sign), rest, target)
        report['permitted_work_mm'] = pair(allowed)
        report['permitted_lower_deviation_um'] = _placement(hole, shaft, nominal, target)[role]
    if role in spec:
        declared, item = _require_member(spec[role], role, nominal)
        require(declared[0] <= work[0] and work[1] <= declared[1],
                f'{name} 工序直径 {pair(work)} 超出指定的 {pair(declared)} mm')
        members = (declared, external) if role == 'hole' else (external, declared)
        design = _gap(*members, target)
        require(design['feasible'], '指定配合在全公差带内不能保证目标孔轴差')
        if 'thermal' in spec:
            hot = report['declared_thermal'] = _thermal(spec['thermal'], *members)
            require(hot['feasible'], '指定配合在全公差带内不能保证指定温度下的孔轴差')
        report.update(declared_work=item, declared_fit=design)
    if 'samples' in spec:
        readings = _sample_check(spec['samples'], role, work, external, target)
        require(readings['status'] != 'hold', readings.get('reason', '直径抽样记录待查'))
        report['samples'] = readings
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
        result = dict(plan, model_diameter_mm=fmt(diameter), model_fit=actual, mate_measured=False)
        if 'thermal' in plan:
            hot = result['model_thermal'] = _thermal(plan['thermal']['condition'], hole, shaft)
            require(hot['feasible'], f'{key} 读回直径不能满足指定温度下的孔轴差')
        results[key] = result
    return results
