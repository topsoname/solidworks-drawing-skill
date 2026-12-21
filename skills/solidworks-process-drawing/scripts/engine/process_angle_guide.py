"""Clearance from a straight axial bushing to a cut angle, including its inside radius."""
from process_chain import bounds, fields, fmt, number, pair, require, sqrt_interval
from process_guide import guide_check


def _nearest(s, side, r, height, minimum):
    """Lower bound against the uncut section, extruded to full width.

    The guide nose starts at s along the outward wall normal. Its nearest
    possible generator is 'side' away from the adjacent inner flat. Moving
    away along either coordinate cannot reduce separation from the stock.
    Use squared tests at tangency, even for a non-terminating square root.
    """
    label = '钻套外圆与角形料的净距不足'
    require(s > 0 and s >= minimum, label+'，请检查端面间距')
    if s > height:
        # Beyond the other leg. Its end face and the drilled face compete.
        d2 = (s-height)**2+max(0, side)**2
        if d2 >= s*s:
            return 'entry_flat', s
        require(d2 >= minimum**2, label+'，请检查相邻翼自由端')
        return 'free_end', sqrt_interval(d2)[0]
    require(side > 0, label+'，外圆可能碰到相邻翼')
    if max(s, side) < r:
        # In the root quadrant the closest point lies on the circular arc.
        d2 = (r-s)**2+(r-side)**2
        require(d2 < r*r and r >= minimum and d2 <= (r-minimum)**2,
                label+'，请检查内根圆角')
        return 'root_arc', max(minimum, r-sqrt_interval(d2)[1])
    require(side >= minimum, label+'，请检查相邻翼直面')
    if s <= side:
        return 'entry_flat', s
    return 'adjacent_flat', side


def _body(spec, guide, inside, distance, root, height):
    fields(spec, ('outside_diameter', 'max_center_error', 'min_gap'))
    od = bounds(spec['outside_diameter'], True)
    offset, minimum = number(spec['max_center_error']), number(spec['min_gap'])
    require(od[0] > bounds(guide['bushing_id'])[1], '钻套最小外径须大于最大内径')
    require(min(offset, minimum) >= 0, '钻套中心偏移与要求净距须为非负值')
    s = bounds(guide['stand_off'])[0]
    result = dict(model='straight_envelope', outside_diameter=pair(od), max_center_error=fmt(offset),
                  min_gap=fmt(minimum), entry_side='inner' if inside else 'outer',
                  fixture_verified=False)
    if inside:
        side = distance-od[1]/2-offset
        region, lower = _nearest(s, side, root, height, minimum)
        result.update(center_to_adjacent=fmt(distance), side_margin=fmt(side),
                      root_radius=fmt(root), adjacent_reach=fmt(height))
    else:
        require(s > 0 and s >= minimum, '钻套端面与外翼板的净距不足')
        region, lower = 'entry_flat', s
    result.update(limiting_surface=region, stock_gap_lower=fmt(lower))
    return result


def guidance(spec, cut, stock, *, measured=None, hole=None):
    """Use the same tool limits first with route intervals, then with the measured section."""
    require(isinstance(spec, dict), '需明确钻套参数')
    z = cut['axis']
    y, = stock['legs'].keys()-{z}
    inside = stock['legs'][z]['inner'] == cut['entry']
    if measured is None:
        wall = bounds(cut['thickness'], True)
        distance = bounds(cut['root_distance'], True)[0]
        root = bounds(stock.get('root_radius', [0, 0]))[1]
        height = bounds(stock['legs'][y]['length'])[1]-wall[0]
    else:
        value = number(hole['thickness'])
        wall = value, value
        plane = measured['planes'][stock['legs'][y]['inner']]
        distance = abs(number(hole['center'][y])-number(plane))
        root = number(measured.get('root_radius', 0))
        height = number(measured['legs'][y]['length'])-value
    params = {k: v for k, v in spec.items() if k not in ('body', 'min_chip_gap')}
    guide = guide_check(params, cut, wall)
    if 'min_chip_gap' in spec:
        minimum = number(spec['min_chip_gap'])
        require(minimum >= 0 and bounds(guide['stand_off'])[0] >= minimum, '钻套端面排屑间距不足或要求无效')
        guide['min_chip_gap'] = fmt(minimum)
    if 'body' in spec:
        guide['body'] = _body(spec['body'], guide, inside, distance, root, height)
    return guide
