"""Link plan-view walls, real pocket arcs and the floor in a second native projection."""
from itertools import product
from math import dist

from process_chain import number, require
from process_compare import AXES, EPS, geometry_signature
from process_panel import box
from process_projection import frames


def roles(shape, basis):
    """Pick a view along the open ends of a channel or land, or across a pocket."""
    entry = next(k for k, v in basis.items() if v[2] == shape['normal'])
    sides = set(AXES)-{shape['normal'][1]}
    if shape['form'] != 'pocket':
        sides -= set(shape['spans'])
    profile = next(k for k in ('F', 'U', 'R') if basis[k][2][1] in sides)
    return entry, profile


def bind(proof, row, patches):
    feature, = row['control']
    shape = proof['outgoing'][feature]
    env = proof['geometry']['after']['envelope']
    basis = frames(row['fixture'].get('setup_view'))
    entry, profile = roles(shape, basis)
    normal, spans, form = shape['normal'], shape['spans'], shape['form']
    z = normal[1]
    top = env[z][int(normal[0] == '+')]
    base = env[z][int(normal[0] == '-')]
    floor = shape['floor']
    y = basis[profile][2][1]
    near = int(basis[profile][2][0] == '+')
    x, = [k for k in AXES if k not in (y, z)]
    radius = shape.get('radius', 0.)
    old = proof['incoming'].get(feature)
    cut_floor = old is None or number(old['depth']) < number(shape['depth'])
    plan, side = [], []

    def add(items, label, names, active=False, **geom):
        sig = geometry_signature([patches[k] for k in names])
        mark = bool(active and row.get('highlight'))
        items.append(dict(role=label, feature=feature, panel_faces=sig, entry=normal, mark=mark,
                          in_profile=items is side, **geom))

    def segment(fixed, axis, limits):
        data = {a: [v, v] for a, v in fixed.items()}
        points = box(dict(data, **{axis: sorted(limits)}))
        return [points[:3], points[3:]]

    changed = {}
    for axis, edges in spans.items():
        other = y if axis == x else x
        lo, hi = spans[other] if form == 'pocket' else env[other]
        for i, position in enumerate(edges):
            changed[axis, i] = old is None or old['spans'][axis][i] != position
            land = 'top'+str(i) if form == 'channel' else 'top'
            key = 'wall'+axis+str(i)
            add(plan, key, [key, land], changed[axis, i],
                segment=segment({axis: position, z: top}, other, (lo+radius, hi-radius)))
            # A land's outside rim sits at the lower level, unlike a channel.
            outer = 'outer'+axis+str(i)
            support = 'floor'+str(i) if form == 'land' else land
            level = floor if form == 'land' else top
            add(plan, outer, [outer, support],
                segment=segment({axis: env[axis][i], z: level}, other, env[other]))
    if form == 'pocket':
        # Corner names on the solid are always in model axis order, even in a rotated view.
        first, second = sorted(spans)
        for i, j in product((0, 1), repeat=2):
            center = {z: top}
            for axis, index in ((first, i), (second, j)):
                center[axis] = spans[axis][index]+radius*(1-2*index)
            p, q = dict(center), dict(center)
            p[first], q[second] = spans[first][i], spans[second][j]
            arc = 'corner'+str(i)+str(j)
            fresh = old is None or changed[first, i] or changed[second, j] or old['radius'] != radius
            add(plan, arc, [arc, 'top'], fresh, center=[center[k] for k in AXES],
                endpoints=[[point[k] for k in AXES] for point in (p, q)], diameter=2*radius,
                sweep=90.)

    def across(label, face, height, low, high, active=False):
        add(side, label, ['outer'+y+str(near), face], active,
            segment=segment({y: env[y][near], z: height}, x, (low, high)))

    a, b = env[x]
    lo, hi = spans[x]
    across('base', 'base', base, a, b)
    if form == 'pocket':
        across('top', 'top', top, a, b)
        # The two true edges coincide in this projection. Read whichever the
        # display retained, with its own face pair and original 3D endpoints.
        for i, position in enumerate(spans[y]):
            add(side, 'floor'+str(i), ['wall'+y+str(i), 'floor'],
                segment=segment({y: position, z: floor}, x, (lo+radius, hi-radius)))
    else:
        land = form == 'land'
        title = 'top' if land else 'floor'
        across(title, title, top if land else floor, lo, hi, not land and cut_floor)
        for i, (start, stop) in enumerate(((a, lo), (hi, b))):
            title = ('floor' if land else 'top')+str(i)
            across(title, title, floor if land else top, start, stop, land and cut_floor)
            wall = 'wall'+x+str(i)
            add(side, wall, ['outer'+y+str(near), wall], changed[x, i],
                segment=segment({x: spans[x][i], y: env[y][near]}, z, (floor, top)))
    proof.update(plate_profile=profile,
                 panel_views=dict(feature=feature, entry=entry, profile=profile, across=x,
                                  plan=plan, side=side))
    if row.get('highlight'):
        proof['edge_plan'] = [t for t in plan if t['mark']]
        proof['end_edges'] = [t for t in side if t['mark']]
        require(proof['edge_plan'] or proof['end_edges'],
                '本序仅改变型腔内部，常规视图无可见的新加工边，需核实剖切或取消突出')



