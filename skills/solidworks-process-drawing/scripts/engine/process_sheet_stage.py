"""Match pierced positions across a bend without relying on a CAD feature sequence."""
from process_bend import _corners
from process_chain import bounds, fmt, number, pair, require
from process_compare import EPS
from process_projection import _negative
from process_sheet import _distance, scan


def _inside(value, interval):
    lo, hi = bounds(interval)
    return lo <= number(value) <= hi


def _check(value, interval, name):
    require(_inside(value, interval), f'{name} 读回 {value} mm 超出 {interval}')


def _sizes(spec, env, shape):
    fixed, moving, width = shape['fixed'], shape['moving'], shape['width_axis']
    leg = shape['legs'][fixed]
    w = _distance(*env[width])
    t = leg['thickness']
    _check(w, spec['width'], '板宽')
    _check(t, spec['thickness'], '板厚')
    result = dict(section='sheet', width_axis=width, state=spec['state'], thickness=t, width=w, fixed_tip=fmt(number(leg['end'])),
                  fixed_outer=fmt(number(leg['outer'])), sides=[fmt(number(x)) for x in env[width]])
    if not shape['bend']:
        length = _distance(*env[moving])
        _check(length, spec['length'], '平板长度')
        return dict(result, length=length)
    plan = spec['bend']
    a, b = _distance(*env[moving]), _distance(*env[fixed])
    r, outer = [fmt(number(v)) for v in shape['bend']]
    _check(a, plan['fixed_length'], '固定翼外长')
    _check(b, plan['required_return'], '回折翼外长')
    _check(r, plan['inner_radius'], '折弯内半径')
    _check(shape['legs'][moving]['thickness'], spec['thickness'], '回折翼板厚')
    return dict(result, fixed_length=a, return_length=b, inner_radius=r, outer_radius=outer)


def _identify(shape, sizes, sheet, candidates, spec, name):
    folded = spec.get('formed')
    side = folded['leg'] if folded else 'fixed'
    axis = shape['fixed'] if side == 'fixed' else shape['moving']
    selected, partial = [], []
    for h in candidates:
        if axis != h['axis']:
            continue
        from_tip, width = number(h['from_tip']), number(h['from_side'])
        across = width if spec['across']['from'] == sheet['sides'][0] else number(sizes['width'])-width
        along = from_tip
        if not folded and spec['along']['from'] != sheet['ends'][0]:
            along = number(sizes['length'])-from_tip
        measurements = [('孔径', fmt(number(h['diameter'])), spec['diameter']),
                        ('沿板宽孔心位置', fmt(across), spec['across']['size']),
                        ('至自由端孔心位置' if folded else '沿板长孔心位置', fmt(along),
                         folded['from_tip'] if folded else spec['along']['size'])]
        errors = [(key, value, limits) for key, value, limits in measurements if not _inside(value, limits)]
        if not errors:
            selected.append(h)
        elif len(errors) == 1:
            partial.extend(errors)
    if not selected and len(partial) == 1:
        label, value, limits = partial[0]
        raise ValueError(f'{name} 未匹配，需核候选孔的{label} {value} mm 与 {limits}')
    require(len(selected) == 1, f'{name} 缺少唯一匹配的孔位、孔径或折边')
    h, = selected
    result = dict(axis=axis, from_tip=h['from_tip'], from_side=h['from_side'],
                  diameter=fmt(number(h['diameter'])), center=h['center'])
    if folded:
        length = number(sizes[side+'_length'])
        position = length-number(h['from_tip'])
        margin = position-number(sizes['outer_radius'])-number(h['diameter'])/2
        require(margin > 0 and margin >= number(sheet['bend']['min_bend_gap']),
                f'{name} 实际孔边至弯曲区间距不足')
        result.update(leg=side, from_outer_plane=fmt(position), bend_gap=fmt(margin))
    return result, h


def _match(state, report, key):
    sheet = state[key]
    info, shape = scan(report, sheet)
    stock = _sizes(sheet, info['envelope'], shape)
    from process_sheet_native import evidence
    stock['native_bend'] = evidence(report, shape, info['envelope'])
    measured, assigned = {key: stock}, {}
    holes = shape['holes']
    missing = len(state)-1-len(holes)
    for name, spec in state.items():
        if name == key:
            continue
        try:
            result, h = _identify(shape, stock, sheet, holes, spec, name)
        except ValueError as exc:
            if missing > 0:
                raise ValueError(f'实有孔数少 {missing}，{name} 未匹配，须核对漏冲或缺孔') from exc
            raise
        require(all(other is not h for other in assigned.values()), '同一孔壁匹配了多个冲孔')
        measured[name] = result
        assigned[name] = h
    require(len(assigned) == len(holes), '板件存在额外或提前冲出的孔')
    shape['openings'] = assigned
    return info, measured, shape


