"""Review roughing stock and fixed settings on supported sections."""
from fractions import Fraction
from math import fsum, isclose, isfinite, pi

from process_chain import bounds, fields, fmt, identifier, number, pair, require, sqrt_interval
from process_meridian import Edge, _positive


def _edges(rows, side):
    require(isinstance(rows, list) and rows, '需要连续的轴向区段')
    result = []
    start = Fraction(0)
    for i, row in enumerate(rows):
        require(isinstance(row, list) and len(row) == 3, '每段给出终点坐标、起径和终径')
        end, d1, d2 = map(number, row)
        require(end > start and min(d1, d2) > 0, '坐标应递增，直径须为正')
        result.append(Edge(f'{side}{i+1}', (start, d1/2), (end, d2/2)))
        start = end
    return result


def _profile(data):
    fields(data, ('outer',), ('inner',))
    outside = _edges(data['outer'], 'outer')
    bore = _edges(data['inner'], 'inner') if 'inner' in data else []
    if bore:
        require(bore[-1].b[0] == outside[-1].b[0], '内外壁总长不符，内孔仅支持贯穿')
        _positive(bore, outside)
    volume = fsum(sign*edge.measures()[2] for sign, group in ((1, outside), (-1, bore))
                  for edge in group)
    require(isfinite(volume) and volume > 0, '回转体体积无效')
    return dict(outer=outside, inner=bore), outside[-1].b[0], volume


def _common(rough, finish, left):
    # z and y are axial positions on the respective drawings. The shift z-y
    # can vary. A linear difference has extrema at the vertices of this polygon.
    lo, hi = left
    u, v = rough.a[0], rough.b[0]
    s, t = finish.a[0], finish.b[0]
    if hi <= u-t or lo >= v-s:
        return []
    candidates = {(z, y) for z in (u, v) for y in (s, t)}
    for shift in (lo, hi):
        candidates.update((z, z-shift) for z in (u, v))
        candidates.update((y+shift, y) for y in (s, t))
    return sorted((z, y) for z, y in candidates
                  if u <= z <= v and s <= y <= t and lo <= z-y <= hi)


def _slope(w):
    return (w.b[1]-w.a[1])/(w.b[0]-w.a[0])


def _separation(rough, finish, direction, left, offset):
    points = _common(rough, finish, left)
    if not points:
        return None
    gaps = [(direction*(rough.radius_at(z)-finish.radius_at(y)), z, y) for z, y in points]
    gap, z, y = min(gaps)
    low, high = gap-offset, max(gaps)[0]+offset
    item = dict(rough=rough.face, finish=finish.face, radial_mm=pair((low, high)),
                limiting_section=dict(rough_z=fmt(z), finish_z=fmt(y), left=fmt(z-y)))
    # Normal distance of parallel supporting lines. The finite faces may end
    # before the foot of a normal, so this is not a verified end clearance.
    slope = _slope(rough)
    if slope and slope == _slope(finish):
        ends = []
        for x in (low, high):
            a, b = sqrt_interval(x*x/(1+slope*slope))
            ends.append((a, b) if x >= 0 else (-b, -a))
        item['normal_lines_mm'] = pair((ends[0][0], ends[1][1]))
        if offset == 0:
            # Project along the normal. Retain only finish stations where its foot
            # remains on the finite rough cone at *every* permitted axial shift.
            u, r = rough.a
            v = rough.b[0]
            s, t = finish.a[0], finish.b[0]
            limits = []
            for shift in left:
                delta = r+slope*(s+shift-u)-finish.a[1]
                advance = shift-slope*delta/(1+slope*slope)
                limits.append((u-advance, v-advance))
            start = max(s, *(x for x, _ in limits))
            end = min(t, *(y for _, y in limits))
            item['normal_foot_finish_z_mm'] = pair((start, end)) if start < end else None
    return item, low


def _shoulders(segments, sign):
    walls = []
    for a, b in zip(segments, segments[1:]):
        r, s = a.b[1], b.a[1]
        if r != s:
            normal = sign*(1 if r > s else -1)
            walls.append((a.b[0], normal, min(r, s), max(r, s), a.face))
    return walls


