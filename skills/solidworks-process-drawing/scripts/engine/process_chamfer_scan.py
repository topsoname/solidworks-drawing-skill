"""Match both ends of each coaxial external 45 degree chamfer, independent of feature order."""
from math import dist, pi, sqrt

from process_chain import bounds, fmt, number, require
from process_compare import AXES, EPS, _axis, _vector, geometry_signature


def external_rims(part, scan, api):
    from process_taper_stage import circle
    cones = [i for i, face in enumerate(scan.faces) if face['code'][0] == 4003]
    if not cones or any(scan.faces[i].get('rev') is not False for i in cones):
        return {}
    if not all(f['code'][0] in (4001, 4002, 4003) for f in scan.faces):
        return {}
    bodies = part.GetBodies2(0, False)
    if not bodies or len(bodies) != 1:
        return {}
    found = {}
    for edge in api.call(bodies[0].GetEdges) or ():
        adj = scan.adj(edge)
        if len(adj) != 2 or any(i < 0 or i >= len(scan.faces) for i in adj):
            continue
        faces = [scan.faces[i] for i in adj]
        kinds = [f['code'][0] for f in faces]
        if sorted(kinds) not in ([4001, 4003], [4002, 4003]):
            continue
        ring = circle(edge, faces, api)
        if not ring:
            return {}
        token = geometry_signature([faces[kinds.index(4003)]])
        which = 'flat' if 4001 in kinds else 'od'
        pair = found.setdefault(token, {})
        if which in pair:
            return {}
        pair[which] = ring
    if len(found) != len(cones) or any(set(v) != {'flat', 'od'} for v in found.values()):
        return {}
    return dict(od_rims=found)


def _ring(item, k, center):
    require(isinstance(item, dict), '倒角端部缺少圆边')
    xyz = _vector(item.get('center'), 3)
    d, arc = _vector([item.get('diameter'), item.get('sweep')], 2)
    normal = _vector(item.get('normal'), 3)
    require(_axis(normal) == k and d > 0 and abs(arc-360) < 1e-6 and
            dist([xyz[i] for i in range(3) if i != k], center) <= EPS,
            '倒角需为同轴的完整正截圆')
    return number(xyz[k]), number(d)


def _cone(physical, spec, surface, pair):
    """Use the two edge measurements for the limits, not the rounded face box."""
    k = AXES.index(physical['axis'])
    axis_sign = 1 if spec['direction'][0] == '+' else -1
    params = _vector(surface.get('props'), 8)
    _, area, box = surface['code']
    center = physical['center']
    require(surface.get('rev') is False and _axis(params[3:6]) == k
            and abs(params[3+k]-1000*axis_sign) <= EPS and abs(1000*pi/4-params[7]) <= .000051,
            '外倒角材料侧、收缩方向或半角错误')
    z, major = _ring(pair['od'], k, center)
    u, minor = _ring(pair['flat'], k, center)
    leg = (u-z)*axis_sign
    require(major == number(physical['diameter']) and major > minor
            and abs(float(z)-physical['span'][int(axis_sign > 0)]) <= EPS,
            '倒角未从原直径向端面收缩')
    lo, hi = bounds(spec['size'], True)
    radial = (major-minor)/2
    require(lo <= leg <= hi and lo <= radial <= hi and abs(float(leg-radial)) < 2e-9,
            f"倒角 {spec['source']} 至 {spec['end']} 轴向 {fmt(leg)} 径向 {fmt(radial)} mm 超限或不等")
    high = float(major)/2
    require(max(abs(a-b) for a, b in zip(sorted((float(z), float(u))), (box[k], box[k+3]))) <= EPS
            and abs(params[6] + axis_sign*(params[k]-float(z)) - high) <= EPS,
            '锥面轴向范围或参考圆半径错误')
    for j, x in zip([j for j in range(3) if j != k], center):
        require(abs(params[j]-x) <= EPS and abs(box[j]-x+high) <= EPS
                and abs(box[j+3]-x-high) <= EPS, '倒角轴心或包围盒错误')
    area_ref = pi*float(major+minor)/2*sqrt(2)*float(leg)
    require(abs(area-area_ref) <= max(.0001, 2*pi*high*EPS), '倒角面积与圆边不符')
    return dict(kind='od_chamfer', source=spec['source'], end=spec['end'],
                direction=spec['direction'], leg=fmt(leg), wall=geometry_signature([surface]),
                od=pair['od'], flat=pair['flat'])


def resolve(state, report, measured):
    """Extend stations to the flat planes while retaining the actual cylindrical span."""
    from process_compare import _cylinder
    requested = {k: v for k, v in state.items() if v['kind'] == 'od_chamfer'}
    cones = [f for f in report['faces'] if f['code'][0] == 4003]
    rings = report.get('od_rims', {})
    require(isinstance(rings, dict) and len(requested) == len(cones) == len(rings),
            '外倒角数量或端部圆边证据不足，请重新 inspect')
    bindings = {}
    for face in cones:
        token = geometry_signature([face])
        pair = rings.get(token)
        require(isinstance(pair, dict) and set(pair) == {'od', 'flat'}
                and all(isinstance(v, dict) for v in pair.values()), '外倒角与圆边不能配对')
        # Confirm the OD and plane via their actual adjacency, even on similar shoulders.
        neighbors = []
        for key, kind in (('od', 4002), ('flat', 4001)):
            items = [f for f in report['faces'] if f['code'][0] == kind
                     and geometry_signature([face, f]) == pair[key].get('faces')]
            require(len(items) == 1, '倒角邻面与实际轴段或端面不符')
            neighbors.append(items[0])
        cylinder, flat = neighbors
        _, area, box = cylinder['code']
        wall = _cylinder(cylinder, box, area)
        require(wall and wall['side'] == 'outer' and wall['complete'], '倒角缺少完整相邻外圆')
        k = AXES.index(wall['axis'])
        planar = _vector(flat.get('props'), 3)
        direction = ('+' if planar[k] > 0 else '-')+wall['axis']
        names = [key for key, spec in requested.items()
                 if spec['direction'] == direction
                 and all(wall[p] == measured[spec['source']][p] for p in ('center', 'diameter'))
                 and wall['span'] == measured[spec['source']].get('straight_span',
                                                                  measured[spec['source']]['span'])]
        require(len(names) == 1 and names[0] not in measured, '倒角不能唯一归到指定外圆端部')
        key, = names
        spec = requested[key]
        data = _cone(wall, spec, face, pair)
        measured[key] = data
        source, end = spec['source'], spec['end']
        obj = measured[source]
        side = int(direction[0] == '+')
        obj.setdefault('straight_span', list(obj['span']))
        obj['span'][side] = data['flat']['center'][k]
        obj.setdefault('edge_trim', {})[end] = data['leg']
        bindings[source, end] = data['flat']['diameter']/2, flat
    return bindings
