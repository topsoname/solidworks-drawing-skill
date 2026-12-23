"""One signed linear setting shared by several worst-case dimensional requirements."""
from math import ceil, floor

from process_chain import bounds, fields, fmt, identifier, links, number, pair, require, spread


def _evaluate(span, coefficient, low, high, settings):
    a, b = (coefficient*x for x in settings)
    lo, hi = span[0]+min(a, b), span[1]+max(a, b)
    out = dict(closed=pair((lo, hi)), meets=True)
    if low is not None:
        out.update(lower_margin=fmt(lo-low), meets=lo >= low)
    if high is not None:
        out.update(upper_margin=fmt(high-hi), meets=out['meets'] and hi <= high)
    return out


def _permitted(span, k, low, high, limits):
    left, right = limits
    if k == 0:
        return limits if _evaluate(span, k, low, high, limits)['meets'] else None
    if low is not None:
        bound = (low-span[0])/k
        if k > 0:
            left = max(left, bound)
        else:
            right = min(right, bound)
    if high is not None:
        bound = (high-span[1])/k
        if k > 0:
            right = min(right, bound)
        else:
            left = max(left, bound)
    return (left, right) if left <= right else None


def linear_check(spec, name, ranges):
    """Return merged signed terms and the affine closure for one setting."""
    fields(spec, ('terms',), ('minimum', 'maximum'))
    low = number(spec['minimum']) if 'minimum' in spec else None
    high = number(spec['maximum']) if 'maximum' in spec else None
    require(low is not None or high is not None, '至少给一个封闭环极限')
    require(low is None or high is None or low <= high, '封闭环上下限倒置')
    terms, _ = links(dict(terms=spec['terms'], ranges={}))
    require(terms.keys() <= ranges.keys(), '组成环缺少范围或设定量名称不符')
    # Include the signed actual-minus-setting error once after combining shared terms.
    return terms, (spread(terms, ranges), terms.get(name, 0), low, high)


def setup_window(data):
    """Find all common settings. Do not choose, approve or write a setting."""
    fields(data, ('method', 'basis', 'setting', 'ranges', 'checks'))
    require(data['method'] == 'setup_window', '设定量核对方式无效')
    setting = data['setting']
    fields(setting, ('name', 'limits', 'error'), ('increment', 'zero', 'value'))
    name = identifier(setting['name'])
    limits = bounds(setting['limits'])
    error = bounds(setting['error'])
    trial = number(setting['value']) if 'value' in setting else None
    inc = number(setting['increment']) if 'increment' in setting else None
    require(inc is not None or 'zero' not in setting, '分度零点需要步距')
    require(inc is None or inc > 0, '分度步距须为正值')
    zero = number(setting.get('zero', 0))
    require(isinstance(data['ranges'], dict), '已知量按名称列出上下限')
    ranges = {identifier(n): bounds(v) for n, v in data['ranges'].items()}
    require(name not in ranges, '设定量不得再列入已知量')
    ranges[name] = error
    checks = data['checks']
    require(isinstance(checks, dict) and checks, '须逐项列出约束')
    rows, specs, windows, used = {}, {}, {}, set()
    for key, spec in checks.items():
        identifier(key)
        terms, values = linear_check(spec, name, ranges)
        used.update(terms)
        span, k, low, high = values
        specs[key] = values
        window = _permitted(*values, limits)
        row = dict(factor=fmt(k), at_zero=pair(span),
                   window=pair(window) if window else None)
        if low is not None:
            row['minimum'] = fmt(low)
        if high is not None:
            row['maximum'] = fmt(high)
        if trial is not None:
            row['trial'] = _evaluate(*values, (trial, trial))
        windows[key], rows[key] = window, row
    require(any(v[1] for v in specs.values()), '没有能通过设定量调整的约束')
    require(used == ranges.keys(), '有未使用的组成环')
    out = dict(method='setup_window', units='mm', basis=identifier(data['basis']),
               name=name, limits=pair(limits), error=pair(error), checks=rows,
               common=None, feasible=False, status='hold', approved=False, applied=False,
               released=False)
    if trial is not None:
        out['trial'] = dict(value=fmt(trial), inside_limits=limits[0] <= trial <= limits[1],
                            on_grid=inc is None or (trial-zero) % inc == 0,
                            failed=[key for key, r in rows.items() if not r['trial']['meets']])
    invalid = [key for key, span in windows.items() if span is None]
    if invalid:
        return dict(out, reason='single_constraint', impossible=invalid)
    a = max(w[0] for w in windows.values())
    b = min(w[1] for w in windows.values())
    out.update(at_lower=[n for n, w in windows.items() if w[0] == a],
               at_upper=[n for n, w in windows.items() if w[1] == b])
    if a > b:
        return dict(out, reason='no_intersection', gap=fmt(a-b))
    out['common'] = pair((a, b))
    if inc is not None:
        first, last = ceil((a-zero)/inc), floor((b-zero)/inc)
        out['grid'] = dict(increment=fmt(inc), zero=fmt(zero), count=max(0, last-first+1))
        if first > last:
            return dict(out, reason='no_grid_value')
        a, b = zero+inc*first, zero+inc*last
    out.update(feasible=True, usable=pair((a, b)))
    for key, values in specs.items():
        rows[key]['over_usable'] = _evaluate(*values, (a, b))
    if trial is not None:
        candidate = out['trial']
        if candidate['failed'] or not candidate['on_grid'] or not candidate['inside_limits']:
            return dict(out, reason='trial_outside')
    return dict(out, status='review_only')
