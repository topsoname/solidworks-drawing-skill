"""One measured assembly at a time. These checks do not imply interchangeability."""
from process_chain import bounds, fields, fmt, identifier, links, number, pair, require, spread


def _repair(data, sign, rest, goal, report):
    """Only the chosen link is shortened. Each assembly can need a different cut."""
    lo, hi = rest
    low, high = goal
    least = number(data['min_removal'])
    require(least >= 0, '修配时的最低去料量不能为负')
    require(('width' in data) != ('stock' in data), '修前公差宽度和现有备料区间须给其中一项')
    # Transform to bounds on the final length of the fitted link. In either
    # orientation it must go down, and it must never need to go up.
    if sign > 0:
        required_low = low-lo
        allowed_high = high-hi
    else:
        required_low = hi-high
        allowed_high = lo-low
    if 'width' in data:
        width = number(data['width'])
        require(width >= 0, '修前公差宽度不能为负')
        a = required_low+least
        b = a+width
    else:
        a, b = bounds(data['stock'], True)
    require(a > 0, '推算的修配件厚度不为正，请核对方向或提供实际备料区间')
    uncut = (lo+a, hi+b) if sign > 0 else (lo-b, hi-a)
    most = max(least, b-allowed_high)
    report.update(stock=pair((a, b)), before=pair(uncut), min_removal=fmt(least),
                  max_required_removal=fmt(most), capacity_checked='max_removal' in data,
                  effect='decrease' if sign > 0 else 'increase')
    reasons = []
    if a-least < required_low:
        reasons.append('按最低去料量加工仍有组合需要补料')
    if a <= least or allowed_high <= 0:
        reasons.append('有组合会切尽修配件')
    if 'max_removal' in data:
        capacity = number(data['max_removal'])
        require(capacity >= least, '可用最大去料量小于最低去料量')
        report['max_removal'] = fmt(capacity)
        if capacity < most:
            reasons.append('可用去料量不足')
    report['feasible'] = not reasons
    if reasons:
        report['reason'] = '，'.join(reasons)
        return
    # Apply only the minimum extra cut needed to reach the allowable range.
    x, y = (u-sign*least for u in uncut)
    adjusted = (min(x, high), min(y, high)) if sign > 0 else (max(x, low), max(y, low))
    require(low <= adjusted[0] <= adjusted[1] <= high, '修配后极值复核失败')
    report['after'] = pair(adjusted)


def fit(data):
    base = ('method', 'terms', 'ranges', 'target', 'link')
    require(isinstance(data, dict), '需要修配或垫片分组参数')
    mode = data.get('method')
    if mode == 'samples':
        from process_samples import samples
        return samples(data)
    if mode == 'sine_bar':
        from process_sine_bar import sine_bar
        return sine_bar(data)
    if mode == 'zone':
        from process_diameter_fit import zone
        return zone(data)
    if mode == 'key_width':
        from process_diameter_fit import key_width
        return key_width(data)
    if mode == 'limits':
        from process_diameter_fit import limits
        return limits(data)
    if mode == 'die_span':
        from process_die_span import die_span
        return die_span(data)
    if mode == 'step_repair':
        fields(data, (*base, 'basis', 'positive_face', 'negative_face', 'removals_mm'),
               ('stock', 'width'))
    elif mode == 'repair':
        fields(data, (*base, 'min_removal'), ('width', 'stock', 'max_removal'))
    else:
        require(mode == 'shims', '只支持正弦规、尺寸抽样、单个公差带、平键与槽宽、孔轴配合、冲裁刃口、单环或压板修配、逐件选择垫片')
        fields(data, base, ('width', 'groups', 'measurement'))
    coefficients, ranges = links(data)
    chosen = identifier(data['link'])
    sign = coefficients.pop(chosen, None)
    require(sign in (-1, 1) and (sign < 0 or mode != 'shims'), '须为单一可修配长度或减环垫片')
    require(set(ranges) == set(coefficients), '调整件以外的组成环须逐一给定')
    goal = bounds(data['target'])
    rest = spread(coefficients, ranges)
    result = dict(method=mode, link=chosen, coefficient=int(sign), units='mm', other_links=pair(rest),
                  target=pair(goal), individual_fit=True, released=False)
    if mode == 'step_repair':
        from process_step_repair import step_repair
        step_repair(data, sign, rest, goal, result)
    elif mode == 'repair':
        _repair(data, sign, rest, goal, result)
    else:
        from process_shim_selection import shims
        shims(data, rest, goal, result)
    result['status'] = 'review_only' if result['feasible'] else 'hold'
    return result
