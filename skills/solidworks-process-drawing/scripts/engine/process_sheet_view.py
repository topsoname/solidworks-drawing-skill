"""Read pierced faces and the true inside/outside arcs of a formed profile."""
from math import dist

from process_angle_view import profile_role
from process_chain import require
from process_compare import AXES, EPS, geometry_signature
from process_panel_view import _distance, projected_edges
from process_projection import frames


def _line(targets, label, feature, first, second):
    limits = [face['code'][2] for face in (first, second)]
    lo = [max(p[i] for p in limits) for i in range(3)]
    hi = [min(p[i+3] for p in limits) for i in range(3)]
    require(all(a <= b+EPS for a, b in zip(lo, hi)) and sum(b-a > EPS for a, b in zip(lo, hi)) == 1,
            f'{label} 的两个相邻面没有唯一公共直边')
    targets.append(dict(feature=feature, role=label, panel_faces=geometry_signature([first, second]),
                        segment=[lo, hi], mark=False))


def _face(shape, sheet, key, axis, direction, highlight):
    patches, leg = shape['patches'], shape['legs'][axis]
    surface = 'inner' if direction[0] == '-+'[leg['high']] else 'outer'
    face = patches[axis+'.'+surface]
    targets = []
    _line(targets, 'tip', key, face, patches[axis+'.tip'])
    if not shape['bend']:
        _line(targets, 'opposite', key, face, patches['free_tip'])
    for index in (0, 1):
        side = 'side'+str(index)
        _line(targets, side, key, face, patches.get(side) or patches[side+axis])
    for name, hole in sorted(shape['openings'].items()):
        if hole['axis'] != axis:
            continue
        center = dict(hole['center'], **{axis: leg[surface]})
        targets.append(dict(feature=name, role='rim.'+name, mark=name in highlight,
                            panel_faces=geometry_signature([face, hole['face']]),
                            center=[center[k] for k in AXES], diameter=hole['diameter'],
                            endpoints=[], sweep=360.))
    return dict(kind='face', axis=axis, normal=direction, surface=surface, targets=targets,
                datum_side='side0' if sheet['width_direction'][0] == '+' else 'side1')


def _profile(shape, env, key, direction, highlight):
    patches = shape['patches']
    width = shape['width_axis']
    index = int(direction[0] == '+')
    side = 'side'+str(index)
    targets = []
    for axis in shape['legs']:
        neighbor = patches.get(side) or patches[side+axis]
        for kind in ('inner', 'outer', 'tip'):
            label = axis+'.'+kind
            _line(targets, label, key, patches[label], neighbor)
    if shape['bend']:
        neighbor = patches.get(side) or patches[side+'.bend']
        for kind in ('inner', 'outer'):
            curve = patches[kind]
            center = curve['props'][:3]
            center[AXES.index(width)] = env[width][index]
            ends = []
            for axis, leg in shape['legs'].items():
                pt = center[:]
                pt[AXES.index(axis)] = leg[kind]
                ends.append(pt)
            targets.append(dict(feature=key, role=kind, mark=key in highlight, keep_center=True,
                                panel_faces=geometry_signature([curve, neighbor]),
                                center=center, diameter=2*curve['props'][6], endpoints=ends, sweep=90.))
    return dict(kind='profile', axis=width, normal=direction, targets=targets)


def bind(proof, row, shape, key):
    basis = frames(row['fixture'].get('setup_view'))
    sheet = row['outgoing'][key]
    f, r = shape['fixed'], shape['moving']
    side = profile_role(shape['width_axis'], basis)
    marks = set(row['control']) if row.get('highlight') else set()
    profile = _profile(shape, proof['geometry']['after']['envelope'], key, basis[side][2], marks)
    views = {side: profile}
    if shape['bend']:
        proof['view_from'][key] = basis[side][2]
        for axis in (f, r):
            role = profile_role(axis, basis)
            views[role] = _face(shape, sheet, key, axis, basis[role][2], marks)
    else:
        direction, = set(proof['view_from'].values())
        role, = [k for k, v in basis.items() if v[2] == direction]
        views[role] = _face(shape, sheet, key, f, direction, marks)
    proof.update(plate_profile=side, sheet_views=dict(stock=key, fixed=f, moving=r, views=views))
    if marks:
        edges = [e for v in views.values() for e in v['targets'] if e['mark']]
        require({e['feature'] for e in edges} == marks, '本序有待突出要素缺少对应的实际可见边')
        proof['edge_plan'] = edges


