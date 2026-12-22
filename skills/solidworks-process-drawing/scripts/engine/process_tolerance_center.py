"""Check a rewritten linear tolerance and separately reported manufacturing targets."""
from process_chain import bounds, fields, fmt, identifier, number, pair, require


def _related(rows, reported, intended):
    require(isinstance(rows, dict) and rows, '径向关系须逐处列出')
    related = {}
    for label, row in rows.items():
        identifier(label)
        fields(row, ('radial_offset_mm',), ('diameter_mm', 'radius_mm'))
        require(('diameter_mm' in row) != ('radius_mm' in row), '须明确记录的是半径或直径')
        kind = 'diameter_mm' if 'diameter_mm' in row else 'radius_mm'
        value, shift = number(row[kind]), number(row['radial_offset_mm'])
        factor = 2 if kind == 'diameter_mm' else 1
        expected = factor*(intended/2 + shift)
        from_record = factor*(reported/2 + shift)
        require(min(expected, from_record, value) >= 0, '关联半径或直径不能为负')
        related[label] = dict(measure=kind, radial_offset_mm=fmt(shift), reported_mm=fmt(value),
                              expected_mm=fmt(expected), from_reported_setting_mm=fmt(from_record),
                              matches_rule=value == expected, matches_record=value == from_record)
    return related


def _setting(item, basic, limits, mid, diameter, issues):
    fields(item, ('basis', 'rule', 'value_mm'), ('specified_mm', 'error_mm', 'related'))
    rule = item['rule']
    require(rule in ('midpoint', 'basic', 'specified'), '目标须说明按公差带中值、基本尺寸或另行指定')
    require((rule == 'specified') == ('specified_mm' in item), '单独给定目标时须有指定值')
    intended = (mid if rule == 'midpoint' else basic if rule == 'basic'
                else number(item['specified_mm']))
    recorded = number(item['value_mm'])
    require(min(recorded, intended) > 0, '目标尺寸应为正')
    a, b = limits
    out = dict(basis=identifier(item['basis']), rule=rule, expected_mm=fmt(intended),
               value_mm=fmt(recorded), difference_mm=fmt(recorded-intended),
               equals_basic=recorded == basic, equals_midpoint=recorded == mid,
               error_checked='error_mm' in item)
    if intended != recorded:
        issues.append('setting_rule')
    if 'error_mm' in item:
        lo, hi = bounds(item['error_mm'])
        left, right = a-lo, b-hi
        result = (recorded+lo, recorded+hi)
        out.update(error_mm=pair((lo, hi)), actual_mm=pair(result),
                   permitted_mm=pair((left, right)) if left <= right else None,
                   lower_margin_mm=fmt(result[0]-a), upper_margin_mm=fmt(b-result[1]))
        if not left <= recorded <= right:
            issues.append('setting_error')
    elif not a <= recorded <= b:
        issues.append('setting_outside_limits')
    if 'related' in item:
        require(diameter, '径向关联仅适用于明确的孔或轴直径')
        related = out['related'] = _related(item['related'], recorded, intended)
        if any(not r['matches_rule'] or not r['matches_record'] for r in related.values()):
            issues.append('related_values')
    return out


def compare(basic, limits, diameter, *, symmetric=None, setting=None):
    """Preserve the original endpoints. Targets never replace the drawing limits."""
    a, b = limits
    mid, half = (a+b)/2, (b-a)/2
    issues = []
    out = dict(nominal_mm=fmt(basic), limits_mm=pair(limits),
               midpoint_mm=fmt(mid), half_width_mm=fmt(half), issues=issues)
    if symmetric is not None:
        fields(symmetric, ('center_mm', 'plus_minus_mm'))
        center, radius = number(symmetric['center_mm']), number(symmetric['plus_minus_mm'])
        require(radius >= 0, '对称偏差幅值不能为负')
        low, high = center-radius, center+radius
        out['symmetric'] = dict(center_mm=fmt(center), plus_minus_mm=fmt(radius),
                                limits_mm=pair((low, high)), center_shift_mm=fmt(center-mid),
                                width_change_mm=fmt(2*(radius-half)),
                                lower_shift_mm=fmt(low-a), upper_shift_mm=fmt(high-b))
        if center != mid:
            issues.append('center_shift')
        if radius != half:
            issues.append('width_change')
    if setting is not None:
        out['setting'] = _setting(setting, basic, limits, mid, diameter, issues)
    return out


def requests(item):
    return {k: _object(item[k]) for k in ('symmetric', 'setting') if k in item}


def _object(value):
    require(isinstance(value, dict), '对称偏差或目标须为对象')
    return value


def _item(item):
    fields(item, ('role', 'nominal_mm'), ('deviations_mm', 'limits_mm', 'table', 'symmetric', 'setting'))
    role = item['role']
    require(role in ('length', 'hole', 'shaft'), '请指定线性长度、内孔或外圆')
    basic = number(item['nominal_mm'])
    require(basic > 0, '基本尺寸应为正')
    request = requests(item)
    limits = bounds(item['limits_mm'], True) if 'limits_mm' in item else None
    if 'deviations_mm' in item:
        calc = tuple(basic+x for x in bounds(item['deviations_mm']))
        require(calc[0] > 0 and (limits is None or limits == calc), '偏差与尺寸极限不符或下限非正')
        limits = calc
    table = None
    if 'table' in item:
        from process_diameter_fit import zone
        require(role != 'length', '公差带表须明确孔或轴身份')
        checked = zone(dict(method='zone', nominal=item['nominal_mm'], role=role, table=item['table']))
        table = checked['table']
        if not checked['feasible']:
            return dict(role=role, nominal_mm=fmt(basic), table=table,
                        issues=['unresolved_zone'], reason=checked['reason'])
        expected = bounds(table['expected_limits_mm'])
        if limits is not None and limits != expected:
            return dict(role=role, nominal_mm=fmt(basic), limits_mm=pair(limits), table=table,
                        issues=['table_conflict'], reason='原始极限与指定公差带表不符')
        limits = expected
    require(limits is not None, '缺少实际极限、偏差或已核实的公差带')
    out = dict(compare(basic, limits, role != 'length', **request), role=role)
    if table:
        out['table'] = table
    return out


def tolerance_center(data):
    fields(data, ('method', 'basis', 'items'))
    require(data['method'] == 'tolerance_center', '核对方式不符')
    require(isinstance(data['items'], dict) and data['items'], '须按尺寸名列出核对项')
    report = {}
    for name, item in data['items'].items():
        try:
            report[identifier(name)] = _item(item)
        except ValueError as exc:
            raise ValueError(f'{name} · {exc}') from exc
    failed = [k for k, row in report.items() if row['issues']]
    return dict(method=data['method'], units='mm', basis=identifier(data['basis']),
                items=report, unresolved=failed, status='hold' if failed else 'review_only',
                released=False, approved=False, applied=False)
