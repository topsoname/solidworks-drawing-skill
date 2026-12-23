"""Check whether each part has a safe common setting after bounded measurements.

All inputs have independent closed bounds. One set of readings must cover every
compatible true value, every unread variable and the full setting error.
"""
from fractions import Fraction
from math import floor

from process_chain import bounds, fields, fmt, identifier, number, pair, require
from process_setup_window import linear_check, setup_window


def _observations(spec, ranges, name):
    fields(spec, ('basis', 'errors'), ('values',))
    identifier(spec['basis'])
    errors = spec['errors']
    require(isinstance(errors, dict) and errors, '须注明逐件测量的组成环和读数误差')
    require(errors.keys() <= ranges.keys() and name not in errors, '只能测量已知范围内的组成环')
    if 'values' in spec:
        values = spec['values']
        require(isinstance(values, dict) and values.keys() == errors.keys(), '各项逐件读数须齐全对应')
    return {identifier(k): bounds(v) for k, v in errors.items()}


def _reading_windows(ranges, errors):
    # As the reading increases, the possible true interval grows from one end,
    # slides at constant length, then shrinks to the other end. Every shorter
    # interval is contained in a full-length one. Test [a+t,a+t+w] only.
    windows = {}
    for key, (lo, hi) in errors.items():
        a, b = ranges[key]
        w = min(b-a, hi-lo)
        windows[key] = (a, a+w), b-a-w, a+w+lo
    return windows


def _sides(base, ranges, windows, name, fixed):
    """Lower bounds on s and on -s. Each is affine in the sliding intervals."""
    lo, hi = bounds(base['setting']['limits'])
    lower = [(None, lo, {})]
    upper = [(None, -hi, {})]
    used, immutable = set(), []
    for key, row in base['checks'].items():
        terms, (_, k, minimum, maximum) = linear_check(row, name, ranges)
        if not k:
            if fixed['checks'][key]['window'] is None:
                immutable.append(key)
            continue
        used.update(n for n, c in terms.items() if c)
        for limit, is_low in ((minimum, True), (maximum, False)):
            if limit is None:
                continue
            sign = 1 if is_low == (k > 0) else -1
            constant = sign*limit/k
            slopes = {}
            for label, c in terms.items():
                coef = -sign*c/k
                ends = ranges[label]
                if label in windows and coef:
                    ends = windows[label][0]
                    slopes[label] = coef
                constant += max(coef*x for x in ends)
            (lower if sign > 0 else upper).append((key, constant, slopes))
    require(windows.keys() <= used, '逐件读数须影响可调的尺寸链')
    return lower, upper, immutable


def _front(a, b, windows):
    """Upper-right boundary of attainable pairs (lower limit, negative upper).

    For opposed slopes start at maximum second coordinate. Increase the
    first at the least loss of the second (a continuous knapsack).
    """
    f, g = a[1], b[1]
    readings, moves = {}, []
    for label, (_, span, start) in windows.items():
        x, y = a[2].get(label, 0), b[2].get(label, 0)
        at_top = y > 0 or (y == 0 and x > 0)
        shift = span if at_top else 0
        f += x*shift
        g += y*shift
        readings[label] = start+shift
        if x*y < 0 and span:
            change = -span if at_top else span
            moves.append((-y/x, label, change, x*change, y*change))
    yield f, g, readings.copy(), None
    for _, label, change, df, dg in sorted(moves):
        yield f, g, readings.copy(), (label, change, df, dg)
        f, g = f+df, g+dg
        readings[label] += change


