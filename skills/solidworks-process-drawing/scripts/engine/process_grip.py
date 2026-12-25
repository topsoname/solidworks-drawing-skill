"""Axial contact on one retained OD. No claim about force, rigidity or collision."""
from process_chain import bounds, fields, fmt, identifier, number, pair, require


def begin(spec, clamp, incoming):
    fields(spec, ('feature', 'from', 'offset', 'width', 'keepout'))
    name, origin = identifier(spec['feature']), identifier(spec['from'])
    require(name in clamp and incoming[name]['kind'] == 'journal',
            '外夹接触段须属于本序已声明的夹持外圆')
    wall = incoming[name]
    require(origin in wall['ends'], f'{name} 夹持起点需为本段端面或轴肩')
    offset, width = bounds(spec['offset']), bounds(spec['width'], True)
    margins = spec['keepout']
    require(isinstance(margins, list) and len(margins) == 2, '需依次给出起点和远端的保留距离')
    near, far = map(number, margins)
    require(near >= 0 and far >= 0 and offset[0] >= near, '夹持接触带侵入起点保留区或保留距离无效')
    sign = '+' if origin == wall['ends'][0] else '-'
    reach = tuple(a+b for a, b in zip(offset, width))
    grip = dict(feature=name, origin=origin, direction=sign+wall['axis'],
                offset=pair(offset), width=pair(width), keepout=[fmt(near), fmt(far)],
                reach=pair(reach), checks=[])
    advance(grip, incoming, 0, [])
    return grip


def _trim(check, face):
    flat = check.get('end_flat')
    if flat and flat['end'] == face:
        return bounds(flat['length'], True)
    info = check.get('chamfers', {}).get(face)
    return bounds(info['size'], True) if info else (0, 0)


def _window(grip):
    start, stop = map(number, grip['keepout'])
    origin, checks = grip['origin'], grip['checks']
    first = start + max(_trim(c, origin)[1] for c in checks)

    def limit(c):
        return number(c['span'][0])-_trim(c, c['stop'])[1]-stop-number(grip['width'][1])

    last = min(checks, key=limit)
    return last['step'], pair((first, limit(last)))


def advance(grip, state, step, changed):
    """A split can silently shorten the uncut source journal or move it off the anchor."""
    name, origin = grip['feature'], grip['origin']
    wall = state[name]
    i = int(grip['direction'][0] == '-')
    require(origin not in changed and wall['ends'][i] == origin, f'{name} 夹持起点被切去或换面')
    low, high = bounds(wall['length'], True)
    near, far = map(number, grip['keepout'])
    a, b = bounds(grip['reach'])
    stop = wall['ends'][1-i]
    check = dict(step=step, stop=stop, span=wall['length'])
    if 'chamfers' in wall:
        check['chamfers'] = wall['chamfers']
    if 'end_flat' in wall:
        check['end_flat'] = wall['end_flat']
    p, q = _trim(check, origin)
    r, s = _trim(check, stop)
    require(number(grip['offset'][0]) >= near+q, f'{name} 夹持接触带侵入起点倒角或保留区')
    clearance = low-far-s-b, high-far-r-a
    require(clearance[0] >= 0,
            f'{name} 在 {stop} 端夹持长度不足，最差还缺 {fmt(-clearance[0])} mm')
    check.update(usable=pair((low-near-far-q-s, high-near-far-p-r)), remaining=pair(clearance))
    grip['checks'].append(check)
    grip['limiting_step'], grip['offset_window'] = _window(grip)


