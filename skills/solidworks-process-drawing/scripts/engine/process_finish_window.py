"""One common finish setting across the entire measured length of one piece."""
from math import ceil, floor

from process_chain import bounds, fields, fmt, identifier, interval_add, number, pair, require
from process_radial_chart import radial_stock


def _section(row, inside, offset, final):
    fields(row, ('name', 'span_mm', 'radius_bounds_mm', 'stock_mm'))
    name = identifier(row['name'])
    start, end = bounds(row['span_mm'])
    require(start < end, f'{name} 须覆盖正长度')
    r0, r1 = bounds(row['radius_bounds_mm'], True)
    minimum, maximum = bounds(row['stock_mm'], True)
    # Solve for actual diameters first. A reversed interval means that
    # this section alone exhausts the allowed spread in single-side cuts.
    if inside:
        low, high = 2*(r1+offset+minimum), 2*(r0-offset+maximum)
    else:
        low, high = 2*(r1+offset-maximum), 2*(r0-offset-minimum)
    before = 2*r0, 2*r1
    stock = radial_stock(before, final, offset, inside)
    report = dict(name=name, span_mm=pair((start, end)), radius_bounds_mm=pair((r0, r1)),
                  required_stock_mm=pair((minimum, maximum)), independent_stock_mm=pair(stock),
                  independent_fits=minimum <= stock[0] and stock[1] <= maximum,
                  lower_diameter_mm=fmt(low), upper_diameter_mm=fmt(high))
    return (start, end), (low, high), before, (minimum, maximum), report


def _errors(data, reports):
    profile = 'diameter_error_profile' in data
    require(profile != ('diameter_error_mm' in data), '全长直径误差与分段误差须且只能提供一种')
    if not profile:
        return bounds(data['diameter_error_mm']), None
    table = data['diameter_error_profile']
    fields(table, ('basis',), ('radius_delta_mm', 'diameter_delta_mm'))
    keys = set(table).difference(('basis',))
    require(len(keys) == 1, '分段偏差应区分半径与直径')
    quantity = keys.pop()
    rows = table[quantity]
    require(isinstance(rows, dict) and set(rows) == {r['name'] for r in reports},
            '偏差记录须与全部实测段一一对应')
    factor = 2 if quantity == 'radius_delta_mm' else 1
    errors = {}
    previous = None
    for row in reports:
        name = row['name']
        lo, hi = limits = tuple(factor*x for x in bounds(rows[name]))
        if previous is not None:
            require(previous[0] <= hi and previous[1] >= lo,
                    f'{name} 与前段的偏差在共同端点不相容，需核实连续加工条件')
        previous = errors[name] = limits
        row['diameter_error_mm'] = pair(limits)
    envelope = min(e[0] for e in errors.values()), max(e[1] for e in errors.values())
    return envelope, (identifier(table['basis']), quantity, errors)


def _setting(limits, step, chosen, envelope, local=None):
    # Translate each constraint before intersecting. A global diameter error
    # can be taken outside the intersection only when it applies everywhere.
    low = max(bound[0] for _, bound in limits)
    high = min(bound[1] for _, bound in limits)
    tests = []
    for src, (lo, hi) in limits:
        error = local[src['name']] if local is not None and 'name' in src else envelope
        tests.append((src, lo-error[0], hi-error[1]))
    left = max(lo for _, lo, _ in tests)
    right = min(hi for _, _, hi in tests)
    issues = []
    result = dict(status='hold', feasible=False, issues=issues,
                  lower_governing=[src for src, lo, _ in tests if lo == left],
                  upper_governing=[src for src, _, hi in tests if hi == right])
    if local is None:
        result.update(lower_mm=fmt(low), upper_mm=fmt(high))
    else:
        result.update(lower_setting_mm=fmt(left), upper_setting_mm=fmt(right))
    if chosen is not None:
        result['chosen_diameter_mm'] = fmt(chosen)
        result['chosen_fits'] = False
    if local is None and low > high:
        issues.append(dict(kind='no_common_diameter', shortfall_mm=fmt(low-high)))
        return result, None
    if left > right:
        kind = 'error_budget' if local is None else 'no_common_setting'
        issues.append(dict(kind=kind, shortfall_mm=fmt(left-right)))
        return result, None
    result['setting_interval_mm'] = pair((left, right))
    first, last = max(1, ceil(left/step))*step, floor(right/step)*step
    if first > last:
        issues.append(dict(kind='grid_miss'))
        return result, None
    grid = first, last
    result.update(feasible=True, settings_mm=pair(grid),
                  actual_diameter_mm=pair(interval_add(grid, envelope)))
    if chosen is not None:
        if chosen % step:
            issues.append(dict(kind='off_grid'))
        if not left <= chosen <= right:
            issues.append(dict(kind='chosen_outside'))
        result['chosen_actual_mm'] = pair(interval_add((chosen, chosen), envelope))
        result['chosen_fits'] = not issues
    if not issues:
        result['status'] = 'review_only'
    return result, grid


