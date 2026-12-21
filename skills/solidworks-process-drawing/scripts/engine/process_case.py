"""Track radial depth inside the post-heat-treatment surface, independently of coatings."""
from process_case_basis import read
from process_chain import bounds, fmt, number, pair, require


def grind_case(obj, step):
    """The pre-grind dimensions must already account for heat-treatment distortion."""
    previous = obj.get('hardened_case')
    if previous is None and not {'case_depth', 'case_target'}.intersection(step):
        return {}
    require(step['method'] in ('grind_od', 'grind_id'), '有效硬化层只支持磨削工步')
    require('coating' not in obj and 'remaining' not in step, '硬化层与附加涂层须分开核对')
    outside = obj['kind'] == 'shaft'
    require(outside or obj['end'] == 'through', '内孔有效层深需明确完整的轴向区间')
    check = {}
    if previous is None:
        require('case_depth' in step, '需给出热后磨前有效层深或明确反算')
        start = bounds(obj['diameter'], True)
        offset = number(step['max_offset'])
        inferred = step['case_depth'] == 'solve'
        initial, basis = ((None, None) if inferred else
                          read(step['case_depth'], check, 'prior_traverse'))
    else:
        require('case_depth' not in step, '同一硬化层不得重复设定初始层深')
        start = bounds(previous['at_diameter'], True)
        offset = number(previous['cumulative_offset']) + number(step['max_offset'])
        inferred = previous['inferred']
        initial = bounds(previous['initial'], True)
        basis = previous.get('basis')
    end = bounds(step['diameter'], True)
    large, small = (start, end) if outside else (end, start)
    # Intermediate diameters cancel, while independent centre errors can accumulate.
    loss = ((large[0]-small[1])/2-offset, (large[1]-small[0])/2+offset)
    check['cumulative_removal'] = pair(loss)
    if 'case_target' in step:
        target, criterion = read(step['case_target'], check, 'target_traverse')
        if initial is None:
            basis = criterion
        require(basis == criterion,
                '磨前与磨后层深依据不一致或缺失，需核实种类、部位、文件、试验力和判定硬度')
        allowed = (target[0]+loss[1], target[1]+loss[0])
        require(allowed[0] <= allowed[1], '累计磨量波动过大，无法保证磨后有效层深')
        check.update(target=pair(target), permitted_initial=pair(allowed))
        if initial is None:
            initial = allowed
        require(allowed[0] <= initial[0] and initial[1] <= allowed[1],
                f'磨后硬化层超限，热后磨前层深须落入 {pair(allowed)} mm')
    require(initial is not None, '反算热后层深需给定磨后有效层深目标')
    require(not outside or initial[1] < start[0]/2, '外圆有效层深已达轴心，需另核截面')
    remaining = initial[0]-loss[1], initial[1]-loss[0]
    require(remaining[0] > 0, '磨削可能切尽有效硬化层')
    obj['hardened_case'] = dict(at_diameter=pair(start), initial=pair(initial),
                                cumulative_offset=fmt(offset), remaining=pair(remaining),
                                inferred=inferred, inspection_verified=False)
    check['basis_declared'] = basis is not None
    if basis:
        obj['hardened_case']['basis'] = basis
    return dict(case_check=check)
