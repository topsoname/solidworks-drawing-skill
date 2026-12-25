"""Plan current-operation content without importing dimensions from the finished part."""
from copy import deepcopy

from process_case import grind_case
from process_chain import bounds, chain, fields, fmt, identifier, number, pair, require
from process_coating import after_grind, apply_layer
from process_indexing import stations
from process_keyseat_transfer import transfer_window
from process_point import clearance
from process_radial_chart import radial_stock
from process_reference import trace as trace_references
from process_shaft import cut_slot, update_shaft_slots
from process_fixture import check_fixed_locators, restraint, round_diamond, vector


def _references(values, available, label):
    require(isinstance(values, list) and values, f'{label}未给出')
    names = [identifier(x) for x in values]
    require(len(names) == len(set(names)), f'{label}重复')
    missing = set(names).difference(available)
    require(not missing, f'{label}尚不存在 {sorted(missing)}')
    return names


def _plane(state, name):
    name = identifier(name)
    require(state.get(name, {}).get('kind') == 'plane', f'{name} 需要已存在的平面')
    return name


def _end(item, partial='blind'):
    end = item['end']
    require(end in ('through', partial), '未说明正确的终止方式')
    if end == 'through':
        require('depth' not in item, '贯穿层不标盲深')
        return {'end': end}
    require('depth' in item, '未提供该层的深度')
    return dict(end=end, depth=pair(bounds(item['depth'], True)))


def _hole(state, item):
    plane = _plane(state, item['entry'])
    result = dict(kind='hole', entry=plane, diameter=pair(bounds(item['diameter'], True)),
                  **_end(item))
    if 'point_angle' in item or 'min_web' in item:
        require(result['end'] == 'blind', '钻尖和剩余壁厚只用于盲孔')
    if 'point_angle' in item:
        result['point_angle'] = pair(bounds(item['point_angle'], True))
    if 'min_web' in item:
        value = number(item['min_web'])
        require(value > 0, '最小剩余壁厚需为正')
        result['min_web'] = fmt(value)
    if 'xy' in item:
        result['xy'] = pair(vector(item['xy'], 2))
    return result


def _stock(stock):
    require(isinstance(stock, dict) and stock, '需要来料状态')
    state = {}
    for feature, info in stock.items():
        identifier(feature)
        require(isinstance(info, dict), '来料要素需定义类型')
        if info.get('kind') == 'plane':
            fields(info, ('kind',), ('from', 'size'))
            require(('size' in info) == ('from' in info), '平面间距需同时给出起算面和尺寸')
            state[feature] = dict(kind='plane')
        elif info.get('kind') == 'shaft':
            fields(info, ('kind', 'diameter'), ('axis', 'xy'))
            state[feature] = dict(kind='shaft', diameter=pair(bounds(info['diameter'], True)))
            if 'axis' in info or 'xy' in info:
                require(info.get('axis') in ('X', 'Y', 'Z') and 'xy' in info, '外圆需指定轴向和轴心')
                state[feature].update(axis=info['axis'], xy=pair(vector(info['xy'], 2)))
        else:
            require(info.get('kind') == 'hole', '未支持的来料类型')
    for feature, info in stock.items():
        if info['kind'] == 'hole':
            fields(info, ('kind', 'entry', 'diameter', 'end'), ('depth', 'xy', 'point_angle', 'min_web'))
            state[feature] = _hole(state, info)
        elif 'size' in info:
            ref = _plane(state, info['from'])
            require(ref != feature, '同一平面不能互量')
            state[feature].update({'from': ref, 'size': pair(bounds(info['size'], True))})
    return state


def _distances(state, planes):
    """Only a confirmed pair of opposite faces establishes a wall span."""
    result = {}
    for name, obj in state.items():
        if 'from' not in obj or name not in planes or obj['from'] not in planes:
            continue
        ref = obj['from']
        require(planes[name][1] == planes[ref][1], f'{name} 与 {ref} 不平行')
        interval = bounds(obj['size'])
        if name in result:
            require(interval == result[name], f'{name} 与 {ref} 两向间距不一致')
        result[ref] = result[name] = interval
    return result