def finish_window(data):
    fields(data, ('kind', 'units', 'surface', 'piece', 'measurement_basis', 'adjustment_basis',
                  'span_mm', 'final_diameter_mm', 'diameter_step_mm',
                  'max_offset_mm', 'sections'),
           ('diameter_error_mm', 'diameter_error_profile', 'chosen_diameter_mm'))
    require(data['kind'] == 'finish_window' and data['units'] == 'mm', '逐件调整以 mm 为单位')
    require(data['surface'] in ('outer', 'inner'), '需要指定外圆或内孔')
    inside = data['surface'] == 'inner'
    length = bounds(data['span_mm'])
    final = bounds(data['final_diameter_mm'], True)
    step = number(data['diameter_step_mm'])
    offset = number(data['max_offset_mm'])
    require(step > 0 and offset >= 0, '直径步距须为正，径向偏移上界不得为负')
    rows = data['sections']
    require(isinstance(rows, list) and rows, '需要本件保留长度内的实测分段')
    cursor, end = length
    reports, checks, names = [], [], set()
    limits = [({'source': 'final'}, final)]
    for row in rows:
        span, limit, before, required, report = _section(row, inside, offset, final)
        require(span[0] == cursor and span[1] <= end, '实测分段须按轴向顺次连续覆盖保留长度')
        cursor = span[1]
        name = report['name']
        require(name not in names, '分段名称重复')
        names.add(name)
        reports.append(report)
        checks.append((before, required, report))
        limits.append((dict(source='section', name=name), limit))
    require(cursor == end, '实测分段未覆盖保留长度末端')
    error, profile = _errors(data, reports)
    chosen = None
    if 'chosen_diameter_mm' in data:
        chosen = number(data['chosen_diameter_mm'])
        require(chosen > 0 and chosen+error[0] > 0, '指定直径及其实际下限须为正')
    result = dict(kind=data['kind'], units='mm', surface=data['surface'],
                  scope='one_piece_parallel_axes', piece=identifier(data['piece']),
                  measurement_basis=identifier(data['measurement_basis']),
                  adjustment_basis=identifier(data['adjustment_basis']),
                  span_mm=pair(length), max_offset_mm=fmt(offset), final_diameter_mm=pair(final),
                  diameter_error_mm=pair(error), diameter_step_mm=fmt(step), sections=reports,
                  independent_fits=all(row['independent_fits'] for row in reports),
                  approved=False, released=False, applied=False)
    uniform, grid = _setting(limits, step, chosen, error)
    if profile is None:
        result.update(uniform)
    else:
        basis, quantity, local = profile
        window, grid = _setting(limits, step, chosen, error, local)
        result.update(window, error_basis=basis, input_quantity=quantity, uniform_envelope=uniform)
    if grid is None:
        return result
    for before, required, report in checks:
        delta = error if profile is None else local[report['name']]
        actual = interval_add(grid, delta)
        require(final[0] <= actual[0] and actual[1] <= final[1], '回算实际直径不符')
        stock = radial_stock(before, actual, offset, inside)
        require(required[0] <= stock[0] and stock[1] <= required[1], '回算单边去量不符')
        report['stock_mm'] = pair(stock)
        if profile is not None:
            report['actual_diameter_mm'] = pair(actual)
        if chosen is not None:
            selected = interval_add((chosen, chosen), delta)
            report['chosen_stock_mm'] = pair(radial_stock(before, selected, offset, inside))
            if profile is not None:
                report['chosen_actual_mm'] = pair(selected)
    return result
