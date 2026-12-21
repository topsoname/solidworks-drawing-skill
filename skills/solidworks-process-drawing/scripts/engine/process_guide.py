"""Geometric contribution from one rigid cutter in one straight guide bushing."""
from fractions import Fraction

from process_chain import bounds, fields, fmt, number, pair, require


def guide_check(spec, hole, thickness):
    """Evaluate a worst case. Distances are axial, clearance is diametral, offset is radial."""
    fields(spec, ('bushing_id', 'guided_diameter', 'bearing_length', 'stand_off'),
           ('max_end_offset', 'max_axis_drift'))
    inner = bounds(spec['bushing_id'], True)
    tool = bounds(spec['guided_diameter'], True)
    bearing = bounds(spec['bearing_length'], True)
    gap = bounds(spec['stand_off'])
    require(gap[0] >= 0, '钻套出口至工件表面的间距不能为负')
    clear = inner[0]-tool[1], inner[1]-tool[0]
    require(clear[0] > 0, '钻套与导向段不能保证正间隙')
    through = hole['end'] == 'through'
    length = thickness if through else bounds(hole['depth'], True)
    require(length is not None, '通孔导向核算需先确定入口至背面距离')
    # Straight limiting centerline contacts opposite sides at the two guide ends.
    # All three station errors are correlated. Their maxima must not be added.
    full_gap = clear[1]
    slope = full_gap/bearing[0]
    drift = slope*length[1]
    entry = full_gap/2 + slope*gap[1]
    end = entry + drift
    limits = {}
    required = Fraction(0)
    if 'max_end_offset' in spec:
        permitted = number(spec['max_end_offset'])
        require(permitted > full_gap/2, '给定孔底或出口偏移限值小于等于最大直径间隙的一半，增加导向长度也无法满足')
        required = full_gap*(gap[1]+length[1])/(permitted-full_gap/2)
        limits['max_end_offset'] = fmt(permitted)
    if 'max_axis_drift' in spec:
        permitted = number(spec['max_axis_drift'])
        require(permitted > 0, '孔壁区间内的轴线偏移限值须为正')
        required = max(required, full_gap*length[1]/permitted)
        limits['max_axis_drift'] = fmt(permitted)
    if limits:
        require(bearing[0] >= required, f'钻套有效导向长度不足，本项计算下限为 {fmt(required)} mm')
        limits['required_bearing_length'] = fmt(required)
    return dict(units='mm', model='rigid_guide_only', axial_span=pair(length),
                end_at='exit' if through else 'full_diameter',
                diametral_clearance=pair(clear), bearing_length=pair(bearing), stand_off=pair(gap),
                guided_diameter=pair(tool), bushing_id=pair(inner),
                max_slope=fmt(slope), axis_drift=fmt(drift),
                radial_offset=dict(entry=fmt(entry), midpoint=fmt(entry+drift/2), end=fmt(end)),
                end_reversal_span=fmt(2*end), limits=limits)