def _depths(state, planes):
    spans = _distances(state, planes)
    result = {}
    for name, obj in state.items():
        if obj['kind'] == 'keyseat' and 'bore' in obj:
            face = state[obj['bore']]['entry']
            require(face not in planes or planes[face][1] != obj['direction'][1],
                    f'{name} 槽深方向不能与基孔同轴')
        if obj['kind'] != 'hole':
            continue
        for layer, body in [('pilot', obj), ('thread', obj.get('thread', {})),
                            ('counterbore', obj.get('counterbore', {}))]:
            if 'depth' not in body:
                continue
            span = spans.get(obj['entry'])
            row = result.setdefault(name, {})
            if layer == 'counterbore' and 'height_control' in body:
                from process_counterbore_height import remaining
                row[layer] = remaining(name, body, span)
            else:
                row[layer] = clearance(name, layer, body, span)
    return result


def _allowance(old, new, item, inside):
    before, after = bounds(old, True), bounds(new, True)
    eccentricity = number(item['max_offset'])
    require(eccentricity >= 0, '最大径向偏移应非负')
    minimum, maximum = radial_stock(before, after, eccentricity, inside)
    require(minimum > 0, f'不能保证单边有余量，最小值 {fmt(minimum)} mm')
    if 'allowance' in item:
        a, b = bounds(item['allowance'])
        require(a >= 0 and a <= minimum and maximum <= b, '单边余量超出约定范围')
    return dict(radial_stock=pair((minimum, maximum)), max_offset=fmt(eccentricity))


def _face(state, feature, step):
    fields(step, ('method', 'feature', 'from', 'size'), ('allowance',))
    ref = _plane(state, step['from'])
    require(ref != feature, '同一平面不能互量')
    old = state[_plane(state, feature)]
    size = bounds(step['size'], True)
    extra = {}
    other = state[ref]
    if old.get('from') == ref or other.get('from') == feature:
        if old.get('from') == ref and other.get('from') == feature:
            require(old['size'] == other['size'], '同一对平面的来料间距矛盾')
        lo, hi = bounds((old if old.get('from') == ref else other)['size'])
        removal = (lo-size[1], hi-size[0])
        require(removal[0] > 0, '不能保证加工后平面间距减小')
        extra['stock'] = pair(removal)
    if 'allowance' in step:
        require('stock' in extra, '更换起算面时需先用尺寸链核对端面余量')
        a, b = bounds(step['allowance'])
        require(0 <= a <= removal[0] and removal[1] <= b, '端面余量超出约定范围')
        extra['allowance'] = pair((a, b))
    for name, obj in state.items():
        if obj.get('from') == feature:
            # The old measurement referred to material which is no longer there.
            del obj['from'], obj['size']
        if obj.get('entry') == feature:
            require(obj['end'] == 'through' and not {'thread', 'counterbore'}.intersection(obj),
                    f'入口面改变，需重新核对 {name} 各层有效深度')
    state[feature] = {'kind': 'plane', 'from': ref, 'size': pair(size)}
    return extra


def _keyseat(state, feature, step):
    fields(step, ('method', 'feature', 'bore', 'direction', 'width', 'across_bore'))
    require(feature not in state, '键槽重复')
    name = identifier(step['bore'])
    hole = state.get(name, {})
    require(hole.get('kind') == 'hole' and hole['end'] == 'through'
            and not {'thread', 'counterbore', 'coating', 'hardened_case'}.intersection(hole), '需要贯穿的单层基孔')
    require(not any(obj.get('bore') == name for obj in state.values()), '同孔多槽需另核对')
    direction = identifier(step['direction'])
    require(direction in ('+X', '-X', '+Y', '-Y', '+Z', '-Z'), '键槽方向无效')
    width = bounds(step['width'], True)
    across = bounds(step['across_bore'], True)
    a, b = bounds(hole['diameter'])
    require(width[1] < a and across[0] > b, '键槽尺寸与基孔不相容')
    # The cut controls D+t. Keep its floor relative to the original axis.
    lo, hi = across
    floor = pair((lo-b/2, hi-a/2))
    state[feature] = dict(kind='keyseat', bore=name, direction=direction, width=pair(width),
                          across_bore=pair(across), original=pair(across),
                          original_floor=floor, axis_to_floor=floor, depth=pair((lo-b, hi-a)),
                          at_diameter=hole['diameter'], offset_sum='0')
    return {}


