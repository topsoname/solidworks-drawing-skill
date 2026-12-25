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


def _reported(row, detail, size, issues):
    if 'reported' not in row:
        return
    ref = row['reported']
    keys = ('nominal_mm', 'deviations_mm', 'limits_mm', 'radius_limits_mm', 'width_mm')
    fields(ref, ('basis',), (*keys, 'removal'))
    require(len(ref) > 1, '缺少工序表中的数值')
    record = detail['reported'] = dict(basis=identifier(ref['basis']))
    for key in keys:
        if key not in ref:
            continue
        raw = ref[key]
        if key in ('nominal_mm', 'width_mm'):
            value = fmt(number(raw))
        else:
            require(isinstance(raw, (tuple, list)) and len(raw) == 2, '所报偏差或极限须有两个端点')
            value = pair(map(number, raw))
        record[key] = value
        if key == 'radius_limits_mm':
            detail['diameter_from_reported_radius_mm'] = pair(2*number(x) for x in raw)
            if size is not None:
                detail[key] = pair(x/2 for x in size)
        if key not in detail:
            detail['dimension_pending'] = True
        elif value != detail[key]:
            issues.append(dict(kind='reported_dimension', stage=row['name'], field=key,
                               reported=value, calculated=detail[key]))
    if 'radius_limits_mm' in record and 'limits_mm' in record:
        diameter = detail['diameter_from_reported_radius_mm']
        if diameter != record['limits_mm']:
            detail['conflicting_limits'] = [
                end for end, x, y in zip(('lower','upper'),diameter,record['limits_mm']) if x!=y]


def _corresponding_limits(before, after, inside):
    """Differences at matching endpoints of two tables. No axis offset or stock promise."""
    small, large = (before, after) if inside else (after, before)
    lower, upper = (y-x for x, y in zip(small, large))
    lo, hi = sorted((lower, upper))
    return dict(lower_to_lower_diameter_mm=fmt(lower), upper_to_upper_diameter_mm=fmt(upper),
                diameter_difference_mm=pair((lo, hi)), diameter_width_mm=fmt(hi-lo),
                radial_half_difference_mm=pair((lo/2, hi/2)), radial_width_mm=fmt((hi-lo)/2))


def _removal_values(cut, measure, method):
    independent = method == 'independent'
    source = cut if independent else cut['corresponding_limits']
    key = 'diameter_difference_mm' if measure == 'diameter' else (
        'radial_stock_mm' if independent else 'radial_half_difference_mm')
    return dict(limits_mm=source[key], width_mm=source[f'{measure}_width_mm'])


def _reported_removal(ref, stage, cut, issues):
    """Compare a card in its own convention. Keep physical checks on independent limits."""
    keys = ('nominal_mm', 'limits_mm', 'width_mm')
    fields(ref, ('measure',), (*keys, 'convention'))
    measure = ref['measure']
    require(measure in ('diameter', 'radial'), '工序卡上余量须声明直径或单边口径')
    convention = ref.get('convention', 'independent')
    require(convention in ('independent', 'corresponding_limits'), '未识别的余量极限算法')
    require(any(k in ref for k in keys), '缺少工序卡中的余量值')
    require('nominal_diameter_allowance_mm' in stage, '来料行不能申报切除量')
    saved = stage['reported']['removal'] = dict(measure=measure)
    if 'convention' in ref:
        saved['convention'] = convention
    values = dict(nominal_mm=stage[f'nominal_{measure}_allowance_mm'])
    comparison = stage['removal_comparison'] = dict(convention=convention, calculated=values)
    if cut is not None:
        values.update(_removal_values(cut, measure, convention))
    mismatch = False
    for field in keys:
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
            mismatch = True
            issues.append(dict(kind='reported_removal', stage=stage['name'], measure=measure,
                               field=field, reported=value, calculated=values[field]))
    if mismatch and cut is not None:
        other = 'corresponding_limits' if convention == 'independent' else 'independent'
        alternate = dict(nominal_mm=values['nominal_mm'], **_removal_values(cut, measure, other))
        if all(saved[k] == alternate[k] for k in keys if k in saved):
            comparison['possible_convention'] = other


