"""Read current, user-supplied finished geometry as evidence for a roughing plan."""
import re
from collections import Counter
from math import isclose, isfinite
from pathlib import Path

from drawing_copies import digest
from process_blank_load import totals
from process_blank_profile import planar, profiles
from process_chain import require
from process_compare import AXES, EPS, _axis, _cylinder, geometry_signature


def _profiles(faces, contours, envelope, volume):
    """Opposing closed loops, both cap areas and native volume must all agree."""
    from process_rectangular_openings import area as opening_area, collect
    sections = []
    report = dict(faces=faces, strip_contours=contours)
    walls = {geometry_signature([f]): f for f in faces if f['code'][0] == 4001}
    for axis in AXES:
        if '+'+axis not in contours or '-'+axis not in contours:
            continue
        front, back, holes, _, areas = profiles(report, '+'+axis, envelope, {}, windows=True)
        radial = tuple(i for i, k in enumerate(AXES) if k != axis)
        lo, hi = envelope[axis]
        windows = collect(front, walls, axis)
        require(windows == collect(back, walls, axis), '矩形通孔两端的尺寸、中心或侧壁不一致')
        cutouts = sum(opening_area(item) for item in windows)
        for table in (front, back):
            targets = [dict(e, role=k, source='blank' if e['outer'] else 'prior')
                       for k, e in table.items() if 'inner_walls' not in e]
            points = {k: planar(e, radial) for k, e in table.items() if 'inner_walls' not in e}
            shape = totals(targets, points)
            area = shape['net_area']-float(cutouts)
            require(all(isclose(area, a, abs_tol=.0001, rel_tol=1e-6) for a in areas)
                    and isclose(volume, area*(hi-lo), rel_tol=1e-6, abs_tol=.001),
                    '两切面净面积、厚度与原生体积不符')
        outer = sorted(k for k, e in front.items() if e['outer'])
        section = dict(axis=axis, span=[lo, hi], thickness_mm=round(hi-lo, 6),
                       net_area_mm2=round(area, 6), gross_area_mm2=round(shape['gross_area'], 6),
                       round_openings=holes, outer_segments=len(outer))
        if windows:
            section['rectangular_openings'] = windows
        if all('segment' in front[k] for k in outer):
            # Preserve actual face identity and sense. Edge directions can change on reload.
            section['straight_outline'] = dict(axes=[AXES[i] for i in radial], walls=[
                dict(key=k, ends_mm=sorted(planar(front[k], radial)),
                     normal=[walls[k]['props'][i] for i in radial]) for k in outer])
        sections.append(section)
    return sections


def _cylinders(faces):
    """A cylindrical wall may be a journal, groove, opening or interrupted arc."""
    groups, off_axis = {}, []
    for f in faces:
        kind, area, box = f['code']
        if kind != 4002:
            continue
        wall = _cylinder(f, box, area)
        if wall is None:
            off_axis.append(f['j'])
            continue
        axis, xy = wall.pop('axis'), wall.pop('center')
        group = groups.setdefault((axis, *xy), dict(axis=axis, center=xy, walls=[]))
        group['walls'].append(dict(wall, face=f['j']))
    for group in groups.values():
        group['walls'].sort(key=lambda w: (w['span'], w['diameter'], w['side'], w['face']))
    return [groups[k] for k in sorted(groups)], sorted(off_axis)


def geometry(scan, contours, volume, mass=None, material=None):
    require(scan.faces and isfinite(volume) and volume > 0, '缺少实际实体面或体积')
    bounds = [row['code'][2] for row in scan.faces]
    envelope = {a: [min(box[i] for box in bounds), max(box[i+3] for box in bounds)]
                for i, a in enumerate(AXES)}
    groups, other = _cylinders(scan.faces)
    sections = _profiles(scan.faces, contours, envelope, volume)
    planes = []
    for f in scan.faces:
        code, area, box = f['code']
        if code == 4001:
            i = _axis(f['props'])
            if i is not None and box[i+3]-box[i] <= EPS:
                planes.append(dict(face=f['j'], axis=AXES[i], station=box[i],
                                   sign=1 if f['props'][i] > 0 else -1, area_mm2=area))
    result = dict(config=scan.config, geometry_signature=geometry_signature(scan.faces),
                  envelope_mm=envelope, volume_mm3=round(volume, 7), material=material or None,
                  face_count=len(scan.faces), planes=planes, cylindrical_axes=groups,
                  other_cylinder_faces=other, prismatic_sections=sections,
                  surface_types=dict(Counter(str(f['code'][0]) for f in scan.faces)))
    for section in sections:
        if 'straight_outline' in section:
            from process_plate_stock import signature
            section['outline_signature'] = signature(result, section)
        if section.get('rectangular_openings'):
            from process_rectangular_openings import check
            check(result, section)
    if mass and isfinite(mass) and mass > 0:
        result.update(model_mass_kg=round(mass, 9), apparent_density_g_cm3=round(mass*1e6/volume, 7))
    return result


