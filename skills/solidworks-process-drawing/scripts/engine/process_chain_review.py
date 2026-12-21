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


def compare(row, result, span, target, multiplier, increment):
    """A proposed work interval can be narrower than the full inverse solution."""
    fields(row, ('basis',), ('component', 'closed', 'meets_target'))
    label = identifier(row['basis'])
    require(('component' in row) == (multiplier is not None),
            '反算核对需给出原资料的组成环范围，正算在 ranges 中提供')
    require(len(row) > 1, '缺少待核对的范围或结论')
    report = dict(basis=label)
    errors = []
    if multiplier is not None:
        limits = bounds(row['component'])
        report['component'] = pair(limits)
        left, right = sorted(multiplier*x for x in limits)
        span = span[0]+left, span[1]+right
        if increment is not None:
            report['on_grid'] = all(x % increment == 0 for x in limits)
            if not report['on_grid']:
                errors.append('原组成环端点未落在指定步距上')
    report['recomputed_closed'] = pair(span)
    if 'closed' in row:
        raw = row['closed']
        require(isinstance(raw, (tuple, list)) and len(raw) == 2, '原封闭环须按所报顺序给出两个极限')
        a, b = map(number, raw)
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
    if 'feasible' in result:
        result['calculated_feasible'] = result['feasible']
    if errors:
        result['feasible'] = False
        reason = label+'，'+'，'.join(errors)
        result['reason'] = '，'.join(filter(None, (result.get('reason'), reason)))
    result['reported'] = report
    return result
