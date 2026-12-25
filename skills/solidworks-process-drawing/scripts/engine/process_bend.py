"""Quarter-turn sheet development. All leg lengths reference the outside virtual sharp."""
from itertools import product

from process_chain import PI_INTERVAL, bounds, fields, fmt, identifier, number, pair, require


def _corners(development, radius, thickness):
    require(isinstance(development, dict), '须给出已选定的折弯展开依据')
    choices = ('k_factor', 'bend_allowance', 'bend_deduction')
    keys = [key for key in choices if key in development]
    require(len(keys) == 1, 'K 因子、折弯补偿和折弯扣除量须且只选一种')
    key, = keys
    fields(development, ('basis', key))
    limits = bounds(development[key])
    if key == 'k_factor':
        require(0 <= limits[0] <= limits[1] <= 1, '中性层位置超出板厚')
    rows = []
    # Every expression is affine in each input with the others held fixed.
    # Keep a common radius and thickness within a row so that shared terms cancel.
    for r, t, value, pi in product(radius, thickness, limits, PI_INTERVAL):
        setback = r+t
        turn = pi/2
        if key == 'k_factor':
            allowance = turn*(r+value*t)
        elif key == 'bend_allowance':
            allowance = value
        else:
            allowance = 2*setback-value
        require(turn*r <= allowance <= turn*setback, '展开值与等厚内外四分之一圆弧不相容')
        rows.append(dict(setback=setback, allowance=allowance,
                         deduction=2*setback-allowance, shift=allowance-setback))
    extrema = {k: (min(v[k] for v in rows), max(v[k] for v in rows)) for k in rows[0]}
    return dict(basis=identifier(development['basis']), **{key: pair(limits)}), extrema


def _minus(a, b):
    return a[0]-b[1], a[1]-b[0]


def _plus(a, b):
    return a[0]+b[0], a[1]+b[1]


def _ends(hole, sheet, field):
    axis, ends = ('length', 'ends') if field == 'along' else ('width', 'sides')
    raw = bounds(hole[field]['size'])
    far = _minus(bounds(sheet[axis]), raw)
    return (raw, far) if hole[field]['from'] == sheet[ends][0] else (far, raw)


def fold(sheet, step, holes):
    fields(step, ('feature', 'method', 'fixed_length', 'return_length', 'inner_radius', 'development'),
           ('min_bend_gap',))
    gap = number(step.get('min_bend_gap', 0))
    require(gap >= 0, '折弯切点至孔边的最小距离不能为负')
    length = bounds(sheet['length'])
    fixed = bounds(step['fixed_length'], True)
    target = bounds(step['return_length'], True)
    radius = bounds(step['inner_radius'], True)
    basis, curve = _corners(step['development'], radius, bounds(sheet['thickness']))
    deduction = curve['deduction']
    first = _minus(fixed, curve['setback'])
    second = _plus(fixed, curve['shift'])
    middle = _minus(fixed, (deduction[0]/2, deduction[1]/2))
    moving = _plus(_minus(length, fixed), deduction)
    # The return length is an acceptance band, not a second independent setting.
    permitted = target[0]+fixed[1]-deduction[0], target[1]+fixed[0]-deduction[1]
    require(first[0] > 0 and second[1] < length[0], '至少一侧没有完整折弯直段')
    require(permitted[0] <= permitted[1], '固定翼与折弯波动已超出回折翼允许范围')
    require(target[0] <= moving[0] and moving[1] <= target[1],
            f'回折翼外长不能保证，按现有固定翼及展开参数需核毛坯长度 {pair(permitted)} mm')
    positions = {}
    for name, hole in holes.items():
        x, back = _ends(hole, sheet, 'along')
        r = bounds(hole['diameter'])[1]/2
        if x[1]+r < first[0]:
            side, tip, sharp, margin = 'fixed', x, _minus(fixed, x), first[0]-x[1]-r
        else:
            require(x[0]-r > second[1], f'{name} 孔口触及或跨越折弯区')
            # x can already contain the blank length. Avoid subtracting it twice.
            side, tip = 'return', back
            sharp = _plus(_minus(x, fixed), deduction)
            margin = x[0]-r-second[1]
        require(margin >= gap, f'{name} 离折弯切点的孔边余量不足')
        positions[name] = dict(leg=side, from_tip=pair(tip), from_outer_plane=pair(sharp),
                               bend_gap_lower=fmt(margin))
    return dict(fixed_length=pair(fixed), return_length=pair(moving), required_return=pair(target),
                inner_radius=pair(radius), outer_radius=pair(curve['setback']), development=basis,
                bend_allowance=pair(curve['allowance']), bend_deduction=pair(deduction),
                first_tangent=pair(first), bend_center=pair(middle), second_tangent=pair(second),
                blank_length_for_return=pair(permitted), min_bend_gap=fmt(gap), holes=positions)
