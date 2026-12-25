"""Plan machining on a cut-to-length angle. Local wall thickness governs through work."""
from copy import deepcopy

from process_chain import bounds, fields, fmt, identifier, pair, require
from process_compare import AXES
from process_projection import DIRECTIONS, frames, _negative

METHODS = {'drill': 'bore', 'round_corners': 'corners', 'mill_notch': 'notch'}


def _minus(a, b):
    return a[0]-b[1], a[1]-b[0]


def initial(stock):
    require(len(stock) == 1, '只支持单根已下料的直角型材')
    key, = stock
    spec = stock[identifier(key)]
    fields(spec, ('kind', 'width', 'sides', 'legs'), ('root_radius',))
    width = bounds(spec['width'], True)
    sides = spec['sides']
    require(isinstance(sides, list) and len(sides) == 2, '按坐标从小到大给出两个下料端面')
    labels = [identifier(k) for k in sides]
    raw = spec['legs']
    require(isinstance(raw, list) and len(raw) == 2, '须给出两翼截面和端面')
    legs = {}
    for leg in raw:
        fields(leg, ('inner', 'outer', 'tip', 'normal', 'thickness', 'length'))
        normal = identifier(leg['normal'])
        require(normal in DIRECTIONS and normal[1] not in legs, '两内表面须相互垂直')
        for k in ('inner', 'outer', 'tip'):
            labels.append(identifier(leg[k]))
        legs[normal[1]] = dict(leg, thickness=pair(bounds(leg['thickness'], True)),
                               length=pair(bounds(leg['length'], True)))
    require(len(set(labels)) == 8 and key not in labels, '端面与型材名称需互不相同')
    root = bounds(spec['root_radius'], True) if 'root_radius' in spec else (0, 0)
    for z, leg in legs.items():
        other, = legs.keys()-{z}
        require(bounds(leg['length'])[0] > bounds(legs[other]['thickness'])[1]+root[1],
                '另一翼厚度和内根已占满本翼长度')
    x, = set(AXES)-legs.keys()
    description = dict(kind='angle', width=pair(width), width_axis=x, sides=sides[:], legs=legs)
    if root[0]:
        description['root_radius'] = pair(root)
    return {key: description}


def _position(item, references):
    fields(item, ('from', 'size'))
    start = identifier(item['from'])
    require(start in references, '尺寸起算面与测量方向不符')
    offset = bounds(item['size'], True)
    return start, offset, {'from': start, 'size': pair(offset)}


def _cut(stock, step):
    require(isinstance(step, dict), '需明确加工工步')
    method = identifier(step.get('method'))
    require(method in METHODS, '直角型材仅支持单翼钻通、双外角铣圆或端部半圆缺口')
    kind = METHODS[method]
    extra = {'bore': ('diameter', 'end', 'across', 'along'), 'corners': ('radius',),
             'notch': ('radius', 'across')}
    fields(step, ('method', 'feature', 'entry', *extra[kind]), ('guide',) if kind == 'bore' else ())
    entry = identifier(step['entry'])
    legs = stock['legs']
    found = [z for z, v in legs.items() if entry in (v['inner'], v['outer'])]
    require(len(found) == 1, '进刀面应为型材一翼的内面或外面')
    z, = found
    y, = legs.keys()-{z}
    leg, other = legs[z], legs[y]
    direction = leg['normal'] if entry == leg['inner'] else _negative(leg['normal'])
    width = bounds(stock['width'])
    length, foot = bounds(leg['length']), bounds(other['thickness'])
    available = _minus(length, foot)
    fillet = bounds(stock.get('root_radius', [0, 0]))
    result = dict(kind='angle_cut', form=kind, axis=z, entry=entry, normal=direction,
                  thickness=leg['thickness'][:])
    if kind == 'bore':
        require(step['end'] == 'through', '此工序仅核对单翼通孔')
        dia = bounds(step['diameter'], True)
        radius = dia[1]/2
        result.update(diameter=pair(dia), end='through')
        start, d, result['along'] = _position(step['along'], (leg['tip'], other['inner'], other['outer']))
        if start == leg['tip']:
            root, tip = _minus(available, d), d
        elif start == other['inner']:
            root, tip = d, _minus(available, d)
        else:
            root, tip = _minus(d, foot), _minus(length, d)
        require(root[0] > radius+fillet[1] and tip[0] > radius, '孔口可能切入内根或自由端')
        clearance = root[0]-fillet[1]-radius
        result.update(root_distance=pair(root), tip_distance=pair(tip))
    else:
        radii = bounds(step['radius'], True)
        radius = radii[1]
        clearance = available[0]-radius-fillet[1]
        require(width[0] > 2*radius and clearance > 0, '外圆角或半圆缺口超出翼板可加工区')
        result.update(radius=pair(radii), tip=leg['tip'])
    if fillet[1]:
        result['min_root_clearance_mm'] = fmt(clearance)
    if kind != 'corners':
        start, d, result['across'] = _position(step['across'], stock['sides'])
        distances = [d, _minus(width, d)]
        if start == stock['sides'][1]:
            distances.reverse()
        require(min(v[0] for v in distances) > radius, '两侧实面留量不足')
        result['side_distances'] = [pair(v) for v in distances]
    return result