def _update_slot(slot, step):
    lo, hi = bounds(slot['original_floor'])
    x, y = bounds(step['diameter'])
    offset = number(slot['offset_sum']) + number(step['max_offset'])
    # Only the shift accumulates. Intermediate measuring diameters cancel.
    lo, hi = lo-offset, hi+offset
    require(lo > y/2, '后序可能切尽槽底，需核实余量')
    slot.update(offset_sum=fmt(offset), axis_to_floor=pair((lo, hi)),
                across_bore=pair((lo+x/2, hi+y/2)), depth=pair((lo-y/2, hi-x/2)))


def _slot_limits(name, slot, step):
    """Back-solve the original dimension, preserving its real measuring diameter."""
    target = step['slot_target']
    fields(target, ('feature',), ('across_bore', 'depth'))
    require(identifier(target['feature']) == name, '键槽目标与本次改径孔不对应')
    require(('across_bore' in target) != ('depth' in target), '跨孔尺寸和孔键槽理论深度须选一项')
    metric = 'across_bore' if 'across_bore' in target else 'depth'
    limits = bounds(target[metric], True)
    shift = number(slot['offset_sum'])
    _, _, allowed = transfer_window(bounds(slot['at_diameter']), bounds(step['diameter']), True,
                                    'across_bore', metric, shift, limits)
    require(allowed is not None, f'{name} 磨前或改径前可分配的槽尺寸公差不足')
    permitted = pair(allowed)
    lo, hi = bounds(slot[metric])
    label = '跨孔尺寸' if metric == 'across_bore' else '孔键槽理论深度'
    require(limits[0] <= lo and hi <= limits[1],
            f"{name} {label}超限，原插槽区间须落入 {permitted} mm")
    return dict(feature=name, target=pair(limits), permitted_original=permitted,
                original_measure='across_bore', target_measure=metric,
                specified_original=slot['original'], result=slot[metric],
                max_radial_shift=slot['offset_sum'], at_diameter=slot['at_diameter'])


