"""Describe the material retained on a stepped plate and the faces used to locate each cut."""
from copy import deepcopy

from process_chain import bounds, fields, fmt, identifier, number, pair, require
from process_projection import DIRECTIONS, frames

METHODS = {'mill_land': 'land', 'mill_channel': 'channel', 'mill_pocket': 'pocket'}


def _positions(item, lo, hi):
    fields(item, ('from', 'wall_positions'), ('opposite_margin','median_check'))
    stations = item['wall_positions']
    require(isinstance(stations, list) and len(stations) == 2, '需从同一外侧面依次给出近壁、远壁位置')
    near, far_wall = [bounds(v, True) for v in stations]
    a, b = near
    c, d = far_wall
    require(b < c, '给定两壁位置可能重叠')
    controls = dict(wall_positions=[pair(near), pair(far_wall)], station_difference=pair((c-b, d-a)))
    if 'opposite_margin' in item:
        left, right = bounds(item['opposite_margin'], True)
        # For each admitted blank width W the far station v and remaining
        # margin m must satisfy W = v + m. They are not independent widths.
        require(c+left <= lo <= hi <= d+right, '部分料宽下远壁位置和对侧边距不能同时满足')
        tail = max(left, lo-d), min(right, hi-c)
        c, d = max(c, lo-right), min(d, hi-left)
        controls.update(opposite_margin=pair((left, right)), feasible_far_wall=pair((c, d)))
    else:
        tail = lo-d, hi-c
    require(tail[0] > 0, '远壁位置超出料宽')
    width = c-b, d-a
    return width, near, tail, controls


def _median(shift, item):
    """Signed, parallel-plane section only. A full tolerance-zone width is not an offset."""
    result = dict(center_range=pair(shift))
    if 'median_check' in item:
        rule = item['median_check']
        fields(rule, ('limits',), ('reference_shift',))
        left, right = bounds(rule['limits'])
        # With no transfer the actual stock median is the datum itself.
        a,b = bounds(rule.get('reference_shift',[0,0]))
        possible = a+shift[0], b+shift[1]
        available = left-a, right-b
        require(available[0] <= available[1], '前序中面偏移范围已宽于本次允许范围')
        require(left <= possible[0] <= possible[1] <= right,
                f'截面中面偏移 {pair(possible)} mm 超出要求，本次相对料宽中点须在 {pair(available)} mm 内')
        result['median_check'] = dict(limits=pair((left,right)), reference_shift=pair((a,b)),
                                      available=pair(available), resulting=pair(possible))
    return result


def _span(item, planes, sizes, axis):
    require(isinstance(item, dict), '需声明侧壁定位')
    stations = 'wall_positions' in item
    methods = ('margin', 'center_shift', 'near_from_center')
    if not stations:
        fields(item, ('from', 'width'), (*methods,'median_check'))
    ref = identifier(item.get('from'))
    require(ref in sizes and planes[ref][1] != axis, '侧壁起点须在已知横向尺寸的外侧面')
    lo, hi = sizes[ref]
    if stations:
        (a, b), near, far, place = _positions(item, lo, hi)
        # The near station is independent of the opposite material margin.
        # The latter already includes the constraint W = far station + margin.
        shift = (near[0]-far[1])/2, (near[1]-far[0])/2
    else:
        a, b = bounds(item['width'], True)
        require(sum(k in item for k in methods)==1, '每向只选单边定位、中心定位或中点到近壁')
        if 'margin' in item:
            near = bounds(item['margin'], True)
            far = lo-b-near[1], hi-a-near[0]
            shift = near[0]+(a-hi)/2, near[1]+(b-lo)/2
            place = dict(margin=pair(near))
        elif 'near_from_center' in item:
            left, right = bounds(item['near_from_center'])
            near = lo/2+left, hi/2+right
            far = lo/2-right-b, hi/2-left-a
            shift = left+a/2, right+b/2
            place = dict(near_from_center=pair((left,right)))
        else:
            left, right = shift = bounds(item['center_shift'])
            near = (lo-b)/2+left, (hi-a)/2+right
            far = (lo-b)/2-right, (hi-a)/2-left
            place = dict(center_shift=pair(shift))
    require(min(near[0], far[0]) > 0, f'{ref} 两侧不能保证有完整的保留区或切除区')
    margins = [pair(near), pair(far)]
    if planes[ref][0] == '+':
        margins.reverse()
    return planes[ref][1], dict(origin=ref, width=pair((a, b)), margins=margins,
                               **place, **_median(shift,item))


def _tool(tool, shape):
    fields(tool, ('diameter',), ('center_spacing',))
    small, large = bounds(tool['diameter'], True)
    form, spans = shape['form'], shape['dimensions']
    if form == 'pocket':
        require(large <= 2*bounds(shape['radius'])[0], '精加工刀具半径可能大于内圆角')
    if form == 'channel':
        require(large <= bounds(next(iter(spans.values()))['width'])[0], '刀具直径可能大于槽宽')
    evidence = dict(diameter=pair((small, large)))
    if 'center_spacing' in tool:
        paths = tool['center_spacing']
        require(isinstance(paths, dict) and set(paths) == set(spans), '两侧刀心间距须逐向对应')
        widths, spacing = {}, {}
        for key, spec in spans.items():
            x, y = bounds(paths[key])
            require(x >= 0, '刀心间距不能为负')
            # The stock is between the two tool tracks on a land and outside them on a pocket.
            width = (x-large, y-small) if form == 'land' else (x+small, y+large)
            a, b = bounds(spec['width'])
            require(a <= width[0] <= width[1] <= b,
                    f'{key} 向实际刀心间距和刀径推得宽度 {pair(width)} mm，与要求不符')
            widths[key], spacing[key] = pair(width), pair((x, y))
        evidence.update(swept_width=widths, center_spacing=spacing)
    return evidence


