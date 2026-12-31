"""额外的原生任务。所有产物在本地，任何一次调用都只占用本次租约。"""
import json
import os
from pathlib import Path
from drawing_delivery import ensure
from drawing_copies import digest


def read_only(api, path, kind):
    error, warning = api.v(), api.v()
    doc = api.sw.OpenDoc6(str(path),kind,3,"",error,warning)
    ensure(doc and not error.value and Path(doc.GetPathName)==path, "只读打开失败")
    return doc


def perform(name,req,api):
    action = req['action']
    dest = Path(req['result'])
    ensure(action==name and dest.is_absolute() and not dest.exists(), "任务路由或新输出路径无效")
    report={"action": action, "revision":api.sw.RevisionNumber}
    from inspection_sources import capture,unchanged
    manifest=capture(api.sw,action,req)
    actual_paths=[]
    if action=="sample":
        from sample_part import generate
        report.update(generate(req['output'],api,req.get('case','plate')))
    elif action=="inspect":
        from shop_rules import brief
        part=Path(req['part']).resolve(strict=True)
        ensure(part.suffix.lower()=='.sldprt','请选择原生零件')
        report.update(brief(api,part))
    elif action in ("assembly","audit","register"):
        part=Path(req['part']).resolve(strict=True)
        docpath=Path(req['document']).resolve(strict=True)
        ext,kind=('.sldasm',2) if action=='assembly' else ('.slddrw',3)
        ensure(part.suffix.lower()=='.sldprt' and docpath.suffix.lower()==ext, "输入文件类型不符")
        requests=[dict(part=str(part),instance=req.get('instance'))]
        if action=='assembly':requests.extend(req.get('additional',()))
        models=[Path(x['part']).resolve(strict=True) for x in requests]
        ensure(all(p.suffix.lower()=='.sldprt' for p in models),'请选择原生零件')
        reports=[]
        from inspection_sources import _path
        paths=set(models)|{docpath}
        before=({p:manifest['files'][_path(p)] for p in paths}
                if manifest else {p:digest(p) for p in paths})
        try:
            if action=='register':
                ensure(req.get('approved') is True,'请明确核准后再登记')
                from family_registration import register
                report.update(register(api,part,docpath))
            else:
                doc=read_only(api,docpath,kind)
                if action=='assembly':
                    from assembly_review import capture_assemblies,analyze_assembly
                    from shop_rules import brief_geometry
                    # Keep the evidence of different instances in independent reports.
                    snapshots=capture_assemblies(doc,requests,source_paths=actual_paths)
                    for model,snapshot in zip(models,snapshots):
                        value=dict(action=action,revision=report['revision'])
                        analysis=analyze_assembly(snapshot)
                        value.update(evidence=snapshot,analysis=analysis,model_digest=before[model],
                            assembly_digest=before[docpath],assembly_path=str(docpath),
                            brief=brief_geometry(snapshot['part'],model,before[model],analysis=analysis))
                        reports.append(value)
                else:
                    from drawing_review import review_drawing
                    report.update(review_drawing(doc,part),model_digest=before[part])
        finally:
            # The broker accepted only an empty, exclusively leased instance.
            # Closing the parent may release all dependent COM proxies. Read
            # a fresh list after each close, never dereference a retired part.
            while True:
                current=api.docs()
                if not current:break
                doc=max(current,key=lambda d:d.GetType)
                if not doc.GetPathName or (not doc.IsOpenedReadOnly and doc.GetSaveFlag):
                    break
                api.sw.CloseDoc(doc.GetTitle)
                if len(api.docs())>=len(current):break
        if manifest:
            ensure(unchanged(manifest),"装配源文件已变化，请按当前装配重新读取")
            try:
                if not all(p and _path(p) in manifest['files'] for p in actual_paths):manifest=None
            except (OSError,ValueError,TypeError):
                manifest=None
        else:
            ensure(before=={p:digest(p) for p in paths}, "只读原件发生变化")
    else:
        raise ValueError("未知工作项")
    ensure(not api.docs(),"作业后仍有未关闭的文档")
    if action=='assembly':
        from inspection_sources import per_target
        ensure(len(reports)==len(requests),'配合证据缺项')
        for i,(report,request) in enumerate(zip(reports,requests)):
            if manifest:report['sources']=per_target(manifest,dict(request,document=docpath))
            target=dest if i==0 else dest.with_name(dest.stem+'-'+str(i)+'.json')
            with target.open('x',encoding='utf8') as f:
                json.dump(report,f,ensure_ascii=False,allow_nan=False,separators=(',',':'))
        print('DONE '+req['key'],flush=True)
        return
    if manifest and unchanged(manifest,actual_paths):
        report['sources']=manifest
    with dest.open("x",encoding="utf8") as f:
        json.dump(report,f,ensure_ascii=False,indent=2,allow_nan=False)
    print("DONE "+req['key'],flush=True)
