"""Native operation edges, identified by model geometry and both adjacent surfaces."""
from math import asin, degrees, isfinite, sqrt

from process_chain import require
from process_compare import AXES, EPS, _axis, _cylinder, geometry_signature


def _center(wall, at):
    point = list(wall['center'])
    point.insert(AXES.index(wall['axis']), at)
    return point


def _slot_edges(info, slot, hole, station, extent):
    """Three real edges at the actual entry plane of a centered through keyseat."""
    origin = _center(hole, station)
    i = AXES.index(hole['axis'])
    j = AXES.index(slot['direction'][1])
    require(i != j, '键槽径向与基孔轴线矛盾')
    k = 3-i-j
    side = 1 if slot['direction'][0] == '+' else -1
    half = slot['width']/2
    radius = hole['diameter']/2
    require(0 < half < radius, '键槽开口超出圆柱面')
    bottom = slot['axis_to_floor']
    mouth = sqrt(radius**2-half**2)
    if 'across_shaft' in slot:
        require(0 < bottom < mouth, '未核实外圆键槽尺寸')
    else:
        require(radius < bottom, '未核实直通键槽尺寸')

    def point(across, along):
        p = origin.copy()
        p[j] += side*along
        p[k] += across
        return p

    a, b = point(-half, bottom), point(half, bottom)
    for label, start, end in (('floor', a, b), ('side_minus', a, point(-half, mouth)),
                              ('side_plus', b, point(half, mouth))):
        yield dict(info, role=label, segment=[start, end], extent=extent)


def _remaining_arc(key, wall, state, measured, parent):
    slots = [measured[k] for k, v in state.items() if v.get(parent) == key]
    require(len(slots) <= 1, '同一圆柱多槽的剩余圆弧需另核实')
    if not slots:
        return 360.
    ratio = slots[0]['width']/wall['diameter']
    require(0 < ratio < 1, '键槽开口超出圆柱面')
    return round(360-degrees(2*asin(ratio)), 3)


def edge_plan(row, measured, directions, envelope):
    """Specify only the edges of this cut. Selection happens later in its facing view."""
    plan = []
    state = row['outgoing']
    for key, methods in row['control'].items():
        feature = state[key]
        require(feature['kind'] in ('hole', 'keyseat', 'shaft') and key in directions,
                f'{key} 未找到可核实的孔口、外圆或直通键槽视图')
        direction = directions[key]
        axis = direction[1]
        info = dict(feature=key, entry=direction)
        extent = envelope[axis]
        at = extent[int(direction[0] == '+')]
        if feature['kind'] == 'shaft':
            wall = measured[key]
            require(wall['axis'] == axis, '外圆端视图的轴向与模型不符')
            sweep = _remaining_arc(key, wall, state, measured, 'shaft')
            plan.append(dict(info, role='outside', center=_center(wall, at),
                             diameter=wall['diameter'], sweep=sweep, extent=extent))
            continue
        if feature['kind'] == 'keyseat':
            hole = measured[feature.get('shaft', feature.get('bore'))]
            require(hole['axis'] == axis, '键槽视向与孔轴不一致')
            plan.extend(_slot_edges(info, measured[key], hole, at, extent))
            continue
        wall = measured[key]
        require(wall['axis'] == axis, '指定进刀面不正对实际孔口')
        counter = wall.get('counterbore')
        if counter:
            require('counterbore' in methods, '沉孔层不是本序加工')
            plan.append(dict(info, role='counterbore', center=_center(wall, at),
                             diameter=counter['diameter'], sweep=360, extent=counter['span']))
            at = counter['station']
            extent = counter['pilot_span']
        elif 'flat_bottom' in wall or 'drill_point' in wall:
            bottom = wall.get('drill_point') or wall['flat_bottom']
            extent = sorted([at, bottom['station']])
        sweep = _remaining_arc(key, wall, state, measured, 'bore')
        plan.append(dict(info, role='shoulder' if counter else 'mouth', center=_center(wall, at),
                         diameter=wall['diameter'], sweep=sweep, extent=extent))
    require(plan, '本序没有可强调的加工边')
    return plan


