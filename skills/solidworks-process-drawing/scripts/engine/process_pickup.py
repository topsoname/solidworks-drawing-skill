"""Part transfer at cut-off. One uninterrupted OD and one active jaw band."""
from process_chain import (bounds, fields, fmt, identifier, interval_add, interval_sub,
                           number, pair, require)


def _engagement(origin, length, cut, lead, offset, land, jaw):
    """At nose spacing g, the two cross-distances are near - g and far + g."""
    base = interval_sub(cut, lead)
    if origin == 'tip':
        # The workpiece band starts at offset measured back from the free tip.
        near = interval_sub(interval_add(length, base), offset)
        far = interval_sub(interval_add(land, jaw), near)
    else:
        # A land located from the cut face moves with that face, independent
        # of total length. Its length occurs only on the tip-side boundary.
        station = interval_add(offset, base)
        near = interval_add(station, land)
        far = interval_sub(jaw, station)
    return near, far


def pickup(data):
    fields(data, ('units', 'cut_length', 'pickup'))
    require(data['units'] == 'mm', '接料尺寸须为 mm')
    spec = data['pickup']
    fields(spec, ('basis', 'nose_gap', 'cut_offset', 'min_face_gap', 'insert_limit',
                  'land', 'jaw'), ('min_grip', 'min_ratio'))
    basis = identifier(spec['basis'])
    blank = bounds(data['cut_length'], True)
    gap = bounds(spec['nose_gap'], True)
    cut = bounds(spec['cut_offset'])
    clearance, limit = number(spec['min_face_gap']), number(spec['insert_limit'])
    require(cut[0] >= 0 and clearance >= 0 and limit > 0, '切断面偏距、间隙或插入上限无效')

    part, tool = spec['land'], spec['jaw']
    fields(part, ('feature', 'from', 'offset', 'length', 'diameter'))
    fields(tool, ('lead_in', 'width', 'od_range'))
    name, origin = identifier(part['feature']), part['from']
    require(origin in ('tip', 'cut'), '可夹外圆须从自由端或切断面起算')
    offset, land = bounds(part['offset']), bounds(part['length'], True)
    diameter, clamping = bounds(part['diameter'], True), bounds(tool['od_range'], True)
    lead, jaw = bounds(tool['lead_in']), bounds(tool['width'], True)
    require(lead[0] >= 0 and offset[0] >= 0, '夹口让位和外圆起点距离不能为负')
    require(offset[1]+land[1] <= blank[0], '外圆可夹段可能超出切下长度，须核对起算面和独立尺寸')

    fixed, ratio = number(spec.get('min_grip', 0)), number(spec.get('min_ratio', 0))
    require(('min_grip' not in spec or fixed > 0) and ('min_ratio' not in spec or ratio > 0)
            and max(fixed, ratio) > 0, '须按依据给出正的接触长度下限或长径比下限')
    required = tuple(max(fixed, ratio*d) for d in diameter)
    target = required[1]
    face_gap = interval_sub(gap, cut)
    insertion = interval_sub(blank, face_gap)
    near, far = _engagement(origin, blank, cut, lead, offset, land, jaw)
    enters, remains = interval_sub(near, gap), interval_add(far, gap)
    # For fixed lengths contact is a trapezoid in the relative shift. Its
    # maximum can be interior. Both widths can grow together at fixed datum
    # offsets, so intersecting the four upper bounds gives the exact peak.
    contact = tuple(max(0, min(land[i], jaw[i], enters[i], remains[i])) for i in (0, 1))
    margin = contact[0]-target, contact[1]-required[0]

    issues = []
    if not clamping[0] <= diameter[0] <= diameter[1] <= clamping[1]:
        issues.append('外圆直径超出夹具认可范围')
    if land[0] < target:
        issues.append('可夹外圆自身长度不足')
    if jaw[0] < target:
        issues.append('夹具有效接触带过短')
    low = max(cut[1]+clearance, blank[1]+cut[1]-limit, target-far[0])
    high = near[0]-target
    window = pair((low, high)) if not issues and low <= high and high > 0 else None
    if face_gap[0] < clearance:
        issues.append('副夹口与切断面的最小间隙不足')
    if insertion[1] > limit:
        issues.append('副轴可能超过插入上限')
    if enters[0] < target:
        issues.append('插入过浅时可夹外圆进入有效夹持带不足')
    if remains[0] < target:
        issues.append('插入过深时可夹外圆越过有效夹持带过多')

    result = dict(units='mm', scope='pickup', basis=basis, feature=name, origin=origin,
                  cut_length=pair(blank), nose_gap=pair(gap), cut_offset=pair(cut),
                  face_gap=pair(face_gap), min_face_gap=fmt(clearance),
                  insertion=pair(insertion), insert_limit=fmt(limit),
                  diameter=pair(diameter), od_range=pair(clamping), land_offset=pair(offset),
                  land_length=pair(land), lead_in=pair(lead), jaw_width=pair(jaw),
                  contact_length=pair(contact), required_contact=pair(required),
                  margin=pair(margin), nose_gap_window=window, released=False)
    if window is not None and low == 0:
        result['nose_gap_lower_open'] = True
    for field in ('min_grip', 'min_ratio'):
        if field in spec:
            result[field] = fmt(number(spec[field]))
    if issues:
        return dict(result, status='hold', reason='。'.join(issues))
    return dict(result, status='review_only')
