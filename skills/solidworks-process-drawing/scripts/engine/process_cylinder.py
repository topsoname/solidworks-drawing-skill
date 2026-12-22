"""Screen a reported cylindrical feature. No metrology is inferred from nominal CAD."""
from process_chain import bounds, fields, fmt, identifier, number, pair, require


def _scope(row):
    lo, hi = bounds(row['span'])
    require(lo < hi, '须明确正长度的检验区段')
    return dict(feature=identifier(row['feature']), origin=identifier(row['origin']),
                span=pair((lo, hi)))


def _alignment(row):
    constraint = row['alignment']
    require(constraint in ('free', 'normal', 'coaxial', 'located'), '需明确测量的方向和位置约束')
    require(('datum' in row) == (constraint != 'free'), '轴线项目与基准不符')
    require(('zone' in row) == (constraint == 'located'), '位置度须标明理论位置的定义编号')
    return {k: identifier(row[k]) for k in ('alignment', 'datum', 'zone') if k in row}


def _criterion(data, limits):
    rule, shaft = data['rule'], data['role'] == 'shaft'
    material = rule in ('maximum_material', 'least_material')
    require(material or rule in ('independent', 'envelope'), '须明确适用的圆柱公差要求')
    require(('axis' in data) == (rule != 'envelope'), '包容只核尺寸边界，其他模式须有轴线要求')
    require('reciprocal' not in data or material and type(data['reciprocal']) is bool,
            '仅可按明确的最大或最小实体要求给出可逆标记')
    alignment = dict(alignment='free')
    tolerance = 0
    if rule != 'envelope':
        axis = data['axis']
        fields(axis, ('control', 'diameter'), ('datum', 'zone'))
        types = dict(straightness='free', perpendicularity='normal',
                     coaxiality='coaxial', position='located')
        control = identifier(axis['control'])
        require(control in types, '须为圆柱带轴线直线度、对平面垂直度、同轴度或位置度')
        tolerance = number(axis['diameter'])
        require(tolerance > 0 or tolerance == 0 and material, '只有实体要求允许轴线公差取零')
        alignment = _alignment(dict(axis, alignment=types[control]))

    if rule == 'independent':
        return dict(kind='axis_zone', **alignment), tolerance, 'at_most', limits
    # MMR uses the outside mating boundary. LMR uses the inside material
    # boundary. Only an explicit reciprocity modifier moves a local limit.
    contains_surface = shaft != (rule == 'least_material')
    low, high = limits
    reciprocal = data.get('reciprocal', False)
    if contains_surface:
        limit = high+tolerance
        local = (low, limit) if reciprocal else limits
        return dict(kind='circumscribed', **alignment), limit, 'at_most', local
    limit = low-tolerance
    require(limit > 0, '实效边界直径须为正')
    local = (limit, high) if reciprocal else limits
    return dict(kind='inscribed', **alignment), limit, 'at_least', local


def _overall(row, expected, limit, sense):
    fields(row, ('kind', 'alignment', 'diameter'), ('datum', 'zone'))
    _alignment(row)
    kind = row['kind']
    require(kind in ('axis_zone', 'inscribed', 'circumscribed'), '须给出检验量的实际类型')
    low, high = bounds(row['diameter'], kind != 'axis_zone')
    require(low >= 0, '轴线误差的直径值不能为负')
    if {k: v for k, v in row.items() if k != 'diameter'} != expected:
        return dict(finding='mismatch', observed=dict(row, diameter=pair((low, high))))
    margin = (limit-high, limit-low) if sense == 'at_most' else (low-limit, high-limit)
    flag = 'within_target' if margin[0] >= 0 else 'outside_target' if margin[1] < 0 else 'remeasure'
    return dict(finding=flag, diameter=pair((low, high)), margin=pair(margin))


def cylinder(data, finding):
    scope = ('feature', 'origin', 'span')
    fields(data, ('method', 'units', 'basis', 'role', 'rule', 'limits', 'readings', *scope),
           ('axis', 'reciprocal'))
    require(data['method'] == 'cylinder' and data['units'] == 'mm', '圆柱复核单位须为 mm')
    require(data['role'] in ('shaft', 'hole'), '须区分轴或孔')
    limits = bounds(data['limits'], True)
    expected, limit, sense, local_limits = _criterion(data, limits)
    requested = _scope(data)
    report = dict(method='cylinder', units='mm', status='hold', released=False, **requested,
                  basis=identifier(data['basis']), rule=data['rule'], role=data['role'],
                  limits=pair(limits), local_limits=pair(local_limits),
                  required=dict(**expected, diameter=fmt(limit), sense=sense))
    if data['rule'] in ('maximum_material', 'least_material'):
        report['reciprocal'] = data.get('reciprocal', False)
    if 'axis' in data:
        report['axis'] = dict(data['axis'], diameter=fmt(number(data['axis']['diameter'])))
    readings = data['readings']
    fields(readings, (*scope, 'coverage'), ('local', 'overall'))
    observed = _scope(readings)
    require(readings['coverage'] in ('complete', 'sampled'), '须区分全段评定和抽测')
    report.update(observed=observed, coverage=readings['coverage'])
    if observed != requested:
        return dict(report, finding='mismatch', reason='实测要素、起点或检验区段与指定范围不符')

    local = readings.get('local', {})
    require(isinstance(local, dict), '局部直径须逐个命名')
    rows = {}
    problems = []
    for name, raw in local.items():
        interval = bounds(raw, True)
        result = finding(interval, local_limits)
        rows[identifier(name)] = dict(diameter=pair(interval), finding=result)
        if result != 'within_target':
            why = '超出尺寸带' if result == 'outside_target' else '与尺寸界限重叠，须复测'
            problems.append(f'{name} 局部尺寸{why}')
    if not rows:
        problems.append('缺少局部尺寸记录')
    if readings['coverage'] != 'complete':
        problems.append('抽测不能代表指定全段')
    overall = dict(finding='missing')
    if 'overall' in readings:
        overall = _overall(readings['overall'], expected, limit, sense)
    report.update(local=rows, overall=overall)
    if overall['finding'] != 'within_target':
        problems.append(dict(missing='缺少所需的整段评定',
                             mismatch='整段评定量、约束方式或基准不符',
                             outside_target='整段评定量超出要求',
                             remeasure='整段评定量与界限重叠，须复测')[overall['finding']])
    # Opposed local spans in normal sections of the same reported cylinder
    # cannot exceed a containing cylinder or be smaller than an inscribed one.
    if expected['kind'] != 'axis_zone' and 'diameter' in overall:
        low, high = bounds(readings['overall']['diameter'])
        conflicts = [name for name, raw in local.items()
                     if (bounds(raw)[0] > high if sense == 'at_most' else bounds(raw)[1] < low)]
        if conflicts:
            report['conflicts'] = conflicts
            problems.append('局部跨距与整段边界直径矛盾，须核实截面方向和记录')
            return dict(report, finding='inconsistent_readings', reason='。'.join(problems))
    if not problems:
        return dict(report, finding='within_target', status='review_only')
    flags = {r['finding'] for r in rows.values()} | {overall['finding']}
    flag = next((k for k in ('outside_target', 'mismatch', 'remeasure') if k in flags), 'incomplete')
    return dict(report, finding=flag, reason='。'.join(problems))
