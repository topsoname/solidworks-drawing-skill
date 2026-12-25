"""Build a pending, unannotated operation view set from a checked stage model."""
from contextlib import contextmanager
from math import isfinite
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from time import sleep

from drawing_copies import digest
from drawing_delivery import ensure
from process_chain import identifier, require
from process_compare import _read, geometry_signature, opening_signature
from process_depth import choose, compact
from process_projection import DIRECTIONS, correction, frames, orientation


_FRAME = (25, 105, 1175, 826)
_SCALES = (.02, .05, .1, .2, .4, .5, 1., 2., 2.5, 4., 5., 10., 20., 50., 100.)


@contextmanager
def _relocation_probe(parent):
    """Some Windows readers briefly hold the empty directory after document close."""
    temp = TemporaryDirectory(dir=parent, prefix='probe-')
    folder = Path(temp.name)
    try:
        yield folder
    finally:
        try:
            temp.cleanup()
        except PermissionError as error:
            if (getattr(error, 'winerror', None) != 32 or not error.filename
                    or Path(error.filename) != folder):
                raise
            # Only retry rmdir on the original, now empty probe directory. Never
            # replay a CAD operation, remove other files or ignore a persistent lock.
            for delay in (.05, .15, .35, .75, 1.5):
                sleep(delay)
                try:
                    folder.rmdir()
                    break
                except FileNotFoundError:
                    break
                except PermissionError as locked:
                    if getattr(locked, 'winerror', None) != 32:
                        raise
            else:
                raise


def _outline_shift(rectangles):
    """Translate all centers together, retaining scale and projected alignment."""
    delta = []
    for i in (0, 1):
        start = min(r[i] for r in rectangles)
        end = max(r[i+2] for r in rectangles)
        low, high = _FRAME[i], _FRAME[i+2]
        # Leave room for the 4-decimal readback at both sides of the sheet.
        if end-start >= high-low-.0002:
            return None
        delta.append(0 if low+.0001 < start and end < high-.0001
                     else (low+high-start-end)/2)
    for i, (a, b, c, d) in enumerate(rectangles):
        for x, y, z, w in rectangles[:i]:
            if not (c < x or z < a or d < y or w < b):
                return None
    return delta


def _fit_facets(api, doc, views, plan, center, span, setup):
    # A face box can include more of a sloping support surface than the part.
    # Never use that envelope to infer stock, a feature size or the model center.
    while True:
        api.prepare_proof(doc)
        boxes = [[round(x*1000, 4) for x in view.GetOutline] for view in views.values()]
        require(all(all(isfinite(x) for x in box) and box[2] > box[0] and box[3] > box[1]
                    for box in boxes), '待审视图实际边界无效')
        shift = _outline_shift(boxes)
        if shift is not None:
            if any(shift):
                for xy in plan['centers'].values():
                    xy[0] += shift[0]
                    xy[1] += shift[1]
                _align(api, doc, center, views, plan)
            return
        plan.update(view_plan(span, setup=setup, projection_views=list(views),
                              after_denominator=plan['denominator']))
        scale = plan['denominator']
        doc.GetCurrentSheet.SetScale(1., scale, True, True)
        for view in views.values():
            view.ScaleRatio = api.vec([1., scale])
        ensure(doc.ForceRebuild3(False) and not doc.Extension.NeedsRebuild2, '投影视图调整比例后重建失败')
        _align(api, doc, center, views, plan)


def binding(stage, report, source):
    require(re.fullmatch(r'[\w-]{1,32}', identifier(stage)), '工序编号需为短名称')
    require(source.is_file() and source.suffix.lower() == '.sldprt', '需要本序的原生模型')
    paired = stage == 'PROJECTION' and isinstance(report, dict) and 'planar_bodies' in report
    info, _, _ = _read(report, two_bodies=paired)
    require(info['model_digest'] == digest(source), '本序读回记录与指定模型内容不符')
    return dict(stage=stage, part=str(source), expected=info['model_digest'], config=info['config'])


def _straight_sleeve(measured, normal):
    """Two end planes, matching OD and through ID, at most one through keyseat."""
    if not measured:
        return False
    rows = list(measured.values())
    ends = [row['end'] for row in rows if 'end' in row]
    walls = [row for row in rows if 'diameter' in row]
    slots = [row for row in rows if 'axis_to_floor' in row]
    if (len(walls) != 2 or len(slots) > 1 or len(rows) != 4+len(slots)
            or sorted(ends) != ['+'+normal[1], '-'+normal[1]]):
        return False
    return (all(w['axis'] == normal[1] and not {'flat_bottom', 'counterbore', 'drill_point'}.intersection(w)
                for w in walls)
            and walls[0]['center'] == walls[1]['center']
            and sum('entry_evidence' in w for w in walls) == 1)


