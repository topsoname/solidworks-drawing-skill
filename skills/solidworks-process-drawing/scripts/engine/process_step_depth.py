"""Reconcile a flat end stop with a stepped entry and the back of one plate."""
from itertools import product
from math import ceil

from process_chain import bounds, fields, fmt, number, pair, require


def _measure(row, allowed):
    fields(row, ('basis', 'value_mm'))
    basis = row['basis']
    require(basis in allowed, f'深度或高度的量取方式应为 {allowed} 之一')
    span = bounds(row['value_mm'])
    require(span[0] >= 0, '深度、剩厚和切出量按非负距离输入')
    return basis, span


def _span(values):
    values = tuple(values)
    return min(values), max(values)


def _depth_limits(basis, limits, plate, start):
    lo, hi = limits
    if basis == 'back':
        return plate-hi, plate-lo
    base = {'top': 0, 'entry': start, 'exit': plate}[basis]
    return base+lo, base+hi


def _common(windows):
    a, b = max(x for x, y in windows), min(y for x, y in windows)
    return pair((a, b)) if a <= b else None


def _passes(depths, limit):
    require(limit > 0, '单次轴向增量上限须为正')
    if depths[0] <= 0:
        return None
    least, most = (ceil(d/limit) for d in depths)
    # At a multiple of the limit the last pass is full, never zero.
    last = pair(d-(least-1)*limit for d in depths) if least == most else None
    return dict(limit_mm=fmt(limit), minimum_count=[least, most],
                last_if_full_first_mm=last)


def step_depth(spec):
    fields(spec, ('method', 'units', 'thickness_mm', 'entry', 'target', 'cut'),
           ('max_stepdown_mm',))
    require(spec['method'] == 'step_depth' and spec['units'] == 'mm', '台阶深度按毫米核对')
    thickness = bounds(spec['thickness_mm'], True)
    level, location = _measure(spec['entry'], ('top', 'back'))
    control, allowed = _measure(spec['target'], ('top', 'entry', 'back', 'exit'))
    mode, observed = _measure(spec['cut'], ('top', 'entry'))
    through = control == 'exit'
    entries, local_walls = [], []
    fixed, rezeroed = [], []
    travel, global_depth, back = [], [], []
    out = False
    # All quantities are affine in independent inputs. Keep the same plate
    # and the same entry in both the actual and the permitted end position.
    for plate, dim in product(set(thickness), set(location)):
        start = dim if level == 'top' else plate-dim
        require(0 <= start < plate, '入口须在最高面与背面之间且有剩余材料')
        entries.append(start)
        local_walls.append(plate-start)
        a, b = _depth_limits(control, allowed, plate, start)
        require(a > start and (through or b < plate),
                '盲切范围须在入口与背面之间，穿透应给出切出范围')
        fixed.append((a, b))
        rezeroed.append((a-start, b-start))
        for setting in set(observed):
            end = setting if mode == 'top' else start+setting
            out |= not a <= end <= b
            global_depth.append(end)
            travel.append(end-start)
            back.append(plate-end)
    local = _span(travel)
    common = {'top': _common(fixed), 'entry': _common(rezeroed)}
    issues = []
    if common[mode] is None:
        issues.append('no_common_setting')
    if out:
        issues.append('target')
    if local[0] <= 0:
        issues.append('entry_not_reached')
    if through and max(back) > 0:
        issues.append('not_through')
    if not through and min(back) <= 0:
        issues.append('breakthrough')
    actual = dict(from_top_mm=pair(_span(global_depth)), from_entry_mm=pair(local))
    if through:
        actual['exit_mm'] = pair((-max(back), -min(back)))
    else:
        actual['remaining_mm'] = pair(_span(back))
    if 'max_stepdown_mm' in spec:
        actual['passes'] = _passes(local, number(spec['max_stepdown_mm']))
    return dict(method='step_depth', units='mm', scope='flat_end_only',
                entry_from_top_mm=pair(_span(entries)), local_wall_mm=pair(_span(local_walls)),
                common_depth_mm=common, cut_basis=mode, control_basis=control,
                actual=actual, issues=issues, feasible=not issues,
                status='hold' if issues else 'review_only',
                applied=False, approved=False, released=False)