def _near(a, b):
    return len(a) == len(b) and all(abs(x-y) <= EPS for x, y in zip(a, b))


def _boundary(target, surface, other):
    if target.get('role') == 'face_border':
        from process_milling import boundary
        return boundary(target, surface, other)
    axis = AXES.index(target['entry'][1])
    point = target['segment'][0] if 'segment' in target else target['center']
    kind, _, box = surface['code']
    if kind != 4001 or not _near([box[axis], box[axis+3]], [point[axis]]*2):
        return False
    if 'is_exit' in target or 'is_floor' in target or 'is_point' in target:
        normal = surface.get('props')
        sign = 1 if target['entry'][0] == '+' else -1
        if not normal or _axis(normal) != axis or normal[axis]*sign <= 0:
            return False
    kind, area, box = other['code']
    if 'taper_faces' in target:
        return (kind == 4003 and other.get('rev') is True
                and geometry_signature([surface, other]) == target['taper_faces'])
    if 'segment' in target:
        if kind != 4001:
            return False
        a, b = target['segment']
        lo = list(map(min, a, b))
        hi = list(map(max, a, b))
        lo[axis], hi[axis] = target['extent']
        return _near(lo+hi, box)
    if kind != 4002:
        return False
    wall = _cylinder(other, box, area)
    side = 'outer' if target.get('role') == 'outside' else 'inner'
    return (wall and wall['side'] == side and wall['axis'] == AXES[axis]
            and _near(wall['span'], target['extent'])
            and _near(_center(wall, point[axis]), point)
            and abs(wall['diameter']-target['diameter']) <= EPS
            and wall['complete'] == (target['sweep'] == 360))


def matches(target, geometry, adjacent):
    if not geometry or len(adjacent) != 2:
        return False
    if 'segment' in target:
        a, b = target['segment']
        if geometry[1] != 'l' or not any(_near(geometry[8], p) and _near(geometry[9], q)
                                         for p, q in ((a, b), (b, a))):
            return False
    elif (geometry[1] != 'c' or not _near(geometry[9], target['center'])
          or abs(geometry[4]-target['diameter']) > EPS
          or abs(geometry[5]-target['sweep']) > .002):
        return False
    if 'chamfer_faces' in target:
        return geometry_signature(adjacent) == target['chamfer_faces']
    if 'panel_faces' in target:
        return geometry_signature(adjacent) == target['panel_faces']
    return bool(_boundary(target, *adjacent) or _boundary(target, *adjacent[::-1]))


def _faces(scan, ids):
    if len(ids) != 2 or any(i < 0 or i >= len(scan.faces) for i in ids) or ids[0] == ids[1]:
        return []
    return [scan.faces[i] for i in ids]


def _role(target, roles, profile_role):
    if target.get('in_profile'):
        require(profile_role, '端面轮廓缺少纵向视图')
        return profile_role
    return roles[target['feature']]


def resolve(plan, roles, visible, scan, profile_role=None):
    """Resolve all targets before changing any display property."""
    found = {}
    used = set()
    for slot, target in enumerate(plan):
        role = _role(target, roles, profile_role)
        hits = [i for i, geom in visible.G[role].items()
                if matches(target, geom, _faces(scan, visible.A[role][i]))]
        require(len(hits) == 1 and (role, hits[0]) not in used,
                f"{target['feature']} 的 {target['role']} 加工边不唯一或重复")
        used.add((role, hits[0]))
        found[slot] = (role, visible.E[role][hits[0]])
    return found


