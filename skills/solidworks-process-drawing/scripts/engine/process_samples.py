"""Preliminary I-MR, Xbar-R or Xbar-S screening from actual readings in supplied order."""
from fractions import Fraction

from process_chain import bounds, fields, fmt, identifier, number, pair, require, sqrt_interval
from process_statistics import capability
from process_s_chart import s_chart

# Factors in thousandths for n=2..10. See references/evidence.md for both tables.
# Columns are d2 (MIT), A2, D3 and D4 (NIST). Keep differing D4 values visible.
_FACTORS = {
    2: (1128, 1880, 0, 3267), 3: (1693, 1023, 0, 2575),
    4: (2059, 729, 0, 2282), 5: (2326, 577, 0, 2115),
    6: (2534, 483, 0, 2004), 7: (2704, 419, 76, 1924),
    8: (2847, 373, 136, 1864), 9: (2970, 337, 184, 1816),
    10: (3078, 308, 223, 1777),
}
_OTHER_D4 = {3: Fraction(2574, 1000), 5: Fraction(2114, 1000)}


def _observations(data):
    single = 'individuals_mm' in data
    require(single != ('groups_mm' in data), '须选取按时间记录的单值或等大子组')
    rows = data['individuals_mm' if single else 'groups_mm']
    require(isinstance(rows, list) and rows, '需给出至少一次观测或一组数据')
    require('baseline' in data or len(rows) >= 2, '未给历史基准时至少需要两次观测或两组数据')
    method = data.get('chart', 'I-MR' if single else 'Xbar-R')
    if single:
        require(method == 'I-MR', '单值只可用 I-MR')
        return method, [[number(x)] for x in rows]
    require(method in ('Xbar-R', 'Xbar-S'), '子组须指定 Xbar-R 或 Xbar-S')
    require(all(isinstance(row, list) and len(row) == len(rows[0]) for row in rows)
            and len(rows[0]) >= 2, '每组须有相同数量且至少两个读数')
    require(method == 'Xbar-S' or len(rows[0]) in _FACTORS, '极差图每组须有 2 至 10 个读数')
    return method, [list(map(number, row)) for row in rows]


def _reported(spec, means, ranges, start, variances):
    """Check decimal round-to-nearest consistency. Keep ties on either side."""
    optional = ('means_mm', 'ranges_mm') + (('std_mm',) if variances else ())
    fields(spec, ('resolution_mm',), optional)
    step = number(spec['resolution_mm'])
    require(step > 0 and len(spec) > 1, '需给出汇总值和正的报数步距')
    mismatches = []
    for key, values, index in [('means_mm', means, 1), ('ranges_mm', ranges, start),
                               ('std_mm', variances, 1)]:
        if key not in spec:
            continue
        given = spec[key]
        require(isinstance(given, list) and len(given) == len(values), f'{key} 项数与原始记录不符')
        for i, (raw, exact) in enumerate(zip(given, values), index):
            shown = number(raw)
            if key == 'std_mm':
                low, high = max(0, shown-step/2), shown+step/2
                ok = shown >= 0 and low**2 <= exact <= high**2
                computed = pair(sqrt_interval(exact))
            else:
                ok = abs(shown-exact)*2 <= step and (key != 'ranges_mm' or shown >= 0)
                computed = fmt(exact)
            if shown % step or not ok:
                mismatches.append(dict(field=key, index=i, reported=fmt(shown), computed=computed))
    return dict(resolution_mm=fmt(step), mismatches=mismatches)


def _reported_limits(spec, chart, deviation):
    """Keep lower and upper labels in their supplied order, including reversed ones."""
    spread = 'std_mm' if deviation else 'range_mm'
    fields(spec, ('resolution_mm',), ('mean_mm', spread))
    step = number(spec['resolution_mm'])
    require(step > 0 and len(spec) > 1, '需给出原表控制限和正的报数步距')
    require('unavailable' not in chart, '离散量为零，不能核对所报控制限')
    targets = {'mean_mm': (chart['lcl_mm'], chart['ucl_mm'])}
    if deviation:
        targets[spread] = chart['std_lcl_mm'], chart['std_ucl_mm']
    else:
        targets[spread] = [(s, s) for s in chart['range_limits_mm']]
    mismatches = []
    for key, limits in targets.items():
        if key not in spec:
            continue
        raw = spec[key]
        require(isinstance(raw, list) and len(raw) == 2, '请依次给出原表的下限、上限')
        values = list(map(number, raw))
        reason = None
        if values[0] > values[1]:
            reason = 'reversed_limits'
        elif key == spread and values[0] < 0:
            reason = 'negative_dispersion'
        elif any(v % step or v+step/2 < Fraction(lo) or v-step/2 > Fraction(hi)
                 for v, (lo, hi) in zip(values, limits)):
            reason = 'check_values_or_rounding'
        if reason:
            mismatches.append(dict(field=key, reason=reason, reported=pair(values),
                                   computed=[list(v) for v in limits]))
    return dict(resolution_mm=fmt(step), mismatches=mismatches)