def _card_arithmetic(stages, offsets, inside):
    """Trace a disagreement back to the printed diameter endpoints.

    Recomputing a card using its own numbers can explain several mismatches,
    but never changes the independent size limits, cut checks or hold status.
    """
    for i, stage in enumerate(stages):
        ref = stage.get('reported', {})
        if 'limits_mm' not in ref:
            continue
        raw = tuple(map(Fraction, ref['limits_mm']))
        facts = {}
        if raw[0] <= 0 or raw[0] > raw[1]:
            stage['card_arithmetic'] = dict(invalid_limits_mm=ref['limits_mm'])
            continue
        if 'limits_mm' in stage and stage['limits_mm'] != ref['limits_mm']:
            control = tuple(map(Fraction, stage['limits_mm']))
            delta = [x-y for x, y in zip(raw, control)]
            facts.update(printed_minus_control_mm=pair(delta),
                         below_lower_mm=fmt(max(0, -delta[0])),
                         above_upper_mm=fmt(max(0, delta[1])))
        width = fmt(raw[1]-raw[0])
        if 'width_mm' in ref and (ref['width_mm'] != width or 'printed_minus_control_mm' in facts):
            facts['width'] = dict(from_limits_mm=width, reported_mm=ref['width_mm'],
                                  matches_card=ref['width_mm'] == width)
        if 'deviations_mm' in ref and 'nominal_mm' in ref:
            from_offsets = pair(Fraction(ref['nominal_mm'])+Fraction(x) for x in ref['deviations_mm'])
            if from_offsets != ref['limits_mm']:
                facts['from_nominal_and_deviations_mm'] = from_offsets
        previous = stages[i-1].get('reported', {}) if i else {}
        declared = ref.get('removal', {})
        if ('limits_mm' in previous and previous['basis'] == ref['basis']
                and ('limits_mm' in declared or 'width_mm' in declared)):
            before = tuple(map(Fraction, previous['limits_mm']))
            if 0 < before[0] <= before[1]:
                method = declared.get('convention', 'independent')
                measure = declared['measure']
                _, cut = removal_report(before, raw, offsets[i], inside)
                cut['corresponding_limits'] = _corresponding_limits(before, raw, inside)
                values = _removal_values(cut, measure, method)
                printed = {k: declared[k] for k in values if k in declared}
                match = all(values[k] == v for k, v in printed.items())
                if not match or facts or stages[i-1].get('limits_mm') != previous['limits_mm']:
                    check = dict(before=stages[i-1]['name'], measure=measure, convention=method,
                                 from_limits=values, reported=printed, matches_card=match)
                    if measure == 'radial' and method == 'independent':
                        check['max_offset_mm'] = fmt(offsets[i])
                    facts['removal'] = check
        if facts:
            stage['card_arithmetic'] = facts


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


def _neighbouring_rows(stages, cuts):
    """Find exact adjacent-row matches. Never move a value or resolve an issue."""
    runs = []
    for field in ('width_mm', 'removal.limits_mm'):
        group = None
        previous = None
        for i, stage in enumerate(stages):
            ref = stage.get('reported', {})
            if field == 'width_mm':
                value = ref.get(field)
                context = {}
                candidates = [s.get(field) for s in stages[max(0,i-1):i+2]]
            else:
                removal = ref.get('removal', {})
                value = removal.get('limits_mm')
                if value is None or 'possible_convention' in stage.get('removal_comparison', {}):
                    continue
                context = dict(measure=removal['measure'],
                               convention=removal.get('convention', 'independent'))
                candidates = []
                for s in stages[max(0,i-1):i+2]:
                    cut = cuts.get(s['name'])
                    candidates.append(None if cut is None else _removal_values(
                        cut, context['measure'], context['convention'])['limits_mm'])
            here = min(i,1)
            if value is None or candidates[here] is None or value == candidates[here]:
                continue
            matches = [j-here for j,x in enumerate(candidates) if x == value]
            if len(matches) != 1:
                continue
            shift, = matches
            match = dict(field=field, basis=ref['basis'], offset=shift, **context)
            if previous != (i-1, match):
                group = dict(match, rows=[])
            group['rows'].append(dict(reported_at=stage['name'], equal_to=stages[i+shift]['name'],
                                      value=value))
            if len(group['rows']) == 2:
                runs.append(group)
            previous = (i, match)
    return runs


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
        _reported(row, detail, size, issues)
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
            cut['corresponding_limits'] = _corresponding_limits(sizes[i-1], sizes[i], inside)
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
            remaining['corresponding_limits'] = _corresponding_limits(sizes[i], sizes[-1], inside)
        stages[i]['to_final'] = remaining
    result = dict(kind=data['kind'], units='mm', input_mode=mode, surface=surface, basis=basis,
                  scope='ideal_cylinders_parallel_axes', stages=stages, cuts=cuts, issues=issues,
                  approved=False, released=False, applied=False)
    if issues:
        _card_arithmetic(stages, offsets, inside)
        alignment = _neighbouring_rows(stages, by_name)
        if alignment:
            result['adjacent_matches'] = alignment
    if 'keyseat' in data:
        from process_keyseat_transfer import check_section
        result['keyseat'] = check_section(data['keyseat'], rows, sizes, offsets, inside, issues)
    result['status'] = 'hold' if issues else 'review_only'
    return result
