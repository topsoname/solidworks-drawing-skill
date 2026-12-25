"""One transverse section of a straight keyseat retained during a diameter change."""
from fractions import Fraction

from process_chain import bounds, fields, fmt, identifier, interval_add, inverse, pair, require, spread
from process_chain_review import margins


def _factors(metric, inside):
    # Measurement = a*diameter + b*floor. The floor is signed from the axis
    # toward the slot opening. Opposite tangents always give R + floor.
    if metric == 'depth':
        return (Fraction(-1, 2), 1) if inside else (Fraction(1, 2), -1)
    require(metric == ('across_bore' if inside else 'across_shaft'), '槽跨距与内外圆不符')
    return Fraction(1, 2), 1


def transfer_window(before, after, inside, original, final, offset, target):
    """Eliminate a shared floor; back-solve only the initial control dimension."""
    a, b = _factors(original, inside)
    c, d = _factors(final, inside)
    k = b*d
    other = spread(dict(start=-k*a, end=c, axis=1),
                   dict(start=before, end=after, axis=(-offset, offset)))
    allowed, _ = inverse(Fraction(k), other, target)
    return k, other, allowed


def _control(spec, inside):
    fields(spec, ('measure', 'limits_mm'))
    metric = identifier(spec['measure'])
    _factors(metric, inside)
    return metric, bounds(spec['limits_mm'], True)


def _walls(width, size, floor, shift, inside, initial_depth=None):
    small, large = size[0]/2, size[1]/2
    half = width[1]/2
    if shift >= width[0]/2:
        return 'axis_outside_slot'
    if inside:
        # At the cut, t = F - R shares that very radius. Later radii
        # vary independently and the largest bore can consume the floor.
        if half+shift >= small or (initial_depth is None and floor[0] <= large+shift):
            return 'bore_slot_intersection'
    else:
        # Both far corners must stay inside the smallest remaining circle.
        # The possible axis motion is one disk, not two independent shifts.
        far = floor[1] if initial_depth is None else small-initial_depth[0]
        if (floor[0] <= shift or small <= shift or
                far*far + half*half >= (small-shift)**2):
            return 'shaft_slot_intersection'
    return None


def check_section(spec, rows, sizes, offsets, inside, issues):
    """Check the measured straight portion only. Never infer axial reach or end radii."""
    fields(spec, ('feature', 'section', 'cut_after', 'width_mm', 'floor_preserved', 'control', 'target'))
    feature, section, start = (identifier(spec[x]) for x in ('feature', 'section', 'cut_after'))
    names = [row['name'] for row in rows]
    require(start in names[:-1], '开槽应在已有直径状态之后且有后续改径')
    require(spec['floor_preserved'] is True, '须确认同一槽底和侧壁保留，重切或变形另核')
    width = bounds(spec['width_mm'], True)
    control, given = _control(spec['control'], inside)
    final, goal = _control(spec['target'], inside)
    i = names.index(start)
    report = dict(feature=feature, section=section, cut_after=start, target_after=names[-1],
                  width_mm=pair(width), original_measure=control, specified_mm=pair(given),
                  target_measure=final, target_mm=pair(goal), scope='retained_straight_section')
    blocked = [name for name, size in zip(names[i:], sizes[i:]) if size is None]
    if blocked:
        report['missing_limits'] = blocked
        return report
    # If the necessary cylinder does not exist, do not offer a slot correction.
    no_stock = {item['after'] for item in issues if item['kind'] == 'no_positive_stock'}
    blocked = [name for name in names[i+1:] if name in no_stock]
    if blocked:
        report['unconfirmed_cut'] = blocked
        return report
    a, b = _factors(control, inside)
    floor = spread(dict(cut=b, diameter=-a*b), dict(cut=given, diameter=sizes[i]))
    report['original_axis_to_floor_mm'] = pair(floor)
    offset = Fraction(0)
    for j in range(i, len(names)):
        if j > i:
            offset += offsets[j]
        depth = given if j == i and control == 'depth' else None
        reason = _walls(width, sizes[j], floor, offset, inside, depth)
        if reason:
            issues.append(dict(kind=reason, feature=feature, stage=names[j]))
            report['wall_check_failed'] = names[j]
            return report

    k, other, allowed = transfer_window(sizes[i], sizes[-1], inside, control, final, offset, goal)
    result = interval_add(tuple(sorted(k*v for v in given)), other)
    window = pair(allowed) if allowed is not None else None
    comparison = margins(result, goal)
    report.update(max_offset_sum_mm=fmt(offset), control_factor=k, other_links_mm=pair(other),
                  result_mm=pair(result), dimensional_window_mm=window, comparison=comparison,
                  width_balance_mm=fmt((goal[1]-goal[0])-(result[1]-result[0])))
    if not comparison['feasible']:
        issues.append(dict(kind='keyseat_window_empty' if window is None else 'keyseat_outside_target',
                           feature=feature, stage=names[-1], cut_after=start))
    return report