def _segments(edges, values, *, ellipse=None):
    """GetPolylines7 stores variable-sized geometry before the display fields."""
    def count(x):
        require(isfinite(x) and x >= 0 and int(x) == x, '原生显示段计数无效')
        return int(x)

    n = padding = 0
    for edge in edges:
        require(n+2 <= len(values), '原生显示段缺头')
        kind = values[n]
        size = count(values[n+1])
        # SW 2021 SP5 may reserve 17 unused values per edge-on ellipse.
        # It stores the zero padding at the end of the array, not inline.
        # Accept only the observed type and a confirmed model ellipse.
        if kind == 0 and size == 17 and ellipse is not None and ellipse(edge):
            padding += size
            size = 0
        start = n+2+size
        require(start+7 <= len(values), '原生显示段缺少线型')
        color, style, font, weight, _, _, length = values[start:start+7]
        n = start+7+3*count(length)
        require(n <= len(values) and isfinite(color) and isfinite(weight), '原生显示段不完整')
        yield edge, kind, color, style, font, weight, values[start+7:n]
    require(n+padding == len(values) and not any(values[n:]), '原生显示段与返回边数不一致')


def _attributes(edges, values, *, strokes=None):
    for edge, kind, color, _, _, weight, points in _segments(edges, values):
        if strokes is not None and kind == 0 and len(points) == 6:
            strokes.append(points)
        yield edge, color, weight


def _display(api, view, role):
    import pythoncom
    data = api.v(pythoncom.VT_VARIANT, None)
    edges = view.GetPolylines7(1, data)
    require(edges and data.value, f'{role} 缺少原生线条记录')
    return edges, data.value


def apply(api, doc, views, scan, proof, roles, profile_role=None):
    import process_outline
    from association_guard import select
    from turret_scan import scan_views

    wanted = proof['edge_plan'] + proof.get('end_edges', [])
    subset = {_role(t, roles, profile_role) for t in wanted}
    visible = scan_views({v: views[v] for v in subset}, scan, api.call, api.vector)
    objects = resolve(wanted, roles, visible, scan, profile_role)
    outlines = proof.get('outline_plan')
    if outlines:
        # On 2021 the visible-only enumeration can discard the sleeve's hidden
        # lines even though GetDisplayMode2 still claims HLV. Select from the
        # actual display and check the two hidden generators again after saving.
        view = views[profile_role]
        displayed = _display(api, view, profile_role)[0] if 'through_edges' in proof else None
        side = process_outline.resolve(api, view, scan, outlines, displayed)
    try:
        for role, edge in objects.values():
            for change, value in ((doc.SetLineColor, 255), (doc.SetLineWidth, 3)):
                doc.ClearSelection2(True)
                select(doc, views[role], edge)
                change(value)
        if outlines:
            process_outline.apply(api, doc, views[profile_role], scan, outlines, side)
    finally:
        doc.ClearSelection2(True)