def measure(plan, item, measured, seen, scale):
    missing = {t['role'] for t in item['targets']}-seen.keys()
    require(not missing, '缺少板料实边 '+', '.join(sorted(missing)))
    stock = measured[plan['stock']]
    f, r = plan['fixed'], plan['moving']
    result = dict(edges_mm=seen, normal=item['normal'])
    tol = 2*EPS*scale+6e-6

    def check(label, value, expected):
        require(abs(value-float(expected)*scale) <= tol, f'板料 {label} 图上跨度与实体不符')
        return round(value/scale, 5)

    def between(label, base, opposite, expected):
        a, b = [check(label, _distance(seen[base], p), expected) for p in seen[opposite]]
        require(abs(a-b)*scale <= tol, f'{label} 两端读数不一致')
        result[label] = a

    formed = stock['state'] == 'formed'
    if item['kind'] == 'face':
        between('width', 'side0', 'side1', stock['width'])
        if not formed:
            between('length', 'tip', 'opposite', stock['length'])
        centers = {}
        for key, hole in measured.items():
            if key == plan['stock'] or hole['axis'] != item['axis']:
                continue
            p, q = seen['rim.'+key]
            centers[key] = dict(diameter=check(key+' 孔径', 2*dist(p, q), hole['diameter']),
                                from_tip=check(key+' 至自由端', _distance(seen['tip'], p), hole['from_tip']),
                                from_side=check(key+' 至侧边', _distance(seen[item['datum_side']], p),
                                                hole['from_side']))
        result.update(holes=centers, surface=item['surface'])
    else:
        between('thickness', f+'.outer', f+'.inner', stock['thickness'])
        if formed:
            between('return_thickness', r+'.outer', r+'.inner', stock['thickness'])
            between('fixed_length', r+'.outer', f+'.tip', stock['fixed_length'])
            between('return_length', f+'.outer', r+'.tip', stock['return_length'])
            require(dist(seen['inner'][0], seen['outer'][0]) <= tol, '折弯内外圆弧投影不同心')
            for kind in ('inner', 'outer'):
                center, *ends = seen[kind]
                for point in ends:
                    result[kind+'_radius'] = check(kind, dist(center, point), stock[kind+'_radius'])
                require(all(any(min(dist(p, end) for end in seen[axis+'.'+kind]) <= tol for p in ends)
                            for axis in (f, r)), '折弯切点与板面投影不接续')
        else:
            result['length'] = check('平板侧视长度', dist(*seen[f+'.inner']), stock['length'])
    return result


def _line_readback(api, view, seen, stock):
    from process_sheet_native import line_in_model
    from turret_scan import _projector
    native = stock.get('native_bend')
    count = api.call(view.GetBendLineCount)
    if not native:
        require(count == 0, '视图出现原生折弯线，需重新提取平板模型')
        return None
    require(count == 1, '冲孔图的原生折弯线缺失或不唯一')
    lines = list(api.call(view.GetBendLines) or [])
    require(len(lines) == 1, '折弯线读回数量不一致')
    endpoints = line_in_model(lines[0], api.call)
    expected = native['line_mm']
    require(any(all(dist(p, q) <= EPS for p, q in zip(ends, expected))
                for ends in (endpoints, endpoints[::-1])), '图中折弯线与展开模型不一致')
    matrix = view.ModelToViewTransform.ArrayData
    project, scale = _projector(matrix), matrix[12]
    points = [project([x/1000 for x in p])[:2] for p in endpoints]
    along = [_distance(seen['tip'], p)/scale for p in points]
    require(all(abs(x-native['from_fixed_mm']) <= EPS for x in along)
            and abs(dist(*points)/scale-float(stock['width'])) <= EPS
            and all(any(_distance(seen['side'+str(i)], p)/scale <= EPS for p in points) for i in (0, 1)),
            '折弯线的投影、长度或至固定端的距离不符')
    return dict(points_mm=points, from_fixed=round(sum(along)/2, 5),
                width=round(dist(*points)/scale, 5))


def readback(api, views, proof, roles, scan):
    plan = proof['sheet_views']
    require(set(plan['views']) <= set(views) and set(roles.values()) <= set(plan['views']),
            '缺少本序正投影或折弯截面')
    result = {key: {} for key in views}
    for role, view in views.items():
        item = plan['views'].get(role)
        seen, marks = projected_edges(api, view, role, scan, item['targets'] if item else [])
        if item:
            result[role]['sheet_'+item['kind']] = measure(
                plan, item, proof['outgoing'], seen, view.ModelToViewTransform.ArrayData[12])
            stock = proof['outgoing'][plan['stock']]
            if item['kind'] == 'face' and stock['state'] == 'flat':
                result[role]['bend_line'] = _line_readback(api, view, seen, stock)
        if marks:
            result[role]['machined_edges'] = [marks[k] for k in sorted(marks)]
    return result
