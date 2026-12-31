"""Read submitted native files in the portal's own SOLIDWORKS 2021 desktop."""
from pathlib import Path
import json
import struct
import traceback
from array import array
from drawing_copies import digest
from drawing_delivery import ensure
from worker_tasks import read_only, _close_read_docs
from process_source import capture


def props(model, call):
    names = ('图号','名称','版本','材质','规格','型号','图类','比例','产品图号','Description','工艺人员','工艺日期')
    values = {}
    for config in (['',model.ConfigurationManager.ActiveConfiguration.Name] if model.GetType==1 else ['']):
        manager = model.Extension.CustomPropertyManager(config)
        for name in names:
            value = manager.Get(name)
            if value:
                values[name] = str(value)
    return values


def geometry(api, model, out, *, fixture=False, scan=None):
    from turret_scan import _face_data
    bodies = list(model.GetBodies2(0,False) or ())
    ensure(bodies and (fixture or len(bodies)==1),'请选择单实体零件')
    bounds = []
    for sign in (-1,1):
        for i in range(3):
            pts=[b.GetExtremePoint(*[float(sign*(i==j)) for j in range(3)]) for b in bodies]
            ensure(all(pt[0] for pt in pts),'无法识别实体外形')
            bounds.append(round(sign*max(sign*pt[i+1] for pt in pts)*1000,6))
    if scan is None:
        faces, objects = _face_data(model,api.call,api.vector)
    else:
        faces, objects = scan.faces, (scan.face_at(f['j']) for f in scan.faces)
    triangles = 0
    with (out/'mesh.bin').open('xb') as stream:
        stream.write(b'RPM1')
        for row,face in zip(faces,objects):
            try:
                mesh = face.GetTessTriangles(True)
            except Exception:
                mesh = None
            if mesh and len(mesh)%9==0:
                nums = array('f',(v*1000 for v in mesh))
                triangles += len(nums)//9
                ensure(triangles<=2000000,'显示网格超过本机限制')
                stream.write(struct.pack('<II',row['j'],len(nums)))
                stream.write(nums.tobytes())
    return dict(bounds=bounds,faces=faces,triangles=triangles)


def snap(doc, path, api):
    doc.ClearSelection2(True)
    doc.ActivateView('')
    api.call(doc.ViewZoomtofit2)
    api.call(doc.GraphicsRedraw2)
    doc.ActiveView.ZoomByFactor(.67)
    api.call(doc.GraphicsRedraw2)
    ensure(not path.exists() and doc.SaveBMP(str(path),3820,2808),'无法生成原生图纸预览')


def _plate_rims(doc, sheet, marks, call):
    """Supplement uniquely identified diameters with one attached model circle."""
    from drawing_review import _sheet_views
    from turret_proof import _curve, _curve_params
    pending = {}
    for mark in marks:
        if (mark.get('sheet') == sheet and mark.get('kind') == 4 and mark.get('dim_type') == 6
                and mark.get('view') and mark.get('name')):
            key = mark['view'], mark['name']
            pending[key] = mark if key not in pending else None
    if not pending:
        return
    # Preserve the dimension readback if SOLIDWORKS cannot expose a unique
    # entity (e.g. a sketch, a centre mark or several attached objects).
    found = {}
    try:
        for view_name, view in _sheet_views(doc, sheet).items():
            for ann in call(view.GetAnnotations) or ():
                if ann.GetType != 4:
                    continue
                key = view_name, ann.GetName
                if pending.get(key):
                    found[key] = ann if key not in found else None
    except Exception:
        return
    for key, ann in found.items():
        if ann is None:
            continue
        try:
            if ann.IsDangling or ann.GetAttachedEntityCount3 != 1:
                continue
            edge, = ann.GetAttachedEntities3
            params = _curve_params(edge, call)
            if params is None:
                continue
            curve = _curve(call(edge.GetCurve), params, call)
            if curve[0] == 'circle':
                _, center, axis, radius, sweep = curve[:5]
                pending[key]['plateRim'] = dict(center=center, axis=axis, radius=radius, sweep=sweep)
        except Exception:
            continue


