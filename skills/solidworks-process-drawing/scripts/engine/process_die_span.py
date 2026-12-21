"""One normal span of a blanking/piercing pair. All dimensions are in mm."""
from process_chain import bounds, fields, fmt, identifier, number, pair, require

_MOTION = {'-': -1, 'center': 0, '+': 1}
_BASE = ('method', 'basis', 'operation', 'work', 'endpoints', 'master_tolerance')
_CUT = ('wear_fraction', 'clearance', 'max_offset', 'manufacture')


def _edges(operation, endpoints):
    require(operation in ('blank', 'pierce'), '需要落料或冲孔')
    if endpoints == 'diameter':
        return ['-', '+'] if operation == 'blank' else ['+', '-']
    require(isinstance(endpoints, list) and len(endpoints) == 2 and
            all(isinstance(v, str) and v in _MOTION for v in endpoints),
            '按坐标递增顺序给出两端保留材料的外法向或稳定中心')
    return endpoints


def _clearance(data):
    fields(data, (), ('per_side', 'two_sides'))
    require(len(data) == 1, '单边或双边间隙只能给一项')
    key, = data
    limits = bounds(data[key], True)
    return limits if key == 'per_side' else tuple(v/2 for v in limits)


def _finish(report, issues):
    report.update(feasible=not issues, status='hold' if issues else 'review_only')
    if issues:
        report['reason'] = '，'.join(issues)
    return report


def die_span(data):
    """Model equal normal recession. This never certifies an entire contour."""
    operation = data.get('operation')
    ends = _edges(operation, data.get('endpoints'))
    k = _MOTION[ends[1]] - _MOTION[ends[0]]
    fields(data, _BASE + (_CUT if k else ()),
           ('master_reading', 'mate_tolerance', 'mate_limits') if k else ())
    require(data['method'] == 'die_span', '需要刃口尺寸参数')
    lo, hi = bounds(data['work'], True)
    width = number(data['master_tolerance'])
    require(width >= 0, '基准件制造公差宽度不能为负')
    report = dict(method='die_span', units='mm', basis=identifier(data['basis']),
                  operation=operation, work=pair((lo, hi)), endpoints=ends,
                  master='die' if operation == 'blank' else 'punch',
                  mate='punch' if operation == 'blank' else 'die',
                  wear_coefficient=k, gap_checked=False, released=False)
    if k:
        x = number(data['wear_fraction'])
        require(0 <= x <= 1, '磨损系数须在 0 到 1 之间')
        basic = hi-x*(hi-lo) if k > 0 else lo+x*(hi-lo)
        master = (basic, basic+width) if k > 0 else (basic-width, basic)
        report.update(wear_fraction=fmt(x), change='grow' if k > 0 else 'shrink')
    else:
        basic = (lo+hi)/2
        master = basic-width/2, basic+width/2
        report.update(change='constant', position_only=True)
    report.update(master_basic=fmt(basic), master_limits=pair(master))
    issues = []
    if master[0] < lo or master[1] > hi:
        issues.append('基准件制造极限超出制件范围')
    if not k:
        return _finish(report, issues)

    mode = data['manufacture']
    require(mode in ('independent', 'matched'), '需明确独立加工或实测配作')
    require(mode == 'matched' or 'master_reading' not in data, '独立加工需用全公差，不能代入单件实测值')
    require(not ('mate_tolerance' in data and 'mate_limits' in data), '配件制造公差与给定极限不能同时指定')
    offset = number(data['max_offset'])
    require(offset >= 0, '单边间隙的附加偏差上界不能为负')
    gap = _clearance(data['clearance'])
    target = bounds(data['mate_limits'], True) if 'mate_limits' in data else None
    tolerance = number(data['mate_tolerance']) if 'mate_tolerance' in data else None
    require(tolerance is None or tolerance >= 0, '配件制造公差宽度不能为负')
    report.update(manufacture=mode, required_per_side=pair(gap), max_offset=fmt(offset))
    if mode == 'matched':
        if 'master_reading' not in data:
            return _finish(report, issues + ['配作缺少基准件实测区间'])
        reading = bounds(data['master_reading'], True)
        report['master_reading'] = pair(reading)
        if reading[0] < master[0] or reading[1] > master[1]:
            issues.append('实测区间超出基准件制造极限')
        master = reading
    if issues:
        return _finish(report, issues)
    a, b = master
    report['wear_to_work_limit'] = fmt((hi-b)/k if k > 0 else (lo-a)/k)

    # G = (master - mate) / k + residual. Reserve the offset at both limits.
    # Keep a negative budget signed even when adjusted limits have crossed.
    low, high = gap[0]+offset, gap[1]-offset
    budget = abs(k)*(high-low)-(b-a)
    report.update(mate_width_available=fmt(budget), permitted_mate=None)
    if budget < 0:
        issues.append('扣除附加偏差及基准件波动后间隙带不足')
    else:
        d0, d1 = sorted((k*low, k*high))
        band = b-d1, a-d0
        if band[0] > 0:
            report['permitted_mate'] = pair(band)
        elif band[1] <= 0 or (target is None and tolerance is None):
            issues.append('推算的配件极限含非正尺寸，请复核零件和间隙')
    if tolerance is not None:
        edge = a-k*low if k > 0 else b-k*low
        target = (edge-tolerance, edge) if k > 0 else (edge, edge+tolerance)
    if target is not None:
        if target[0] <= 0:
            issues.append('配件尺寸不为正')
        values = [(m-p)/k for m in master for p in target]
        actual = min(values)-offset, max(values)+offset
        report.update(mate_limits=pair(target), actual_per_side=pair(actual), gap_checked=True)
        if actual[0] < gap[0]:
            issues.append('最小单边间隙不足')
        if actual[1] > gap[1]:
            issues.append('最大单边间隙超限')
    return _finish(report, issues)
