"""Select one shim grade per measured assembly, with optional bounded error in mm."""
from math import ceil, floor

from process_chain import bounds, fields, fmt, identifier, number, pair, require


def _coverage(intervals, domain):
    lo, hi = domain
    covered = []
    for a, b in sorted(intervals):
        a, b = max(a, lo), min(b, hi)
        if a > b:
            continue
        if covered and a <= covered[-1][1]:
            covered[-1] = (covered[-1][0], max(covered[-1][1], b))
        else:
            covered.append((a, b))
    return covered


def _measurement(info, rest, report):
    fields(info, ('basis', 'bounded_error_mm'), ('reading_mm',))
    error = bounds(info['bounded_error_mm'])
    domain = rest[0]+error[0], rest[1]+error[1]
    result = dict(basis=identifier(info['basis']), bounded_error_mm=pair(error),
                  definition='reading_minus_space', reading_range=pair(domain))
    report.update(measurement=result, approved=False, applied=False)
    if 'reading_mm' in info:
        y = number(info['reading_mm'])
        # Only true positions inside the independent assembly limits are possible.
        a, b = max(rest[0], y-error[1]), min(rest[1], y-error[0])
        result.update(reading_mm=fmt(y), possible_space=pair((a, b)) if a <= b else None)
        if a > b:
            report.update(feasible=False, reason='给定读数与空位区间及误差界限矛盾')
    return error, domain


def _readings(begin, end, rest, error, domain):
    """Admissible iff every space consistent with the reading fits this grade."""
    a = domain[0] if begin <= rest[0] else begin+error[1]
    b = domain[1] if end >= rest[1] else end+error[0]
    return (a, b) if a <= b else None


def _uniform(width, rest, goal, error_span, report):
    require(width >= 0, '垫片厚度公差不能为负')
    lo, hi = rest
    low, high = goal
    span = high-low-width
    step = span-error_span
    if span < 0 or (span == 0 and hi > lo):
        report.update(feasible=False, reason='单组可覆盖范围不足')
        return
    if hi-lo <= span:
        count, step = 1, span
    elif step <= 0:
        report.update(feasible=False, reason='误差区间过宽，增加同公差垫片组也无法连续选片')
        return
    else:
        # The first grade covers span. Each transition needs overlap equal
        # to the total error width. End grades use known limits on true space.
        count = 1+ceil((hi-lo-span)/step)
    start = hi-high-(count-1)*step
    if start <= 0:
        start = lo-low-width
    if start <= 0:
        report.update(feasible=False, reason='最小空位无法容纳正厚度的该级垫片')
        return
    report.update(count=count, first=pair((start, start+width)), step=fmt(step))
    return start, step, count


def _large_series(start, step, count, width, rest, goal, error, domain, data, report):
    last = start+(count-1)*step
    low, high = goal
    first_begin, first_end = low+start+width, high+start
    # Check end positions and the identical overlap at every adjacent pair.
    require(first_begin <= rest[0] and rest[1] <= high+last and
            first_begin+step+error[1] <= first_end+error[0], '等差分组复核失败')
    report.update(last=pair((last, last+width)), series_only=True, feasible=True)
    if 'measurement' not in data:
        return
    report.update(nominal_feasible=True, covered=[pair(rest)])
    info = report['measurement']
    info.update(covered=[pair(domain)], continuous=True)
    if 'reading_mm' in data['measurement']:
        value = number(data['measurement']['reading_mm'])
        x, y = max(rest[0], value-error[1]), min(rest[1], value-error[0])
        begin = max(0, ceil((y-first_end)/step))
        end = min(count-1, floor((x-first_begin)/step))
        require(begin <= end, '等差分组选片复核失败')
        info['eligible_index_range'] = [begin+1, end+1]


def shims(data, rest, goal, report):
    """An added spacer reduces the gap. Verify every thickness in a grade."""
    require(('width' in data) != ('groups' in data), '请给定厚度公差宽度，或提供实际分组')
    measured = 'measurement' in data
    error, domain = (0, 0), rest
    if measured:
        error, domain = _measurement(data['measurement'], rest, report)
        if 'reason' in report:
            return
    if 'width' in data:
        width = number(data['width'])
        plan = _uniform(width, rest, goal, error[1]-error[0], report)
        if plan is None:
            return
        start, step, count = plan
        if count > 1000:
            _large_series(start, step, count, width, rest, goal, error, domain, data, report)
            return
        groups = [(start+n*step, start+n*step+width) for n in range(count)]
    else:
        require(isinstance(data['groups'], list) and data['groups'], '实际分组为空')
        groups = [bounds(item, True) for item in data['groups']]
        report['count'] = len(groups)

    rows, spaces, readings, eligible = [], [], [], []
    selected = measured and 'reading_mm' in data['measurement']
    y = number(data['measurement']['reading_mm']) if selected else None
    for index, (a, b) in enumerate(groups, 1):
        # Space - b >= low and space - a <= high must hold together.
        begin, end = goal[0]+b, goal[1]+a
        row = dict(thickness=pair((a, b)), accepts=None)
        if begin <= end:
            row['accepts'] = pair((begin, end))
            spaces.append((begin, end))
        if measured:
            interval = _readings(begin, end, rest, error, domain)
            row['accepts_readings'] = pair(interval) if interval else None
            if interval:
                readings.append(interval)
                if selected and interval[0] <= y <= interval[1]:
                    eligible.append(index)
        rows.append(row)
    nominal = _coverage(spaces, rest)
    report.update(groups=rows, covered=[pair(v) for v in nominal], feasible=nominal == [rest])
    if not report['feasible']:
        report['reason'] = '现有分组不能连续覆盖全部装配空位'
    if measured:
        covered = _coverage(readings, domain)
        info = report['measurement']
        info.update(covered=[pair(v) for v in covered], continuous=covered == [domain])
        if selected:
            info['eligible_indices'] = eligible
        report['nominal_feasible'] = report['feasible']
        if report['feasible'] and not info['continuous']:
            report.update(feasible=False, reason='计入读数误差后，部分读数无法确定合适的垫片组')
