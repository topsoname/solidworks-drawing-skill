"""Through-drilling travel and backing clearance, separate from part geometry."""
from fractions import Fraction
from math import ceil, floor

from process_chain import bounds, fields, fmt, number, pair, require
from process_point import point_heights


def check(spec, hole, span):
    fields(spec, ('tool_diameter', 'point_angle', 'approach', 'full_exit'),
           ('tip_from_entry', 'clear_below', 'min_gap', 'rpm', 'feed_per_rev'))
    require(hole.get('end') == 'through', '越程核对仅支持钻直通孔')
    require(span is not None and span[0] > 0, '核对钻通行程需要入口至背面壁厚')
    tool = bounds(spec['tool_diameter'], True)
    require(tool[1] <= bounds(hole['diameter'], True)[1], '切削直径上限已超出孔径上限')
    h0, h1 = point_heights(spec['tool_diameter'], spec['point_angle'])
    w0, w1 = span
    a0, a1 = bounds(spec['approach'])
    e0, e1 = required = bounds(spec['full_exit'])
    require(min(a0, e0) >= 0, '接近距离和全径切出量不能为负')
    # The apex passes the back face before the full cutting diameter does.
    if 'tip_from_entry' in spec:
        mode = 'entry_referenced'
        z0, z1 = bounds(spec['tip_from_entry'], True)
        b0, b1 = z0-w1, z1-w0
        e0, e1 = b0-h1, b1-h0
        require(e0 >= required[0], f'最厚处不能保证全径切出，切出量下限 {fmt(e0)} mm')
        require(e1 <= required[1], f'最薄处全径切出量 {fmt(e1)} mm 超出上限')
    else:
        mode = 'exit_referenced'
        b0, b1 = h0+e0, h1+e1
        z0, z1 = w0+b0, w1+b1
    distance = z0+a0, z1+a1
    require(('clear_below' in spec) == ('min_gap' in spec), '背面净空与最小间隙须同时指定')
    backing = dict(status='unknown')
    if 'clear_below' in spec:
        free = bounds(spec['clear_below'], True)
        limit = number(spec['min_gap'])
        require(limit >= 0, '最小间隙不能为负')
        # Reuse the same back station. Subtracting independent bounds of z
        # and w here would add the plate tolerance twice in exit reference.
        remaining = free[0]-b1, free[1]-b0
        require(remaining[0] > 0 and remaining[0] >= limit,
                f'钻尖与背面障碍间隙下限 {fmt(remaining[0])} mm 不足')
        backing = dict(status='input_checked', clear_below=pair(free), min_gap=fmt(limit),
                       remaining=pair(remaining))
    require(('rpm' in spec) == ('feed_per_rev' in spec), '恒定转速与每转进给须同时提供')
    timing = {}
    if 'rpm' in spec:
        speed = bounds(spec['rpm'], True)
        feed = bounds(spec['feed_per_rev'], True)
        low, high = speed[0]*feed[0], speed[1]*feed[1]
        tick = Fraction(1, 10**9)
        seconds = floor(60*distance[0]/high/tick)*tick, ceil(60*distance[1]/low/tick)*tick
        timing.update(rpm=pair(speed), feed_per_rev=pair(feed), feed_seconds=pair(seconds))
    return dict(mode=mode, wall=pair(span), tool_diameter=pair(tool),
                point_angle=pair(bounds(spec['point_angle'])), point_height=pair((h0, h1)),
                approach=pair((a0, a1)), required_exit=pair(required), full_exit=pair((e0, e1)),
                tip_beyond_back=pair((b0, b1)), tip_from_entry=pair((z0, z1)),
                total_travel=pair(distance), backing=backing, released=False, **timing)


def check_sequence(changes, controls, state):
    for change in changes:
        if 'breakthrough' in change:
            name = change['feature']
            require(controls[name] == ['drill'] and
                    not any(v.get('bore') == name for v in state.values()),
                    f'{name} 需在改径、开槽或复合孔加工前单独核实钻通')
            require(all(c['method'] != 'face' for c in changes), '端面加工与钻通行程需分序核实壁厚')


def boundaries(mouth, wall):
    """Model cylinder and its two real bounding circles, regardless of thread length."""
    from process_edges import _center
    entry = mouth['entry']
    if 'drill_point' in wall:
        stop = _center(wall, wall['drill_point']['station'])
        return 'point_edges', [dict(mouth, is_point=False),
                               dict(mouth, is_point=True, role='cone_start', form='drill_point',
                                    center=stop, start=mouth['center'], stop=stop)]
    if 'flat_bottom' in wall:
        stop = _center(wall, wall['flat_bottom']['station'])
        return 'seat_edges', [dict(mouth, is_floor=False),
                              dict(mouth, is_floor=True, role='floor', center=stop)]
    opposite = ('-' if entry[0] == '+' else '+') + entry[1]
    stop = _center(wall, mouth['extent'][int(entry[0] == '-')])
    return 'through_edges', [dict(mouth, is_exit=False),
                             dict(mouth, entry=opposite, is_exit=True, role='exit', center=stop)]