def inspect(api, job):
    if job['op']=='technical':
        from fixture_technical import read_drawing
        return read_drawing(api, job)
    fixture=job.get('fixture') is True
    if fixture:
        import fixture_source
        if job['op']=='inspect':
            return fixture_source.inspect(api,job)
    part, drawing = (Path(job[k]).resolve(strict=True) for k in ('part','drawing'))
    out = Path(job['out']).resolve(strict=True)
    ensure(part.suffix.lower()=='.sldprt' and drawing.suffix.lower()=='.slddrw' and
           part.parent==drawing.parent,'每件须提供一份三维模型和一份成品工程图')
    before = [digest(p) for p in (part,drawing)]
    # Get the drawing's stored references before opening either file. Loading
    # a same-named part first could otherwise resolve a different reference.
    refs = list(api.sw.GetDocumentDependencies2(str(drawing), False, False, False) or ())
    docs = {Path(str(v)).name.casefold() for v in refs
            if Path(str(v)).suffix.lower() in ('.sldprt', '.sldasm')}
    ensure(docs == {part.name.casefold()}, '原保存引用与提交的三维文件不配套')
    model = read_only(api,part,1)
    ensure(model.IsOpenedReadOnly and not model.IsOpenedViewOnly,'部件未以可量取的只读方式载入')
    if fixture:
        fixture_source.select(model,job['config'])
    report = geometry(api,model,out,fixture=fixture)
    report['sourcePair'] = {'model':part.name, 'drawing':drawing.name, 'savedReference':part.name}
    report['partProps'] = props(model,api.call)
    doc = read_only(api,drawing,3)
    ensure(doc.IsOpenedReadOnly and not doc.IsOpenedViewOnly,'工程图未以可量取的只读方式载入')
    report['drawingProps'] = props(doc,api.call)
    report.update(fixture_source.verify(api,job,model,part,doc) if fixture else capture(api,model,part,doc))
    report['finished']['drawing_digest'] = before[1]
    if not fixture:
        ensure(len(report['faces']) == report['model']['face_count'],'重建后面数发生变化')
    pages = list(api.call(doc.GetSheetNames))
    report['sheets'] = []
    for i,name in enumerate(pages):
        if doc.GetCurrentSheet.GetName != name:
            ensure(doc.ActivateSheet(name),'无法激活图纸')
        sheet = doc.GetCurrentSheet
        info = dict(name=name,format=Path(sheet.GetTemplateName or '').name,
                    properties=list(api.call(sheet.GetProperties2) or ()))
        if job['op']=='verify':
            if not fixture:
                if job.get('plate') is True:
                    _plate_rims(doc, name, report['finished']['marks'], api.call)
                from rough_ink import frame_finish
                info['sheetFinish'] = frame_finish(doc,api.call)
            api.call(doc.EditTemplate)
            try:
                if not fixture:
                    info['formatFinish'] = frame_finish(doc,api.call)
                notes = list(doc.GetFirstView.GetNotes or ())
                info['links'] = [[str(n.PropertyLinkedText),str(n.GetText)] for n in notes if '$PRP' in str(n.PropertyLinkedText)]
            finally:
                api.call(doc.EditSheet)
        snap(doc,out/('page-%d.bmp'%i),api)
        if not fixture and job['op']=='verify':
            from rough_ink import scan_sheet
            info['roughInk']=scan_sheet(doc,name,api)
        report['sheets'].append(info)
    ensure([digest(p) for p in (part,drawing)] == before,'读取期间原始文件发生变化')
    return dict(ok=True,**report)


def run(req, api):
    ensure(not api.docs() and api.sw.RevisionNumber.startswith('29.'),'需要本网站独占的空白 2021 实例')
    old = api.sw.CommandInProgress
    api.sw.CommandInProgress = True
    try:
        try:
            if req['job'].get('fixture'):
                from fixture_source import fixture_scope
                with fixture_scope():
                    return inspect(api,req['job'])
            return inspect(api, req['job'])
        except Exception as exc:
            path = Path(req['job']['out'])/'diagnostic.txt'
            path.write_text(traceback.format_exc(),'utf8')
            return dict(ok=False,detail=str(exc)[:320])
        finally:
            _close_read_docs(api)
    finally:
        api.sw.CommandInProgress = old
