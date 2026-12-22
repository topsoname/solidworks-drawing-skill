"""Compare an independent reported result to the physical limits of a dimensional chain."""
from process_chain import bounds, fields, fmt, identifier, number, pair, require


def margins(actual, target):
    lower, upper = actual[0]-target[0], target[1]-actual[1]
    detail = dict(lower_margin=fmt(lower), upper_margin=fmt(upper), feasible=min(lower, upper) >= 0)
    messages = []
    if lower < 0:
        messages.append(f'下限不足 {fmt(-lower)}')
    if upper < 0:
        messages.append(f'上限超出 {fmt(-upper)}')
    if messages:
        detail['reason'] = '封闭环'+'，'.join(messages)
    return detail


def _with_component(other, multiplier, limits):
    if multiplier is None:
        return limits
    left, right = sorted(multiplier*x for x in limits)
    return other[0]+left, other[1]+right


def _givens(row, report, errors, span, target, coefficients, ranges, independent):
    """Replay the same chain with transcribed givens. Never edit the accepted inputs."""
    changed = {}
    printed = list(span)
    if 'ranges' in row:
        givens = row['ranges']
        require(isinstance(givens, dict) and givens, '所报已知环为空')
        require(independent, '关联量不能按独立区间重算资料的已知环')
        for name, raw in givens.items():
            require(identifier(name) in ranges, f'所报已知环 {name} 不在原链已知量中')
            other = bounds(raw)
            original = ranges[name]
            if original == other:
                continue
            # A negative net coefficient exchanges the two active endpoints.
            k = coefficients[name]
            shift = tuple(k*(other[i]-original[i]) for i in ((1, 0) if k < 0 else (0, 1)))
            printed[0] += shift[0]
            printed[1] += shift[1]
            changed[name] = dict(original=pair(original), reported=pair(other),
                                 closed_shift=pair(shift))
        if changed:
            errors.append('资料改用了已知环 '+'、'.join(changed)+' 的限值')
            report['changed_ranges'] = changed
    printed_target = target
    if 'target' in row:
        require(target is not None, '缺少原目标，无法核对所报目标')
        printed_target = bounds(row['target'])
        if printed_target != target:
            errors.append('资料改用了目标范围')
            report['changed_target'] = dict(original=pair(target), reported=pair(printed_target))
    report['givens_match'] = not changed and printed_target == target
    playback = dict(closed=pair(printed))
    if 'closed' in row:
        playback['closed_matches'] = playback['closed'] == report['closed']
    if printed_target is not None:
        meets = margins(printed, printed_target)['feasible']
        playback.update(target=pair(printed_target), calculated_meets_target=meets)
        if 'meets_target' in row:
            playback['decision_matches'] = meets == row['meets_target']
    report['as_printed'] = playback


def _marking(mark, reference, other, multiplier, target, increment, errors):
    """Keep the printed positions, even if the two deviations were interchanged."""
    fields(mark, ('nominal', 'upper', 'lower'))
    nominal, upper, lower = (number(mark[k]) for k in ('nominal', 'upper', 'lower'))
    limits = nominal+lower, nominal+upper
    detail = dict(nominal=fmt(nominal), upper=fmt(upper), lower=fmt(lower), limits=pair(limits),
                  matches=limits == reference, reversed=lower > upper)
    if detail['reversed']:
        errors.append('标注下偏差大于上偏差')
        return detail
    if not detail['matches']:
        errors.append(f'标注换算为 {pair(limits)}，与核对范围 {pair(reference)} 不符')
    if increment is not None:
        detail['on_grid'] = all(x % increment == 0 for x in limits)
        if not detail['on_grid']:
            errors.append('标注端点未落在指定步距上')
    closed = _with_component(other, multiplier, limits)
    detail['recomputed_closed'] = pair(closed)
    if target is not None:
        detail.update(margins(closed, target))
    return detail


def compare(row, result, span, target, multiplier, increment, *, coefficients, ranges, independent):
    """A proposed work interval can be narrower than the full inverse solution."""
    fields(row, ('basis',), ('component', 'closed', 'meets_target', 'ranges', 'target', 'marking'))
    label = identifier(row['basis'])
    require(('component' in row) == (multiplier is not None),
            '反算核对需给出原资料的组成环范围，正算在 ranges 中提供')
    require(len(row) > 1, '缺少待核对的范围或结论')
    report = dict(basis=label)
    errors = []
    other, reference = span, span
    if multiplier is not None:
        limits = bounds(row['component'])
        report['component'] = pair(limits)
        reference = limits
        span = _with_component(other, multiplier, limits)
        if increment is not None:
            report['on_grid'] = all(x % increment == 0 for x in limits)
            if not report['on_grid']:
                errors.append('原组成环端点未落在指定步距上')
    report['recomputed_closed'] = pair(span)
    if 'closed' in row:
        raw = row['closed']
        require(isinstance(raw, (tuple, list)) and len(raw) == 2, '原封闭环须按所报顺序给出两个极限')
        a, b = map(number, raw)
        if multiplier is None:
            reference = a, b
        report.update(closed=pair((a, b)), closed_matches=(a, b) == span)
        if a > b:
            errors.append('所报封闭环上下限颠倒')
        elif not report['closed_matches']:
            errors.append(f'所报封闭环与复算 {pair(span)} 不符')
    if target is not None:
        outcome = margins(span, target)
        report.update(lower_margin=outcome['lower_margin'], upper_margin=outcome['upper_margin'],
                      calculated_meets_target=outcome['feasible'])
        if multiplier is not None and not outcome['feasible']:
            errors.append('所报组成环代入后'+outcome['reason'])
    if 'meets_target' in row:
        claim = row['meets_target']
        require(target is not None and type(claim) is bool, '核对合格结论需给目标范围及布尔值')
        report.update(meets_target=claim, decision_matches=claim == report['calculated_meets_target'])
        if not report['decision_matches']:
            errors.append('所报结论与极限复算不符')
    if 'ranges' in row or 'target' in row:
        _givens(row, report, errors, span, target, coefficients, ranges, independent)
    if 'marking' in row:
        report['marking'] = _marking(row['marking'], reference, other, multiplier, target, increment, errors)
    if 'feasible' in result:
        result['calculated_feasible'] = result['feasible']
    if errors:
        result['feasible'] = False
        reason = label+'，'+'，'.join(errors)
        result['reason'] = '，'.join(filter(None, (result.get('reason'), reason)))
    result['reported'] = report
    return result