def _cut(state, step, planes):
    require(isinstance(step, dict), '工步需要对象')
    method = identifier(step.get('method'))
    feature = identifier(step.get('feature'))
    old = state.get(feature, {})
    keys = ('method', 'feature')
    require('hardened_case' not in old or method in ('grind_od', 'grind_id'),
            '已有有效硬化层的后续工步需单独核对，当前只支持磨削')
    if method == 'coat':
        require(not any(s.get('shaft') == feature for s in state.values()), '带轴键槽外圆的涂覆需另核')
        return apply_layer(state, feature, step)
    if method == 'keyseat':
        if 'shaft' in step:
            return cut_slot(state, feature, step)
        return _keyseat(state, feature, step)
    if method == 'face':
        return _face(state, feature, step)
    if method == 'drill':
        fields(step, (*keys, 'entry', 'diameter', 'end'), ('depth', 'xy', 'point_angle', 'min_web'))
        require(not old, '已有孔不得按新孔重复钻入')
        state[feature] = _hole(state, step)
        return {}
    if method in ('turn', 'grind_od'):
        fields(step, (*keys, 'max_offset', 'diameter'),
               ('allowance', 'remaining', 'case_depth', 'case_target', 'slot_target'))
        require(old.get('kind') == 'shaft', '缺少前序外圆')
        extra = _allowance(old['diameter'], step['diameter'], step, False)
        extra.update(grind_case(old, step))
        after_grind(old, step)
        extra.update(update_shaft_slots(state, feature, step))
        old['diameter'] = pair(bounds(step['diameter'], True))
        return extra
    require(method in ('bore', 'ream', 'grind_id', 'tap', 'counterbore'), '未支持的加工方法')
    require(old.get('kind') == 'hole', '缺少前序底孔')
    require(old['entry'] == step.get('entry'), '进刀端不同，需按真实轴向区间核对')
    require('coating' not in old or method == 'grind_id', '已涂覆的孔需另查局部切除，当前仅支持磨削')
    slots = {name: obj for name, obj in state.items() if obj.get('bore') == feature}
    if method in ('bore', 'ream', 'grind_id'):
        fields(step, (*keys, 'entry', 'max_offset', 'diameter'),
               ('allowance', 'xy', 'slot_target', 'remaining', 'case_depth', 'case_target'))
        require('slot_target' not in step or len(slots) == 1, '本序孔没有唯一可核对的原键槽')
        if 'xy' in step:
            require('xy' in old, '未确认原底孔轴线')
            xy, prior = vector(step['xy'], 2), vector(old['xy'], 2)
            if xy != prior:
                require(not slots, '已有键槽的孔移心需重新核实对称性')
                require(method == 'bore', '铰削或内圆磨削不能代替已核准的纠偏工步')
                delta2 = sum((v-w)**2 for v, w in zip(xy, prior))
                require(delta2 <= number(step['max_offset'])**2, '最大偏移未计入实际移心量')
                old['xy'] = pair(xy)
        require(not {'thread', 'counterbore'}.intersection(old), '复合层改径需复核全部交接位置')
        require('point_angle' not in old, '锥底孔改径需另给精加工区间，不能按新直径重算原钻尖')
        extra = _allowance(old['diameter'], step['diameter'], step, True)
        extra.update(grind_case(old, step))
        after_grind(old, step)
        extra['position_verified'] = False
        for name, slot in slots.items():
            _update_slot(slot, step)
            extra['dependent_keyseat_span'] = slot['across_bore']
            if 'slot_target' in step:
                extra['slot_check'] = _slot_limits(name, slot, step)
        old['diameter'] = pair(bounds(step['diameter'], True))
        return extra
    require(not slots, '有键槽的基孔需核实加工交界')
    if method == 'tap':
        fields(step, (*keys, 'entry', 'size', 'end'), ('depth',))
        require('thread' not in old, '已有螺纹')
        require('counterbore' not in old, '有沉台时需另核实有效螺纹的起算面')
        thread = dict(size=identifier(step['size']), **_end(step, 'partial'))
        if old['end'] == 'blind':
            require(thread['end'] == 'partial', '盲底孔不能攻通')
            require(bounds(thread['depth'])[1] < bounds(old['depth'])[0], '底孔有效深度未留出攻丝余量')
        old['thread'] = thread
        return {}
    controlled = bool({'from', 'back_height', 'compensation'}.intersection(step))
    if controlled:
        fields(step, (*keys, 'entry', 'diameter', 'from', 'back_height'), ('depth', 'compensation'))
    else:
        fields(step, (*keys, 'entry', 'diameter', 'depth'))
    require('counterbore' not in old and 'thread' not in old, '沉孔与已加工层相交，需另核对')
    d = bounds(step['diameter'], True)
    require(d[0] > bounds(old['diameter'])[1], '沉孔与底孔直径范围相交或倒置')
    if controlled:
        from process_counterbore_height import shoulder
        span = _distances(state, planes).get(old['entry'])
        result = shoulder(step, old, planes, span)
        old['counterbore'] = dict(diameter=pair(d), **result)
        return {}
    depth = bounds(step['depth'], True)
    if old['end'] == 'blind':
        require(depth[1] < bounds(old['depth'])[0], '沉孔可能贯穿底孔')
    old['counterbore'] = dict(diameter=pair(d), depth=pair(depth))
    return {}


def _groups(groups, state, controls, planes):
    from review_plan import pitch_circle
    require(isinstance(groups, list), '孔组需要数组')
    used, result = set(), []
    for group in groups:
        fields(group, ('members', 'tolerance'), ('axis', 'indexing'))
        names = _references(group['members'], controls, '本工序圆周孔')
        require(not used.intersection(names), '同一孔重复编组')
        used.update(names)
        rows = [state[name] for name in names]
        require(all(r.get('kind') == 'hole' and 'xy' in r for r in rows), '缺少实际孔心')
        def signature(name):
            return controls[name], {k: v for k, v in state[name].items() if k != 'xy'}
        require(all(signature(n) == signature(names[0]) for n in names),
                '加工内容、入口、层次或尺寸不同，不能合标')
        center = None
        entry = planes.get(rows[0]['entry'])
        reference = None
        if 'axis' in group:
            axis = identifier(group['axis'])
            require(axis not in names and 'xy' in state.get(axis, {}), '缺少独立定心轴线')
            datum = state[axis]
            reference = datum.get('axis')
            if datum['kind'] == 'hole':
                reference = planes.get(datum['entry'], '')[1:]
            require(not reference or not entry or reference == entry[1],
                    '分度孔与定心轴线不平行')
            center = list(map(float, datum['xy']))
        points = [list(map(float, r['xy'])) for r in rows]
        circle = pitch_circle(points, float(number(group['tolerance'])), center)
        item = dict(members=names, circle=circle)
        if 'indexing' in group:
            require(entry and reference, '分度要有独立定心轴线及实际进刀方向')
            item['indexing'] = stations(group['indexing'], names, state, group['axis'], entry)
        result.append(item)
    return result