def _axial(rough, finish, sign, left, offset):
    """Only compare unambiguous, like-facing shoulders with common radial land."""
    first, second = _shoulders(rough, sign), _shoulders(finish, sign)
    # A recess can have one like-facing land in common with an unrelated
    # projection. Only compare the complete ordered pattern of transitions.
    if [w[1] for w in first] != [w[1] for w in second]:
        return []
    items = []
    for (z, direction, a, b, rname), (y, _, c, d, fname) in zip(first, second):
        if min(b, d)-max(a, c) <= offset:
            continue
        gap = sorted(direction*(z-y-s) for s in left)
        items.append(dict(rough_after=rname, finish_after=fname, normal=direction,
                          rough_z=fmt(z), finish_z=fmt(y), axial_mm=pair(gap)))
    return items


def turning_shoulders(rough, finish, left, offset):
    shoulders, unmatched = [], []
    for side, sign in (('outer', 1), ('inner', -1)):
        r, f = rough[side], finish[side]
        comparisons = _axial(r, f, sign, left, offset)
        shoulders.extend(comparisons)
        for phase, group in (('rough', r), ('finish', f)):
            linked = {x[phase+'_after'] for x in comparisons}
            unmatched.extend(dict(phase=phase, after=key, station=fmt(z))
                             for z, _, _, _, key in _shoulders(group, sign) if key not in linked)
    return shoulders, unmatched


def turning(plan):
    fields(plan, ('kind', 'units', 'rough', 'finish', 'left_mm', 'max_offset_mm'))
    require(plan['kind'] == 'turning' and plan['units'] == 'mm', '请明确回转件和 mm 单位')
    raw, part = _profile(plan['rough']), _profile(plan['finish'])
    left = bounds(plan['left_mm'])
    offset = number(plan['max_offset_mm'])
    require(offset >= 0, '平行轴径向偏移须非负')
    return review_turning(raw, part, left, offset)


def review_turning(raw, part, left, offset):
    """Evaluate already parsed profiles, including exact shifts found by a search."""
    rough, length, volume = raw
    finish, target, final = part
    right = length-target-left[1], length-target-left[0]
    notes = []
    if min(*left, *right) < 0:
        notes.append('粗加工两端未覆盖成品全部轴向范围')
    if rough['inner'] and not finish['inner']:
        notes.append('已有通孔的粗件不能覆盖实心成品')
    shoulders, unmatched = turning_shoulders(rough, finish, left, offset)
    checks = []
    for side, sign in (('outer', 1), ('inner', -1)):
        r, f = rough[side], finish[side]
        for a in r:
            for b in f:
                result = _separation(a, b, sign, left, offset)
                if result is None:
                    continue
                row, low = result
                if low < 0:
                    notes.append(f"{a.face}/{b.face} 同截面余量不足，最小径向差 {fmt(low)} mm")
                checks.append(row)
    if any(Fraction(item['axial_mm'][0]) < 0 for item in shoulders):
        notes.append('同向台肩存在负轴向差，请核对真实对应关系和起算面')
    contact = [key for key, p in (('left', left), ('right', right)) if p[0] == 0]
    contact.extend(s['rough']+'/'+s['finish'] for s in checks if s['radial_mm'][0] == '0')
    contact.extend('after '+s['rough_after'] for s in shoulders if s['axial_mm'][0] == '0')
    return dict(kind='turning', status='hold' if notes else 'review_only', approved=False, released=False,
                scope='nominal_profiles', issues=notes, max_offset_mm=fmt(offset),
                length_mm=dict(rough=fmt(length), finish=fmt(target)),
                end_stock_mm=dict(left=pair(left), right=pair(right)),
                volume_mm3=dict(rough=volume, finish=final),
                sections=checks, shoulders=shoulders, unmatched_shoulders=unmatched,
                zero_minimum=contact,
                bore_deferred=bool(finish['inner'] and not rough['inner']))


