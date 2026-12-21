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


def advance(grip, state, step, changed):
    """A split can silently shorten the uncut source journal or move it off the anchor."""
    name, origin = grip['feature'], grip['origin']
    wall = state[name]
    i = int(grip['direction'][0] == '-')
    require(origin not in changed and wall['ends'][i] == origin, f'{name} 夹持起点被切去或换面')
    low, high = bounds(wall['length'], True)
    near, far = map(number, grip['keepout'])
    a, b = bounds(grip['reach'])
    clearance = low-far-b, high-far-a
    stop = wall['ends'][1-i]
    require(clearance[0] >= 0,
            f'{name} 在 {stop} 端夹持长度不足，最差还缺 {fmt(-clearance[0])} mm')
    grip['checks'].append(dict(step=step, stop=stop, span=wall['length'],
                               usable=pair((low-near-far, high-near-far)),
                               remaining=pair(clearance)))
    # Intersection of the allowed starting offsets over all cuts made in one setup.
    critical = min(grip['checks'], key=lambda c: number(c['span'][0]))
    grip['limiting_step'] = critical['step']
    limit = number(critical['span'][0])-far-number(grip['width'][1])
    grip['offset_window'] = pair((near, limit))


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
    observations = []
    for i, check in enumerate(spec['checks']):
        if i:
            change = changes[i-1]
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
        require(lo <= length <= hi and length >= last+far, f'{name} 工步 {i} 实测夹持长度不足或超限')
        require(check['remaining'] == pair((lo-far-last, hi-far-reach[0]))
                and check['usable'] == pair((lo-near-far, hi-near-far)),
                f'{name} 夹持长度或剩余间距与计划不一致')
        observations.append(dict(step=i, stop=stop, span=fmt(length), usable=fmt(length-near-far),
                                 remaining=fmt(length-last-far)))
    planned = min(spec['checks'], key=lambda c: number(c['span'][0]))
    observed = min(observations, key=lambda v: number(v['remaining']))
    require(planned['step'] == spec['limiting_step']
            and spec['offset_window'] == pair((near, number(planned['span'][0])-far-width[1])),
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