def readback(api, views, proof, roles, depth_targets, profile_role=None):
    """Check the saved edge, adjacent faces, view, line weight and color, not just a selection."""
    import process_milling
    import process_outline
    import process_through
    import process_sleeve
    from turret_scan import _geometry, _projector, scan_model

    from process_depth import attach_back_heights, record
    from process_index_view import capture, on_paper
    from process_turning_view import journal_edges, lengths
    indexed, by_view, matrices, profile = {}, {}, {}, {}
    for g in proof['groups']:
        if 'indexing' in g:
            by_view[roles[g['members'][0]]] = g['indexing']['entry']
    position = proof.get('hole_coordinates')
    coordinate_role = roles[position['points'][0]['feature']] if position else None
    if position:
        require(all(roles[p['feature']] == coordinate_role for p in position['points']),
                '同一组两向坐标需在同一投影核实')
    wanted = proof.get('edge_plan', []) + proof.get('end_edges', [])
    part = views['F'].ReferencedDocument
    scan = scan_model(part, api.call, api.vector)
    require(geometry_signature(scan.faces) == proof['geometry']['after']['geometry_signature'],
            '加工边复核时的实际模型几何发生变化')
    if 'flat_views' in proof:
        from process_flat_view import readback as flat_readback
        return flat_readback(api, views, proof, roles, scan)
    if 'contour_views' in proof:
        from process_profile_view import readback as profile_readback
        return profile_readback(api, views, proof, scan)
    if 'facet_views' in proof:
        from process_facet_view import readback as facet_readback
        return facet_readback(api, views, proof, scan)
    if 'cross_views' in proof:
        from process_cross_view import readback as crossed_readback
        return crossed_readback(api, views, proof, roles, scan)
    if 'blank_views' in proof:
        from process_blank_view import readback as blank_readback
        return blank_readback(api, views, proof, roles, scan)
    if 'sheet_views' in proof:
        from process_sheet_view import readback as sheet_readback
        return sheet_readback(api, views, proof, roles, scan)
    if 'ring_views' in proof:
        from process_ring_view import readback as ring_readback
        return ring_readback(api, views, proof, roles, scan)
    if any(k in proof for k in ('panel_views', 'angle_views', 'fork_views')):
        from process_panel_view import readback as panel_readback
        return panel_readback(api, views, proof, roles, scan)
    outlines = proof.get('outline_plan', [])
    seen, found, lines, plate, openings = {}, {}, {}, {}, []
    references = {k: t['back_reference'] for k, t in depth_targets.items() if 'back_reference' in t}
    exits = {}
    taper, generators, inner = {}, {}, {}
    bevels = proof.get('chamfer_edges', {})
    chamfer_lines = {}
    for role, view in views.items():
        inspect_depth = any(t['view'] == role for t in depth_targets.values())
        rims = [e for e in proof.get('index_edges', []) if e['entry'] == by_view.get(role)]
        if role == coordinate_role:
            rims.extend(proof['coordinate_edges'])
        ends = proof.get('profile_edges', []) if role == profile_role else []
        if ends and bevels:
            ends = ends + [pair[0] for pair in bevels.values()]
        refs = proof.get('plate_references', {}) if role == profile_role else {}
        bore_ends = [t for k in ('through_edges', 'seat_edges', 'point_edges') for t in proof.get(k, [])
                     if roles[t['feature']] == role]
        entrances = [t for t in bore_ends if not process_through.terminal(t)]
        cones = [t for t in proof.get('taper_edges', []) if role in (roles[t['feature']], profile_role)]
        visible = {}
        if not (wanted or inspect_depth or rims or ends or refs or bore_ends or cones):
            continue
        edges, values = _display(api, view, role)
        matrix = view.ModelToViewTransform.ArrayData
        matrices[role] = matrix
        project = _projector(matrix)
        spatial = role == coordinate_role
        convert = (lambda values: api.vector(values, 9)) if spatial else api.vector
        strokes = [] if ends and bevels else None
        for edge, color, weight in _attributes(edges, values, strokes=strokes):
            styled = color == 255 or weight == 3
            if styled:
                require(color == 255 and weight == 3 and edge is not None, f'{role} 线宽与颜色不符')
                if not hasattr(edge, 'GetCurveParams3'):
                    require(outlines and role == profile_role, f'{role} 存在未计划的粗轮廓')
                    process_outline.record(api, edge, role, view, scan, outlines,
                                           project, lines, color, weight)
                    continue
            elif ends and edge is not None and hasattr(edge, 'GetFace'):
                if process_sleeve.reference(proof) in proof:
                    process_sleeve.record(api, edge, view, scan, matrix, project, proof, inner)
                continue
            elif cones and role == profile_role and edge is not None and hasattr(edge, 'GetFace'):
                from process_taper_view import record as record_taper
                record_taper(api, view, edge, scan, cones, matrix, project, generators)
                continue
            elif (not (inspect_depth or rims or ends or refs or bore_ends or cones)
                  or edge is None or not hasattr(edge, 'GetCurveParams3')):
                continue
            shape = _geometry(0, edge, project, api.call, convert)
            if not styled and not refs and (not shape or shape[1] != 'c'):
                continue
            adjacent = _faces(scan, scan.adj(edge))
            if refs:
                process_milling.capture(refs, shape, adjacent, project, matrix[12], plate)
            if ends:
                capture(ends, shape, adjacent, matrix, project, profile)
            if cones and role != profile_role:
                capture(cones, shape, adjacent, matrix, project, taper)
            if entrances:
                capture(entrances, shape, adjacent, matrix, project, visible)
            if rims:
                capture(rims, shape, adjacent, matrix, project, indexed, spatial=spatial)
            if inspect_depth:
                record(role, depth_targets, shape, adjacent, matrix, project, found)
                if references:
                    record(role, references, shape, adjacent, matrix, project, exits)
            if not styled:
                continue
            hits = [i for i, target in enumerate(wanted)
                    if _role(target, roles, profile_role) == role and matches(target, shape, adjacent)]
            require(len(hits) == 1, f'{role} 存在非本序的红色粗线或关联失效')
            i = hits[0]
            label = wanted[i]['role']
            if wanted[i].get('in_profile'):
                label = 'face_profile' if label == 'face_border' else 'end_face'
            mark = dict(feature=wanted[i]['feature'], role=label, view=role,
                        faces=geometry_signature(adjacent), color=int(color), line_weight=int(weight))
            if 'neighbor' in wanted[i]:
                mark['neighbor'] = wanted[i]['neighbor']
                mark['xy_mm'] = process_milling.projected(wanted[i], shape, project, matrix[12])
            require(i not in seen or seen[i] == mark, '同一轮廓的显示段存在多个来源')
            seen[i] = mark
        if bore_ends:
            openings.extend(process_through.verify(api, part, scan, bore_ends, project, visible,
                                                   role, matrix[12]))
        if strokes is not None:
            from process_chamfer_view import displayed
            chamfer_lines = displayed(bevels, matrix, view.Position, strokes)
        if ends:
            profile = journal_edges(api, part, scan, ends, matrix, project, profile)
    require(len(seen) == len(wanted), '部分本序加工边样式未保存')
    require(set(found) == set(depth_targets), '未能在选定视图复核所有孔深终止边')
    attach_back_heights(references, exits, found)
    result = {role: {} for role in views}
    if 'tap_pilots' in proof:
        from process_tap_pilot import readback as pilot_readback
        for item in pilot_readback(proof['tap_pilots'], openings, found, roles):
            result[item['view']].setdefault('tap_pilots', []).append(item)
    if position:
        from process_coordinates import on_paper as coordinate_readback
        result[coordinate_role]['hole_coordinates'] = coordinate_readback(
            position, indexed, matrices[coordinate_role], coordinate_role)
    if 'taper_edges' in proof:
        from process_taper_view import readback as taper_readback
        verified = taper_readback(api, part, scan, proof, roles, profile_role, matrices, taper, generators)
        for key, data in verified.items():
            result[key].update(data)
    if 'ball_gauge' in proof:
        from process_ball_gauge import on_paper as gauge_readback
        checked = gauge_readback(proof['ball_gauge'], openings, found)
        result[checked['view']]['ball_gauge'] = checked
    if profile_role and 'profile_edges' in proof:
        matrix = matrices[profile_role]
        axial = lengths(proof, profile_role, matrix, profile)
        from process_axial import readback as axial_readback
        result[profile_role]['journal_lengths'] = axial
        result[profile_role].update(axial_readback(proof, profile_role, matrix, axial))
        if bevels:
            from process_chamfer_view import readback as chamfer_readback
            result[profile_role].update(chamfer_readback(proof, profile_role, matrix, profile,
                                                       chamfer_lines))
        bore_key = process_sleeve.reference(proof)
        if bore_key in proof:
            result[profile_role][bore_key] = process_sleeve.readback(
                proof, openings, inner, axial, profile_role, matrix[12])
        contours = process_outline.verify(outlines, lines, axial, matrix[12])
        if contours:
            result[profile_role]['machined_outlines'] = contours
    if 'plate_references' in proof:
        result[profile_role]['milled_section'] = process_milling.on_paper(
            proof['slab'], matrices[profile_role][12], plate)
    for label, records in (('through_openings', [o for o in openings if 'exit_center' in o]),
                           ('seated_openings', [o for o in openings if 'floor_center' in o]),
                           ('indexed_patterns', on_paper(proof, roles, matrices, indexed)),
                           ('machined_edges', [seen[i] for i in range(len(wanted))]),
                           ('depth_edges', [found[k] for k in sorted(found)])):
        for item in records:
            result[item['view']].setdefault(label, []).append(item)
    return result