def _projected(target, geom, project, scale):
    if 'segment' in target:
        from process_milling import projected
        return projected(target, geom, project, scale)
    points = [project([v/1000 for v in pt])[:2] for pt in target['endpoints']]
    center = project([v/1000 for v in target['center']])[:2]
    tol = EPS*scale+4e-6
    require(dist(geom[2:4], center) <= tol, '圆弧或孔心投影不符')
    if target['sweep'] == 360:
        return [geom[2:4], geom[7][:2]]
    ends = [geom[7][:2], geom[8][:2]]
    ordered = [pair for pair in (ends, ends[::-1])
               if all(dist(a, b) <= tol for a, b in zip(pair, points))]
    require(len(ordered) == 1, '圆弧端点与入口边不符')
    return [geom[2:4], *ordered[0]] if target.get('keep_center') else ordered[0]


def _distance(line, point):
    (x, y), (a, b) = line
    length = dist(*line)
    require(length > 0, '视图中基线退化')
    return abs((a-x)*(point[1]-y)-(b-y)*(point[0]-x))/length


def _measure(shape, targets, seen, profile, scale):
    expected = {t['role'] for t in targets}
    if profile and shape['form'] == 'pocket':
        # SOLIDWORKS can show the near, far, or both superposed edges.
        alternatives = {'floor0', 'floor1'}
        require(seen.keys() & alternatives, '侧视图中缺少真实型腔底边')
        expected -= alternatives
    require(expected <= seen.keys(), '视图缺少实际轮廓边 '+', '.join(sorted(expected-seen.keys())))
    tol = 2*EPS*scale+5e-6

    def gap(line, other, required):
        measured = [_distance(seen[line], p) for p in seen[other]]
        require(all(abs(v-float(required)*scale) <= tol for v in measured),
                f'{line} 至 {other} 的实际投影间距不符')
        return round(sum(measured)/(2*scale), 5)

    if not profile:
        widths = {axis: gap('wall'+axis+'0', 'wall'+axis+'1', size['width'])
                  for axis, size in shape['dimensions'].items()}
        margins, positions, shifts, offsets = {}, {}, {}, {}
        for axis, spec in shape['dimensions'].items():
            walls = ['wall'+axis+str(i) for i in (0, 1)]
            ends = ['outer'+axis+str(i) for i in (0, 1)]
            margins[axis] = [gap(ends[i], walls[i], value) for i, value in enumerate(spec['margins'])]
            k = spec['origin_side']
            a,b = margins[axis][k], margins[axis][1-k]
            # Each screen gap is measured between named projected edges.
            # A view mirror changes neither the origin nor the inward sign.
            shift = (a-b)/2
            require(abs(shift-float(spec['center_shift'])) <= tol/scale+1.e-5,
                    f'{axis} 向图面中点偏移与实际侧壁不符')
            shifts[axis] = round(shift,6)
            if 'near_from_center' in spec:
                offset = shift-widths[axis]/2
                require(abs(offset-float(spec['near_from_center'])) <= 2*tol/scale+1.e-5,
                        f'{axis} 向图面近壁起点或方向不符')
                offsets[axis] = round(offset,6)
            if 'wall_positions' in spec:
                positions[axis] = [gap(ends[k], walls[i], pos)
                                   for i, pos in zip((k, 1-k), spec['wall_positions'])]
        return dict(widths=widths, margins=margins, wall_positions=positions, edges_mm=seen,
                    center_shift=shifts, near_from_center=offsets)
    floors = sorted(k for k in seen if k.startswith('floor'))
    top = sorted(k for k in seen if k.startswith('top'))
    require(top and floors, '侧视图缺少底面或上表面')
    web = [gap('base', name, shape['web']) for name in floors]
    depth = [gap(k, name, shape['depth']) for k in top for name in floors]
    for k in top:
        gap('base', k, number(shape['depth'])+number(shape['web']))
    return dict(web=web[0], depth=depth[0], edges_mm=seen)


