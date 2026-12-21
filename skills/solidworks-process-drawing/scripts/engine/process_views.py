"""Build a pending, unannotated operation view set from a checked stage model."""
from math import isfinite
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from drawing_copies import digest
from drawing_delivery import ensure
from process_chain import identifier, require
from process_compare import _read, geometry_signature, opening_signature


def binding(stage, report, source):
    require(re.fullmatch(r'[\w-]{1,32}', identifier(stage)), '工序编号需为短名称')
    require(source.is_file() and source.suffix.lower() == '.sldprt', '需要本序的原生模型')
    info, _, _ = _read(report)
    require(info['model_digest'] == digest(source), '本序读回记录与指定模型内容不符')
    return dict(stage=stage, part=str(source), expected=info['model_digest'], config=info['config'])


DIRECTIONS = {'+Z': 'F', '-Z': 'B', '+X': 'R', '-X': 'L', '+Y': 'U', '-Y': 'D'}


def view_plan(span, view_from=None):
    """Add first-angle projections for current entry faces hidden from the default three."""
    require(len(span) == 3 and all(isfinite(x) and x > 0 for x in span), '模型范围无效')
    required = set((view_from or {}).values())
    require(required.issubset(DIRECTIONS), '进刀面未对应常规视图')
    x, y, z = span
    horizontal = ['R', 'F']
    vertical = ['U', 'F']
    if '-Z' in required:
        horizontal.insert(0, 'B')
    if '-X' in required:
        horizontal.append('L')
    if '-Y' in required:
        vertical.append('D')
    # The clearance is in paper mm. Extra opposing entries consume another gap each.
    widths = {'R': z, 'F': x, 'B': x, 'L': z}
    heights = {'U': z, 'F': y, 'D': z}

    def occupied(order, sizes, d):
        return sum(sizes[key] for key in order)/d + 80*(len(order)-1)

    denominator = next((d for d in (.2, .4, .5, 1., 2., 2.5, 4., 5., 10., 20., 50., 100.)
                        if occupied(horizontal, widths, d) <= 1060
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
    return dict(denominator=denominator, centers=centers)


def _orientation(key, matrix):
    require(len(matrix) == 16 and all(isfinite(n) for n in matrix) and matrix[12] > 0,
            '工序视图变换无效')
    # Column 3 of the SOLIDWORKS ModelToViewTransform is the viewing normal in model axes.
    normal = (matrix[2], matrix[5], matrix[8])
    sign_axis = next(axis for axis, name in DIRECTIONS.items() if name == key)
    expected = [0., 0., 0.]
    expected['XYZ'.index(sign_axis[1])] = 1. if sign_axis[0] == '+' else -1.
    require(all(abs(a-b) < 1e-7 for a, b in zip(normal, expected)), f'{key} 视向与所需端面不符')


def _readback(api, doc, model, config, names, title):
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
        ensure(25 < bounds[0] < bounds[2] < 1175 and 105 < bounds[1] < bounds[3] < 826,
               '实际视图超出工序可用图幅')
        for other in result.values():
            a, b, c, d = other['outline']
            ensure(c < bounds[0] or d < bounds[1] or bounds[2] < a or bounds[3] < b,
                   '工序投影视图相交')
        result[k] = dict(name=view.GetName2, outline=bounds,
                         transform=[round(t, 9) for t in view.ModelToViewTransform.ArrayData])
        _orientation(k, result[k]['transform'])
    return result


def build(api, req):
    from turret_delivery import ROOT
    from turret_native import layout, fast_mode
    from turret_scan import scan_model
    from turret_production import feature_work
    source = Path(req['part']).resolve(strict=True)
    stage = req['stage']
    proof = req['operation']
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
            doc, views = layout(vars(api), model, scan, created,
                                drawing_plan=view_plan(scan.span, proof['view_from']), sheet_name=title)
            # Only the new drawing's settings. swDisplayOrigins=6, swHIDDEN_GREYED=1.
            doc.SetUserPreferenceToggle(6, False)
            for view in views.values():
                view.SetDisplayMode4(False, 1, False, False, False)
            names = {k: v.GetName2 for k, v in views.items()}
            first = _readback(api, doc, part, scan.config, names, title)
            err, warn = api.v(), api.v()
            ensure(not doc.GetPathName and not drawing.exists(), '只能新建待审工作副本')
            ok = doc.Extension.SaveAs(str(drawing), 0, 1, api.nul, err, warn)
            ensure(ok and not err.value and not warn.value and drawing.is_file(),
                   '原生保存失败或有警告 '+str((err.value, warn.value)))
        finally:
            api.close_job(folder, created)
        try:
            saved = api.open_for_proof(drawing)
            current = _readback(api, saved, part, scan.config, names, title)
            ensure(first == current, '复开后视图或变换不一致')
        finally:
            api.close_job(folder, [])
        # A pending working drawing is never registered as a completed release.
        # Test relocation with closed documents and only the local drawing/part pair.
        with TemporaryDirectory(dir=folder.parent, prefix='probe-') as work:
            other = Path(work).resolve()
            with api.job_directory(other):
                for file in (part, drawing):
                    shutil.copyfile(file, other/file.name)
                try:
                    doc = api.open_for_proof(other/drawing.name)
                    moved = _readback(api, doc, other/part.name, scan.config, names, title)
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
                feature_views={k: DIRECTIONS[v] for k, v in proof['view_from'].items()},
                status='unannotated', reopened=True, relocated=True, released=False)
