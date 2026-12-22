"""Containment and opposing cuts for solid rectangular intermediate stock."""
from itertools import permutations
from math import prod

from process_chain import bounds, fields, fmt, pair, require


_AXES = 'XYZ'


def _spans(spec):
    fields(spec, _AXES)
    return {axis: bounds(spec[axis], positive=True) for axis in _AXES}


def _orientation_limits(stock, target):
    # Necessary conditions only, using the largest stock and smallest target.
    # Minimum width, maximum point separation and volume are rotation invariant.
    big = [stock[a][1] for a in _AXES]
    small = [target[a][0] for a in _AXES]
    return [key for key, fits in (
        ('minimum_width', min(small) <= min(big)),
        ('diagonal', sum(x*x for x in small) <= sum(x*x for x in big)),
        ('volume', prod(small) <= prod(big))
    ) if not fits]


def _fixed(side, other, delta):
    lo = max(side[0], delta[1]-other[1])
    hi = min(side[1], delta[0]-other[0])
    return pair((lo, hi)) if lo <= hi else None


def _allocation(spec, delta):
    fields(spec, ('minus_mm', 'plus_mm', 'mode'))
    mode = spec['mode']
    require(mode in ('individual', 'fixed_minus', 'fixed_plus'), '需要说明两面去量的分配方式')
    minus, plus = bounds(spec['minus_mm']), bounds(spec['plus_mm'])
    require(min(minus[0], plus[0]) >= 0, '两面去量不得为负')
    lower, upper = minus[0]+plus[0], minus[1]+plus[1]
    fixed = dict(fixed_minus=_fixed(minus, plus, delta), fixed_plus=_fixed(plus, minus, delta))
    issues = []
    if delta[0] < lower:
        issues.append('below_minimum_cut')
    if delta[1] > upper:
        issues.append('above_maximum_cut')
    if not issues and mode != 'individual' and fixed[mode] is None:
        issues.append('no_common_cut')
    row = dict(mode=mode, allowed_total_mm=pair((lower, upper)),
               excess_over_minimum_mm=fmt(delta[0]-lower),
               capacity_remaining_mm=fmt(upper-delta[1]),
               fixed_minus_mm=fixed['fixed_minus'], fixed_plus_mm=fixed['fixed_plus'])
    return row, issues


def block(plan):
    fields(plan, ('kind', 'units', 'stock_mm', 'target_mm', 'stock_axes'), ('cuts',))
    require(plan['kind'] == 'block' and plan['units'] == 'mm', '仅支持毫米制实心长方体')
    stock, target = _spans(plan['stock_mm']), _spans(plan['target_mm'])
    order = plan['stock_axes']
    require(isinstance(order, str) and sorted(order) == list(_AXES), '来料轴顺序须为 XYZ 的一个排列')
    cuts = plan.get('cuts', {})
    fields(cuts, (), _AXES)
    require('cuts' not in plan or cuts, '给出两面去量时需指定方向')
    result, issues = {}, []
    for axis, source in zip(_AXES, order):
        s, t = stock[source], target[axis]
        delta = s[0]-t[1], s[1]-t[0]
        row = dict(stock_axis=source, total_mm=pair(delta))
        if delta[0] < 0:
            issues.append(dict(axis=axis, kind='too_small' if delta[1] < 0 else 'possible_shortage'))
        if axis in cuts:
            row['allocation'], errors = _allocation(cuts[axis], delta)
            for kind in errors:
                issues.append(dict(axis=axis, kind=kind))
        result[axis] = row
    candidates = [''.join(p) for p in permutations(_AXES)
                  if all(stock[s][0] >= target[a][1] for a, s in zip(_AXES, p))]
    return dict(kind='block', units='mm', scope='independent_solid_rectangular_spans',
                stock_axes=order, axes=result, unchecked_cuts=[a for a in _AXES if a not in cuts],
                size_only_orders=candidates, rotation_exclusions=_orientation_limits(stock, target),
                status='hold' if issues else 'review_only', issues=issues,
                approved=False, released=False, applied=False)