def _plate_source(plan, report):
    require(isinstance(report, dict) and report.get('purpose') == 'rough'
            and report.get('status') == 'review_only' and report.get('released') is False
            and report.get('approved') is False and isinstance(report.get('flags'), list),
            '请提供 rough 本地详单')
    model = report.get('model')
    reference = plan['source']
    fields(reference, ('config', 'model_digest', 'geometry_signature'))
    require(isinstance(model, dict) and all(model.get(k) == identifier(v) for k, v in reference.items()),
            '成品内容、配置或几何不符')
    axis = plan['axis']
    require(axis in ('X', 'Y', 'Z'), '板厚须沿主轴')
    options = [s for s in model.get('prismatic_sections', []) if s['axis'] == axis]
    require(len(options) == 1, '未核实唯一的等厚断面')
    section, = options
    lo, hi = bounds(section['span'])
    thickness = number(section['thickness_mm'])
    require(hi-lo == thickness > 0 and section['span'] == model['envelope_mm'][axis],
            '两端站位与厚度不符')
    net, gross = (float(section[k]) for k in ('net_area_mm2', 'gross_area_mm2'))
    require(isfinite(gross) and gross >= net > 0 and
            isclose(net*float(thickness), model['volume_mm3'], rel_tol=1e-6, abs_tol=.001),
            '板厚、面积与三维体积不符')
    holes = section['round_openings']
    require(len({identifier(h['key']) for h in holes}) == len(holes)
            and all(h['axis'] == axis and number(h['diameter']) > 0 for h in holes),
            '圆孔识别有冲突')
    area = fsum(pi*float(h['diameter'])**2/4 for h in holes)
    if 'rectangular_openings' in section:
        from process_rectangular_openings import area as opening_area, check
        windows = section['rectangular_openings']
        require(isinstance(windows, list) and windows and all(isinstance(w, dict) for w in windows),
                '缺少矩形通孔的采集记录')
        check(model, section)
        area += float(sum(opening_area(w) for w in windows))
    require(isclose(gross, net+area, rel_tol=1e-6, abs_tol=.0001), '毛净面积与孔口不符')
    return model, section, thickness


def _openings(holes, plan, windows=()):
    if not windows and plan in ('keep_all', 'defer_all'):
        plan = {h['key']: ('keep' if plan == 'keep_all' else 'defer') for h in holes}
    keys = {h['key'] for h in (*holes, *windows)}
    require(isinstance(plan, dict) and set(plan) == keys and len(keys) == len(holes)+len(windows),
            '应逐一说明每个贯穿圆孔及矩形孔的本序做法')
    openings, added = [], []
    for h in holes:
        action = plan[h['key']]
        size = number(h['diameter'])
        delta = Fraction(0)
        if action == 'keep':
            now, method = size, 'keep'
        elif action == 'defer':
            now, method = Fraction(0), 'defer'
        else:
            fields(action, ('rough_diameter_mm', 'max_offset_mm'))
            now, method = number(action['rough_diameter_mm']), 'pilot'
            delta = number(action['max_offset_mm'])
            require(0 < now < size and delta >= 0 and now+2*delta < size,
                    '预孔未保证整圈留量，请核对孔径与中心偏移')
        added.append(pi*float(size**2-now**2)/4)
        row = dict(key=h['key'], center=h['center'], method=method, finished_diameter_mm=fmt(size),
                   rough_diameter_mm=fmt(now) if now else None)
        if method == 'pilot':
            stock = (size-now)/2
            row.update(max_offset_mm=fmt(delta), radial_mm=pair((stock-delta, stock+delta)))
        openings.append(row)
    if windows:
        from process_rectangular_openings import plan as plan_window
        for item in windows:
            row, increase = plan_window(item, plan[item['key']])
            openings.append(row)
            added.append(increase)
    return openings, fsum(added)


