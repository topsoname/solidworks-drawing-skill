"""Plans for a round-nosed fork, with independent machining of each lug."""
from copy import deepcopy

from process_chain import bounds, fields, fmt, identifier, pair, require, number, sqrt_interval
from process_compare import AXES
from process_projection import DIRECTIONS, _negative, frames


def _diff(a, b):
    return a[0]-b[1], a[1]-b[0]


def _inside(limits, spec, label):
    low, high = bounds(spec)
    require(low <= limits[0] and limits[1] <= high, f'{label} {pair(limits)} 超出 {pair((low, high))}')


def initial(stock):
    require(len(stock) == 1, '需单件六面方料')
    name, = stock
    row = stock[identifier(name)]
    fields(row, ('kind', 'length_axis', 'height_axis', 'length', 'width', 'height'))
    x, z = identifier(row['length_axis']), identifier(row['height_axis'])
    require(x in DIRECTIONS and z in DIRECTIONS and x[1] != z[1], '长度、竖向须为不同的模型轴')
    y, = set(AXES)-{x[1], z[1]}
    sizes = {key: pair(bounds(row[key], True)) for key in ('length', 'width', 'height')}
    body = dict(kind='fork_stock', length_axis=x, width_axis=y, height_axis=z, **sizes)
    labels = _references(body)
    require(name not in labels, '方料与表面重名')
    return {name: body}


def _references(body):
    sides = ['-'+body['width_axis'], '+'+body['width_axis']]
    labels = {'bottom', 'end', *sides}
    if 'deck' in body:
        labels.add('deck')
        labels.update('inside.'+k for k in sides)
        labels.update('shoulder.'+k for k in sides)
        labels.update('top.'+k for k in sides if k not in body['rounded'])
    else:
        labels.update(['front', 'top'])
    return labels


def _profile(body, step):
    fields(step, ('method', 'feature', 'deck', 'lug_length', 'walls'))
    require('deck' not in body, '重复铣叉形轮廓')
    deck = bounds(step['deck'], True)
    length = bounds(step['lug_length'], True)
    walls = step['walls']
    y = body['width_axis']
    fields(walls, ('-'+y, '+'+y))
    dimensions = {k: bounds(v, True) for k, v in walls.items()}
    require(sum(v[1] for v in dimensions.values()) < bounds(body['width'])[0], '两耳之间无间隙')
    require(bounds(body['height'])[0] > deck[1]+length[1]/2, '耳板露出高度不足')
    require(bounds(body['length'])[0] > length[1]+bounds(body['width'])[1]/2, '耳板与底板圆端重叠')
    body.update(deck=pair(deck), lug_length=pair(length), rounded=[],
                walls={k: pair(v) for k, v in dimensions.items()})


def _clear(body, wall):
    port = wall['port']
    offset = bounds(wall['from_end'])
    radius = bounds(wall['diameter'])[1]/2
    width, ear = bounds(body['width']), bounds(body['lug_length'])
    if port == 'pad':
        require(offset[0]-radius > ear[1], '底孔与耳板所在区域重叠')
        low, high = bounds(wall['from_low_side'])
        for w in width:
            dx = max(0, offset[1]-bounds(body['length'])[0]+w/2)
            dy = max(abs(low-w/2), abs(high-w/2))
            require(w/2 > radius and dx**2+dy**2 < (w/2-radius)**2, '底孔可能切入圆端或外侧面')
    else:
        low, high = bounds(wall['from_bottom'])
        require(low-radius > bounds(body['deck'])[1], '耳孔与底板相交')
        require(high+radius < bounds(body['height'])[0] and
                radius < offset[0] and offset[1]+radius < ear[0], '耳孔切入板边')
        if port in body['rounded']:
            for t in ear:
                dx = max(abs(x-t/2) for x in offset)
                dz = max(0, high-bounds(body['height'])[0]+t/2)
                require(dx**2+dz**2 < (t/2-radius)**2, '耳孔切入圆头')


def _bottom(state, body, step, change):
    fields(step, ('method', 'feature', 'remove', 'deck'), ('hole_heights',))
    removal = bounds(step['remove'], True)
    require(bounds(body['deck'])[0] > removal[1], '铣底会切到台面')
    for k in ('deck', 'height'):
        body[k] = pair(_diff(bounds(body[k]), removal))
    _inside(bounds(body['deck']), step['deck'], '留底厚度')
    heights = step.get('hole_heights', {})
    require(isinstance(heights, dict), '按现有耳孔给出铣底后的受控孔高')
    moved = {}
    for name, obj in state.items():
        if obj.get('port') and obj['port'] != 'pad':
            after = _diff(bounds(obj['from_bottom']), removal)
            moved[name] = dict(before=obj['from_bottom'], after=pair(after))
            obj['from_bottom'] = pair(after)
            if name in heights:
                _inside(after, heights[name], f'{name} 换基准后孔高')
    require(not heights.keys()-moved.keys(), '孔高复核须对应已有耳孔')
    change.update(remove=pair(removal), shifted_heights=moved)