def _stepped_turning(measured, normal):
    if not measured:
        return False
    measured = {k: v for k, v in measured.items() if v.get('kind') != 'od_chamfer'}
    walls = [w for w in measured.values() if 'span' in w]
    journals = [w for w in walls if not w.get('through_bore')]
    return (len(journals) >= 1 and len(walls)-len(journals) <= 1
            and len(measured) == len(walls)+len(journals)+1
            and all(wall.get('axis') == normal[1] for wall in walls)
            and sum('normal' in row for row in measured.values()) == len(journals)+1)


def view_plan(span, view_from=None, setup=None, measured=None, depth_views=None, slab=None,
              *, projection_views=(), after_denominator=0):
    """Add first-angle projections for current entry faces hidden from the default three."""
    require(len(span) == 3 and all(isfinite(x) and x > 0 for x in span), '模型范围无效')
    axes = frames(setup)
    roles = {basis[2]: k for k, basis in axes.items()}
    require(all(v in roles for v in (view_from or {}).values()), '进刀面未对应常规视图')
    entries = {name: roles[v] for name, v in (view_from or {}).items()}
    require(not projection_views or (not entries and not measured and set('FRU') <= set(projection_views)
            and set(projection_views) <= axes.keys()), '全平面投影需要主、右、俯视向')
    required = set(entries.values()).union(projection_views)
    for hint in (depth_views or {}).values():
        if 'read_from' in hint:
            require(hint['read_from'] in roles, '孔深投影方向错误')
            required.add(roles[hint['read_from']])
    x, y, z = (span['XYZ'.index(axis[1])] for axis in axes['F'])
    horizontal = ['R', 'F']
    vertical = ['U', 'F']
    if 'B' in required:
        horizontal.insert(0, 'B')
    if 'L' in required:
        horizontal.append('L')
    if 'D' in required:
        vertical.append('D')
    if setup:
        # Preserve first-angle layout. Drop the opposing auxiliary view only
        # when no entry on this operation needs it.
        if 'L' in required and 'R' not in required:
            horizontal = ['F', 'L'] + (['B'] if 'B' in required else [])
        if 'D' in required and 'U' not in required:
            vertical = ['F', 'D']
        if len(required) == 1:
            role = next(iter(required))
            if role in ('R', 'L', 'U', 'D') and (
                    (slab and axes['F'][2][1] == slab['across'] and axes[role][2] == slab['normal'])
                    or _straight_sleeve(measured, axes[role][2])
                    or _stepped_turning(measured, axes[role][2])):
                if role in ('R', 'L'):
                    vertical = ['F']
                else:
                    horizontal = ['F']
    # A verified six-plane blank with a single tapered through bore needs
    # one end view and one axial projection. Keep the requested setup front.
    if setup and measured and len(entries) == 1:
        name, role = next(iter(entries.items()))
        wall = measured.get(name, {})
        if (wall.get('entry') == axes[role][2] and 'large_diameter' in wall
                and 'small_diameter' in wall and all('end' in v or k == name for k, v in measured.items())):
            if role == 'F':
                if max((x+z)/980, y/620) <= max(x/1060, (y+z)/540):
                    vertical = ['F']
                else:
                    horizontal = ['F']
            elif role in ('R', 'L', 'B'):
                vertical = ['F']
            else:
                horizontal = ['F']
    targets = choose(measured, entries, axes, horizontal+vertical, depth_views or {})
    if setup and compact(entries, targets, measured):
        kept = {'F', *entries.values(), *(t['view'] for t in targets.values())}
        horizontal = [k for k in horizontal if k in kept]
        vertical = [k for k in vertical if k in kept]
    if len(entries) == 1 and measured:
        name, entry = next(iter(entries.items()))
        shape = measured.get(name, {})
        if shape.get('section') == 'ring':
            require(entry == 'F' and shape['axis'] == axes['U'][2][1],
                    '环件需要本序径向孔正视和环形端面投影')
            horizontal = ['F']
            vertical = ['U', 'F']
        if shape.get('section') == 'fork':
            body, = [v for v in measured.values() if v.get('kind') == 'fork_stock']
            require(entry == 'F', '叉形件需要本序进刀面正视')
            # From either lug, look at the open slot from above, even with
            # the job rotated to put the deck below or to the left on paper.
            open_side = roles[body['height_axis']]
            if open_side == 'D':
                vertical = ['F', 'D']
            elif open_side == 'L':
                horizontal = ['F', 'L']
        if shape.get('section') == 'angle':
            from process_angle_view import profile_role
            kept = {'F', entry, profile_role(shape['width_axis'], axes)}
            horizontal = [k for k in horizontal if k in kept]
            vertical = [k for k in vertical if k in kept]
        if shape.get('form') in ('land', 'channel', 'pocket'):
            from process_panel_view import roles as panel_roles
            face, profile = panel_roles(shape, axes)
            require(face == entry, '板料加工侧与定位视图不一致')
            kept = {'F', entry, profile}
            horizontal = [k for k in horizontal if k in kept]
            vertical = [k for k in vertical if k in kept]
    sheets = [v for v in (measured or {}).values() if v.get('section') == 'sheet']
    if sheets and sheets[0]['state'] in ('flat', 'blanked'):
        from process_angle_view import profile_role
        keep = {'F', *required, profile_role(sheets[0]['width_axis'], axes)}
        horizontal = [k for k in horizontal if k in keep]
        vertical = [k for k in vertical if k in keep]
    # The clearance is in paper mm. Extra opposing entries consume another gap each.
    widths = {'R': z, 'F': x, 'B': x, 'L': z}
    heights = {'U': z, 'F': y, 'D': z}

    def occupied(order, sizes, d):
        return sum(sizes[key] for key in order)/d + 80*(len(order)-1)

    denominator = next((d for d in _SCALES if d > after_denominator
                        and occupied(horizontal, widths, d) <= 1060
                        and occupied(vertical, heights, d) <= 620), None)
    require(denominator is not None, '当前纸幅无法放下投影')

    def positions(order, sizes, center):
        cursor = center - occupied(order, sizes, denominator)/2
        result = {}
        for key in order:
            size = sizes[key]/denominator
            result[key] = cursor + size/2
            cursor += size + 80
        return result

    xs = positions(horizontal, widths, 595)
    ys = positions(vertical, heights, 466)
    centers = {k: [xs.get(k, xs['F']), ys.get(k, ys['F'])]
               for k in 'FRUBLD' if k in xs or k in ys}
    return dict(denominator=denominator, centers=centers, feature_views=entries, depth_targets=targets,
                basis={k: axes[k] for k in centers},
                model_views={k: DIRECTIONS[axes[k][2]] for k in centers})