def _check_chain(spec, before, after):
    """Resolve explicitly named measurements from this setup, never from a later operation."""
    if not isinstance(spec, dict) or 'bind' not in spec:
        return chain(spec)
    info = dict(spec)
    sources = info.pop('bind')
    require(isinstance(sources, dict) and sources, '需要尺寸链的测量来源')
    require(isinstance(info.get('ranges', {}), dict), '已知环上下限需按名称提供')
    values = dict(info.get('ranges', {}))
    seen = set()
    for name, link in sources.items():
        identifier(name)
        require(name not in values, f'{name} 不能同时手填和引用工序尺寸')
        require(isinstance(link, list) and len(link) == 3, '引用需给出阶段、要素和量名')
        phase, key, measure = map(identifier, link)
        require(phase in ('incoming', 'outgoing'), f'{name} 的工序状态无效')
        features = before if phase == 'incoming' else after
        require(key in features, f'{name} 引用了该阶段没有的要素 {key}')
        obj = features[key]
        require(measure != 'diameter' or 'thread' not in obj,
                f'{name} 在攻后仍指向底孔，请明确引用攻前状态或 thread_minor_diameter')
        if measure in ('thread_depth', 'thread_minor_diameter', 'counterbore_depth',
                       'counterbore_back_height', 'counterbore_diameter'):
            layer, field = measure.split('_', 1)
            value = obj.get(layer, {}).get(field)
        else:
            require(measure in ('size', 'diameter', 'depth', 'width', 'across_bore',
                                'across_shaft', 'axis_to_floor'), '不支持的测量类型')
            value = obj.get(measure)
        require(value is not None, f'{name} 缺少 {measure} 的量取依据')
        require(tuple(link) not in seen, '同一测量量需共用一个量名')
        seen.add(tuple(link))
        values[name] = value
    from process_keyseat_chain import evaluate
    from process_counterbore_height import reduce_chain
    shared, shoulders = {}, []

    def measure(coefficients, ranges):
        other, (lo, hi) = reduce_chain(coefficients, sources, before, after, shoulders)
        a, b = evaluate(other, ranges, sources, before, after, shared)
        return lo+a, hi+b

    check = chain(dict(info, ranges=values), evaluate=measure)
    if shoulders:
        check['shared_shoulders'] = shoulders
    if shared:
        check['shared_keyseats'] = shared
    check.update(bind=deepcopy(sources), bound_ranges={k: values[k] for k in sources})
    return check


