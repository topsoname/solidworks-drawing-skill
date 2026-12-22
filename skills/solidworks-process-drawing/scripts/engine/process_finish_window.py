"""One common finish diameter across the entire measured length of one piece."""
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


def finish_window(data):
    fields(data, ('kind', 'units', 'surface', 'piece', 'measurement_basis', 'adjustment_basis',
                  'span_mm', 'final_diameter_mm', 'diameter_error_mm', 'diameter_step_mm',
                  'max_offset_mm', 'sections'), ('chosen_diameter_mm',))
    require(data['kind'] == 'finish_window' and data['units'] == 'mm', '逐件调整以 mm 为单位')
    require(data['surface'] in ('outer', 'inner'), '需要指定外圆或内孔')
    inside = data['surface'] == 'inner'
    length = bounds(data['span_mm'])
    final = bounds(data['final_diameter_mm'], True)
    error = bounds(data['diameter_error_mm'])
    step = number(data['diameter_step_mm'])
    offset = number(data['max_offset_mm'])
    require(step > 0 and offset >= 0, '直径步距须为正，径向偏移上界不得为负')
    chosen = None
    if 'chosen_diameter_mm' in data:
        chosen = number(data['chosen_diameter_mm'])
        require(chosen > 0 and chosen+error[0] > 0, '指定直径及其实际下限须为正')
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
    low = max(limit[0] for _, limit in limits)
    high = min(limit[1] for _, limit in limits)
    issues = []
    result = dict(kind=data['kind'], units='mm', surface=data['surface'],
                  scope='one_piece_parallel_axes', piece=identifier(data['piece']),
                  measurement_basis=identifier(data['measurement_basis']),
                  adjustment_basis=identifier(data['adjustment_basis']),
                  span_mm=pair(length), max_offset_mm=fmt(offset), final_diameter_mm=pair(final),
                  diameter_error_mm=pair(error), diameter_step_mm=fmt(step), sections=reports,
                  independent_fits=all(row['independent_fits'] for row in reports),
                  lower_mm=fmt(low), upper_mm=fmt(high),
                  lower_governing=[src for src, (lo, _) in limits if lo == low],
                  upper_governing=[src for src, (_, hi) in limits if hi == high],
                  approved=False, released=False, applied=False, status='hold',
                  feasible=False, issues=issues)
    if chosen is not None:
        result['chosen_diameter_mm'] = fmt(chosen)
        result['chosen_fits'] = False
    if low > high:
        issues.append(dict(kind='no_common_diameter', shortfall_mm=fmt(low-high)))
        return result
    # Actual = setting + signed error. Both extreme errors must fit.
    left, right = low-error[0], high-error[1]
    if left > right:
        issues.append(dict(kind='error_budget', shortfall_mm=fmt(left-right)))
        return result
    result['setting_interval_mm'] = pair((left, right))
    first, last = max(1, ceil(left/step))*step, floor(right/step)*step
    if first > last:
        issues.append(dict(kind='grid_miss'))
        return result
    result.update(feasible=True, settings_mm=pair((first, last)))
    actual = interval_add((first, last), error)
    result['actual_diameter_mm'] = pair(actual)
    if chosen is not None:
        if chosen % step:
            issues.append(dict(kind='off_grid'))
        if not left <= chosen <= right:
            issues.append(dict(kind='chosen_outside'))
        selected = interval_add((chosen, chosen), error)
        result['chosen_actual_mm'] = pair(selected)
        result['chosen_fits'] = not issues
    for before, required, report in checks:
        stock = radial_stock(before, actual, offset, inside)
        require(required[0] <= stock[0] and stock[1] <= required[1], '回算单边去量不符')
        report['stock_mm'] = pair(stock)
        if chosen is not None:
            report['chosen_stock_mm'] = pair(radial_stock(before, selected, offset, inside))
    if not issues:
        result['status'] = 'review_only'
    return result
