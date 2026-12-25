"""Trace a cylindrical through bore across successive cuts and turned shoulders."""
from math import dist

from process_chain import bounds, fmt, number, pair, require, sqrt_interval
from process_compare import EPS


def separate(state, cylinders, axis, center):
    """No inference of hole type from apparent rings or an annular face."""
    inner = [v for v in cylinders if v['side'] == 'inner']
    names = [k for k, v in state.items() if v['kind'] == 'through_bore']
    require(len(inner) == len(names) <= 1, '所见内圆与声明的通孔状态不符')
    if not names:
        return {}, 0.
    hole, = inner
    name, = names
    require(hole['complete'] and hole['axis'] == axis and dist(hole['center'], center) <= EPS
            and not set(hole).intersection(('flat_bottom', 'counterbore', 'drill_point')),
            f'{name} 限用同轴无台阶完整圆柱通孔')
    low, high = bounds(state[name]['diameter'], True)
    require(low <= number(hole['diameter']) <= high, f'{name} 实测通孔直径超出范围')
    measured = {k: hole[k] for k in ('axis', 'center', 'diameter', 'span')}
    return {name: dict(measured, through_bore=True)}, hole['diameter']/2


def check_walls(state, measured):
    for name, spec in state.items():
        if spec['kind'] != 'through_bore':
            continue
        hole = measured[name]
        span = [measured[f]['coordinate'] for f in spec['ends']]
        require(dist(hole['span'], span) <= EPS, f'{name} 内圆未接通两个实际端面')
        length = number(hole['span'][1])-number(hole['span'][0])
        low, high = bounds(spec['length'], True)
        require(low <= length <= high, f'{name} 通孔实际长度超限')
        walls = {}
        for feature, tolerance in spec['walls'].items():
            journal = measured[feature]
            delta = sum((number(x)-number(y))**2 for x, y in zip(journal['center'], hole['center']))
            require(delta <= number(tolerance['max_offset'])**2, f'{feature} 内外圆轴线偏移超限')
            radial = (number(journal['diameter'])-number(hole['diameter']))/2
            radial -= max((number(s) for s in journal.get('edge_trim', {}).values()), default=0)
            lo, hi = sqrt_interval(delta)
            require(radial > hi and radial-hi >= number(tolerance['minimum']),
                    f'{feature} 实测壁厚不足')
            walls[feature] = dict(thinnest=pair((radial-hi, radial-lo)),
                                  guaranteed=tolerance['minimum'])
        hole.update(length=fmt(length), walls=walls)


def bind(proof, row):
    from process_edges import _center
    from process_projection import frames
    for key, wall in proof['outgoing'].items():
        if not wall.get('through_bore'):
            continue
        axis = wall['axis']
        active = [c for c in row['changes'] if c['feature'] == key]
        if active:
            sight = active[-1]['direction']
        elif 'shaft_view' in row:
            sight = proof['outgoing'][row['shaft_view']]['normal']
        else:
            basis = frames(row['fixture'].get('setup_view'))
            sight = next(basis[k][2] for k in 'FRU' if basis[k][2][1] == axis)
        proof['view_from'][key] = sight
        ref = dict(feature=key, ends=row['outgoing'][key]['ends'], sight=sight)
        if active:
            proof['machined_bore'] = dict(ref, entry=active[-1]['entry'], entry_source='route',
                                          methods=[c['method'] for c in active])
        else:
            proof['retained_bore'] = ref
        rims = []
        for high in (0, 1):
            direction = '-+'[high]+axis
            far = direction != sight
            rims.append(dict(feature=key, entry=direction, role='exit' if far else 'mouth',
                             center=_center(wall, wall['span'][high]), extent=wall['span'],
                             diameter=wall['diameter'], sweep=360., is_exit=far, retained=not active))
        proof['through_edges'] = rims


def reference(proof):
    return 'machined_bore' if 'machined_bore' in proof else 'retained_bore'


def record(api, edge, view, scan, matrix, project, proof, seen):
    """Read the hidden native silhouette. An internal generator remains hidden even on a fresh cut."""
    from process_compare import AXES, geometry_signature
    from process_outline import match, silhouette
    name = proof[reference(proof)]['feature']
    target = dict(proof['outgoing'][name], feature=name)
    face, points = silhouette(api, edge, view, scan)
    surface = scan.faces[face]
    hits = match([target], matrix, surface, points, 'inner')
    if not hits:
        return
    require(len(hits) == 1, f'{name} 内孔轮廓归属不唯一')
    side = hits[0][1]
    axis = AXES.index(target['axis'])
    xy = [project([x/1000 for x in p])[:2] for p in sorted(points, key=lambda p: p[axis])]
    item = dict(side=side, xy_mm=xy, cylinder=geometry_signature([surface]))
    require(side not in seen or seen[side] == item, f'{name} 内孔轮廓来源不唯一')
    seen[side] = item


def readback(proof, openings, seen, axial, role, scale):
    """Compare both projected lines with the real inner wall and both OD end stations."""
    key = reference(proof)
    ref = proof[key]
    retained = key == 'retained_bore'
    name = ref['feature']
    bore = proof['outgoing'][name]
    entries = [o for o in openings if o['feature'] == name and o.get('retained') is retained]
    direction = 'sight' if retained else 'entry'
    require(len(entries) == 1 and entries[0].get(direction) == ref['sight']
            and entries[0]['view'] != role, f'{name} 缺少独立的轴端投影')
    if not retained:
        require(entries[0].get('entry_source') == 'route'
                and proof['outgoing'][ref['entry']]['normal'] == ref['sight'],
                f'{name} 加工孔口与路线指定端面不符')
    entry, = entries
    length = bore['span'][1]-bore['span'][0]
    require(abs(entry['wall_mm']-length) <= EPS and abs(entry['diameter_mm']-bore['diameter']) <= EPS,
            f'{name} 端视孔径或孔长与实际不符')
    require(set(seen) == {-1, 1}, f'{name} 内孔纵向轮廓不完整')
    lines = [seen[s] for s in (-1, 1)]
    eps = 2*EPS*scale+4e-6
    for line in lines:
        require(line['cylinder'] == entry['cylinder'] and
                abs(dist(*line['xy_mm'])-length*scale) <= eps, f'{name} 纵向轮廓来源或长度不符')
    for i, face in enumerate(ref['ends']):
        ends = [j[k]['xy_mm'] for j in axial for k in ('start', 'stop') if j[k]['face'] == face]
        pair_xy = [v['xy_mm'][i] for v in lines]
        midpoint = [(a+b)/2 for a, b in zip(*pair_xy)]
        require(len(ends) == 1 and dist(ends[0], midpoint) <= eps
                and abs(dist(*pair_xy)-bore['diameter']*scale) <= eps,
                f'{name} 与 {face} 的纵向投影未对齐或孔径变化')
    result = dict(feature=name, view=role, end_view=entry['view'], length_mm=bore['length'],
                  diameter_mm=bore['diameter'], walls=bore['walls'], generators=lines)
    if not retained:
        result.update(entry=ref['entry'], direction=ref['sight'], entry_source='route',
                      methods=ref['methods'])
    return result