def measured(spec, changes, incoming, outgoing):
    """Use stations from the moment of each cut. A future shoulder is not an input datum."""
    name, origin = spec['feature'], spec['origin']
    sign = 1 if spec['direction'][0] == '+' else -1
    require(spec['direction'] == ('+' if sign > 0 else '-')+outgoing[name]['axis']
            and not outgoing[name].get('through_bore'), '夹持方向或外圆来源无效')
    start = number(incoming[origin]['coordinate'])
    require(start == number(outgoing[origin]['coordinate']), f'{origin} 夹持起点移动')
    positions = {k: number(v['coordinate']) for k, v in incoming.items() if 'coordinate' in v}
    near, far = map(number, spec['keepout'])
    offset, width = bounds(spec['offset']), bounds(spec['width'], True)
    reach = tuple(a+b for a, b in zip(offset, width))
    require(near >= 0 and far >= 0 and offset[0] >= near
            and reach == bounds(spec['reach']), '外夹接触带边界或保留距离无效')
    first, last = offset[0], reach[1]
    require(len(spec['checks']) == len(changes)+1, '缺少逐步夹持记录')
    cut_edges = {k: v for k, v in incoming.items() if v.get('kind') == 'od_chamfer'}
    observations = []
    for i, check in enumerate(spec['checks']):
        if i:
            change = changes[i-1]
            if change['method'] == 'chamfer_od':
                cut_edges[change['feature']] = dict(outgoing[change['feature']], source=change['source'])
            for key in change.get('carried_chamfers', ()):
                require(key in cut_edges and cut_edges[key]['source'] == change['source'],
                        '夹持段倒角分段次序不符')
                cut_edges[key] = dict(cut_edges[key], source=change['land'])
            key = change.get('shoulder', change['feature'])
            if 'coordinate' in outgoing[key]:
                positions[key] = number(outgoing[key]['coordinate'])
            if 'far_shoulder' in change:
                far_face = change['far_shoulder']
                positions[far_face] = number(outgoing[far_face]['coordinate'])
        stop = check['stop']
        require(check['step'] == i and stop in positions, '夹持端面工步次序错误')
        length = sign*(positions[stop]-start)
        lo, hi = bounds(check['span'], True)
        trims = {}
        for face, entry in check.get('chamfers', {}).items():
            key = entry['feature']
            edge = cut_edges.get(key, {})
            require(face in (origin, stop) and edge.get('end') == face and edge['source'] == name,
                    '夹持倒角归属或次序错误')
            v = number(edge['leg'])
            l, h = bounds(entry['size'], True)
            require(l <= v <= h, '夹持段倒角实测超限')
            trims[face] = v
        require(set(trims) == {v['end'] for v in cut_edges.values() if v['source'] == name},
                '缺少夹持端的倒角')
        first_trim, last_trim = trims.get(origin, 0), trims.get(stop, 0)
        at_flat = i and change['method'] == 'mill_flat' and change['source'] == name
        require(bool(at_flat) == ('end_flat' in check), '夹持段未核对铣扁让位')
        if at_flat:
            flat = check['end_flat']
            edge = change['end']
            require(flat == dict(feature=change['feature'], end=edge, length=change['length'])
                    and edge in (origin, stop), '铣扁面与夹持段不一致')
            cut = number(outgoing[flat['feature']]['length'])
            low, high = bounds(flat['length'], True)
            require(low <= cut <= high and cut > trims.get(edge, 0), '夹持段铣扁实测超限')
            if edge == origin:
                first_trim = cut
            else:
                last_trim = cut
        p, q = _trim(check, origin)
        r, s = _trim(check, stop)
        require(lo <= length <= hi and length >= last+far+last_trim and first >= near+first_trim,
                f'{name} 工步 {i} 实测夹持长度不足或超限')
        require(check['remaining'] == pair((lo-far-s-last, hi-far-r-reach[0]))
                and check['usable'] == pair((lo-near-far-q-s, hi-near-far-p-r)),
                f'{name} 夹持长度或剩余间距与计划不一致')
        actual = dict(step=i, stop=stop, span=fmt(length),
                      usable=fmt(length-near-far-first_trim-last_trim),
                      remaining=fmt(length-last-far-last_trim))
        if trims:
            actual['chamfers'] = {f: fmt(v) for f, v in trims.items()}
        if at_flat:
            actual['end_flat'] = dict(end=edge, length=fmt(cut))
        observations.append(actual)
    critical, window = _window(spec)
    planned = spec['checks'][critical]
    observed = min(observations, key=lambda v: number(v['remaining']))
    require(critical == spec['limiting_step'] and spec['offset_window'] == window
            and number(window[0]) <= first <= offset[1] <= number(window[1]),
            '夹持起点可用范围与最短轴段不符')
    return dict(feature=name, origin=origin, direction=spec['direction'],
                contact_envelope=pair((start+sign*first, start+sign*last)),
                limiting_step=observed['step'], minimum_remaining=observed['remaining'],
                guaranteed=planned['remaining'][0], guaranteed_step=planned['step'],
                checks=observations)


def on_paper(proof, role, stations, along, sign, scale):
    """Locate on the measured axis, without adding a jaw, leader or dimension to the view."""
    from process_compare import EPS
    plan = proof['fixture']['grip']
    observation = measured(plan, proof['changes'], proof['incoming'], proof['outgoing'])
    require(observation == proof.get('grip'), '夹持区实测记录与工序不一致')
    name, origin = observation['feature'], observation['origin']
    target = observation['checks'][-1]
    wall = proof['outgoing'][name]
    stop = target['stop']
    sense = 1 if observation['direction'][0] == '+' else -1
    begin, end = stations[origin], stations[stop]
    tolerance = 2*EPS*scale+4e-6
    require(set((origin, stop)) == {t['face'] for t in proof['profile_edges'] if t['journal'] == name}
            and not wall.get('through_bore') and name in proof['clamp']
            and abs((end[along]-begin[along])*sign*sense-float(target['span'])*scale) <= tolerance
            and abs(end[1-along]-begin[1-along]) <= tolerance,
            f'{name} 夹持段与视图中的实际轴段不符')
    points = []
    for coordinate in observation['contact_envelope']:
        delta = number(coordinate)-number(proof['outgoing'][origin]['coordinate'])
        point = list(begin)
        point[along] += float(delta)*scale*sign
        points.append([round(v, 6) for v in point])
    return dict(feature=name, origin=origin, stop=stop, view=role, axis='XY'[along],
                contact_axis_xy=points, remaining_mm=target['remaining'],
                limiting_step=observation['limiting_step'], minimum_mm=observation['minimum_remaining'],
                guaranteed_mm=observation['guaranteed'], geometry_only=True)