def _orientation(key, matrix, basis=None):
    orientation(key, matrix, basis or frames()[key])


def _model_range(bodies):
    """Use native extrema, in part coordinates. Face boxes can include support geometry."""
    require(bodies, '缺少可用于排版的实体')
    points = []
    for body in bodies:
        witnesses = []
        low, high = [], []
        for i in range(3):
            for sign, dest in [(-1, low), (1, high)]:
                direction = [float(sign if i == j else 0) for j in range(3)]
                values = body.GetExtremePoint(*direction)
                require(isinstance(values, (tuple, list)) and len(values) == 4 and values[0],
                        '无法读回实体极点')
                point = values[1:]
                require(all(type(x) in (int, float) and isfinite(x) for x in point), '实体极点坐标无效')
                dest.append(point[i])
                witnesses.append(point)
        require(all(low[k] < high[k] and all(low[k]-1e-9 <= p[k] <= high[k]+1e-9
                    for p in witnesses) for k in range(3)), '实体六向极点相互矛盾')
        points.extend((low, high))
    limits = [[min(axis), max(axis)] for axis in zip(*points)]
    return [round((b-a)*1000, 8) for a, b in limits], [(a+b)/2 for a, b in limits]


def _align(api, doc, center, views, plan):
    """Use only the new drawing views. No change to model orientations."""
    changed = False
    for key, view in views.items():
        angle = correction(view.ModelToViewTransform.ArrayData, plan['basis'][key])
        if abs(angle) > 1e-7:
            view.Angle = view.Angle+angle
            changed = True
    if changed:
        ensure(doc.ForceRebuild3(False) and not doc.Extension.NeedsRebuild2, '装夹视图旋转后重建失败')
    for key, view in views.items():
        transform = view.ModelToViewTransform.ArrayData
        _orientation(key, transform, plan['basis'][key])
        x, y = plan['centers'][key]
        px, py = api.project(transform, center)[:2]
        if max(abs(x-px), abs(y-py)) > .001:
            ox, oy = view.Position[:2]
            view.Position = api.vec([ox+(x-px)/1000., oy+(y-py)/1000.])