def bind(row, op, measured, directions, envelope):
    from process_edges import edge_plan
    result, targets, seats = {}, [], []
    specs = {s['feature']: s['breakthrough'] for s in op['steps'] if 'breakthrough' in s}
    names = list(specs)
    gauge = row['fixture'].get('ball_gauge')
    if gauge and gauge['feature'] not in specs:
        names.append(gauge['feature'])
    for name in names:
        entry = directions[name]
        extent = envelope[entry[1]]
        if name in specs:
            thick = number(extent[1])-number(extent[0])
            result[name] = check(specs[name], row['outgoing'][name], (thick, thick))
        mouths = edge_plan(dict(row, control={name: row['control'][name]}), measured, directions, envelope)
        require(len(mouths) == 1 and mouths[0]['role'] == 'mouth' and mouths[0]['sweep'] == 360,
                f'{name} 需完整圆孔入口')
        kind, rims = boundaries(mouths[0], measured[name])
        if gauge and gauge['feature'] == name and 'seat' in gauge:
            require(kind == 'seat_edges' and name not in specs, '平底支承不能用钻通或锥底')
            seats.extend(rims)
        else:
            require(kind == 'through_edges', '钻通需核实通孔两端')
            targets.extend(rims)
    proof = {}
    if targets:
        proof['through_edges'] = targets
    if seats:
        proof['seat_edges'] = seats
    if result:
        proof['breakthrough'] = result
    if gauge:
        from process_ball_gauge import bind as bind_gauge
        proof['ball_gauge'] = bind_gauge(gauge, measured, envelope)
    return proof


def terminal(edge):
    if 'is_point' in edge:
        return edge['is_point']
    return edge['is_floor'] if 'is_floor' in edge else edge['is_exit']


def _record(targets, ids, adjacent, shape, model):
    from process_compare import geometry_signature
    from process_edges import matches
    from process_depth import matches as cone
    hits = [t for t in targets if (cone if t.get('is_point') else matches)(t, shape, adjacent)]
    if not hits:
        return
    require(len(hits) == 1, '同一实体圆边匹配多个孔')
    t = hits[0]
    key = t['feature'], terminal(t)
    require(key not in model, f'{key[0]} 同一端存在多条候选圆边')
    i = int(adjacent[0]['code'][0] != 4002)
    model[key] = dict(wall=ids[i], plane=ids[1-i], faces=geometry_signature(adjacent),
                      xy_mm=shape[2:4], center=shape[9], diameter=shape[4])
    if 'retained' in t:
        model[key]['cylinder'] = geometry_signature([adjacent[i]])


def join(targets, model, displayed, role, scale):
    from math import dist
    from process_compare import AXES, EPS
    results = []
    for t in targets:
        if terminal(t):
            continue
        name, entry = t['feature'], t['entry']
        a, b = model.get((name, False)), model.get((name, True))
        require(a and b and a['wall'] == b['wall'] and a['plane'] != b['plane'],
                f'{name} 孔口与终止圆边未共用同一段孔壁')
        mouth = displayed.get((entry, name))
        require(mouth and a['faces'] == mouth['faces'], f'{name} 图上未显示指定侧的实际孔口')
        tol = 2*EPS*scale+4e-6
        require(all(dist(end['xy_mm'], mouth['xy_mm']) <= tol for end in (a, b)),
                f'{name} 两端圆边投影与图上孔心不一致')
        i = AXES.index(entry[1])
        sign = 1 if entry[0] == '+' else -1
        length = sign*(a['center'][i]-b['center'][i])
        require(abs(length-(t['extent'][1]-t['extent'][0])) <= EPS and length > 0
                and abs(a['diameter']-b['diameter']) <= EPS
                and all(abs(a['center'][j]-b['center'][j]) <= EPS for j in range(3) if j != i),
                f'{name} 圆柱孔直径、方向或轴向跨距不符')
        item = dict(feature=name, view=role, entry=entry, xy_mm=mouth['xy_mm'],
                    mouth_faces=a['faces'], mouth_center=a['center'], diameter_mm=a['diameter'],
                    shared_cylinder=True)
        if 'is_point' in t:
            item.update(cone_faces=b['faces'], cone_center=b['center'], depth_mm=round(length, 8))
        elif 'is_floor' in t:
            item.update(floor_faces=b['faces'], floor_center=b['center'], depth_mm=round(length, 8))
        else:
            item.update(exit_faces=b['faces'], exit_center=b['center'], wall_mm=round(length, 8),
                        exit_source='model')
        if 'retained' in t:
            require(a.get('cylinder') and a['cylinder'] == b.get('cylinder'),
                    f'{name} 两端的通孔柱面不一致')
            item.update(retained=t['retained'], cylinder=a['cylinder'])
            if t['retained']:
                item['sight'] = item.pop('entry')
            else:
                item['entry_source'] = 'route'
        results.append(item)
    return results


def verify(api, part, scan, targets, project, displayed, role, scale):
    from process_edges import _faces
    from turret_scan import _geometry

    bodies = part.GetBodies2(0, False)
    require(bodies and len(bodies) == 1, '圆柱孔复核需单一实体')
    model = {}
    for edge in api.call(bodies[0].GetEdges) or ():
        shape = _geometry(0, edge, project, api.call, api.vector)
        if shape and shape[1] == 'c':
            ids = scan.adj(edge)
            _record(targets, ids, _faces(scan, ids), shape, model)
    return join(targets, model, displayed, role, scale)