def readback(api, views, proof, roles, scan):
    """Account for the rim, bottom and side projections even when no edge is colored."""
    if 'fork_views' in proof:
        from process_fork_view import measure
        family = 'fork'
    elif 'angle_views' in proof:
        from process_angle_view import measure
        family = 'angle'
    else:
        family, measure = 'panel', _measure
    plan = proof[family+'_views']
    name = plan['feature']
    main, side = plan['entry'], plan['profile']
    require(main == roles[name] and main in views and side in views and main != side,
            '板料加工侧与侧面投影不完整')
    result = {role: {} for role in views}
    for role, view in views.items():
        targets = plan['plan'] if role == main else plan['side'] if role == side else []
        seen, marks = projected_edges(api, view, role, scan, targets)
        scale = view.ModelToViewTransform.ArrayData[12]
        if targets:
            key = family+('_profile' if role == side else '_plan')
            item = plan.get('item', proof['outgoing'][name])
            result[role][key] = measure(item, targets, seen, role == side, scale)
        if marks:
            result[role]['machined_edges'] = [marks[k] for k in sorted(marks)]
    return result


def projected_edges(api, view, role, scan, targets):
    """Match each projected shape and both adjacent faces before measuring it."""
    from process_edges import _attributes, _display, _faces, matches
    from turret_scan import _geometry, _projector
    matrix = view.ModelToViewTransform.ArrayData
    project, scale = _projector(matrix), matrix[12]
    seen, marks = {}, {}
    for edge, color, weight in _attributes(*_display(api, view, role)):
        styled = color == 255 or weight == 3
        if not targets or edge is None or not hasattr(edge, 'GetCurveParams3'):
            require(not styled, f'{role} 存在未登记的粗轮廓或颜色')
            continue
        geom = _geometry(0, edge, project, api.call, api.vector)
        adjacent = _faces(scan, scan.adj(edge))
        hits = [t for t in targets if matches(t, geom, adjacent)]
        if not hits:
            require(not styled, f'{role} 非本序加工边被突出')
            continue
        require(len(hits) == 1, f'{role} 同一轮廓对应多个面组')
        t, = hits
        label = t['role']
        require(t['mark'] == styled and (not styled or (color == 255 and weight == 3)),
                f'{role} 的 {label} 颜色或线宽不符')
        xy = _projected(t, geom, project, scale)
        if 'arc_mid' in t:
            from process_blank_scan import rim
            mid = rim(edge, api).get('mid')
            require(mid and dist(mid, t['arc_mid']) <= EPS, '落料圆弧截取区间不符')
            xy.append(project([v/1000 for v in mid])[:2])
        require(label not in seen or seen[label] == xy, f'{role} 同一轮廓显示不一致')
        seen[label] = xy
        if styled:
            marks[label] = dict(feature=t['feature'], role=label, view=role, color=int(color),
                                faces=t['panel_faces'], line_weight=int(weight), xy_mm=xy)
    return seen, marks
