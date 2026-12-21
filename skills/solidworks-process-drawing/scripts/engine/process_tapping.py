"""Axial check for a specified cutting tap. Tool travel never becomes a hole depth."""
from process_chain import bounds, fields, fmt, identifier, number, pair, require


def check(spec, hole, span):
    thread = hole['thread']
    blind = hole['end'] == 'blind'
    partial = thread['end'] == 'partial'
    common = ('tool', 'basis', 'thread_size', 'application', 'lead_in', 'projection', 'min_gap')
    rear = () if blind else ('clear_below',)
    exit_req = () if partial else ('min_full_exit',)
    fields(spec, common + rear + exit_req, ('tip_from_entry',))
    tool, basis = identifier(spec['tool']), identifier(spec['basis'])
    size = identifier(spec['thread_size'])
    require(size == thread['size'], '丝锥规格与本工步螺纹不符')
    application = spec['application']
    require(application in ('through_only', 'partial_only', 'either'), '需核实丝锥适用的终止方式')
    require(not partial or application != 'through_only', '本孔中途退刀，不能套用要求切出工件的丝锥')
    require(partial or application != 'partial_only', '未核实丝锥可用于攻通')
    lead = bounds(spec['lead_in'], True)
    point = bounds(spec['projection'])
    gap = number(spec['min_gap'])
    require(point[0] >= 0 and gap > 0, '突出量不得为负，须给出正的最小净距')
    # Both are measured parallel to the axis. The projection ends where the
    # chamfer starts, so no point length is counted twice.
    offset = lead[0]+point[0], lead[1]+point[1]
    result = dict(tool=tool, basis=basis, thread_size=size, application=application,
                  pilot_end=hole['end'], thread_end=thread['end'], entry=hole['entry'],
                  lead_in=pair(lead), projection=pair(point), tip_to_full=pair(offset),
                  min_gap=fmt(gap), released=False)
    if blind:
        require(partial, '盲底孔不能攻通')
        limit = bounds(hole['depth'], True)
        result.update(limit='pilot_cylinder_end', pilot_depth=pair(limit))
    else:
        require(span is not None and span[0] > 0, '攻丝行程需核实入口至背面厚度')
        free = bounds(spec['clear_below'])
        require(free[0] >= 0, '背面可用空间不能为负')
        limit = span[0]+free[0], span[1]+free[1]
        result.update(limit='backing', wall=pair(span), clear_below=pair(free))

    # For every possible tool and workpiece, the entire interval of stops
    # must produce the specified full profile and respect the limiting plane.
    high = limit[0]-gap
    if partial:
        depth = bounds(thread['depth'], True)
        low = depth[0]+offset[1]
        high = min(high, depth[1]+offset[0])
        result['required_depth'] = pair(depth)
    else:
        exit_min = number(spec['min_full_exit'])
        require(exit_min >= 0, '完整牙型最小切出量不能为负')
        low = span[1]+exit_min+offset[1]
        result['min_full_exit'] = fmt(exit_min)
    require(low <= high, f'牙深或切出与刀端净距冲突，刀端至少 {fmt(low)} mm、至多 {fmt(high)} mm')
    result.update(tip_window=pair((low, high)), status='window_only')
    if 'tip_from_entry' not in spec:
        return result

    z = bounds(spec['tip_from_entry'], True)
    require(low <= z[0] <= z[1] <= high, f'实际刀端范围超出可用区间 {pair((low, high))} mm')
    full = z[0]-offset[1], z[1]-offset[0]
    result.update(status='input_checked', tip_from_entry=pair(z), full_from_entry=pair(full),
                  remaining=pair((limit[0]-z[1], limit[1]-z[0])))
    if not blind:
        result['tip_beyond_back'] = pair((z[0]-span[1], z[1]-span[0]))
        if not partial:
            result['full_exit'] = pair((full[0]-span[1], full[1]-span[0]))
    return result