def _grid_gap(f, g, move, inc, zero):
    """Return a point where the pair misses two adjacent grid points.

    A gap exists when -g-inc < grid < f, strictly at both ends. The
    projection of this open strip along one linear segment is an interval.
    """
    if move is None:
        left = -g-inc
        grid = zero+(floor((left-zero)/inc)+1)*inc
        return (grid, Fraction(0)) if grid < f else None
    _, _, df, dg = move
    slack = f+g+inc
    rate = df+dg
    if max(slack, slack+rate) <= 0:
        return None
    # Retain the part with f+g+inc > 0. Both f and -g increase.
    lo = -slack/rate if slack < 0 else 0
    hi = -slack/rate if slack+rate < 0 else 1
    left, right = -g-lo*dg-inc, f+hi*df
    grid = zero+(floor((left-zero)/inc)+1)*inc
    if grid >= right:
        return None
    first = max(Fraction(0), (grid-f)/df)
    last = min(Fraction(1), (-grid-inc-g)/dg)
    return grid, (first+last)/2


def _witness(a, b, f, g, readings):
    return dict(lower_check=a[0], upper_check=b[0], lower=fmt(f), upper=fmt(-g),
                width=fmt(-g-f), readings={n: fmt(y) for n, y in readings.items()})


def _guarantee(lower, upper, windows, inc, zero):
    worst, critical, skipped = None, None, None
    for a in lower:
        for b in upper:
            for f, g, readings, move in _front(a, b, windows):
                label, dy, df, dg = move or (None, 0, 0, 0)
                if worst is None or f+g > worst:
                    worst = f+g
                    critical = _witness(a, b, f, g, readings)
                if move and f+df+g+dg > worst:
                    worst = f+df+g+dg
                    critical = _witness(a, b, f+df, g+dg, {**readings, label: readings[label]+dy})
                if inc and skipped is None and worst <= 0:
                    gap = _grid_gap(f, g, move, inc, zero)
                    if gap is not None:
                        grid, t = gap
                        if move:
                            readings[label] += dy*t
                        skipped = _witness(a, b, f+t*df, g+t*dg, readings)
                        skipped['bracketing_grid'] = pair((grid, grid+inc))
    if worst > 0:
        return dict(guaranteed=False, reason='no_common_setting', critical=critical)
    if skipped:
        return dict(guaranteed=False, reason='between_grid_points', critical=critical,
                    grid_conflict=skipped)
    return dict(guaranteed=True, critical=critical)


def _current(base, ranges, errors, values):
    possible, conflicts = dict(base['ranges']), []
    for key, (lo, hi) in errors.items():
        read = number(values[key])
        a, b = ranges[key]
        ends = max(a, read-hi), min(b, read-lo)
        if ends[0] > ends[1]:
            conflicts.append(key)
        possible[key] = pair(ends)
    if conflicts:
        return dict(status='hold', reason='inconsistent_readings', conflicts=conflicts, released=False)
    return dict(setup_window(dict(base, ranges=possible)), conditional_ranges=possible)


def observed_setting(data):
    """Test the whole input range and, optionally, the current readings separately."""
    fields(data, ('method', 'basis', 'setting', 'ranges', 'checks', 'observation'))
    require(data['method'] == 'observed_setting', '逐件测量设定方式无效')
    base = {k: v for k, v in data.items() if k != 'observation'}
    base['method'] = 'setup_window'
    fixed = setup_window(base)
    setting = data['setting']
    require('value' not in setting, '固定候选值请单独用 setup_window 核对')
    name = fixed['name']
    ranges = {k: bounds(v) for k, v in base['ranges'].items()}
    ranges[name] = bounds(setting['error'])
    spec = data['observation']
    errors = _observations(spec, ranges, name)
    windows = _reading_windows(ranges, errors)
    lower, upper, immutable = _sides(base, ranges, windows, name, fixed)
    out = dict(method='observed_setting', units='mm', basis=base['basis'],
               measurement_basis=spec['basis'], name=name, fixed=fixed,
               status='hold', released=False, applied=False, approved=False)
    if 'values' in spec:
        out['current'] = _current(base, ranges, errors, spec['values'])
    if immutable:
        return dict(out, guaranteed=False, reason='independent_failure', impossible=immutable)
    inc = number(setting['increment']) if 'increment' in setting else None
    out.update(_guarantee(lower, upper, windows, inc, number(setting.get('zero', 0))))
    if out['guaranteed'] and out.get('current', {}).get('status') != 'hold':
        out['status'] = 'review_only'
    return out
