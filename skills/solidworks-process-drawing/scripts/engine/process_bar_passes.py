"""Cross-check recorded radial passes against turning, boring and counterboring steps."""
from process_chain import (bounds, fields, fmt, identifier, interval_add, interval_sub, number,
                           pair, require)
from process_radial_chart import radial_stock
from process_route import review


_MODES = ('radial_mm', 'diameter_change_mm', 'to_diameter_mm')


def _exceeds(actual, limits):
    return actual[0] < limits[0] or actual[1] > limits[1]


def _group(group, index, before, offset, inside, ordinal):
    fields(group, ('count',), (*_MODES, 'pass_limits_mm', 'after_limits_mm'))
    count = group['count']
    require(type(count) is int and count > 0, f'第 {index} 组刀数应为正整数')
    modes = [mode for mode in _MODES if mode in group]
    require(len(modes) == 1, f'第 {index} 组需明确单边进刀、直径改变量或车到直径')
    mode = modes[0]
    limits = bounds(group[mode], True)
    issues = []
    detail = dict(group=index, first_pass=ordinal, last_pass=ordinal+count-1,
                  count=count, before_mm=pair(before), issues=issues)
    detail[mode] = pair(limits)
    increment = None
    if mode == 'to_diameter_mm':
        require(count == 1, '车到指定直径时需逐刀给出结束直径')
        after = limits
        first = radial_stock(before, after, offset, inside)
    else:
        # The diameter change and the previous diameter are independent.
        # The new diameter and the previous one are not.
        depth = tuple(v/2 for v in limits) if mode == 'diameter_change_mm' else limits
        first = depth[0]-offset, depth[1]+offset
        if count > 1:
            detail['following_radial_mm'] = pair(depth)
        increment = tuple(v*count for v in depth)
        delta = tuple(2*v for v in increment)
        after = interval_add(before, delta) if inside else interval_sub(before, delta)
    detail.update(first_radial_mm=pair(first), after_mm=pair(after))
    if after[0] <= 0:
        issues.append('nonpositive_diameter')
    if first[0] <= 0:
        issues.append('no_positive_cut')
    # Any offset affects the first engagement only. All later equal passes
    # in this group are on the same axis and lie inside that first range.
    for key, actual, issue in (('pass_limits_mm', first, 'pass_outside_limits'),
                               ('after_limits_mm', after, 'intermediate_diameter_mismatch')):
        if key in group:
            expected = bounds(group[key], True)
            detail[key] = pair(expected)
            if _exceeds(actual, expected):
                issues.append(issue)
    return detail, after, increment


def bar_passes(data):
    fields(data, ('method', 'basis', 'operation', 'step', 'feature', 'route', 'groups'))
    require(data['method'] == 'bar_passes', '分刀核对方式不符')
    operation = identifier(data['operation'])
    step, feature = data['step'], identifier(data['feature'])
    require(type(step) is int and step > 0, '工步从 1 开始编号')
    groups = data['groups']
    require(isinstance(groups, list) and groups, '须按顺序提供分刀记录')
    result = dict(method='bar_passes', scope='single_bar_step_common_axis', units='mm',
                  basis=identifier(data['basis']), operation=operation, step=step, feature=feature,
                  status='hold', released=False, applied=False, approved=False)
    report = review(data['route'])
    if report['status'] != 'review_only':
        return dict(result, reason=report['reason'], failed=report.get('failed'))
    rows = {row['id']: row for row in report['operations']}
    require(operation in rows, '未找到指定的工序')
    row = rows[operation]
    require(row.get('profile') == 'bar' and step <= len(row['changes']),
            '需指定直肩轴或轴套的实际工步')
    change = row['changes'][step-1]
    require(change['feature'] == feature, '分刀记录与工步要素不符')
    require(change['method'] in ('turn', 'turn_step', 'bore'), '仅核对车外圆、车阶梯或镗已有通孔')
    inside = change['method'] == 'bore'
    start = bounds(change['input_diameter'], True)
    target = bounds(change['result']['diameter'], True)
    offset = number(change['max_offset'])
    return _passes(result, groups, start, target, offset, inside)[0]


