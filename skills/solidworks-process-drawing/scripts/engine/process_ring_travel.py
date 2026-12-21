"""Drill travel from the tangent plane of a round blank into a coaxial bore."""
from process_chain import bounds, fields, fmt, number, pair, require, sqrt_interval
from process_through import check


def chord(outer, inner, diameter):
    """Axial distance from OD tangent to the last point of full-diameter exit."""
    a, b = (v/2 for v in inner)
    lo, hi = (v/2 for v in diameter)
    require(0 < lo <= hi < a <= b < outer[0]/2, '需为可完整进入内孔的径向直孔')
    near = sqrt_interval(a*a-hi*hi)[0]
    far = sqrt_interval(b*b-lo*lo)[1]
    return (outer[0]/2-far, outer[1]/2-near), near


def travel(spec, hole, outer, inner):
    """At the far wall the limiting tool section may be the nose or the rim."""
    fields(spec, ('tool_diameter', 'point_angle', 'approach', 'full_exit'),
           ('tip_from_entry', 'rpm', 'feed_per_rev', 'minimum_opposite_gap', 'mandrel'))
    cutter = bounds(spec['tool_diameter'], True)
    span, crossing = chord(outer, inner, cutter)
    values = {k: v for k, v in spec.items() if k not in ('minimum_opposite_gap', 'mandrel')}
    result = check(values, dict(diameter=pair(hole), end='through'), span)
    result['full_diameter_travel'] = result.pop('wall')
    result['tip_past_full_exit'] = result.pop('tip_beyond_back')
    result.pop('backing')
    a, b = outer[0]/2, inner[0]/2
    if result['mode'] == 'entry_referenced':
        to_axis = a-bounds(result['tip_from_entry'])[1]
        shoulder = to_axis+bounds(result['point_height'])[0]
    else:
        # The same outside radius enters both the path and the distance to
        # the far wall. It cancels if the cut is referenced to full exit.
        shoulder = crossing-bounds(result['full_exit'])[1]
        to_axis = shoulder-bounds(result['point_height'])[1]
    # At distance u from drill centre, the worst far surface coordinate
    # is sqrt(b^2-u^2). Subtracting a linear drill-point profile leaves
    # a concave function. Its minimum is at u=0 or at the full radius.
    point, edge = to_axis+b, shoulder+crossing
    lower = min(point, edge)
    limit = number(spec.get('minimum_opposite_gap', 0))
    require(limit >= 0 and lower > 0 and lower >= limit, '钻尖或全径刃可能切到对侧内壁')
    result.update(reference='od_tangent', opposite_tip_gap_lower=fmt(point),
                  opposite_rim_gap_lower=fmt(edge), minimum_opposite_gap=fmt(limit),
                  opposite_gap_lower=fmt(lower), mandrel=dict(status='unknown'))
    if 'mandrel' in spec:
        pin = spec['mandrel']
        fields(pin, ('diameter', 'max_center_error', 'min_gap'))
        diameter = bounds(pin['diameter'], True)
        offset, margin = number(pin['max_center_error']), number(pin['min_gap'])
        size = diameter[1]/2+offset
        require(min(offset, margin) >= 0 and size <= b, '心轴外廓或偏移与内孔不符')
        free = to_axis-size
        require(free > 0 and free >= margin, '钻尖不能避开未让位的心轴')
        result['mandrel'] = dict(status='envelope_checked', diameter=pair(diameter),
                                  max_center_error=fmt(offset), min_gap=fmt(margin),
                                  axial_gap_lower=fmt(free))
    return result