def _operation(before, op, planes):
    require(not any('intersects' in obj for obj in before.values()),
            '相贯孔后续工序需另查孔壁及装夹接触')
    if isinstance(op.get('steps'), list) and any(
            isinstance(s, dict) and s.get('method') == 'cross_bore' for s in op['steps']):
        from process_cross_stage import operation
        return operation(before, op, planes)
    if any(v['kind'] == 'fork_stock' for v in before.values()):
        from process_fork_route import operation as fork_operation
        return fork_operation(before, op)
    if any(v['kind'] == 'sheet' for v in before.values()):
        from process_sheet_route import operation as sheet_operation
        return sheet_operation(before, op)
    if any(v['kind'] == 'angle' for v in before.values()):
        from process_angle_route import operation as angle_operation
        return angle_operation(before, op)
    from process_panel_route import METHODS, operation as panel_operation
    if (any(v['kind'] == 'panel' for v in before.values())
            or (isinstance(op.get('steps'), list) and any(
                isinstance(s, dict) and isinstance(s.get('method'), str) and s['method'] in METHODS
                for s in op['steps']))):
        return panel_operation(before, op, planes)
    _depths(before, planes)
    require(all(obj['kind'] != 'taper' for obj in before.values()),
            '锥镗后的后续工序需另核接触和剩余锥面')
    fields(op, ('id', 'locate', 'clamp', 'inspect_from', 'steps'), ('groups', 'chains', 'restraint', 'pins', 'location_errors',
           'setup_view', 'highlight', 'shaft_view', 'slab', 'hole_coordinates', 'pin_offsets', 'ball_gauge',
           'taper_gauge', 'surface_measurements', 'diameter_fits', 'surface_texture'))
    locate = _references(op['locate'], before, '装夹定位')
    clamp = _references(op['clamp'], before, '夹紧接触')
    require(isinstance(op['steps'], list) and op['steps'], '工序没有工步')
    tapered = any(isinstance(s, dict) and s.get('method') == 'taper_bore' for s in op['steps'])
    if tapered:
        fields(op, ('id', 'locate', 'clamp', 'inspect_from', 'steps'),
               ('setup_view', 'highlight', 'restraint', 'taper_gauge'))
        require(len(op['steps']) == 1, '请单独列出锥镗工序')
    fixture = {}
    if 'setup_view' in op:
        from process_projection import frames
        require(isinstance(op['setup_view'], dict), '装夹视向需给出正面和上方')
        frames(op['setup_view'])
        fixture['setup_view'] = deepcopy(op['setup_view'])
    if 'restraint' in op:
        fixture['restraint'] = restraint(op['restraint'], locate)
    if 'pins' in op:
        fixture['pins'] = round_diamond(op['pins'], locate, before)
    state, controls, changes = deepcopy(before), {}, []
    for i, step in enumerate(op['steps'], 1):
        try:
            require(isinstance(step, dict), '工步需要对象')
            cut = {k: v for k, v in step.items() if k not in ('guide', 'breakthrough', 'tap_travel', 'tap_diameters')}
            if tapered:
                from process_taper import cut as cut_taper
                extra = cut_taper(state, cut, planes, _distances(state, planes))
            else:
                extra = _cut(state, cut, planes)
            if 'tap_travel' in step:
                from process_tapping import check as check_tap
                require(step['method'] == 'tap', '丝锥行程只适用于攻丝工步')
                hole = state[step['feature']]
                span = _distances(state, planes).get(hole['entry'])
                extra['tap_travel'] = check_tap(step['tap_travel'], hole, span)
            if 'tap_diameters' in step:
                from process_tap_diameters import check as check_tap_diameters
                require(step['method'] == 'tap', '攻前底孔与攻后小径核对只用于攻丝工步')
                name = step['feature']
                limits = check_tap_diameters(step['tap_diameters'], name, state[name], extra.get('tap_travel'))
                state[name]['thread'].update(mode=limits['mode'], thread_class=limits['thread_class'],
                                             minor_diameter=limits['minor_limits'][:])
                extra['tap_diameters'] = limits
            if 'breakthrough' in step:
                from process_through import check as check_through
                require(step['method'] == 'drill', '越程核对只适用于钻孔工步')
                wall = state[step['feature']]
                span = _distances(state, planes).get(wall['entry'])
                extra['breakthrough'] = check_through(step['breakthrough'], wall, span)
            if 'guide' in step:
                from process_guide import guide_check
                require(step['method'] in ('drill', 'ream'), '仅钻孔与铰孔工步支持直导向套')
                wall = state[step['feature']]
                span = _distances(state, planes).get(wall['entry'])
                extra['guide'] = guide_check(step['guide'], wall, span)
            depths = _depths(state, planes)
            name, method = step['feature'], step['method']
            require(name not in locate + clamp, f'加工面 {name} 与装夹接触重合，需核实接触区域或分装夹')
            if method == 'keyseat':
                if 'vee_setting' in step:
                    from process_vee import check_support
                    check_support(op, step['shaft'], state, planes, state[name]['vee_setting'])
                elif 'shaft' in step:
                    require(step['shaft'] not in locate + clamp, '铣槽区域与外圆装夹可能干涉')
                else:
                    require(step['bore'] not in locate + clamp, '插槽区域与基孔装夹可能干涉')
            changes.append(dict(feature=name, method=method, result=deepcopy(state[name]), **extra))
            methods = controls.setdefault(name, [])
            require(not methods or 'coat' not in methods + [method], '涂覆与该面的切削须分序核对实际层厚')
            methods.append(method)
        except ValueError as exc:
            raise ValueError(f'工步 {i} · {exc}') from exc
    if any('breakthrough' in c for c in changes):
        from process_through import check_sequence
        check_sequence(changes, controls, state)
    if 'hole_coordinates' in op:
        from process_coordinates import check as check_coordinates
        fixture['hole_coordinates'] = check_coordinates(op['hole_coordinates'], state, controls, planes)
    if 'pin_offsets' in op:
        from process_pin_offsets import check as check_offsets
        fixture['pin_offsets'] = check_offsets(op['pin_offsets'], op.get('pins'), fixture,
                                               state, controls)
    if 'slab' in op:
        from process_milling import plan
        fixture['slab'] = plan(op['slab'], changes, planes, locate, clamp)
    if 'location_errors' in op:
        from process_location import check
        fixture['location_errors'] = check(op['location_errors'], before, locate, controls, planes,
                                           op.get('pins'), after=state)
        for feature in controls:
            if 'vee_setting' in state[feature]:
                from process_vee import check_angles
                check_angles(state[feature], fixture['location_errors'])
    check_fixed_locators(op, fixture)
    inspect_from = _references(op['inspect_from'], state, '检验起点')
    if 'diameter_fits' in op:
        from process_diameter_fit import plan as check_diameters
        fixture['diameter_fits'] = check_diameters(op['diameter_fits'], state, controls)
    if 'surface_measurements' in op:
        from process_surface import plan as measure_faces
        fixture['surface_measurements'] = measure_faces(op['surface_measurements'], controls,
                                                       planes, inspect_from)
    if 'taper_gauge' in op:
        require(tapered, '内锥测量只用于本序锥镗')
        from process_taper_gauge import check as check_taper
        fixture['taper_gauge'] = check_taper(op['taper_gauge'], state, controls, planes, inspect_from)
    if 'ball_gauge' in op:
        from process_ball_gauge import check as check_balls
        fixture['ball_gauge'] = check_balls(op['ball_gauge'], state, controls, planes, inspect_from,
                                            _distances(state, planes))
    groups = _groups(op.get('groups', []), state, controls, planes)
    require(isinstance(op.get('chains', {}), dict), '尺寸链需按名称提供')
    checks = {identifier(key): _check_chain(spec, before, state)
              for key, spec in op.get('chains', {}).items()}
    blocked = [k for k, v in checks.items() if v.get('feasible') is False]
    if blocked:
        details = '，'.join(f"{k} {checks[k]['reason']}" for k in blocked if 'reason' in checks[k])
        raise ValueError(f'尺寸链不能保证 {blocked}' + (f'，{details}' if details else ''))
    display = {'profile': 'taper'} if tapered else {}
    if 'shaft_view' in op:
        end = _plane(state, op['shaft_view'])
        shafts = [state[k] for k in controls if state[k]['kind'] == 'shaft']
        shafts.extend(state[state[k]['shaft']] for k in controls if 'shaft' in state[k])
        require(shafts and end in planes and all(obj.get('axis') == planes[end][1] for obj in shafts),
                '外圆端视图需指定与本序外圆同轴的实际端面')
        display['shaft_view'] = end
    if 'highlight' in op:
        require(op['highlight'] == 'red_thick', '加工边显示方式无效')
        require('shaft_view' in display or not any('shaft' in state[k] for k in controls),
                '突出轴键槽须指定外圆端视图')
        require('slab' in fixture or all(state[k]['kind'] in ('hole', 'keyseat', 'taper') or
                    state[k]['kind'] == 'shaft' and 'shaft_view' in display for k in controls),
                '本序含未支持的加工轮廓，请单独复核')
        display['highlight'] = op['highlight']
    return dict(id=op['id'], locate=locate, clamp=clamp, inspect_from=inspect_from,
                incoming=before, changes=changes, control=controls, fixture=fixture, depths=depths,
                context_only=[name for name in state if name not in controls],
                outgoing=state, groups=groups, chains=checks, **display)