def _readback(api, doc, model, config, names, title, plan, center, proof):
    api.check_path(doc, model)
    api.prepare_proof(doc)
    ensure(not doc.GetUserPreferenceToggle(6), '原点显示设置未保留')
    ensure(len(doc.GetSheetNames) == 1 and doc.GetCurrentSheet.GetName == title,
           '工序图页不匹配')
    views = api.reopen_views(names, api.blank(doc))
    result = {}
    for k, view in views.items():
        ensure(view.ReferencedConfiguration == config, '工序视图配置不匹配')
        ensure(view.GetDisplayMode2 == 1, '隐线显示方式不符')
        ensure(not view.GetAnnotations, '模板自动生成了未经确认的标注')
        bounds = [round(x*1000, 4) for x in view.GetOutline]
        ensure(_FRAME[0] < bounds[0] < bounds[2] < _FRAME[2]
               and _FRAME[1] < bounds[1] < bounds[3] < _FRAME[3],
               f'{k} 实际视图超出工序可用图幅 {bounds} mm')
        for other in result.values():
            a, b, c, d = other['outline']
            ensure(c < bounds[0] or d < bounds[1] or bounds[2] < a or bounds[3] < b,
                   '工序投影视图相交')
        result[k] = dict(name=view.GetName2, outline=bounds,
                         transform=[round(t, 9) for t in view.ModelToViewTransform.ArrayData])
        xf = view.ModelToViewTransform.ArrayData
        _orientation(k, xf, plan['basis'][k])
        ensure(abs(xf[12]-1/plan['denominator']) < 1e-7, '视图倍率与本序计划不符')
        xy = api.project(xf, center)[:2]
        ensure(all(abs(a-b) < .02 for a, b in zip(xy, plan['centers'][k])),
               f'{k} 装夹后的投影对齐位置不符')
    evidence = ('edge_plan', 'index_edges', 'profile_edges', 'plate_references',
                'through_edges', 'seat_edges', 'tap_pilots', 'coordinate_edges', 'taper_edges',
                'panel_views', 'angle_views',
                'ring_views', 'fork_views', 'sheet_views', 'blank_views', 'cross_views',
                'facet_views', 'contour_views', 'flat_views')
    if any(k in proof for k in evidence) or plan['depth_targets']:
        from process_edges import readback
        from process_turning_view import profile_view
        side = proof.get('plate_profile') or profile_view(proof, plan['basis'])
        records = readback(api, views, proof, plan['feature_views'], plan['depth_targets'], side)
        for key, checks in records.items():
            result[key].update(checks)
    return result