def _mark(ann, sheet, view, call):
    item = dict(sheet=sheet, view=view, name=ann.GetName, kind=ann.GetType,
                dangling=bool(ann.IsDangling))
    if item['kind'] == 6:
        # A note may provide an instruction, but never a substitute measured size.
        item['note'] = call(ann.GetSpecificAnnotation.GetText) or ''
        return item
    data = call(ann.GetDisplayData)
    item['display'] = [data.GetTextAtIndex(i) or '' for i in range(data.GetTextCount)] if data else []
    if item['kind'] != 4:
        return item
    di = ann.GetSpecificAnnotation
    dim = di.GetDimension2(0)
    item.update(override=bool(di.GetOverride), parenthesized=bool(di.ShowParenthesis),
                hole_callout=bool(di.IsHoleCallout), dim_type=di.Type2)
    if dim is None:
        item['unmeasured'] = True
        return item
    raw = dim.SystemValue
    require(isfinite(raw), '原生尺寸值无效')
    item['primary_si'] = raw
    # Keep angular, chamfer and multilayer hole data in their own form.
    if not item['hole_callout'] and di.Type2 in (2, 5, 6, 11, 12):
        item['model_mm'] = round(1000*raw, 8)
    if di.Type2 == 10:
        second = di.GetDimension2(1)
        if second is None:
            item['unmeasured'] = True
        else:
            item['secondary_si'] = second.SystemValue
    tol = dim.Tolerance
    if tol is not None:
        item['tolerance_type'] = tol.Type
        if tol.Type >= 2:
            item.update(lower_si=tol.GetMinValue, upper_si=tol.GetMaxValue)
    return item


def _drawing(doc, part, config, call):
    from drawing_review import _active, _activate, _configuration, _fresh, _sheet_views
    current = _active(doc)
    pages = list(call(doc.GetSheetNames) or ())
    require(current in pages and len(set(pages)) == len(pages), '成品图图纸页不明')
    records, views = [], []
    try:
        for sheet in pages:
            _activate(doc, sheet)
            _fresh(doc)
            mapped = _sheet_views(doc, sheet)
            require(mapped, f'{sheet} 没有可识别的成品视图')
            for name, view in mapped.items():
                model = call(view.ReferencedDocument)
                require(model and Path(call(model.GetPathName)).resolve(strict=True) == part,
                        f'{sheet}/{name} 引用的不是本件三维')
                require(_configuration(model) == call(view.ReferencedConfiguration) == config,
                        f'{sheet}/{name} 的配置与本件不符')
                views.append(dict(sheet=sheet, name=name, view_type=view.Type, scale=view.ScaleDecimal))
                for ann in call(view.GetAnnotations) or ():
                    if ann.GetType in (2, 4, 5, 6, 7):
                        records.append(_mark(ann, sheet, name, call))
            # Technical requirements may be attached to the sheet itself.
            frame = call(doc.GetFirstView)
            for ann in call(frame.GetAnnotations) or ():
                if ann.GetType == 6:
                    records.append(_mark(ann, sheet, None, call))
            _fresh(doc)
        require(pages == list(call(doc.GetSheetNames)), '读取成品图时页序改变')
    finally:
        _activate(doc, current)
    return dict(views=views, marks=records)


def summarize(source, finished):
    flags = []
    if not source.get('material'):
        flags.append(dict(reason='material_unknown'))
    if 'model_mass_kg' not in source:
        flags.append(dict(reason='mass_unknown'))
    if finished is None:
        flags.append(dict(reason='model_only'))
    else:
        for i, m in enumerate(finished['marks']):
            for reason in ('dangling', 'override', 'unmeasured'):
                if m.get(reason):
                    flags.append(dict(reason=reason, mark_index=i))
            if m['kind'] == 4 and not any(m['display']):
                flags.append(dict(reason='empty_display', mark_index=i))
    return dict(status='review_only', released=False, approved=False,
                model=source, finished=finished, flags=flags)