def review(route):
    """Commit a stage only after all its checks succeed. Never release a drawing."""
    fields(route, ('units', 'stock', 'operations'), ('planes', 'ring_indexing', 'rough_datums', 'workpiece_records'))
    require(route['units'] == 'mm', '当前工序分析只接受 mm')
    stock = route['stock']
    bar = None
    ring = isinstance(stock, dict) and any(isinstance(v, dict) and v.get('kind') == 'ring' for v in stock.values())
    if 'ring_indexing' in route:
        require(ring and isinstance(route['ring_indexing'], dict), '环件等分仅适用于已声明的直圆环')
    if ring:
        from process_ring_route import initial
        require('planes' not in route, '环件按 axis 和 ends 指定轴线与端面')
        current = initial(stock)
    elif isinstance(stock, dict) and any(isinstance(v, dict) and v.get('kind') == 'bar' for v in stock.values()):
        from process_turning import Bar
        require('planes' not in route, '阶梯轴的两端按 ends 和 axis 定向')
        bar = Bar(stock)
        current = bar.describe()
    elif isinstance(stock, dict) and any(isinstance(v, dict) and v.get('kind') == 'fork_stock' for v in stock.values()):
        from process_fork_route import initial
        require('planes' not in route, '叉形料按长度方向和高度方向确定各面')
        current = initial(stock)
    elif isinstance(stock, dict) and any(isinstance(v, dict) and v.get('kind') == 'strip' for v in stock.values()):
        from process_blank_route import initial
        require('planes' not in route, '条料按板面、送料方向和宽度定向')
        current = initial(stock)
    elif isinstance(stock, dict) and any(isinstance(v, dict) and v.get('kind') == 'sheet' for v in stock.values()):
        from process_sheet_route import initial
        require('planes' not in route, '板料按两翼内法向与板宽方向确定各面')
        current = initial(stock)
    elif isinstance(stock, dict) and any(isinstance(v, dict) and v.get('kind') == 'angle' for v in stock.values()):
        from process_angle_route import initial
        require('planes' not in route, '角形料按两翼实面与两个下料端面定向')
        current = initial(stock)
    else:
        current = _stock(stock)
    if 'planes' in route:
        planes = route['planes']
        require(isinstance(planes, dict) and planes, '需要平面到模型外端的对应关系')
        for name, end in planes.items():
            _plane(current, name)
            require(end in ('+X', '-X', '+Y', '-Y', '+Z', '-Z'), '端面方向无效')
        require(len(planes) == len(set(planes.values())), '多个要素指向同一外端')
    ops = route['operations']
    require(isinstance(ops, list) and ops, '缺少有序工序')
    ids = [identifier(op.get('id') if isinstance(op, dict) else None) for op in ops]
    require(len(ids) == len(set(ids)), '工序编号重复')
    report = dict(units='mm', status='review_only', released=False, operations=[])
    if 'workpiece_records' in route:
        from process_workpiece import compare
        check = compare(route['workpiece_records'], current, ops)
        report['workpiece'] = check
        if check['status'] == 'hold':
            return dict(report, status='hold', reason=check['reason'], pending=ids)
    if bar and bar.parting is not None:
        report['parting'] = bar.parting
        if bar.parting['status'] == 'hold':
            return dict(report, status='hold', reason=bar.parting['reason'], pending=ids)
    rough = None
    if 'rough_datums' in route:
        from process_rough_datum import RoughDatums
        rough = RoughDatums(route['rough_datums'], current, route.get('planes', {}))
    origins = dict.fromkeys(current, 'stock')
    for i, declared in enumerate(ops):
        op = {k: v for k, v in declared.items() if k not in ('reference_stages', 'rough_supports')}
        try:
            if ring:
                from process_ring_route import operation
                row = operation(current, op, route.get('ring_indexing'), len(ops))
            else:
                row = bar.operation(op, i+1) if bar else _operation(current, op, route.get('planes', {}))
            if 'surface_texture' in op:
                from process_texture import plan as check_texture
                row['fixture']['surface_texture'] = check_texture(
                    op['surface_texture'], row['outgoing'], row['control'])
            origins = trace_references(declared, row, origins)
            if rough is not None:
                rough.check(declared, row)
            else:
                require('rough_supports' not in declared, '须先指定实际毛坯面 rough_datums')
        except ValueError as exc:
            report.update(status='hold', failed=ids[i], reason=str(exc), pending=ids[i+1:])
            break
        report['operations'].append(row)
        current = row['outgoing']
    return report
