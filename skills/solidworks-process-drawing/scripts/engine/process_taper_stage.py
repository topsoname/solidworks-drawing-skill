"""Bind an explicitly planned taper to two real circular rims of one inner conical face."""
from math import atan, degrees, dist, pi, sqrt, tan

from process_chain import bounds, fmt, number, pair, require, sqrt_interval
from process_compare import AXES, EPS, _axis, _read, _vector, geometry_signature
from process_taper import angles, slopes


def circle(edge, faces, api):
    """Full or partial model edge, with the two supporting surfaces bound by geometry."""
    curve = api.call(edge.GetCurve)
    if not curve or api.call(curve.Identity) != 3002:
        return None
    data = api.call(curve.CircleParams)
    params = api.call(edge.GetCurveParams3)
    if not data or len(data) != 7 or not params:
        return None
    return dict(faces=geometry_signature(faces), center=api.vector(data[:3], 9),
                diameter=round(data[6]*2000, 9), normal=list(data[3:6]),
                sweep=round(degrees(api.call(params.UMaxValue)-api.call(params.UMinValue)), 9))


def rims(part, scan, api):
    """Only the supported six-plane blank. No assumptions about edge order or feature names."""
    if len(scan.faces) != 7 or sum(f['code'][0] == 4003 for f in scan.faces) != 1:
        return {}
    bodies = part.GetBodies2(0, False)
    if not bodies or len(bodies) != 1:
        return {}
    ends = []
    for edge in api.call(bodies[0].GetEdges) or ():
        adjacent = scan.adj(edge)
        if len(adjacent) != 2 or any(i < 0 or i >= len(scan.faces) for i in adjacent):
            continue
        faces = [scan.faces[i] for i in adjacent]
        if sorted(f['code'][0] for f in faces) != [4001, 4003]:
            continue
        ring = circle(edge, faces, api)
        if not ring:
            return {}
        ends.append(ring)
    return dict(taper_rims=sorted(ends, key=lambda e: e['diameter'], reverse=True)) if len(ends) == 2 else {}


def _plate(report, envelope, axis, diameters):
    """Check all six faces and the material left around each end. No split faces."""
    planes = {}
    for face in report['faces']:
        kind, area, box = face['code']
        if kind != 4001:
            continue
        normal = face['props']
        i = _axis(normal)
        require(i is not None, '锥孔工件有斜面')
        side = int(normal[i] > 0)
        end = '-+'[side]+AXES[i]
        require(end not in planes, '外平面不唯一')
        planes[end] = face
        expected = 1.
        for k, key in enumerate(AXES):
            lo, hi = envelope[key]
            if k == i:
                lo = hi = envelope[key][side]
            else:
                expected *= hi-lo
            require(abs(box[k]-lo) <= EPS and abs(box[k+3]-hi) <= EPS, '外平面范围不符')
        if i == axis:
            expected -= pi*(diameters[side]/2)**2
        require(expected > 0 and abs(area-expected) <= max(.0001, EPS*sum(
                envelope[k][1]-envelope[k][0] for k in AXES if k != AXES[i])),
                '端面材料面积与孔径不符')
    require(len(planes) == 6, '工件需保留六个完整外平面')
    return planes


def _rings(report, axis):
    rings = report.get('taper_rims')
    require(isinstance(rings, list) and len(rings) == 2, '锥孔缺少两端真实圆边，请重新 inspect')
    for rim in rings:
        require(isinstance(rim, dict), '锥孔圆边记录无效')
        _vector(rim.get('center'), 3)
        normal = _vector(rim.get('normal'), 3)
        diameter, sweep = _vector([rim.get('diameter'), rim.get('sweep')], 2)
        require(diameter > 0 and abs(sweep-360) < 1e-6 and _axis(normal) == axis,
                '锥孔端部非完整正截圆')
    return sorted(rings, key=lambda r: r['diameter'], reverse=True)


