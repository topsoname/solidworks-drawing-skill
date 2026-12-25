"""Two grinding faces forming one signed step in an individual fit (mm)."""
from process_chain import bounds, fields, fmt, identifier, interval_add, number, pair, require


def _oriented(sign, limits):
    return limits if sign > 0 else (-limits[1], -limits[0])


def step_repair(data, sign, rest, goal, report):
    """Both heights share an unchanged back plane. Each cut lowers its face."""
    p, n = identifier(data['positive_face']), identifier(data['negative_face'])
    require(p != n, '高差须由两个不同的面组成')
    require(('stock' in data) != ('width' in data), '修前高差区间和高差公差总宽须给其中一项')
    capacities = data['removals_mm']
    fields(capacities, (p, n))
    # g = other + sign * (H_p - H_n + cut_n - cut_p).
    inc, dec = (n, p) if sign > 0 else (p, n)
    a, b = bounds(capacities[inc])
    c, d = bounds(capacities[dec])
    require(a >= 0 and c >= 0, '两面的去料量均须非负')
    adj = a-d, b-c
    low, high = goal
    # Never sort an empty interval into a feasible one, even for sign = -1.
    left, right = _oriented(sign, (low-rest[0]-adj[1], high-rest[1]-adj[0]))
    report.update(basis=identifier(data['basis']), positive_face=p, negative_face=n,
                  increases=inc, decreases=dec, correction=pair(adj),
                  removals_mm={inc: pair((a, b)), dec: pair((c, d))},
                  allowed_stock=pair((left, right)) if left <= right else None,
                  approved=False, applied=False)
    if 'width' in data:
        width = number(data['width'])
        require(width >= 0, '修前高差公差总宽不能为负')
        x, y = left+width/2, right-width/2
        report.update(width=fmt(width), feasible=x <= y,
                      centers=pair((x, y)) if x <= y else None,
                      shortfall=fmt(max(0, x-y)))
        if x > y:
            report['reason'] = '两面允许去料量和封闭环公差不足以容纳该高差公差'
        return

    stock = bounds(data['stock'])  # Signed difference, not physical thickness.
    before = interval_add(rest, _oriented(sign, stock))
    after_min = (before[0]+a-c, before[1]+a-c)
    # After both compulsory cuts, remove only enough on one face to reach
    # the nearest target limit. The two maxima need not occur on the same part.
    max_inc = a+max(0, low-after_min[0])
    max_dec = c+max(0, after_min[1]-high)
    shortages = {inc: max(0, max_inc-b), dec: max(0, max_dec-d)}
    feasible = not any(shortages.values())
    require(feasible == (left <= stock[0] and stock[1] <= right), '高差反算与极值试修不一致')
    report.update(stock=pair(stock), before=pair(before), after_minimum=pair(after_min),
                  max_required_removal={inc: fmt(max_inc), dec: fmt(max_dec)},
                  shortfalls={face: fmt(v) for face, v in shortages.items()}, feasible=feasible)
    if not feasible:
        report['reason'] = '可去料量不足的面为' + '、'.join(f for f, v in shortages.items() if v)
        return
    after = []
    for gap in before:
        trial = gap+a-c
        add, sub = a+max(0, low-trial), c+max(0, trial-high)
        final = gap+add-sub
        require(a <= add <= b and c <= sub <= d and low <= final <= high, '逐件修配极值复核失败')
        after.append(final)
    report['after'] = pair(after)
