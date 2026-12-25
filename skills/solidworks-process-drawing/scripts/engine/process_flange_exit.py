"""Axial holes through the annular shoulder of a coaxial flange, in mm."""
from fractions import Fraction
from math import ceil, floor

from process_chain import bounds, fields, fmt, number, pair, require
from process_location import _projection


def _boundary(distance, radius, minimum):
    """Signed centre clearance from a circular boundary, then both sides of the hole."""
    a, b = distance
    small, large = radius
    gap = a-large, b-small
    other = a+small, b+large
    if gap[0] > 0:
        kind = 'clear'
    elif gap[0] == gap[1] == 0:
        kind = 'tangent'
    elif gap[1] < 0 and other[0] > 0:
        kind = 'straddles'
    elif other[1] <= 0:
        kind = 'outside_land'
    elif gap[1] <= 0:
        kind = 'no_clearance'
    else:
        kind = 'possible_contact'
    return dict(gap=pair(gap), opposite_margin=pair(other), relation=kind,
                sufficient=gap[0] > 0 and gap[0] >= minimum)


def _spacing(pitch, hole, count, shift, minimum):
    """A common translation cancels. Two independent centre errors may close the chord."""
    require(type(count) is int and count >= 2, '等分孔数须为不小于 2 的整数')
    sine, exact = _projection(90-Fraction(180, count))
    if exact:
        chord = tuple(d*sine for d in pitch)
    else:
        # Enclose the 55-digit approximation before reporting to 15 places.
        pad, scale = Fraction(1, 10**40), 10**15
        chord = (Fraction(floor(pitch[0]*max(0, sine-pad)*scale), scale),
                 Fraction(ceil(pitch[1]*(sine+pad)*scale), scale))
    nearest = max(0, chord[0]-2*shift)
    gap = nearest-hole[1]
    return dict(equal_count=count, unshifted_chord=pair(chord), center_distance_lower=fmt(nearest),
                gap_lower=fmt(gap), sufficient=gap > 0 and gap >= minimum)


def flange_exit(data):
    fields(data, ('method', 'flange_diameter', 'hub_diameter', 'hole_diameter',
                  'pitch_diameter', 'pattern_shift', 'hole_shift'),
           ('bore_diameter', 'min_gap', 'equal_count'))
    require(data['method'] == 'flange_exit', '需要明确指定法兰轴向孔出口检查')
    rim, hub, hole, pitch = [bounds(data[k+'_diameter'], True)
                             for k in ('flange', 'hub', 'hole', 'pitch')]
    require(hub[1] < rim[0], '轴颈与外缘之间须有完整环形台肩')
    common, single = (number(data[k]) for k in ('pattern_shift', 'hole_shift'))
    minimum = number(data.get('min_gap', 0))
    require(min(common, single, minimum) >= 0, '径向偏移上界和最小净距均不能为负')
    # Only the radial distances to the coaxial circles depend on both offsets.
    near = max(0, pitch[0]/2-common-single)
    far = pitch[1]/2+common+single
    radius = tuple(d/2 for d in hole)
    require(near > radius[1], '孔可能经过中心轴，超出偏置小孔的核对范围')
    edges = dict(hub=_boundary((near-hub[1]/2, far-hub[0]/2), radius, minimum),
                 rim=_boundary((rim[0]/2-far, rim[1]/2-near), radius, minimum))
    if 'bore_diameter' in data:
        bore = bounds(data['bore_diameter'], True)
        require(bore[1] < hub[0], '同轴内孔须在轴颈内')
        edges['bore'] = _boundary((near-bore[1]/2, far-bore[0]/2), radius, minimum)
    if 'equal_count' in data:
        edges['adjacent'] = _spacing(pitch, hole, data['equal_count'], single, minimum)
    labels = dict(hub='背面轴颈', rim='法兰外缘', bore='中心孔', adjacent='相邻等分孔')
    issues = [key for key, row in edges.items() if not row['sufficient']]
    result = dict(method='flange_exit', units='mm', scope='coaxial_shoulder_only',
                  center_radius=pair((near, far)), hole_radius=pair(radius), min_gap=fmt(minimum),
                  checks=edges, issues=issues, spacing_checked='adjacent' in edges,
                  bore_checked='bore' in edges, travel_checked=False, feasible=not issues,
                  status='hold' if issues else 'review_only', released=False)
    if issues:
        result['reason'] = '不能保证完整出口或所需净距，需核对'+'、'.join(labels[k] for k in issues)
    return result