def _formed(plan, old, new, key):
    blank, bent = old[key], new[key]
    length, t = number(blank['length']), number(blank['thickness'])
    a, b, radius = (number(bent[k]) for k in ('fixed_length', 'return_length', 'inner_radius'))
    _, curve = _corners(plan['development'], [radius]*2, [t]*2)
    allowance = length-a-b+2*(radius+t)
    expected = curve['allowance']
    # The native reader rounds positions. Use EPS only to register two CAD states,
    # never to enlarge the supplied dimensional tolerances.
    eps = number(EPS)
    require(expected[0]-eps <= allowance <= expected[1]+eps,
            '平板展开长度与折后两翼、板厚、半径及展开依据不符')
    station = a-(a+b-length)/2
    for model in (blank, bent):
        meta = model['native_bend']
        if meta:
            require(abs(number(meta['radius_mm'])-radius) <= eps and
                    abs(number(meta['allowance_mm'])-allowance) <= eps,
                    '原生特征的折弯半径或展开补偿与配对模型不符')
    if blank['native_bend']:
        actual = number(blank['native_bend']['from_fixed_mm'])
        require(abs(actual-station) <= eps,
                f'原生折弯线距固定端 {fmt(actual)} mm，与折后反算 {fmt(station)} mm 不符')
    positions = {}
    for name in sorted(old.keys()-{key}):
        p, q = old[name], new[name]
        u = number(p['from_tip'])
        if q['leg'] == 'return':
            u = length-u
        require(p['diameter'] == q['diameter'] and p['from_side'] == q['from_side']
                and abs(u-number(q['from_tip'])) <= eps, f'{name} 折弯前后孔径或孔心相对自由端、侧边改变')
        positions[name] = dict(leg=q['leg'], flat_from_fixed=p['from_tip'],
                               flat_from_tip=fmt(u), formed_from_tip=q['from_tip'],
                               from_side=p['from_side'], bend_gap=q['bend_gap'])
    return dict(feature=key, method='fold90', flat_length=blank['length'],
                calculated_allowance=pair(expected), observed_allowance=fmt(allowance),
                observed_deduction=fmt(a+b-length), bend_from_fixed=fmt(station),
                native_line_checked=blank['native_bend'] is not None, holes=positions)


def verify(row, before, after, same_frame):
    require(same_frame is True, '须确认同一坐标系、方向、单位和固定翼')
    key, = [k for k, v in row['incoming'].items() if v['kind'] == 'sheet']
    a, old, _ = _match(row['incoming'], before, key)
    b, new, shape = _match(row['outgoing'], after, key)
    require(a['model_digest'] != b['model_digest'] or a['config'] != b['config'], '前后模型与配置相同')
    require(all(old[key][k] == new[key][k] for k in ('width', 'sides', 'fixed_tip', 'fixed_outer', 'thickness')),
            '固定端、板面、板厚或板宽两侧坐标改变')
    sheet = row['outgoing'][key]
    if sheet['state'] == 'formed':
        actual = [_formed(sheet['bend'], old, new, key)]
        view_from = {key: sheet['width_direction']}
    else:
        if old[key]['native_bend']:
            require(new[key]['native_bend'] == old[key]['native_bend'], '冲孔前后原生折弯参数或折弯线不同')
        require(a['envelope'] == b['envelope'] and all(new[k] == old[k] for k in old if k != key),
                '冲孔时原外形或已有孔改变')
        actual = [dict(feature=k, method='pierce', **new[k]) for k in row['control']]
        direction = sheet['fixed_normal']
        view_from = {k: direction if row['outgoing'][k]['entry'] == sheet['skins'][0]
                     else _negative(direction) for k in row['control']}
    result = dict(status='review_only', geometry=dict(before=a, after=b, actual=actual, issues=[]),
                  incoming=old, outgoing=new, view_from=view_from)
    for label in ('profile', 'fixture', 'control', 'changes', 'locate', 'clamp', 'inspect_from',
                  'context_only', 'groups', 'chains', 'depths'):
        result[label] = row[label]
    if 'feed' in sheet:
        from process_blank_stage import piercing
        result['shearing'] = piercing(row, new, key)
    from process_sheet_view import bind
    bind(result, row, shape, key)
    return result
