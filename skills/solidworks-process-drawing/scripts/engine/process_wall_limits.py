"""Independent OD, ID and axis bounds for nominally coaxial sleeve stock."""
from process_chain import fmt, number, pair, require


def stock_offset(hole):
    """Accept either a radial bound or a diametral zone, never add them together."""
    require(not ('max_offset' in hole and 'coaxial_diameter' in hole),
            '来料径向偏移与同轴公差带直径只能指定一种')
    if 'coaxial_diameter' in hole:
        diameter = number(hole['coaxial_diameter'])
        require(diameter >= 0, '来料同轴公差带直径不得为负')
        return diameter/2, dict(source='coaxial_diameter', diameter=fmt(diameter),
                                max_offset=fmt(diameter/2))
    offset = number(hole.get('max_offset', 0))
    require(offset >= 0, '来料最大径向偏移不得为负')
    source = 'max_offset' if 'max_offset' in hole else 'assumed_coaxial'
    return offset, dict(source=source, max_offset=fmt(offset))


def evaluate(outer, inner, offset, edge_loss, minimum, flat_distance=None):
    """A full circular section has minimum wall (D-d)/2-e, for parallel axes.

    The small size difference governs guaranteed thickness. The large one
    governs a single sufficient threshold for inferring an offset bound from
    the measured circumferential minimum, without using either measured size.
    """
    low = (outer[0]-inner[1])/2
    high = (outer[1]-inner[0])/2
    straight = low-offset
    round_wall = straight-edge_loss
    limiting = low-edge_loss
    proof = dict(scope='ideal_parallel_cylinders', coaxial_wall=pair((low, high)),
                 max_offset=fmt(offset), least_straight_wall=fmt(straight),
                 edge_loss=fmt(edge_loss), min_straight_wall_to_imply_offset=fmt(high-offset))
    if flat_distance is not None:
        flat = flat_distance-inner[1]/2
        proof['least_flat_wall'] = fmt(flat-offset)
        limiting = min(limiting, flat)
    proof['least_wall'] = fmt(limiting-offset)
    if minimum > 0:
        proof['max_offset_for_min_wall'] = fmt(limiting-minimum)
    return round_wall, proof