def _cut(step, planes, sizes, prior):
    method = identifier(step.get('method'))
    require(method in METHODS, '同一装夹只支持同一轮廓的分步加工')
    form = METHODS[method]
    common = ('method', 'feature', 'entry', 'depth', 'spans')
    fields(step, (*common, 'radius') if form == 'pocket' else common, ('min_web', 'tool'))
    entry = identifier(step['entry'])
    require(entry in sizes, '需给出加工侧外表面及其至底面的厚度')
    normal = planes[entry]
    depth = bounds(step['depth'], True)
    web = sizes[entry][0]-depth[1], sizes[entry][1]-depth[0]
    minimum = number(step.get('min_web', 0))
    require(minimum >= 0 and 0 < web[0] and web[0] >= minimum, '槽底或台阶剩余厚度不足')
    items = step['spans']
    qty = 2 if form == 'pocket' else 1
    require(isinstance(items, list) and len(items) == qty, '侧壁对数与加工结构不一致')
    dims = dict(_span(item, planes, sizes, normal[1]) for item in items)
    require(len(dims) == qty, '型腔的定位和宽度需分别对应两个正交方向')
    result = dict(kind='panel', form=form, normal=normal, entry=entry, dimensions=dims,
                  depth=pair(depth), web=pair(web), min_web=fmt(minimum))
    if form == 'pocket':
        radius = bounds(step['radius'], True)
        require(all(bounds(w['width'])[0] > 2*radius[1] for w in dims.values()),
                '内圆角可能消掉直壁')
        result['radius'] = pair(radius)
    if prior:
        require(prior['form'] == form and prior['normal'] == normal
                and set(prior['dimensions']) == set(dims), '已切轮廓的类型、方向或位置不对应')
        require(depth[1] >= bounds(prior['depth'])[0], '前序底面已深于本序底面')
        for key, spec in dims.items():
            pre = prior['dimensions'][key]
            old, new = (spec, pre) if form == 'land' else (pre, spec)
            require(bounds(new['width'])[1] >= bounds(old['width'])[0]
                    and all(bounds(a)[1] >= bounds(b)[0] for a, b in zip(old['margins'], new['margins'])),
                    f'{key} 向一侧已无材料可供加工')
    extra = dict(tool=_tool(step['tool'], result)) if 'tool' in step else {}
    return result, extra


def operation(before, op, planes):
    from process_route import _distances, _references
    fields(op, ('id', 'locate', 'clamp', 'inspect_from', 'steps'), ('setup_view', 'highlight'))
    require(planes and set(planes.values()) == set(DIRECTIONS)
            and all(obj['kind'] in ('plane', 'panel') for obj in before.values())
            and {k for k, v in before.items() if v['kind'] == 'plane'} == set(planes),
            '台阶、槽或型腔需明确矩形板料的六个外表面')
    locate = _references(op['locate'], before, '装夹定位')
    clamp = _references(op['clamp'], before, '夹紧接触')
    require(all(k in planes for k in locate+clamp), '需核实工装是否接触已有加工轮廓')
    sizes = _distances(before, planes)
    require(isinstance(op['steps'], list) and op['steps'], '缺少铣削工步')
    fixture, display = {}, {}
    if 'setup_view' in op:
        require(isinstance(op['setup_view'], dict), '需明确装夹方向')
        frames(op['setup_view'])
        fixture['setup_view'] = deepcopy(op['setup_view'])
    if 'highlight' in op:
        require(op['highlight'] == 'red_thick', '加工边显示方式无效')
        display['highlight'] = op['highlight']
    states, changes, state = [], [], before
    for i, step in enumerate(op['steps'], 1):
        try:
            require(isinstance(step, dict), '工步需要对象')
            name = identifier(step.get('feature'))
            require(name not in planes and all(k == name or k in planes for k in state),
                    '本序需沿用唯一轮廓且不可与外表面重名')
            shape, extra = _cut(step, planes, sizes, state.get(name))
            require(shape['entry'] not in locate+clamp, '加工侧与装夹接触重叠')
            state = {**state, name: shape}
            states.append(state)
            changes.append(dict(feature=name, method=step['method'], result=shape, **extra))
        except ValueError as exc:
            raise ValueError(f'工步 {i} · {exc}') from exc
    inspect = _references(op['inspect_from'], state, '检验起点')
    return dict(id=op['id'], profile='panel', fixture=fixture, incoming=before, outgoing=state,
                intermediate_states=states[:-1], control={name: [c['method'] for c in changes]},
                context_only=list(planes), changes=changes, locate=locate, clamp=clamp,
                inspect_from=inspect, groups=[], chains={}, depths={}, **display)
