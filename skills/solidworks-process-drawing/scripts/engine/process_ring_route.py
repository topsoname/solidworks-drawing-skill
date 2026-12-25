"""Plan one indexed radial cut per operation on a straight annular blank."""
from copy import deepcopy

from process_chain import bounds, fields, identifier, pair, require
from process_compare import AXES
from process_indexing import moves
from process_projection import DIRECTIONS, _negative, frames
from process_ring_travel import chord, travel


def initial(stock):
    require(len(stock) == 1, '只支持单个直圆环毛坯')
    name, = stock
    spec = stock[identifier(name)]
    fields(spec, ('kind', 'axis', 'ends', 'outer', 'inner', 'length', 'outside_diameter', 'inside_diameter'))
    axis = identifier(spec['axis'])
    require(axis in list(AXES), '环件需用 X、Y 或 Z 表示轴线')
    ends = spec['ends']
    require(isinstance(ends, list) and len(ends) == 2, '需按小到大命名两个环形端面')
    labels = [identifier(k) for k in [*ends, spec['outer'], spec['inner']]]
    require(len(set(labels)) == 4 and name not in labels, '端面、内外圆和毛坯不可重名')
    out = deepcopy(spec)
    for key in ('outside_diameter', 'inside_diameter', 'length'):
        out[key] = pair(bounds(spec[key], True))
    require(bounds(out['outside_diameter'])[0] > bounds(out['inside_diameter'])[1], '环件无最小壁厚')
    return {name: out}


def _index(spec, station, total, blank, side):
    fields(spec, ('count', 'view', 'first_side', 'sense'), ('machine',))
    n = spec['count']
    require(type(n) is int and n in (2, 4) and n == total, '环件等分组需提供两或四个径向工位的全部工序')
    view, first = identifier(spec['view']), identifier(spec['first_side'])
    require(view in DIRECTIONS and view[1] == blank['axis'], '分度观察端应沿环件轴线')
    require(first in DIRECTIONS and first[1] != blank['axis'], '起始孔须在环件的径向')
    sign = spec['sense']
    require(sign in ('cw', 'ccw'), '需指定从给定端面观察的孔位顺序')
    # With the first side facing up, screen right is one clockwise step.
    right = frames(dict(front=view, up=first))['F'][0]
    order = [first, right, _negative(first), _negative(right)]
    index = (station-1)*(4//n)*(1 if sign == 'cw' else -1)
    require(side == order[index % 4], '实际指定进刀侧与分度顺序不符')
    result = dict(station=station, count=n, first_side=first, view=view,
                  feature_sense=sign, work_turn='ccw' if sign == 'cw' else 'cw',
                  step_deg=360//n, turns_before=station-1, reference='first_hole')
    if 'machine' in spec:
        machine = spec['machine']
        result['machine'] = moves(machine, n, 0)
        require(machine['zeroed_at'] == 'first', '环件只核实从首孔对准位置开始的分度')
    return result


def operation(state, op, indexing, total):
    from process_route import _references
    fields(op, ('id', 'locate', 'clamp', 'inspect_from', 'setup_view', 'steps'), ('highlight',))
    blanks = {k: v for k, v in state.items() if v['kind'] == 'ring'}
    blank, = blanks.values()
    sides = [blank['outer'], blank['inner'], *blank['ends']]
    references = {k: _references(op[k], sides, k) for k in ('locate', 'clamp', 'inspect_from')}
    require(isinstance(op['steps'], list) and len(op['steps']) == 1, '每次分度后单独核实一侧径向孔')
    step, = op['steps']
    fields(step, ('feature', 'method', 'entry', 'end', 'diameter', 'along'), ('breakthrough',))
    require(step['method'] == 'radial_drill' and step['end'] == 'to_bore',
            '仅限从外圆钻到内孔的单侧径向孔')
    name = identifier(step['feature'])
    require(name not in state and name not in sides, '径向孔与前序或来料表面重名')
    side = identifier(step['entry'])
    require(side in DIRECTIONS and side[1] != blank['axis'], '进刀侧必须与内孔轴线垂直')
    setup = op['setup_view']
    require(isinstance(setup, dict), '需给出径向孔装夹方向')
    frames(setup)
    require(setup['front'] == side and setup['up'][1] == blank['axis'], '主视应正对本序孔口，图上方沿环件轴线')
    along = step['along']
    fields(along, ('from', 'size'))
    origin = identifier(along['from'])
    require(origin in blank['ends'] and origin in op['inspect_from'], '轴向定位由指定检验端面起量')
    size = bounds(along['size'], True)
    diameter = bounds(step['diameter'], True)
    radius = diameter[1]/2
    length = bounds(blank['length'], True)
    require(min(size[0], length[0]-size[1]) > radius, '径向孔可能切到环形端面')
    outer, inner = (bounds(blank[k]) for k in ('outside_diameter', 'inside_diameter'))
    stop, _ = chord(outer, inner, diameter)
    hole = dict(kind='radial', side=side, diameter=pair(diameter),
                along={'from': origin, 'size': pair(size)}, end='to_bore',
                center_wall=pair(((outer[0]-inner[1])/2, (outer[1]-inner[0])/2)),
                full_exit_from_tangent=pair(stop))
    for prior in (v for k, v in state.items() if k not in blanks):
        require(prior['side'] != side, '同一侧径向工位重复')
        if prior['side'][1] != side[1]:
            require(diameter[1]**2+bounds(prior['diameter'])[1]**2 < inner[0]**2,
                    '相邻径向孔在内壁可能串通')
        if indexing is not None:
            require(prior['along'] == hole['along'] and prior['diameter'] == hole['diameter'],
                    '等分组应使用相同孔径要求与轴向起算关系')
    change = dict(feature=name, method=step['method'], result=hole)
    if indexing is not None:
        change['index_station'] = _index(indexing, len(state), total, blank, side)
    if 'breakthrough' in step:
        opposite, = (label for label in blank['ends'] if label != origin)
        stations = {origin: size, opposite: (length[0]-size[1], length[1]-size[0])}
        change['radial_travel'] = travel(step['breakthrough'], diameter, outer, inner, stations=stations)
    display = {}
    if 'highlight' in op:
        require(op['highlight'] == 'red_thick', '加工边显示方式无效')
        display['highlight'] = op['highlight']
    return dict(id=op['id'], profile='ring', fixture=dict(contact_verified=False, setup_view=deepcopy(setup)),
                incoming=state, outgoing={**state, name: hole}, control={name: [step['method']]},
                context_only=list(state), changes=[change], groups=[], chains={}, depths={},
                **references, **display)
