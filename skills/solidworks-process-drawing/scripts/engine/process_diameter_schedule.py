"""Back-calculate basic diameters, then check actual radial cuts over all tolerance bands."""
from fractions import Fraction

from process_chain import bounds, fields, fmt, identifier, number, pair, require
from process_radial_chart import radial_chart, removal_report
from process_standard_tolerance import placed_grade


def _dimension(row, nominal, inside, issues):
    sources = ('deviations_mm', 'grade', 'table', 'unknown_limits')
    selected = [k for k in sources if k in row]
    name = row['name']
    require(len(selected) == 1, f'{name} 的直径极限须有一种依据')
    basis, = selected
    detail = dict(name=name, nominal_mm=fmt(nominal), basis=basis)
    if basis == 'unknown_limits':
        require(row[basis] is True, '缺失极限须明确记为 true')
        issues.append(dict(kind='unknown_limits', stage=name))
        return detail, None
    if basis == 'table':
        from process_diameter_fit import zone
        check = zone(dict(method='zone', nominal=fmt(nominal), role='hole' if inside else 'shaft',
                          table=row[basis]))
        detail['table'] = check['table']
        if not check['feasible']:
            issues.append(dict(kind='unresolved_zone', stage=name, reason=check['reason']))
            return detail, None
        offsets = tuple(x/1000 for x in bounds(check['table']['expected_deviations_um']))
    elif basis == 'grade':
        offsets, detail['grade'] = placed_grade(row[basis], nominal)
    else:
        offsets = bounds(row[basis])
    size = tuple(nominal+x for x in offsets)
    require(size[0] > 0, f'{name} 的直径必须为正')
    detail.update(deviations_mm=pair(offsets), limits_mm=pair(size), width_mm=fmt(offsets[1]-offsets[0]))
    return detail, size


def _reported(row, detail, issues):
    if 'reported' not in row:
        return
    ref = row['reported']
    fields(ref, ('basis',), ('nominal_mm', 'deviations_mm', 'limits_mm', 'removal'))
    require(len(ref) > 1, '缺少工序表中的数值')
    record = detail['reported'] = dict(basis=identifier(ref['basis']))
    for key in ('nominal_mm', 'deviations_mm', 'limits_mm'):
        if key not in ref:
            continue
        raw = ref[key]
        if key == 'nominal_mm':
            value = fmt(number(raw))
        else:
            require(isinstance(raw, (tuple, list)) and len(raw) == 2, '所报偏差或极限须有两个端点')
            value = pair(map(number, raw))
        record[key] = value
        if value != detail.get(key):
            issues.append(dict(kind='reported_dimension', stage=row['name'], field=key,
                               reported=value, calculated=detail.get(key)))


def _reported_removal(ref, stage, cut, issues):
    """A card may quote nominal, limits or spread, in one declared measure."""
    fields(ref, ('measure',), ('nominal_mm', 'limits_mm', 'width_mm'))
    measure = ref['measure']
    require(measure in ('diameter', 'radial'), '工序卡上余量须声明直径或单边口径')
    require(len(ref) > 1, '缺少工序卡中的余量值')
    require('nominal_diameter_allowance_mm' in stage, '来料行不能申报切除量')
    saved = stage['reported']['removal'] = dict(measure=measure)
    values = dict(nominal_mm=stage[f'nominal_{measure}_allowance_mm'])
    if cut is not None:
        limits = 'diameter_difference_mm' if measure == 'diameter' else 'radial_stock_mm'
        values.update(limits_mm=cut[limits], width_mm=cut[f'{measure}_width_mm'])
    for field in ('nominal_mm', 'limits_mm', 'width_mm'):
        if field not in ref:
            continue
        raw = ref[field]
        if field == 'limits_mm':
            require(isinstance(raw, (list, tuple)) and len(raw) == 2, '余量限值须有两个端点')
            value = pair(map(number, raw))
        else:
            value = fmt(number(raw))
        saved[field] = value
        if field not in values:
            stage['removal_pending'] = True
        elif value != values[field]:
            issues.append(dict(kind='reported_removal', stage=stage['name'], measure=measure,
                               field=field, reported=value, calculated=values[field]))


def _prepare(rows, direct):
    require(isinstance(rows, list) and len(rows) >= 2, '至少需要两个连续直径状态')
    names = set()
    changes, offsets = [Fraction(0)], [Fraction(0)]
    for i, row in enumerate(rows):
        options = ['deviations_mm', 'table', 'grade', 'unknown_limits', 'reported']
        required = ['name']
        if direct or i == len(rows)-1:
            required.append('nominal_mm')
        if i:
            required.append('max_offset_mm')
            options.extend(('stock_mm', 'setting'))
            if not direct:
                options.extend(('diameter_allowance_mm', 'radial_allowance_mm'))
        elif not direct:
            options.append('selected_nominal_mm')
        fields(row, required, options)
        name = identifier(row['name'])
        require(name not in names, f'重复的直径状态 {name}')
        names.add(name)
        if not i:
            continue
        offset = number(row['max_offset_mm'])
        require(offset >= 0, f'{name} 轴线偏移上界不得为负')
        if 'stock_mm' in row:
            bounds(row['stock_mm'], True)
        offsets.append(offset)
        if direct:
            continue
        require(('diameter_allowance_mm' in row) != ('radial_allowance_mm' in row),
                f'{name} 须区分名义直径余量或单边余量，只给一项')
        amount = (number(row['diameter_allowance_mm']) if 'diameter_allowance_mm' in row
                  else 2*number(row['radial_allowance_mm']))
        require(amount > 0, f'{name} 名义余量须大于零')
        changes.append(amount)
    return changes, offsets