def _baseline(spec, n, diameter, deviation):
    """Historical means and spreads are never treated as new raw measurements."""
    summary = 'mean_std_mm' if deviation else 'mean_range_mm'
    column = 'std_mm' if deviation else 'ranges_mm'
    common = ('reference', 'subgroup_size')
    detailed = isinstance(spec, dict) and 'means_mm' in spec
    needed = ('means_mm', column) if detailed else ('center_mm', summary)
    fields(spec, (*common, *needed), ('tail_mm',))
    reference = identifier(spec['reference'])
    require(type(spec['subgroup_size']) is int and spec['subgroup_size'] == n,
            '历史控制限与本次子组大小不同')
    if detailed:
        means, spreads = spec['means_mm'], spec[column]
        require(n > 1 and isinstance(means, list) and isinstance(spreads, list)
                and len(means) == len(spreads) >= 2, '须给同一批历史子组逐组对应的均值和离散量')
        means, spreads = list(map(number, means)), list(map(number, spreads))
        require(min(spreads) >= 0 and (not diameter or min(means) > 0), '历史子组统计量无效')
        center, spread = sum(means)/len(means), sum(spreads)/len(spreads)
    else:
        center, spread = number(spec['center_mm']), number(spec[summary])
    require(spread > 0, '历史平均标准差须为正值' if deviation else '历史平均极差须为正值')
    raw = spec.get('tail_mm', [])
    require(isinstance(raw, list) and len(raw) <= 7, '只需提供紧邻本次的至多七个历史均值或单值')
    tail = list(map(number, raw))
    require(not diameter or min([center, *tail]) > 0, '历史直径须为正值')
    return reference, center, spread, tail


def _zones(tail, means, n, center, sigma):
    """Only windows ending in new observations. Three-sigma checks are separate."""
    stream = tail+means
    events = []
    for window, count, level in ((3, 2, 2), (5, 4, 1), (8, 8, 0)):
        threshold = (level*sigma)**2/n
        for end in range(max(len(tail)+1, window), len(stream)+1):
            values = stream[end-window:end]
            for sign, side in ((1, 'upper'), (-1, 'lower')):
                hits = sum(sign*(x-center) > 0 and (x-center)**2 > threshold for x in values)
                if hits >= count:
                    events.append(dict(end=end-len(tail), side=side, window=window,
                                       required=count, hits=hits, sigma_multiple=level,
                                       from_history=max(0, window+len(tail)-end)))
    return sorted(events, key=lambda row: row['end'])


def _charts(means, ranges, n, start, baseline):
    """Use the squared point distance for decisions, independent of displayed rounding."""
    k = max(2, n)
    d2, a2, d3, d4 = (Fraction(x, 1000) for x in _FACTORS[k])
    if baseline:
        reference, center, rbar, tail = baseline
    else:
        center, rbar, tail = sum(means)/len(means), sum(ranges)/len(ranges), []
    sigma = rbar/d2
    alternate = _OTHER_D4.get(k, d4)
    result = dict(center_mm=fmt(center), mean_range_mm=fmt(rbar), sigma_mm=fmt(sigma),
                  factors=dict(d2=fmt(d2), D3=fmt(d3), D4=fmt(d4), reference='NIST_R_MIT_d2'),
                  range_observations=len(ranges), range_start=start, mean_signals=[], range_signals=[],
                  mean_sensitive=[], range_sensitive=[], preliminary=not baseline)
    if baseline:
        result.update(reference=reference, prior_points=len(tail))
    if not rbar:
        result['unavailable'] = 'zero_mean_range'
        return result, center, sigma
    squared = (3*sigma)**2/n
    a, b = sqrt_interval(squared)
    result.update(lcl_mm=pair((center-b, center-a)), ucl_mm=pair((center+a, center+b)),
                  range_limits_mm=pair((d3*rbar, d4*rbar)))
    if n > 1:
        result['factors']['A2_table'] = fmt(a2)
    if alternate != d4:
        result['factors']['D4_MIT'] = fmt(alternate)
    for i, x in enumerate(means, 1):
        exceeds = (x-center)**2 > squared
        if exceeds:
            result['mean_signals'].append(i)
        if n > 1 and exceeds != (abs(x-center) > a2*rbar):
            result['mean_sensitive'].append(i)
    for i, r in enumerate(ranges, start):
        if not d3*rbar <= r <= d4*rbar:
            result['range_signals'].append(i)
        if (r > d4*rbar) != (r > alternate*rbar):
            result['range_sensitive'].append(i)
    return result, center, sigma