def _checked_mass(api, extension, volume):
    """Never take the mass returned by a unit-density body volume query."""
    try:
        props = extension.CreateMassProperty
        # On some 2021 models asking for volume first initializes unit density.
        mass = props.Mass
        primary = props.Volume
        density = props.Density
        if not props.UseSystemUnits:
            return None, 'units'
        status = api.v()
        values = extension.GetMassProperties2(2, status, False)
        if status.value != 0 or values is None or len(values) < 6:
            return None, 'calculation'
        if not all(isfinite(x) and x > 0 for x in (primary, density, mass, values[3], values[5])):
            return None, 'invalid'
        if isclose(density, 1.):
            return None, 'unit_density'
        # Independent tessellation/integration settings can differ very slightly.
        if not all(isclose(x, y, rel_tol=1e-5) for x, y in
                   ((volume, primary), (volume, values[3]), (mass, values[5]),
                    (mass/primary, density), (values[5]/values[3], density))):
            return None, 'inconsistent'
        return mass, 'checked'
    except Exception:
        # A failed optional mass query must not hide readable model geometry.
        return None, 'unavailable'


# Search only inside one annotation. A matched hole could still be solid,
# pre-drilled or complete here. These terms never select a machining stage.
_ROUTE_WORDS = re.compile(
    r'配作(?!业)|配做|配钻(?!模板|床|头)|配铰(?!链|刀)|配镗|配磨|配攻|配制销孔|'
    r'合[镗钻铰]|(?<!不)同[镗钻铰]|一起加工|同时加工|配合加工|组合加工|'
    r'焊后加工|固定后加工|后序加工|后续加工|预镗|'
    r'暂不加工|暂不钻|留实料|不钻通|不钻孔|预钻|[只仅]钻|留底孔|预留孔|留铰|留镗|待铰|待钻'
)
_STAGE_WORDS = re.compile(
    r'装配[时后前]|装好后|合装后|合箱后|合模后|组装[时后]|装焊后|安装[时后]|'
    r'定位销后|打销后|叠合后|拆开后'
)
_CUTTING = re.compile(r'[钻铰锪镗铣刨磨]|攻[丝牙螺]|加工|切削|切割|修配|留量|余量|销孔|留实')


def _route_terms(compact):
    matches = list(_ROUTE_WORDS.finditer(compact))
    if matches or _CUTTING.search(compact):
        matches.extend(_STAGE_WORDS.finditer(compact))
    return list(dict.fromkeys(m.group() for m in sorted(matches, key=lambda m: m.start())))


def overview(report):
    """Keep title block notes and detailed face records in the local report."""
    model = report['model']
    keys = ('config', 'material', 'envelope_mm', 'volume_mm3', 'model_mass_kg', 'mass_check',
            'apparent_density_g_cm3', 'face_count')
    short = {k: model[k] for k in keys if k in model}
    short['cylinder_axis_count'] = len(model['cylindrical_axes'])
    short['sections'] = [{k: item[k] for k in ('axis', 'thickness_mm', 'net_area_mm2')}
                         for item in model['prismatic_sections']]
    result = {k: report[k] for k in ('status', 'released', 'approved', 'flags')}
    result.update(model=short, requirements=[], overrides=[])
    drawing = report['finished']
    if drawing is None:
        return result
    words = ('技术要求', '技术条件', '留磨', '等高', '余量', '留量',
             '时效', '热处理', '调质', '淬火', '退火', '精磨', '粗车', '粗铣', '下料')
    for i, mark in enumerate(drawing['marks']):
        ref = dict(mark_index=i, sheet=mark['sheet'], view=mark['view'], name=mark['name'])
        if mark.get('override'):
            result['overrides'].append(dict(ref, display=mark['display'], model_mm=mark.get('model_mm')))
        raw = mark.get('note') or ' '.join(mark.get('display', ()))
        compact = ''.join(raw.split())
        terms = _route_terms(compact)
        if terms or any(word in compact for word in words):
            item = dict(ref, text=raw)
            if terms:
                item['route_terms'] = terms
            result['requirements'].append(item)
    return result


def capture(api, model, part, finished=None):
    from turret_scan import scan_model, _optional
    from process_blank_scan import contours
    require(model.IsOpenedReadOnly and Path(model.GetPathName).resolve(strict=True) == part,
            '请以只读方式打开指定模型')
    bodies = model.GetBodies2(0, False) or ()
    require(len(bodies) == 1, '粗加工输入暂限单实体零件')
    scan = scan_model(model, api.call, api.vector)
    volume = bodies[0].GetMassProperties(1.)[3]
    material = _optional(model, 'MaterialIdName', api.call)
    mass, check = _checked_mass(api, model.Extension, volume)
    loops = contours(model, scan, api, windows=True).get('strip_contours', {})
    result = geometry(scan, loops, volume*1e9, mass, material)
    result.update(model_digest=digest(part), mass_check=check)
    drawing = None
    if finished is not None:
        require(finished.IsOpenedReadOnly, '请以只读方式打开指定成品图')
        drawing = _drawing(finished, part, scan.config, api.call)
    return summarize(result, drawing)