def _cleanup(before, after, offset, inside):
    """Most favorable target for a full cut. Zero stock is tangency, not cleanup."""
    if inside:
        best = (after[1]-before[0])/2
        adaptive = (after[1]-before[1])/2-offset
        worst = (after[0]-before[1])/2-offset
    else:
        best = (before[1]-after[0])/2
        adaptive = (before[0]-after[0])/2-offset
        worst = (before[0]-after[1])/2-offset
    if best <= 0:
        state = 'no_pair'
    elif adaptive <= 0:
        state = 'some_inputs_fail'
    elif worst <= 0:
        state = 'target_dependent'
    else:
        state = 'all_pairs'
    return dict(state=state, best_mm=fmt(best), worst_input_best_target_mm=fmt(adaptive),
                worst_mm=fmt(worst))


def _check_cuts(rows, sizes, surface, issues):
    """Check every known run. Never bridge a missing stage to claim a local cut."""
    cuts, run = [], []

    def finish():
        if len(run) >= 2:
            result = radial_chart(dict(kind='radial', surface=surface, units='mm', stages=run))
            cuts.extend(result['cuts'])
            issues.extend(result['issues'])
        run.clear()

    for row, size in zip(rows, sizes):
        if size is None:
            finish()
            continue
        stage = dict(name=row['name'], ideal_diameter_mm=pair(size))
        if run:
            stage['max_offset_mm'] = row['max_offset_mm']
            if 'stock_mm' in row:
                stage['stock_mm'] = row['stock_mm']
        run.append(stage)
    finish()
    return cuts


def diameter_schedule(data):
    fields(data, ('kind', 'units', 'basis', 'surface', 'stages'), ('keyseat', 'input_mode'))
    require(data['kind'] == 'diameter_schedule' and data['units'] == 'mm', '工序直径使用 mm')
    surface, rows = data['surface'], data['stages']
    require(surface in ('inner', 'outer'), '须指定内孔或外圆')
    basis = identifier(data['basis'])
    inside = surface == 'inner'
    sign = -1 if inside else 1
    mode = data.get('input_mode', 'allowances')
    require(mode in ('diameters', 'allowances'), '按各道基本直径核对，或按名义余量倒推')
    direct = mode == 'diameters'
    changes, offsets = _prepare(rows, direct)
    n = len(rows)
    if direct:
        nominal = [number(row['nominal_mm']) for row in rows]
    else:
        nominal = [None]*n
        nominal[-1] = number(rows[-1]['nominal_mm'])
        for i in range(n-1, 0, -1):
            nominal[i-1] = nominal[i]+sign*changes[i]
        if 'selected_nominal_mm' in rows[0]:
            theoretical = nominal[0]
            require(theoretical > 0, '倒推的来料直径须为正')
            nominal[0] = number(rows[0]['selected_nominal_mm'])
    require(min(nominal) > 0, '基本尺寸应为正，实心钻孔从首个已有孔开始核对')
    stages, sizes, issues = [], [], []
    for i, row in enumerate(rows):
        detail, size = _dimension(row, nominal[i], inside, issues)
        _reported(row, detail, issues)
        if 'setting' in row:
            from process_tolerance_center import compare, requests
            request = requests(row)
            if size is not None:
                check = compare(nominal[i], size, True, **request)
                detail['setting'] = check['setting']
                for issue in check['issues']:
                    issues.append(dict(kind=issue, stage=row['name']))
            else:
                detail['setting_pending'] = True
        stages.append(detail)
        sizes.append(size)
        if i:
            actual = sign*(nominal[i-1]-nominal[i])
            detail.update(nominal_diameter_allowance_mm=fmt(actual),
                          nominal_radial_allowance_mm=fmt(actual/2))
            if not direct:
                detail.update(planned_diameter_allowance_mm=fmt(changes[i]),
                              allowance_adjustment_mm=fmt(actual-changes[i]))
                if actual <= 0:
                    issues.append(dict(kind='nonpositive_nominal_allowance', after=row['name']))
        elif 'selected_nominal_mm' in row:
            detail['theoretical_nominal_mm'] = fmt(theoretical)
    cuts = _check_cuts(rows, sizes, surface, issues)
    by_name = {cut['after']: cut for cut in cuts}
    for i, (row, detail) in enumerate(zip(rows, stages)):
        if detail['name'] in by_name:
            cut = by_name[detail['name']]
            cut['cleanup'] = _cleanup(sizes[i-1], sizes[i], offsets[i], inside)
        ref = row.get('reported', {})
        if 'removal' in ref:
            _reported_removal(ref['removal'], detail, by_name.get(detail['name']), issues)
    # Do not sum extrema of adjacent cuts. A shared intermediate diameter cancels.
    offset = Fraction(0)
    for i in range(n-2, -1, -1):
        offset += offsets[i+1]
        remaining = dict(nominal_diameter_mm=fmt(sign*(nominal[i]-nominal[-1])),
                         max_offset_sum_mm=fmt(offset))
        if sizes[i] is not None and sizes[-1] is not None:
            _, total = removal_report(sizes[i], sizes[-1], offset, inside)
            remaining.update(total)
        stages[i]['to_final'] = remaining
    result = dict(kind=data['kind'], units='mm', input_mode=mode, surface=surface, basis=basis,
                  scope='ideal_cylinders_parallel_axes', stages=stages, cuts=cuts, issues=issues,
                  approved=False, released=False, applied=False)
    if 'keyseat' in data:
        from process_keyseat_transfer import check_section
        result['keyseat'] = check_section(data['keyseat'], rows, sizes, offsets, inside, issues)
    result['status'] = 'hold' if issues else 'review_only'
    return result