def _capability(data, limits, center, sigma, issues):
    spec = data['capability']
    assumptions = ('stable', 'normal', 'independent_samples')
    fields(spec, (*assumptions, 'sufficient_data'))
    require(type(spec['sufficient_data']) is bool, '样本充分性须明确给出布尔值')
    unmet = issues[:] if spec['sufficient_data'] else [*issues, 'sufficient_data']
    flags = {k: spec[k] for k in assumptions}
    first = capability(flags, limits, center, sigma[0]**2, unmet=unmet)
    if sigma[0] != sigma[1] and first['status'] == 'estimate_only':
        other = capability(flags, limits, center, sigma[1]**2)
        for key in ('cp', 'cpl', 'cpu', 'cpk'):
            values = [*map(Fraction, first[key]), *map(Fraction, other[key])]
            first[key] = pair((min(values), max(values)))
    return first


def screen(data, limits, *, diameter=False):
    fields(data, (), ('individuals_mm', 'groups_mm', 'reported', 'capability', 'baseline', 'weco',
                      'chart', 'reported_limits'))
    weco = data.get('weco', False)
    require(type(weco) is bool, '附加判异规则 weco 须明确使用布尔值')
    method, rows = _observations(data)
    deviation = method == 'Xbar-S'
    n = len(rows[0])
    baseline = _baseline(data['baseline'], n, diameter, deviation) if 'baseline' in data else None
    start = 1 if n > 1 or (baseline and baseline[3]) else 2
    means = [sum(row)/n for row in rows]
    if n > 1:
        ranges = [max(row)-min(row) for row in rows]
    else:
        stream = baseline[3][-1:] + means if start == 1 else means
        ranges = [abs(b-a) for a, b in zip(stream, stream[1:])]
    variances = []
    if deviation:
        variances = [sum((x-m)**2 for x in row)/(n-1) for row, m in zip(rows, means)]
        chart, center, sigma = s_chart(means, variances, n, baseline)
    else:
        chart, center, exact = _charts(means, ranges, n, start, baseline)
        sigma = exact, exact
    if baseline and 'means_mm' in data['baseline']:
        chart['historical_groups'] = len(data['baseline']['means_mm'])
    if weco and not chart.get('unavailable'):
        tail = baseline[3] if baseline else []
        events = _zones(tail, means, n, center, sigma[1])
        chart['zone_events'] = events
        if sigma[0] != sigma[1]:
            possible = _zones(tail, means, n, center, sigma[0])
            if possible != events:
                chart['zone_sensitive'] = [r for r in possible if r not in events]
    values = [x for row in rows for x in row]
    require(not diameter or min(values) > 0, '实测直径须为正值')
    result = dict(units='mm', method='samples', chart=method,
                  subgroup_size=n, observations=len(values), groups=len(rows),
                  observed_mm=pair((min(values), max(values))), mean_mm=fmt(sum(values)/len(values)),
                  means_mm=list(map(fmt, means)), ranges_mm=list(map(fmt, ranges)),
                  screening=chart, specification_mm=None, outside_spec=None,
                  stability_verified=False, released=False)
    if deviation:
        result['std_mm'] = [pair(sqrt_interval(v)) for v in variances]
    issues = []
    if limits is not None:
        lo, hi = limits
        outside = [dict(group=i, member=j, value_mm=fmt(x),
                        side='lower' if x < lo else 'upper',
                        excess_mm=fmt(lo-x if x < lo else x-hi))
                   for i, row in enumerate(rows, 1) for j, x in enumerate(row, 1)
                   if not lo <= x <= hi]
        result.update(specification_mm=pair(limits), outside_spec=outside)
    if 'reported' in data:
        result['reported'] = _reported(data['reported'], means, ranges, start, variances)
        if result['reported']['mismatches']:
            issues.append('reported_mismatch')
    if 'reported_limits' in data:
        result['reported_limits'] = _reported_limits(data['reported_limits'], chart, deviation)
        if result['reported_limits']['mismatches']:
            issues.append('reported_limits_mismatch')
    if chart.get('unavailable'):
        issues.append(chart['unavailable'])
    for key in ('mean_signals', 'range_signals', 'mean_sensitive', 'range_sensitive',
                'std_signals', 'std_sensitive', 'zone_events', 'zone_sensitive'):
        if chart.get(key):
            issues.append(key)
    if 'capability' in data:
        require(not baseline, '本次过程能力须另按当前原始样本估算，不套用历史控制限')
        result['capability'] = _capability(data, limits, center, sigma, issues)
    if result['outside_spec']:
        issues.append('outside_spec')
    result.update(status='hold' if issues else 'review_only', issues=issues)
    return result


def samples(data):
    params = data.copy()
    require(params.pop('method', None) == 'samples', '请指定尺寸抽样复核')
    limits = bounds(params.pop('limits_mm')) if 'limits_mm' in params else None
    return screen(params, limits)