def _separation(state, z):
    items = [v for v in state.values() if v.get('axis') == z]
    cuts = {v['form']: v for v in items}
    require(len(items) == len(cuts), '同翼同一类加工只核对一处')
    corner = bounds(cuts['corners']['radius'])[1] if 'corners' in cuts else 0
    if 'notch' in cuts:
        notch = cuts['notch']
        radius = bounds(notch['radius'])[1]
        require(min(bounds(v)[0] for v in notch['side_distances']) > corner+radius,
                '缺口与外圆角之间未留实面')
    if 'bore' in cuts:
        hole = cuts['bore']
        r = bounds(hole['diameter'])[1]/2
        end = bounds(hole['tip_distance'])[0]
        if corner > r:
            x = min(bounds(v)[0] for v in hole['side_distances'])
            require(max(0, corner-x)**2+max(0, corner-end)**2 < (corner-r)**2,
                    '通孔可能与外圆角相交')
        if 'notch' in cuts:
            # Measure from the same side so a shared width cancels.
            if hole['across']['from'] == notch['across']['from']:
                lo, hi = _minus(bounds(hole['across']['size']), bounds(notch['across']['size']))
            else:
                lo, hi = _minus(bounds(hole['side_distances'][0]), bounds(notch['side_distances'][0]))
            require(max(0, lo, -hi)**2+end**2 > (r+radius)**2, '通孔可能与半圆缺口相交')


def operation(before, op):
    from process_route import _references
    fields(op, ('id', 'locate', 'clamp', 'inspect_from', 'steps'), ('setup_view', 'highlight'))
    blank, = [v for v in before.values() if v['kind'] == 'angle']
    faces = set(blank['sides'])
    for leg in blank['legs'].values():
        faces.update(leg[k] for k in ('inner', 'outer', 'tip'))
    locate = _references(op['locate'], faces, '装夹定位')
    clamp = _references(op['clamp'], faces, '夹紧接触')
    inspect = _references(op['inspect_from'], faces, '检验起点')
    require(isinstance(op['steps'], list) and len(op['steps']) == 1, '请逐序给出单翼的一项加工')
    step, = op['steps']
    cut = _cut(blank, step)
    name = identifier(step['feature'])
    require(name not in before and name not in faces, '加工要素与型材、表面或前序重名')
    require(cut['entry'] not in locate+clamp, '请核实同面装夹与进刀间的让位')
    for key in ('across', 'along'):
        if key in cut:
            require(cut[key]['from'] in inspect, '检验起点不包含给定的定位尺寸基准')
    state = {**before, name: cut}
    _separation(state, cut['axis'])
    fixture, display = dict(contact_verified=False), {}
    if 'setup_view' in op:
        require(isinstance(op['setup_view'], dict), '需明确装夹方向')
        frames(op['setup_view'])
        fixture['setup_view'] = deepcopy(op['setup_view'])
    if 'highlight' in op:
        require(op['highlight'] == 'red_thick', '加工边显示方式无效')
        display['highlight'] = op['highlight']
    step_info = dict(feature=name, method=step['method'], result=cut)
    if 'guide' in step:
        from process_angle_guide import guidance
        step_info['guide'] = guidance(step['guide'], cut, blank)
    return dict(id=op['id'], profile='angle', fixture=fixture, incoming=before, outgoing=state,
                control={name: [step['method']]}, context_only=list(before), changes=[step_info],
                locate=locate, clamp=clamp, inspect_from=inspect, groups=[], chains={}, depths={}, **display)