def plate(plan, report):
    fields(plan, ('kind', 'units', 'source', 'axis', 'rough_thickness_mm', 'outline', 'openings'),
           ('minus_mm',))
    require(plan['units'] == 'mm' and plan['kind'] == 'plate', '等厚板材，单位 mm')
    model, section, thickness = _plate_source(plan, report)
    t = number(plan['rough_thickness_mm'])
    total = t-thickness
    require(total >= 0, '本序板厚小于成品')
    minus = bounds(plan['minus_mm']) if 'minus_mm' in plan else (Fraction(0), total)
    require(0 <= minus[0] and minus[1] <= total, '一面余量超出总厚差')
    plus = total-minus[1], total-minus[0]
    openings, extra = _openings(section['round_openings'], plan['openings'],
                                 section.get('rectangular_openings', ()))
    outline = plan['outline']
    net = section['net_area_mm2']+extra
    if outline != 'keep':
        from process_plate_stock import offset_outline
        outline, added = offset_outline(model, section, outline)
        net += float(added)
    volume = net*float(t)
    require(isfinite(volume) and volume > 0, '本序板材体积无效')
    result = dict(kind='plate', scope='nominal_section', status='review_only', approved=False,
                  released=False, source=plan['source'], source_flags=report['flags'],
                  outline=outline, axis=plan['axis'], openings=openings,
                  thickness_mm=dict(finish=fmt(thickness), rough=fmt(t), total_stock=fmt(total)),
                  end_stock_mm=dict(minus=pair(minus), plus=pair(plus), fixed=minus[0] == minus[1]),
                  net_area_mm2=net, volume_mm3=volume)
    if model.get('mass_check') == 'checked' and model.get('model_mass_kg'):
        mass = number(model['model_mass_kg'])
        density = number(model['apparent_density_g_cm3'])
        require(density > 0 and mass > 0 and
                isclose(float(mass*10**6/density), model['volume_mm3'], rel_tol=.00001, abs_tol=.001),
                '原生质量、密度和体积不符')
        result['estimated_mass_kg'] = volume*float(density)/1e6
    return result


def allowance(plan, source=None):
    require(isinstance(plan, dict), '需要粗加工方案')
    if plan.get('kind') == 'plate':
        return plate(plan, source)
    require(source is None, '只有等厚板方案读取 rough 资料')
    if plan.get('kind') == 'vee_bore':
        from process_vee_bore import vee_bore
        return vee_bore(plan)
    if plan.get('kind') == 'flats':
        from process_flats import flats
        return flats(plan)
    if plan.get('kind') == 'block':
        from process_block import block
        return block(plan)
    if plan.get('kind') == 'corner':
        from process_corner import corner
        return corner(plan)
    if plan.get('kind') == 'bore_cleanup':
        from process_bore_cleanup import bore_cleanup
        return bore_cleanup(plan)
    if plan.get('kind') == 'centering':
        from process_centering import centering
        return centering(plan)
    if plan.get('kind') == 'position':
        from process_position import position
        return position(plan)
    if plan.get('kind') == 'round_slot':
        from process_round_slot import round_slot
        return round_slot(plan)
    if plan.get('kind') == 'shoulder_root':
        from process_shoulder_root import shoulder_root
        return shoulder_root(plan)
    if plan.get('kind') == 'turn_arc':
        from process_turn_arc import turn_arc
        return turn_arc(plan)
    if plan.get('kind') == 'arc_slot':
        from process_arc_slot import arc_slot
        return arc_slot(plan)
    if plan.get('kind') == 'plunge':
        from process_plunge import plunge
        return plunge(plan)
    if plan.get('kind') == 'finish_window':
        from process_finish_window import finish_window
        return finish_window(plan)
    if plan.get('kind') == 'diameter_schedule':
        from process_diameter_schedule import diameter_schedule
        return diameter_schedule(plan)
    if plan.get('kind') == 'radial':
        from process_radial_chart import radial_chart
        return radial_chart(plan)
    if plan.get('kind') == 'axial':
        from process_station_chart import axial_chart
        return axial_chart(plan)
    return turning(plan)