def _passes(result, groups, start, target, offset, inside):
    current = start
    cuts, issues, ordinal = [], [], 1
    total = (number(0), number(0))
    for index, group in enumerate(groups, 1):
        info, current, increment = _group(group, index, current, offset if index == 1 else 0,
                                          inside, ordinal)
        cuts.append(info)
        ordinal += info['count']
        if increment is None:
            # An absolute diameter breaks the dependency on the starting
            # diameter. Independent endpoint extremes now give the total.
            total = None
        elif total is not None:
            total = interval_add(total, increment)
    if total is None:
        removed = radial_stock(start, current, offset, inside)
    else:
        removed = total[0]-offset, total[1]+offset
    if _exceeds(current, target):
        small, large = ('excess_stock', 'overcut') if inside else ('overcut', 'excess_stock')
        if current[0] < target[0]:
            issues.append(small)
        if current[1] > target[1]:
            issues.append(large)
    unresolved = [g['group'] for g in cuts if g['issues']]
    if not issues and not unresolved:
        result['status'] = 'review_only'
    return dict(result, surface='inner' if inside else 'outer', before_mm=pair(start),
                max_offset_mm=fmt(offset), target_mm=pair(target), after_mm=pair(current),
                radial_removed_mm=pair(removed), pass_count=ordinal-1, groups=cuts,
                unresolved=unresolved, issues=issues), current


def _through_hole(row, name):
    """Use the incoming hole or an explicitly drilled through hole in this setup."""
    relevant = [(i, c) for i, c in enumerate(row['changes'], 1) if c['feature'] == name]
    hole = row['incoming'].get(name)
    if relevant and relevant[0][1]['method'] == 'drill':
        hole = relevant.pop(0)[1]['result']
    require(hole and hole.get('kind') == 'hole' and hole.get('end') == 'through'
            and not {'thread', 'counterbore', 'coating', 'intersects'}.intersection(hole),
            '需先有单层直通孔')
    require(not any(obj.get('bore') == name for obj in row['outgoing'].values()),
            '有键槽的基孔需另核断续切削')
    require(relevant and all(c['method'] in ('bore', 'counterbore') for _, c in relevant),
            '仅支持同一工序内镗通孔及其入口沉孔')
    return bounds(hole['diameter'], True), relevant


def bore_passes(data):
    fields(data, ('method', 'basis', 'operation', 'feature', 'route', 'schedule'))
    require(data['method'] == 'bore_passes', '镗孔分刀核对方式不符')
    operation, feature = identifier(data['operation']), identifier(data['feature'])
    result = dict(method='bore_passes', scope='one_setup_through_hole', units='mm',
                  basis=identifier(data['basis']), operation=operation, feature=feature,
                  status='hold', released=False, applied=False, approved=False)
    report = review(data['route'])
    if report['status'] != 'review_only':
        return dict(result, reason=report['reason'], failed=report.get('failed'))
    rows = {r['id']: r for r in report['operations']}
    require(operation in rows, '未找到指定的工序')
    row = rows[operation]
    require('profile' not in row and 'incoming' in row, '需用平面和孔定义本序')
    current, relevant = _through_hole(row, feature)
    schedule = data['schedule']
    require(isinstance(schedule, list) and len(schedule) == len(relevant),
            '须逐步给出本序该孔的完整镗孔和沉孔分刀记录')
    steps, unresolved = [], []
    pilot = current
    for item, (step, change) in zip(schedule, relevant):
        counter = change['method'] == 'counterbore'
        keys = ('step', 'groups')
        fields(item, (*keys, 'max_offset_mm') if counter else keys)
        require(type(item['step']) is int and item['step'] == step,
                f'需按原卡顺序核对工步 {step}')
        groups = item['groups']
        require(isinstance(groups, list) and groups, '须按顺序提供分刀记录')
        offset = number(item['max_offset_mm'] if counter else change['max_offset'])
        require(offset >= 0, '最大径向偏移应非负')
        body = change['result']
        layer = body['counterbore'] if counter else body
        target = bounds(layer['diameter'], True)
        meta = dict(step=step, method=change['method'], status='hold',
                    pending_upstream=unresolved[:])
        # Keep exact computed limits even when the previous step missed its
        # target. Never substitute the planned diameter or clip to tolerance.
        info, current = _passes(meta, groups, current, target, offset, True)
        if counter:
            info['depth_mm'] = layer['depth']
            result['counterbore_mm'] = pair(current)
        else:
            pilot = current
        if info['status'] != 'review_only':
            unresolved.append(step)
        steps.append(info)
    if not unresolved:
        result['status'] = 'review_only'
    return dict(result, pilot_mm=pair(pilot), steps=steps, unresolved=unresolved)