def _cone(report, envelope, obj, direction):
    from process_stage import _in_range
    axis = AXES.index(direction[1])
    hi = int(direction[0] == '+')
    sign = 1-2*hi
    radial = [k for k in range(3) if k != axis]
    cone, = [face for face in report['faces'] if face['code'][0] == 4003]
    _, area, box = cone['code']
    params = _vector(cone.get('props'), 8)
    require(cone.get('rev') is True and _axis(params[3:6]) == axis
            and abs(params[axis+3]-sign*1000) <= EPS and params[6] > 0 and 0 < params[7] < 500*pi,
            '锥面的材料侧、收缩方向或半角有误')
    rings = _rings(report, axis)
    large, small = (e['diameter'] for e in rings)
    _in_range(large, obj['large_diameter'], '大端直径')
    _in_range(small, obj['small_diameter'], '小端直径')
    length = sign*(number(rings[1]['center'][axis])-number(rings[0]['center'][axis]))
    lo, upper = bounds(obj['length'], True)
    require(lo <= length <= upper, '实际锥长或大小端次序不符')
    slope = slopes((number(large),)*2, (number(small),)*2, (length,)*2)
    checked = angles(slope, obj['angle'])
    require(abs(atan(slope[0])*1000-params[7]) <= .000051, '实体锥面半角与两端直径变化不符')
    extent = envelope[direction[1]]
    xy = [rings[0]['center'][k] for k in radial]
    require(dist(xy, [float(x) for x in obj['xy']]) <= EPS, '锥孔位置与计划不一致')
    for k, c in zip(radial, xy):
        side = envelope[AXES[k]]
        require(abs(params[k]-c) <= EPS and abs(box[k]-c+large/2) <= EPS
                and abs(box[k+3]-c-large/2) <= EPS and side[0]+EPS < c-large/2
                and c+large/2 < side[1]-EPS, '锥孔侧边不完整或锥轴不符')
    slant = sqrt(float(length)**2+((large-small)/2)**2)
    require(abs(area-pi*(large+small)*slant/2) < max(.0001, pi*EPS*(slant+large)),
            '锥壁面积与完整圆台不符')
    planes = _plate(report, envelope, axis, [small, large] if hi else [large, small])
    targets = []
    for j, ring in enumerate(rings):
        side = hi if j == 0 else 1-hi
        end = '-+'[side]+direction[1]
        xyz = ring['center']
        expected = params[6] - sign*(xyz[axis]-params[axis])*tan(params[7]/1000)
        require(abs(xyz[axis]-extent[side]) <= EPS and abs(xyz[axis]-box[axis+3*side]) <= EPS
                and [xyz[k] for k in radial] == xy and abs(expected-ring['diameter']/2) <= EPS,
                '圆边不在同一锥面与两端平面的交线上')
        require(ring.get('faces') == geometry_signature([planes[end], cone]), '锥孔端边邻面不符')
        targets.append(dict(role='small_end' if j else 'large_end', entry=end, center=xyz,
                            diameter=ring['diameter'], sweep=360, extent=extent,
                            taper_faces=ring['faces'], taper_wall=geometry_signature([cone]),
                            is_exit=bool(j)))
    return dict(axis=direction[1], center=xy, length=fmt(length), large_diameter=large,
                small_diameter=small, entry=direction, angles=checked), targets


def verify(planes, op, row, before, after, same_frame):
    from process_stage import _match, _record_count
    require(same_frame is True, '锥镗需确认相同坐标系、方向和单位')
    key, = row['control']
    obj = row['outgoing'][key]
    direction = planes[obj['entry']]
    i = AXES.index(direction[1])
    a, _, _ = _read(before)
    b, _, _ = _read(after)
    require(not a['source_issues'] and not b['source_issues'], '原始报告仍有未处理项')
    require(a['model_digest'] != b['model_digest'] or a['config'] != b['config'], '两序模型及配置完全相同')
    require(not a['unsupported_faces'] and len(before['faces']) == 7, '来料须为单一直通底孔')
    require(len(after['faces']) == 7 and b['unsupported_faces'] == 1
            and sum(f['code'][0] == 4003 for f in after['faces']) == 1 and not after['holes']
            and not after.get('wizards'), '锥孔须完整贯通，不能含台阶、残留圆柱或未核对的孔特征')
    require(a['envelope'] == b['envelope'], '锥镗工序不可改变工件外形')
    incoming = _match(row['incoming'], planes, before)
    require(_record_count(incoming) == len(before['holes']), '来料有未对应的孔口记录')
    pilot = incoming[key]
    _plate(before, a['envelope'], i, [pilot['diameter']]*2)
    cone, targets = _cone(after, b['envelope'], obj, direction)
    outgoing = _match(row['outgoing'], planes, after)
    outgoing[key] = cone
    shift2 = sum((number(x)-number(y))**2 for x, y in zip(pilot['center'], cone['center']))
    require(shift2 <= number(row['changes'][0]['max_offset'])**2, '实测移心超出锥镗计划')
    delta = sqrt_interval(shift2)
    d = number(pilot['diameter'])
    low = (number(cone['small_diameter'])-d)/2-delta[1]
    high = (number(cone['large_diameter'])-d)/2+delta[1]
    minimum, maximum = bounds(row['changes'][0]['radial_stock'])
    require(0 < minimum <= low <= high <= maximum, '实测锥镗径向余量超出计划')
    stock = dict(feature=key, method='taper_bore', radial_stock=pair((low, high)),
                 axis_offset=pair(delta), large_diameter=cone['large_diameter'],
                 small_diameter=cone['small_diameter'], angles=cone['angles'])
    # The generic comparison continues to reject cones. Only this explicit
    # route has verified the single surface and both of its real circular edges.
    b.update(unsupported_faces=0, checked_taper_faces=1)
    proof = dict(incoming=incoming, outgoing=outgoing, view_from={key: direction},
                 status='review_only', geometry=dict(before=a, after=b, actual=[stock], issues=[]),
                 taper_edges=[dict(t, feature=key) for t in targets])
    for k in ('profile', 'changes', 'control', 'context_only', 'fixture', 'locate', 'clamp',
              'inspect_from', 'depths', 'groups', 'chains'):
        proof[k] = row[k]
    if 'highlight' in row:
        proof['edge_plan'] = proof['taper_edges']
    if 'taper_gauge' in op:
        from process_taper_gauge import check
        state = dict(row['outgoing'])
        state[key] = dict(obj, length=[cone['length']]*2)
        proof['taper_gauge'] = check(op['taper_gauge'], state, row['control'], planes, row['inspect_from'])
    return proof
