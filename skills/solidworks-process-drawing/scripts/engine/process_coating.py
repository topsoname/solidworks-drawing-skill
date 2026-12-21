"""One uniform external or internal radial coating on an uninterrupted cylinder."""
from process_chain import bounds, fields, fmt, number, pair, require


def apply_layer(state, name, step):
    fields(step, ('method', 'feature', 'thickness'), ('diameter',))
    obj = state.get(name, {})
    require(obj.get('kind') in ('shaft', 'hole'), '涂覆需指向已有圆柱')
    outside = obj['kind'] == 'shaft'
    require('coating' not in obj, '重复涂覆需分别明确各层界面')
    if not outside:
        require(obj['end'] == 'through' and not {'thread', 'counterbore'}.intersection(obj)
                and not any(s.get('bore') == name for s in state.values()),
                '内孔涂覆只支持完整直通单层孔')
    base = bounds(obj['diameter'], True)
    lo, hi = bounds(step['thickness'], True)
    delta = (2*lo, 2*hi) if outside else (-2*hi, -2*lo)
    diameter = [base[i]+delta[i] for i in range(2)]
    require(diameter[0] > 0, '涂覆可能封闭内孔')
    extra = dict(diametral_change=pair(delta))
    if 'diameter' in step:
        target = bounds(step['diameter'], True)
        allowed = (target[0]-delta[0], target[1]-delta[1])
        require(allowed[0] <= allowed[1] and allowed[1] > 0, '层厚波动过大，无法保证涂后直径')
        require(allowed[0] <= base[0] and base[1] <= allowed[1],
                f'涂前直径未落入反算范围 {pair(allowed)} mm')
        extra['permitted_substrate'] = pair(allowed)
        extra['target_diameter'] = pair(target)
    obj['coating'] = dict(substrate=pair(base), as_applied=pair((lo, hi)),
                          remaining=pair((lo, hi)), cumulative_offset='0')
    obj['diameter'] = pair(diameter)
    return extra


def after_grind(obj, step):
    """Eliminate the shared intermediate diameter before taking worst-case limits."""
    layer = obj.get('coating')
    require(layer or 'remaining' not in step, '未提供涂覆层，不能指定剩余层厚')
    if not layer:
        return
    require(step['method'] in ('grind_od', 'grind_id'), '涂覆层后续切削需另核，当前仅支持磨削')
    old = bounds(layer['substrate'], True)
    final = bounds(step['diameter'], True)
    outer, inner = (final, old) if obj['kind'] == 'shaft' else (old, final)
    offset = number(layer['cumulative_offset']) + number(step['max_offset'])
    thickness = ((outer[0]-inner[1])/2-offset, (outer[1]-inner[0])/2+offset)
    require(thickness[0] > 0, '磨削后可能露出基体')
    if 'remaining' in step:
        target = bounds(step['remaining'], True)
        require(target[0] <= thickness[0] and thickness[1] <= target[1],
                f'磨后层厚 {pair(thickness)} mm 超出约定范围')
    layer.update(remaining=pair(thickness), cumulative_offset=fmt(offset))
