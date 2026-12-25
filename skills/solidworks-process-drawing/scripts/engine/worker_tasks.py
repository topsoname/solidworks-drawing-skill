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


def _close_read_docs(api):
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


def _rough_input(req,api):
    from process_source import capture
    part=Path(req['part']).resolve(strict=True)
    drawing=Path(req['finished']).resolve(strict=True) if req.get('finished') else None
    ensure(part.suffix.lower()=='.sldprt' and (drawing is None or drawing.suffix.lower()=='.slddrw'),
           '需要本件三维和可选的当前成品工程图')
    ensure(not api.docs() and req.get('section') is None, '粗加工资料需在空闲会话内单独核对')
    paths=[part]+([drawing] if drawing else [])
    before=[digest(p) for p in paths]
    try:
        model=read_only(api,part,1)
        doc=read_only(api,drawing,3) if drawing else None
        result=capture(api,model,part,doc)
        if drawing:
            result['finished']['drawing_digest']=before[1]
    finally:
        _close_read_docs(api)
    ensure(before==[digest(p) for p in paths], '粗加工输入资料发生变化')
    return result


def perform(name,req,api):
    action = req['action']
    dest = Path(req['result'])
    ensure(action==name and dest.is_absolute() and not dest.exists(), "任务路由或新输出路径无效")
    report={"action": action, "revision":api.sw.RevisionNumber}
    if action=="sample":
        from sample_part import generate
        report.update(generate(req['output'],api))
    elif action=="views":
        from process_views import build
        report.update(build(api, req))
    elif action=="inspect" and req.get('purpose')=='rough':
        report.update(purpose='rough', **_rough_input(req,api))
    elif action=="inspect":
        from shop_rules import brief
        part=Path(req['part']).resolve(strict=True)
        ensure(part.suffix.lower()=='.sldprt','请选择原生零件')
        report.update(brief(api,part,section=req.get('section')))
    elif action in ("assembly","audit","register"):
        part=Path(req['part']).resolve(strict=True)
        docpath=Path(req['document']).resolve(strict=True)
        ext,kind=('.sldasm',2) if action=='assembly' else ('.slddrw',3)
        ensure(part.suffix.lower()=='.sldprt' and docpath.suffix.lower()==ext, "输入文件类型不符")
        before=[digest(p) for p in (part,docpath)]
        try:
            if action=='register':
                ensure(req.get('approved') is True,'请明确核准后再登记')
                from family_registration import register
                report.update(register(api,part,docpath))
            else:
                doc=read_only(api,docpath,kind)
                if action=='assembly':
                    from assembly_review import capture_assembly,analyze_assembly
                    data=capture_assembly(doc,part,instance=req.get("instance"))
                    report.update(evidence=data,analysis=analyze_assembly(data),model_digest=before[0],
                                  assembly_digest=before[1],assembly_path=str(docpath))
                else:
                    from drawing_review import review_drawing
                    report.update(review_drawing(doc,part),model_digest=before[0])
        finally:
            _close_read_docs(api)
        ensure(before==[digest(p) for p in (part,docpath)], "只读原件发生变化")
    else:
        raise ValueError("未知工作项")
    ensure(not api.docs(),"作业后仍有未关闭的文档")
    with dest.open("x",encoding="utf8") as f:
        json.dump(report,f,ensure_ascii=False,indent=2,allow_nan=False)
    print("DONE "+req['key'],flush=True)