def _bore(state, body, step, name, change):
    first = step['method'] == 'drill'
    if first:
        port = identifier(step.get('port'))
        require(port in body['walls'] or port == 'pad', '须注明一个实际外侧或底板孔')
        second = 'from_low_side' if port == 'pad' else 'from_bottom'
        fields(step, ('method', 'feature', 'port', 'diameter', 'from_end', second), ('max_axis_offset',))
        require(name not in state and name not in _references(body), '加工要素重名')
        require(not any(v.get('port') == port for v in state.values()), '同一板已开孔，改径需复用该孔')
        item = state[name] = dict(kind='fork_bore', port=port)
        for key in ('from_end', second):
            item[key] = pair(bounds(step[key], True))
    else:
        fields(step, ('method', 'feature', 'diameter'))
        item = state.get(name)
        require(item and item.get('kind') == 'fork_bore', '须对应已有的底孔或耳孔')
        port = item['port']
        require(bounds(step['diameter'], True)[0] > bounds(item['diameter'])[1], '旧孔与新孔未保证扩大量')
    item['diameter'] = pair(bounds(step['diameter'], True))
    _clear(body, item)
    if 'max_axis_offset' in step:
        require(port != 'pad', '两耳中心偏移仅适用于两侧耳孔')
        opposite = next((v for v in state.values() if v.get('port') == _negative(port)), None)
        require(opposite, '另一耳尚未开孔')
        limit = number(step['max_axis_offset'])
        squared = sum(max(map(abs, _diff(bounds(item[k]), bounds(opposite[k]))))**2
                      for k in ('from_end', 'from_bottom'))
        require(limit >= 0 and squared <= limit**2, '两耳孔心在独立定位极限下可能超过指定偏移')
        change.update(max_axis_offset=fmt(limit), predicted_axis_offset=pair(sqrt_interval(squared)))
    change.update(cut='open_bore' if first else 'enlarge_bore', port=port)
    return body['height_axis'] if port == 'pad' else port


def operation(before, op):
    from process_route import _references as references
    fields(op, ('id', 'steps', 'locate', 'clamp', 'inspect_from'), ('highlight', 'setup_view'))
    require(isinstance(op['steps'], list) and len(op['steps']) == 1, '请按一次轮廓加工或一侧孔加工逐序给出')
    state = deepcopy(before)
    stock, = [k for k, v in state.items() if v['kind'] == 'fork_stock']
    body = state[stock]
    labels = _references(body)
    locate = references(op['locate'], labels, '定位基准')
    clamp = references(op['clamp'], labels, '夹紧接触')
    step, = op['steps']
    require(isinstance(step, dict), '需提供工步参数')
    name, method = identifier(step.get('feature')), identifier(step.get('method'))
    change = dict(feature=name, method=method, cut=method)
    z, y = body['height_axis'], body['width_axis']
    if method != 'fork_profile':
        require('deck' in body, '须先成形两耳及底板')
    if method in ('drill', 'bore', 'ream'):
        entry = _bore(state, body, step, name, change)
        access = 'deck' if entry == z else entry
    else:
        require(stock == name, '外形加工须对应本件方料')
        if method == 'fork_profile':
            _profile(body, step)
            entry, access = z, 'top'
        elif method == 'face_bottom':
            _bottom(state, body, step, change)
            entry, access = _negative(z), 'bottom'
        else:
            require(method == 'round_lug', '叉形件不支持此加工方式')
            fields(step, ('method', 'feature', 'port'))
            entry = access = identifier(step['port'])
            require(entry in body['walls'] and entry not in body['rounded'], '圆头侧别有误或重复加工')
            body['rounded'].append(entry)
            for obj in state.values():
                if obj.get('port') == entry:
                    _clear(body, obj)
            change.update(port=entry)
    require(access not in locate+clamp, '进刀面同时用于定位或夹紧，需另核让位')
    retained = _references(body)
    require(set(locate+clamp) <= retained, '本序将去掉定位或夹紧所用表面')
    inspect = references(op['inspect_from'], retained, '检验起点')
    if method in ('drill', 'bore', 'ream'):
        origin = '-'+y if entry == z else 'bottom'
        require('end' in inspect and origin in inspect, '孔位检验须包括端面及另一向的实际起算面')
    if method == 'face_bottom':
        require('deck' in inspect, '铣底后须由台面核对底板厚度')
        require(not change['shifted_heights'] or 'bottom' in inspect, '换基准须从新底面核实耳孔高度')
    setup = deepcopy(op.get('setup_view', dict(front=entry, up=z if entry[1] == y else '+'+y)))
    frames(setup)
    require(setup['front'] == entry, '叉形件须以本序进刀侧作为主视方向')
    fixture = dict(setup_view=setup, contact_verified=False)
    display = {}
    if 'highlight' in op:
        require(op['highlight'] == 'red_thick', '加工边显示方式无效')
        display['highlight'] = op['highlight']
    change.update(entry=entry, result=state[name])
    return dict(id=op['id'], profile='fork', fixture=fixture, incoming=before, outgoing=state,
                control={name: [method]}, context_only=[k for k in state if k != name], changes=[change],
                locate=locate, clamp=clamp, inspect_from=inspect, groups=[], chains={}, depths={}, **display)
