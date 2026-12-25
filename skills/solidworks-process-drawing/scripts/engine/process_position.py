"""Continuous axial placement of two specified piecewise conical profiles."""
from fractions import Fraction
from math import ceil, floor

from process_allowance import _profile, review_turning, turning_shoulders
from process_chain import bounds, fields, fmt, number, pair, require


def _forbidden(a, b, sign, need):
    # The two axial parameters z,y lie in a rectangle. For a cut short of
    # stock, g(z,y) < 0. This linear half-plane clips the rectangle and
    # its projection on z-y is one open interval. Equality is permissible.
    # A shared endpoint without any positive axial overlap is also allowed.
    corners = [(p[0]-q[0], sign*(p[1]-q[1])-need)
               for p, q in ((a.a, b.a), (a.b, b.a), (a.b, b.b), (a.a, b.b))]
    if all(g >= 0 for _, g in corners):
        return None
    cuts = [x for x, g in corners if g <= 0]
    for (x, g), (y, h) in zip(corners, corners[1:]+corners[:1]):
        if g*h < 0:
            cuts.append(x+(y-x)*g/(g-h))
    return min(cuts), max(cuts)


def _remaining(left, right, blocked):
    # Two open intervals that just meet can leave one valid setting.
    for start, end in sorted(blocked):
        if end <= left:
            continue
        if start >= right:
            break
        if left <= start:
            yield left, start
        left = end
        if left > right:
            return
    if left <= right:
        yield left, right


def _setting(windows, spec):
    fields(spec, ('increment_mm', 'error_mm'))
    step = number(spec['increment_mm'])
    low, high = bounds(spec['error_mm'])
    require(step > 0 and low <= 0 <= high, '轴向调节步距须为正，误差区间应包含零')
    choices, candidates = [], []
    for i, (lo, hi) in enumerate(windows):
        a, b = lo-low, hi-high
        first, last = ceil(a/step), floor(b/step)
        if first > last:
            continue
        choices.append(dict(window=i, commands_mm=pair((first*step, last*step))))
        centre = (a+b)/(2*step)
        for k in (floor(centre), ceil(centre)):
            if first <= k <= last:
                v = k*step
                candidates.append((min(v-a, b-v), -v, i))
    data = dict(increment_mm=fmt(step), error_mm=pair((low, high)), choices=choices)
    if not candidates:
        return data, None
    margin, negative, index = max(candidates)
    value = -negative
    actual = value+low, value+high
    data.update(window=index, suggested_left_mm=fmt(value), actual_left_mm=pair(actual),
                remaining_shift_mm=fmt(margin))
    return data, actual


def _minimum(values, keys):
    fields(values, keys)
    limits = {k: number(values[k]) for k in keys}
    require(all(v >= 0 for v in limits.values()), '各处所需留量不得为负')
    return limits


def _recheck(raw, part, interval, offset, end, radial, shoulder):
    check = review_turning(raw, part, interval, offset)
    require(not check['issues'] and
            all(Fraction(check['end_stock_mm'][k][0]) >= v for k, v in end.items()) and
            all(Fraction(v['axial_mm'][0]) >= shoulder for v in check['shoulders']) and
            all(Fraction(v['radial_mm'][0]) >= radial['outer' if v['rough'].startswith('outer') else 'inner']
                for v in check['sections']), '轴向位置未通过原轮廓复核')
    return check


def position(plan):
    fields(plan, ('kind', 'units', 'rough', 'finish', 'max_offset_mm', 'end_min_mm', 'radial_min_mm'),
           ('minimum_shoulder_mm', 'setting'))
    require(plan['kind'] == 'position' and plan['units'] == 'mm', '轴向定位用 mm')
    raw, part = _profile(plan['rough']), _profile(plan['finish'])
    rough, finish = raw[0], part[0]
    offset = number(plan['max_offset_mm'])
    shoulder = number(plan.get('minimum_shoulder_mm', 0))
    require(offset >= 0 and shoulder >= 0, '轴线偏移及台肩留量不得为负')
    end = _minimum(plan['end_min_mm'], ('left', 'right'))
    common = ['outer']+(['inner'] if rough['inner'] and finish['inner'] else [])
    radial = _minimum(plan['radial_min_mm'], common)
    left, right = end['left'], raw[1]-part[1]-end['right']
    pairs, unpaired = turning_shoulders(rough, finish, (0, 0), offset)
    issues, limits, blocked = [], [], []
    result = dict(kind='position', units='mm', scope='nominal_profiles', status='hold',
                  applied=False, approved=False, released=False, issues=issues, max_offset_mm=fmt(offset),
                  shoulder_limits=limits, unmatched_shoulders=unpaired, left_windows_mm=[])
    if rough['inner'] and not finish['inner']:
        issues.append(dict(kind='bore_in_solid'))
    for p in pairs:
        normal = p['normal']
        x = Fraction(p['rough_z'])-Fraction(p['finish_z'])-normal*shoulder
        if normal > 0:
            right = min(right, x)
        else:
            left = max(left, x)
        limits.append(dict(rough_after=p['rough_after'], finish_after=p['finish_after'],
                           relation='at_most' if normal > 0 else 'at_least', left_mm=fmt(x)))
    for side, sign in (('outer', 1), ('inner', -1)):
        before, after = rough[side], finish[side]
        for a in before:
            for b in after:
                interval = _forbidden(a, b, sign, radial[side]+offset)
                if interval is not None:
                    blocked.append((*interval, a.face, b.face))
    if 'minimum_shoulder_mm' in plan and (unpaired or not limits):
        issues.append(dict(kind='shoulder_mapping'))
    if left > right:
        issues.append(dict(kind='axial_conflict', lower_mm=fmt(left), upper_mm=fmt(right)))
    windows = []
    if not issues:
        result['axial_bounds_mm'] = pair((left, right))
        active = [(s, t, a, b) for s, t, a, b in blocked if s < right and t > left]
        result['excluded_open'] = [dict(rough=a, finish=b, left_mm=pair((s, t)))
                                   for s, t, a, b in active]
        windows = list(_remaining(left, right, [(s, t) for s, t, _, _ in active]))
        result['left_windows_mm'] = [pair(w) for w in windows]
        if not windows:
            issues.append(dict(kind='radial_conflict'))
    if 'setting' in plan:
        result['setting'], actual = _setting(windows, plan['setting'])
        if actual is not None:
            result['verification'] = _recheck(raw, part, actual, offset, end, radial, shoulder)
        elif windows:
            issues.append(dict(kind='no_setting'))
    if not issues:
        result['status'] = 'review_only'
    return result