def build(api, req):
    from turret_delivery import ROOT
    from turret_native import layout, fast_mode
    from turret_scan import scan_model
    from turret_production import feature_work
    source = Path(req['part']).resolve(strict=True)
    stage = req['stage']
    proof = req['operation']
    require(proof.get('profile') != 'end_flat' or proof.get('flat_views'), '缺少铣扁面和轴端边的投影依据')
    require(proof.get('profile') != 'blank' or proof.get('blank_views'), '缺少落料外周和原边的投影依据')
    require(proof.get('profile') != 'sheet' or proof.get('sheet_views'), '缺少冲孔板面与折弯截面的投影依据')
    require(proof.get('profile') != 'fork' or proof.get('fork_views'), '缺少叉形件孔口、板厚及台面投影依据')
    require(proof.get('profile') != 'contour' or proof.get('contour_views'), '缺少两端轮廓及投影依据')
    require(proof.get('profile') != 'facet' or proof.get('facet_views'), '缺少平面交线与来源依据')
    require(proof.get('profile') != 'cross' or proof.get('cross_views'), '缺少交叉孔投影依据')
    require(proof.get('profile') != 'ring' or proof.get('ring_views'), '缺少径向孔的相贯边证据')
    require(proof.get('profile') != 'angle' or proof.get('angle_views'), '缺少角形料的加工和截面依据')
    require(proof.get('profile') != 'panel' or proof.get('panel_views'), '缺少铣削轮廓投影依据')
    ensure(proof['stage'] == stage and proof['status'] == 'review_only'
           and proof['geometry']['after']['model_digest'] == req['expected']
           and proof['geometry']['after']['config'] == req['config'], '工序核对记录与本序模型不符')
    ensure(re.fullmatch(r'[\w-]{1,32}', stage) and source.suffix.lower() == '.sldprt'
           and digest(source) == req['expected'], '工序模型发生变化或工序名无效')
    folder = ROOT/'work'/req['key']
    folder.mkdir(parents=True, exist_ok=False)
    ensure(folder.resolve() == folder, '工作目录不能重定向')
    part = folder/source.name
    drawing = folder/('PENDING-'+stage+'.SLDDRW')
    title = '待审-'+stage
    shutil.copyfile(source, part)
    ensure(digest(part) == req['expected'], '副本不一致')
    created = []
    with fast_mode(api.sw), api.job_directory(folder):
        try:
            model = api.work_open(part)
            scan = scan_model(model, api.call, api.vector)
            ensure(scan.config == req['config'], '配置变化，请重新提取本序模型')
            ensure(geometry_signature(scan.faces) == proof['geometry']['after']['geometry_signature'],
                   '所选模型的实际几何与工序证据不符，请重新提取')
            physical, _, issues = feature_work(scan)
            ensure(not issues and opening_signature(scan.wizards, physical['holes'])
                   == proof['geometry']['after']['opening_signature'], '原生孔口与本序读回不一致')
            setup = proof['fixture'].get('setup_view')
            solids = model.GetBodies2(0, False) or ()
            paired = proof.get('profile') == 'facet' and 'body_edges' in proof['facet_views']
            ensure(len(solids) == (2 if paired else 1), '实际实体数量与待验项目不符')
            span, center = _model_range(solids)
            projection = proof.get('facet_views', proof.get('contour_views', {}))
            plan = view_plan(span, proof['view_from'], setup, proof['outgoing'],
                             proof.get('depth_views'), proof.get('slab'),
                             projection_views=projection.get('views', ()))
            keys = plan['model_views']
            native = dict(denominator=plan['denominator'], model_center=center,
                          centers={key: plan['centers'][k] for k, key in keys.items()})
            doc, made = layout(vars(api), model, scan, created, drawing_plan=native, sheet_name=title)
            views = {k: made[key] for k, key in keys.items()}
            _align(api, doc, center, views, plan)
            # Only the new drawing's settings. swDisplayOrigins=6, swHIDDEN_GREYED=1.
            doc.SetUserPreferenceToggle(6, False)
            for view in views.values():
                view.SetDisplayMode4(False, 1, False, False, False)
            if projection:
                _fit_facets(api, doc, views, plan, center, span, setup)
            elif 'cross_views' in proof:
                from process_cross_view import apply
                api.prepare_proof(doc)
                apply(api, doc, views, scan, proof['cross_views'], plan['feature_views'])
            elif 'ring_views' in proof:
                from process_ring_view import apply
                api.prepare_proof(doc)
                apply(api, doc, views, scan, proof['ring_views'])
            elif 'edge_plan' in proof:
                from process_edges import apply
                api.prepare_proof(doc)
                from process_turning_view import profile_view
                apply(api, doc, views, scan, proof, plan['feature_views'],
                      proof.get('plate_profile') or profile_view(proof, plan['basis']))
            names = {k: v.GetName2 for k, v in views.items()}
            first = _readback(api, doc, part, scan.config, names, title, plan, center, proof)
            err, warn = api.v(), api.v()
            ensure(not doc.GetPathName and not drawing.exists(), '只能新建待审工作副本')
            ok = doc.Extension.SaveAs(str(drawing), 0, 1, api.nul, err, warn)
            ensure(ok and not err.value and not warn.value and drawing.is_file(),
                   '原生保存失败或有警告 '+str((err.value, warn.value)))
        finally:
            api.close_job(folder, created)
        try:
            saved = api.open_for_proof(drawing)
            current = _readback(api, saved, part, scan.config, names, title, plan, center, proof)
            ensure(first == current, '复开后视图或变换不一致')
        finally:
            api.close_job(folder, [])
        # A pending working drawing is never registered as a completed release.
        # Test relocation with closed documents and only the local drawing/part pair.
        with _relocation_probe(folder.parent) as other:
            with api.job_directory(other):
                for file in (part, drawing):
                    shutil.copyfile(file, other/file.name)
                try:
                    doc = api.open_for_proof(other/drawing.name)
                    moved = _readback(api, doc, other/part.name, scan.config, names, title, plan, center, proof)
                    ensure(moved == current, '异目录复开后视图或变换不一致')
                    if req.get('preview') is True:
                        image = Path(req['result']).with_suffix('.bmp')
                        ensure(not image.exists() and doc.SaveBMP(str(image), 0, 0) and image.is_file(),
                               '本机原生显示留图失败')
                finally:
                    api.close_job(other, [])
    ensure(digest(part) == digest(source) == req['expected'], '工序模型内容改变')
    return dict(stage=stage, model_digest=req['expected'], config=scan.config, operation=proof,
                drawing=str(drawing), model=str(part), views=first,
                span_mm=span, center_mm=[round(x*1000, 8) for x in center],
                feature_views=plan['feature_views'], model_views=keys, basis=plan['basis'],
                depth_targets=plan['depth_targets'],
                status='unannotated', reopened=True, relocated=True, released=False)
