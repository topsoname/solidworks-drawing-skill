"""Register one retained blank to its actual incoming strip and prior pierced holes."""
from math import fsum, isclose, pi

from process_blank_load import force, totals
from process_blank_profile import planar, profiles, strip_edges
from process_chain import require
from process_compare import AXES, EPS, _read
from process_projection import _negative, frames
from process_sheet import _distance
from process_sheet_stage import _check, _identify, _match


def _metrics(data, sheet, row, thickness):
    axes = ''.join(a for a in AXES if a != sheet['fixed_normal'][1])
    return dict(axes=axes, thickness=thickness, **data,
                **force(data['length'], thickness, row.get('cutting')))


def piercing(row, current, key):
    """Through holes made now, excluding holes present before this operation."""
    sheet = row['outgoing'][key]
    centers, lengths = [], []
    for name in row['control']:
        hole = current[name]
        lengths.append(pi*float(hole['diameter']))
        centers.append([hole['center'][k] for k in AXES if k in hole['center']])
    length = fsum(lengths)
    center = [fsum(p[i]*w for p, w in zip(centers, lengths))/length for i in range(2)]
    return _metrics(dict(length=length, pressure_center=center, lengths=dict(pierce=length)),
                    sheet, row, current[key]['thickness'])


def _limits(sheet, spec, old_env, env, edge_refs):
    fixed = sheet['fixed_normal'][1]
    require(env[fixed] == old_env[fixed], '落料使板厚或原板面位置改变')
    measured = {}
    for field in ('along', 'across'):
        placement = spec[field]
        j, origin = edge_refs[placement['from']]
        axis = AXES[j]
        lo, hi = env[axis]
        require(old_env[axis][0] <= lo <= hi <= old_env[axis][1], '落料外形超出条料')
        span = _distance(lo, hi)
        offset = _distance(lo if origin == old_env[axis][0] else hi, origin)
        _check(span, placement['span'], '落料跨度')
        _check(offset, placement['offset'], '落料偏距')
        measured[field] = dict(span=span, offset=offset)
    return measured


def _holes(row, key, holes, origins, old):
    sheet = row['outgoing'][key]
    for name, label in ((sheet['ends'][0], 'from_tip'), (sheet['sides'][0], 'from_side')):
        index, x = origins[name]
        for h in holes:
            h[label] = _distance(h['center'][AXES[index]], x)
    shape = dict(fixed=sheet['fixed_normal'][1])
    measured, names = {}, {}
    for name, spec in row['outgoing'].items():
        if name == key:
            continue
        result, hit = _identify(shape, old[key], sheet, holes, spec, name)
        require(hit['key'] not in names, '同一实体孔被重复登记')
        if name in old:
            require(result == old[name], f'{name} 已冲出的孔发生移位或改径')
        names[hit['key']] = name
        measured[name] = result
    require(len(names) == len(holes), '工件存在计划外孔口')
    return measured, names


def _targets(front, names, key, row):
    targets = []
    for label, identity in enumerate(sorted(front)):
        edge = front[identity]
        if edge['outer']:
            feature = key
            source = 'kept' if 'kept' in edge else 'blank'
        else:
            feature = names[identity]
            source = 'pierce' if feature in row['control'] else 'prior'
        marked = bool(row.get('highlight') and source in ('blank', 'pierce'))
        edge.update(role='rim'+str(label), feature=feature, mark=marked, source=source)
        targets.append(edge)
    return targets


def verify(row, before, after, same_frame):
    require(same_frame is True, '落料前后须在同一条料坐标系内')
    key, = [k for k, v in row['incoming'].items() if v['kind'] == 'sheet']
    sheet = row['outgoing'][key]
    spec = sheet['outline']
    a, old, _ = _match(row['incoming'], before, key)
    b = _read(after)[0]
    require((a['model_digest'], a['config']) != (b['model_digest'], b['config']), '未提供落料后的独立状态')
    require(not after['issues'] and not after['holes'] and not after.get('wizards'), '孔特征或未处理问题需另核')
    native = after.get('sheet_native')
    require(not old[key]['native_bend'] and (native is None or native == {'state': 'plain'}),
            '折弯件须另核平板状态')
    normal = sheet['fixed_normal']
    if spec['entry'] != sheet['skins'][0]:
        normal = _negative(normal)
    env = b['envelope']
    origins = strip_edges(sheet, a['envelope'])
    extent = _limits(sheet, spec, a['envelope'], env, origins)
    front, back, holes, kept, areas = profiles(after, normal, env, origins)
    require(kept == spec['edges_kept'], f'实际保留的条料原边为 {kept}，与工序不符')
    new, names = _holes(row, key, holes, origins, old)
    targets = _targets(front, names, key, row)
    axes = [i for i in range(3) if AXES[i] != normal[1]]
    sums = totals(targets, {t['role']: planar(t, axes) for t in targets})
    require(sums['lengths']['blank'] > EPS, '没有识别到本序落料边')
    require(all(isclose(sums['net_area'], area, abs_tol=.0001, rel_tol=1e-6) for area in areas),
            '外轮廓扣除全部内孔后的净面积与实体不符')
    for name in ('outer_length', 'net_area'):
        if name in spec:
            _check(str(sums[name]), spec[name], name)
    material = float(old[key]['length'])*float(old[key]['width'])
    require(0 < sums['gross_area'] < material, '落料外形与条料面积冲突')
    sums.update(strip_area=material, gross_ratio=sums['gross_area']/material, net_ratio=sums['net_area']/material)
    t = old[key]['thickness']
    data = _metrics(sums, sheet, row, t)
    if new:
        from process_ligament import measure
        gaps, issues = measure(row, targets, axes, new, spec.get('ligaments', {}))
        data['ligaments'] = gaps
        if issues:
            return dict(status='hold', reason='，'.join(issues), shearing=data)
    width = sheet['width_direction'][1]
    new[key] = dict(section='sheet', state='blanked', width_axis=width, thickness=t,
                    edges_kept=kept, **extent)
    actual = [dict(feature=name, method=row['control'][name][0], **new[name]) for name in row['control']]
    proof = dict(status='review_only', geometry=dict(before=a, after=b, actual=actual, issues=[]),
                 incoming=old, outgoing=new, shearing=data, view_from={k: normal for k in row['control']})
    for field in ('profile', 'fixture', 'control', 'changes', 'locate', 'clamp', 'inspect_from',
                  'context_only', 'groups', 'chains', 'depths'):
        proof[field] = row[field]
    from process_angle_view import profile_role
    basis = frames(row['fixture'].get('setup_view'))
    side = profile_role(width, basis)
    proof.update(plate_profile=side, blank_views=dict(stock=key, targets=targets, profile=side,
                 opposite=[e['panel_faces'] for e in back.values() if e['outer']]))
    if row.get('highlight'):
        proof['edge_plan'] = [t for t in targets if t['mark']]
    return proof
