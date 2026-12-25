"""Compare actual outlines across stock thickness changes, before reading a slot drawing."""
from math import dist, isclose, isfinite
import re

from process_blank_load import totals
from process_blank_profile import planar, profiles
from process_blank_scan import split
from process_chain import identifier, require
from process_compare import AXES, EPS, _vector, geometry_signature
from process_surface_gap import _check_transform, mapped


def _number(x):
    return type(x) in (int, float) and isfinite(x) and x > 0


def sheet(report, normal):
    """Two end loops, one body and the volume of the actual trimmed contour."""
    require(normal in [s+a for s in '+-' for a in AXES], '板面方向无效')
    require(type(report['solid_count']) is int and report['solid_count'] == 1 and
            re.fullmatch('[a-f0-9]{64}', report['model_digest']), '需要单实体及有效模型摘要')
    identifier(report['config'])
    faces = report['faces']
    require(faces and len({f['j'] for f in faces}) == len(faces), '板件面记录为空或重复')
    axis = AXES.index(normal[1])
    axes = [i for i in range(3) if i != axis]
    signed = int(normal[0] == '+')
    caps = [report['strip_contours'][s+normal[1]] for s in '-+']
    endpoints = [[_vector(point, 3) for e in cap for point in e['ends']] for cap in caps]
    levels = [pts[0][axis] for pts in endpoints]
    thickness = levels[1]-levels[0]
    require(thickness > EPS, '板厚无效')
    front, back, holes, _, areas = profiles(report, normal, {normal[1]: levels}, {})
    rows = [dict(row, role=key, source='blank' if row['outer'] else 'pierce')
            for key, row in front.items()]
    values = totals(rows, {key: planar(row, axes) for key, row in front.items()})
    area = values['net_area']
    require(all(isclose(area, a, rel_tol=1.e-5, abs_tol=.001) for a in areas),
            '截面积与实际板面不一致')
    require(_number(report['volume_mm3']) and
            isclose(area*thickness, report['volume_mm3'], rel_tol=1.e-7, abs_tol=.0001),
            '实体体积与贯通轮廓、板厚不符')
    caps, _ = split(faces, axis)
    walls = {geometry_signature([f]): f for f in faces}
    return dict(caps=caps, axis=axis, axes=axes, normal=normal, levels=levels, thickness=thickness,
                front=front, back=back, holes=holes, walls={k: walls[k] for k in front},
                level=levels[signed], area=area, perimeter=values['outer_length'])


def _at(pair, other):
    return all(dist(a, b) <= EPS for a, b in zip(pair, other, strict=True))


def _same(a, b):
    if len(a) != len(b):
        return False
    if len(a) == 2:
        return _at(a, b) or _at(a, b[::-1])
    return _at(a, b) or _at(a, [b[0], b[2], b[1], b[3]])


def _shape(row, axes, transform=None):
    def pt(p):
        out = p if transform is None else mapped(p, transform)
        return [out[j] for j in axes]
    if 'segment' in row:
        return 'line', [pt(p) for p in row['segment']]
    if not row['endpoints']:
        return 'circle', [pt(row['center']), [row['diameter']]]
    return 'arc', [pt(p) for p in (row['center'], *row['endpoints'], row['arc_mid'])]


def _piercing(material, other, tr, actions):
    """Compare registered solid centres and sizes to the very same stock plan."""
    from process_allowance import _openings
    from process_chain import number
    decisions, extra = _openings(other['holes'], actions)
    axes = other['axes']
    live = {}
    for h in material['holes']:
        kind, (point, diameter) = _shape(material['front'][h['key']], axes, tr)
        require(kind == 'circle', '本序需要真实整圆贯穿孔')
        live[h['key']] = (point, diameter[0])
    for item in decisions:
        point = [item['center'][AXES[i]] for i in axes]
        hits = [key for key, (xy, _) in live.items() if dist(point, xy) <= EPS]
        if item['method'] == 'defer':
            require(not hits, '后序圆孔在本序被提前切除，成品中心 '+str(point))
            continue
        require(len(hits) == 1, '本序孔心缺失、重复或定位改变，成品中心 '+str(point))
        key, = hits
        _, d = live.pop(key)
        size = float(number(item['rough_diameter_mm']))
        require(abs(d-size) <= EPS, '本序贯穿直径不符，中心 '+str(point)+'，应为 '+str(size)+'，实测 '+str(d))
        item.update(stage_key=key, measured_mm=round(d, 6))
    require(not live, '本序模型多出未登记的孔口')
    return decisions, extra


def compare_outline(stock, source, registration, normal):
    """Map stock to the finished model. Distinguish model and drawing thickness."""
    tr = registration['transform']
    _check_transform(tr)
    for part, role in ((stock, 'stage'), (source, 'finished')):
        require(registration[role+'_digest'] == part['model_digest'] and
                registration[role+'_config'] == part['config'], '板件或成品配置、摘要已经变化')
    material = sheet(stock, normal)
    i = material['axis']
    nz = mapped([int(a == i) for a in range(3)], tr, direction=True)
    j = max(range(3), key=lambda k: abs(nz[k]))
    require(abs(abs(nz[j])-1) < 1.e-11 and
            all(abs(nz[k]) < 1.e-9 for k in range(3) if k != j), '两模型板面不平行')
    s = nz[j] * (1 if normal[0] == '+' else -1)
    other = sheet(source, ('+' if s > 0 else '-')+AXES[j])
    decisions = None
    if 'openings' in registration:
        decisions, extra = _piercing(material, other, tr, registration['openings'])
    remaining = {k: _shape(v, other['axes']) for k, v in other['front'].items()
                 if v['outer'] or decisions is None}
    for row in material['front'].values():
        if decisions is not None and not row['outer']:
            continue
        kind, shape = _shape(row, other['axes'], tr)
        matches = [k for k, (tag, points) in remaining.items()
                   if tag == kind and (_at(shape, points) if tag == 'circle' else _same(shape, points))
                   and other['front'][k]['outer'] == row['outer']]
        require(len(matches) == 1, '板面轮廓与成品模型不一致，需核实该边的工序留量')
        del remaining[matches[0]]
    require(not remaining, '下料轮廓缺少成品中的实际边')
    lo, hi = sorted(nz[j]*q+tr[9+j]*1000 for q in material['levels'])
    gaps = [other['levels'][0]-lo, hi-other['levels'][1]]
    require(min(gaps) >= -EPS, '板坯未覆盖成品实体的两面')
    h = material['thickness']
    model = other['thickness']
    needed = registration['finished_mm']
    approved = registration['thickness_mm']
    require(_number(approved) and abs(h-approved) <= EPS, '实测板厚与指定来料厚度不符')
    require(_number(needed) and h+EPS >= needed, '板料厚度不足以覆盖成品图要求')
    summary = dict(stock_mm=round(h, 6), model_mm=round(model, 6), drawing_mm=needed,
                   difference_mm=round(needed-model, 6), excess_total_mm=round(h-needed, 6),
                   to_model_mm=[round(v, 6) for v in gaps],
                   matched_edges=len(material['front']), through_holes=len(material['holes']),
                   perimeter_mm=round(material['perimeter'], 5), area_mm2=round(material['area'], 5))
    if decisions is not None:
        require(isclose(material['area'], other['area']+extra, abs_tol=.001, rel_tol=.00001),
                '本序截面积与留实和预孔材料面积不符')
        summary.update(openings=decisions, retained_area_mm2=round(extra, 6))
    return material, summary
