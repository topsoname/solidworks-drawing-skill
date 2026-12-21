"""One centered straight through keyseat on an outside diameter."""
from process_chain import bounds, chain, fields, fmt, identifier, number, pair, require


MEASURES = ('depth', 'across_shaft')


def _measure(spec):
    selected = [key for key in MEASURES if key in spec]
    require(len(selected) == 1, '槽深与对侧母线跨距应选择一项独立控制')
    return selected[0]


def _fits(slot, diameter, eccentricity, *, initial=False):
    # For a slotted cylinder the upper boundary is the chord, not the radius.
    half = bounds(slot['width'])[1]/2 + eccentricity
    radius = bounds(diameter)[0]/2
    near, far = bounds(slot['axis_to_floor'])
    require(near > 0, '轴键槽到达或越过轴心')
    if initial:
        # When depth is specified the radius also appears in the floor height.
        # The smallest diameter has the largest sagitta for a given width.
        far = radius - bounds(slot['depth'])[0]
    require(far**2 + half**2 < radius**2, '轴键槽侧壁可能被切尽或槽宽超出弦长')


def cut_slot(state, name, step):
    fields(step, ('method', 'feature', 'shaft', 'direction', 'width'), (*MEASURES, 'vee_setting'))
    require(name not in state, '键槽重复')
    key = identifier(step['shaft'])
    obj = state.get(key, {})
    require(obj.get('kind') == 'shaft' and 'axis' in obj, '轴键槽需有已定轴向的外圆')
    require(not {'coating', 'hardened_case'}.intersection(obj), '表面处理后的开槽范围需另核')
    require(not any(s.get('shaft') == key for s in state.values()), '同轴多槽需另核')
    direction = identifier(step['direction'])
    require(direction in ('+X', '-X', '+Y', '-Y', '+Z', '-Z')
            and direction[1] != obj['axis'], '轴键槽方向须垂直于轴线')
    width = bounds(step['width'], True)
    metric = _measure(step)
    lo, hi = bounds(step[metric], True)
    a, b = bounds(obj['diameter'], True)
    setup = None
    if 'vee_setting' in step:
        from process_vee import setting
        setup, depth, span, floor = setting(step['vee_setting'], direction, (a, b), metric, (lo, hi))
    elif metric == 'depth':
        depth, span, floor = (lo, hi), (a-hi, b-lo), (a/2-hi, b/2-lo)
    else:
        depth, span, floor = (a-hi, b-lo), (lo, hi), (lo-b/2, hi-a/2)
    slot = dict(kind='keyseat', shaft=key, direction=direction, width=pair(width),
                at_diameter=obj['diameter'], original_measure=metric, original=pair((lo, hi)),
                depth=pair(depth), across_shaft=pair(span), axis_to_floor=pair(floor),
                original_floor=pair(floor), offset_sum='0')
    if setup:
        slot['vee_setting'] = setup
        slot['original'] = slot[metric]
    _fits(slot, obj['diameter'], 0, initial=not setup)
    state[name] = slot
    return {}


def _limits(name, slot, step):
    target = step['slot_target']
    fields(target, ('feature',), MEASURES)
    require(identifier(target['feature']) == name, '轴键槽目标与本次加工的外圆不对应')
    measure = _measure(target)
    goal = bounds(target[measure], True)
    offset = number(slot['offset_sum'])
    if 'vee_setting' in slot:
        from process_vee import after_cut
        return after_cut(name, slot, measure, goal, step['diameter'], offset)
    # Same reference: original + (Dfinal - Dinitial)/2.
    # Opposite reference: (Dinitial + Dfinal)/2 - original.
    sign = 1 if measure == slot['original_measure'] else -1
    terms = [['cut', sign], ['initial_d', '-.5' if sign == 1 else '.5'],
             ['final_d', '.5'], ['shift', 1]]
    ranges = dict(initial_d=slot['at_diameter'], final_d=step['diameter'],
                  shift=pair((-offset, offset)))
    check = chain(dict(terms=terms, ranges=ranges, target=target[measure], solve='cut'))
    require(check['feasible'], f'{name} 本次外圆变化未给槽尺寸留足公差')
    actual = bounds(slot[measure])
    require(goal[0] <= actual[0] and actual[1] <= goal[1],
            f"{name} 键槽尺寸超限，原加工范围须落入 {check['permitted']} mm")
    return dict(feature=name, original_measure=slot['original_measure'], target_measure=measure,
                target=pair(goal), result=slot[measure], permitted_original=check['permitted'],
                specified_original=slot['original'], max_radial_shift=slot['offset_sum'],
                at_diameter=slot['at_diameter'])


def update_shaft_slots(state, feature, step):
    slots = [(key, obj) for key, obj in state.items() if obj.get('shaft') == feature]
    require('slot_target' not in step or len(slots) == 1, '外圆没有唯一可核对的轴键槽')
    extra = {}
    for name, slot in slots:
        offset = number(slot['offset_sum']) + number(step['max_offset'])
        lo, hi = bounds(slot['original_floor'])
        lo, hi = lo-offset, hi+offset
        x, y = bounds(step['diameter'], True)
        slot.update(offset_sum=fmt(offset), axis_to_floor=pair((lo, hi)),
                    depth=pair((x/2-hi, y/2-lo)), across_shaft=pair((x/2+lo, y/2+hi)))
        _fits(slot, step['diameter'], offset)
        extra['dependent_keyseat'] = dict(feature=name, depth=slot['depth'],
                                          across_shaft=slot['across_shaft'])
        if 'slot_target' in step:
            extra['slot_check'] = _limits(name, slot, step)
    return extra
