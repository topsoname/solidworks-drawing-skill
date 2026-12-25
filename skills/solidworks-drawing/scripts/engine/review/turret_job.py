"""独立桌面内跑完一件。外部由 turret_cli 取得唯一租约并传入绝对路径。"""
from turret_native import fast_mode,populate,readback,compact_angles,angle_inputs
from turret_views import prepare
import turret_proof
import turret_cosmetics
import turret_production
from turret_cache import job_policy
from contextlib import contextmanager
from turret_scan import scan_model
from turret_verify import snapshot,compare
from turret_family import load,approved_recipe,quality
from drawing_delivery import Delivery,ensure,identity
from release_workflow import ReleaseWorkflow
from drawing_copies import digest
from pathlib import Path
from time import monotonic
import time,os,sys,re,json,shutil,traceback


def dependency(dwg):
    pairs=sw.GetDocumentDependencies2(str(dwg),False,False,False)or ()
    ensure(len(pairs)==2 and str(pairs[1]).lower().endswith('.sldprt'),'仅处理单零件引用')
    return Path(pairs[1])


def work_open(path,ro=True):
    err,warn=v(),v()
    doc=sw.OpenDoc6(str(path),1 if path.suffix.lower()=='.sldprt'else 3,
                    3 if ro else 1,'',err,warn)
    ensure(doc and not err.value and Path(doc.GetPathName)==path and (ro or not doc.IsOpenedReadOnly),
           '不能正常打开本次工作副本 '+str((path.name,err.value,warn.value)))
    if doc.ActiveView:doc.ActiveView.EnableGraphicsUpdate=False
    return doc


def close_job(folder,created):
    # 只关闭本轮创建的对象。其他会话、未保存文件和用户打开的文档不参与。
    for is_drawing in (True,False):
        for doc in docs():
            name=doc.GetPathName
            if name:
                path=Path(name)
                if path.parent!=folder:continue
                if (path.suffix.lower()=='.slddrw')!=is_drawing:continue
            elif not is_drawing or not any(r==doc for r in created):continue
            sw.CloseDoc(doc.GetTitle)
    ensure(not docs(),'验证前仍有文件打开，已保留现场')


def materialize(drawing,model,recipe):
    original=recipe['source']
    ensure(not drawing.exists() and original.is_file() and not original.is_symlink(),'参考图路径或新建路径不正确')
    shutil.copyfile(original,drawing)
    previous=dependency(drawing)
    if previous!=model:
        ensure(sw.ReplaceReferencedDocument(str(drawing),str(previous),str(model))and
               dependency(drawing)==model,'无法重定向同系列工程图')
    doc=work_open(drawing,False)
    check_path(doc,model)
    return doc


def check_path(doc,model):
    ensure({Path(vw.ReferencedDocument.GetPathName)if vw.ReferencedDocument else None for vw in blank(doc)}=={model},
           '引用零件不在当前交付目录')


def checked_rebuild(doc):
    doc.ClearSelection2(True)
    doc.ActivateView('')
    ensure(doc.ForceRebuild3(False)and doc.Extension.NeedsRebuild2==0,'工程图重建不完整')


def reopen_views(names, current):
    """恢复本次建图的逻辑键。原生名称必须一一对应，不能依赖枚举顺序。"""
    current=list(current)
    by_name={v.GetName2:v for v in current}
    ensure(len(current)==len(by_name)==len(names) and set(names.values())==set(by_name),
           '复开视图缺失、重名或发生替换')
    return {key:by_name[name] for key,name in names.items()}


def prepare_proof(doc):
    """一批标注写完或重开一次，仅提交一次。先生成公差框和各引线的显示数据。"""
    start=monotonic()
    if doc.ActiveView:doc.ActiveView.EnableGraphicsUpdate=True
    doc.ClearSelection2(True)
    doc.ActivateView('')
    call(doc.ViewZoomtofit2)
    call(doc.GraphicsRedraw2)
    for vw in blank(doc):
        for a in vw.GetAnnotations or ():
            if a.GetType!=5:continue
            display=call(a.GetDisplayData)
            if display:call(display.GetLineCount)
            for i in range(a.GetLeaderCount):a.GetLeaderPointsAtIndex(i)
            _=a.GetPosition
    checked_rebuild(doc)
    call(doc.ViewZoomtofit2)
    call(doc.GraphicsRedraw2)
    return round(monotonic()-start,4)


def open_for_proof(path):
    before=sw.CommandInProgress
    try:
        sw.CommandInProgress=False
        return work_open(path)
    finally:
        sw.CommandInProgress=before


@contextmanager
def job_directory(path):
    previous=sw.GetCurrentWorkingDirectory
    sw.SetCurrentWorkingDirectory(str(path))
    try:yield
    finally:
        if previous:sw.SetCurrentWorkingDirectory(previous)


def submit_native(request):
    key=request['request_key']
    ensure(re.fullmatch('[a-f0-9]{64}',key)and request['policy']==identity(['turret_job',key]),'请求登记错误')
    ensure(sw.GetProcessID==int(os.environ['REVIEW_PID']),'须使用指定的独立桌面')
    ensure(not docs(),'仅在空闲调度实例启动')
    original=Path(request['model']).resolve(strict=True)
    supplied=Path(request['drawing']).resolve(strict=True)if request.get('drawing')else None
    outdir=Path(request['output'])
    result=Path(request['result'])
    records=Path(request['cache'])
    ensure(all(p.is_absolute()for p in (outdir,result,records))and not result.exists() and not outdir.exists(),
           '目标应是未使用的独立目录')
    ensure(original.suffix.lower()=='.sldprt' and (supplied is None or supplied.suffix.lower()=='.slddrw'),
           '当前入口需要原生三维模型')
    source_hash=digest(original)
    target=outdir/original.name
    archive=Path(str(outdir)+'.zip')
    ensure(not archive.exists(),'不覆盖已有压缩包')
    log_folder=records.parent/'runs'/key
    log_folder.mkdir(parents=True,exist_ok=True)
    times=[]
    start=monotonic()
    def event(stage,**metadata):
        times.append(dict(name=stage,elapsed=round(monotonic()-start,3),time=time.time(),**metadata))
        (log_folder/'steps.json').write_text(json.dumps(times,ensure_ascii=False),encoding='utf8')
    def save_side(name,value):
        (log_folder/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,allow_nan=False),encoding='utf8')
    outdir.mkdir(parents=True)
    shutil.copyfile(original,target)
    ensure(digest(target)==source_hash,'零件复制不一致')
    created=[]
    with fast_mode(sw), job_directory(outdir):
        try:
            event('模型')
            part=work_open(target,False)
            model=scan_model(part,call,vector)
            event('参数',faces=len(model.faces),wizards=len(model.wizards))
            save_side('part',dict(faces=model.faces,wizards=model.wizards,features=model.features,bores=model.bores,
                                  config=model.config,span=model.span))
            recipe=approved_recipe(model,supplied) if supplied is not None else None
            if recipe:
                drawing=outdir/(target.stem+'_刀塔箱_加工图.SLDDRW')
                event('同族',changes=recipe['changes'])
                close_job(outdir,created)
                doc=materialize(drawing,target,recipe)
                report=dict(issues=[],changes=recipe['changes'])
            else:
                drawing=outdir/(target.stem+'_刀塔箱_工艺待审.SLDDRW')
                event('新建')
                profile=dict(source=original,inventory=turret_production.feature_work(model))
                inputs=request.get('inputs',{})
                ensure(not inputs or inputs.get('model')==source_hash,'本件模型已经变更')
                if inputs.get('assembly'):
                    report,stamp=inputs['assembly']
                    ensure(digest(report)==stamp,'装配证据已更新')
                    source=load(report)
                    evidence=source['evidence']
                    ensure(source['action']=='assembly' and source['model_digest']==source_hash and
                           source['assembly_digest']==digest(source['assembly_path']) and
                           evidence['part']['config']==model.config,'装配文件、零件或配置不一致')
                    profile.update(mates=evidence['mates'],components=evidence['components'],
                                   assembly_review=source.get('analysis',{}).get('review',[]))
                if inputs.get('case'):profile['case']=inputs['case']
                doc,selected=prepare(globals(),part,model,created,profile)
                # 视图裁剪、转正和最终定位后，即便 NeedsRebuild2 为零也不能复用之前的投影。
                # 这是读几何的前提，与后续一批标注只提交一次分开。
                sw.FrameState=1
                if doc.ActiveView:doc.ActiveView.EnableGraphicsUpdate=True
                call(doc.ViewZoomtofit2)
                call(doc.GraphicsRedraw2)
                checked_rebuild(doc)
                call(doc.GraphicsRedraw2)
                if doc.ActiveView:doc.ActiveView.EnableGraphicsUpdate=False
                event('建立视图投影')
                report=populate(globals(),doc,target,selected,model,event,profile=profile)
                compact_angles(globals(),doc,selected,angle_inputs(selected,call),report)
                if profile.get('answer'):
                    report['issues'].append('已确认的本件工艺与实际标注逐项核对，未验证项保留待审。')
                else:
                    report['issues'].append('本件超出已核准的同族范围，须确认配合、公差、粗糙度、剖面与技术条件。')
                if supplied:report['issues'].append('参考图尚未通过同族校核，未移植其工艺。')
            save_side('plan',report)
            def review_queue(stage):
                if recipe:return
                from drawing_triage import build
                packet=build(profile['inventory'],report,model=source_hash,config=model.config,stage=stage)
                packet['request_key']=key
                save_side('review',packet)
            review_queue('plan')
            event('重建')
            check_path(doc,target)
            # 仅独立桌面。两次重开及保存前采用同一显示比例和字体度量。
            sw.FrameState=1
            event('排版提交',seconds=prepare_proof(doc))
            if not recipe and report.get('control_links'):
                from axis_datum import restore
                restored=restore(doc,selected,report['control_links'],call)
                if restored:event('基准回到原尺寸界线外',count=restored)
            repair=report.get('repair')
            target_hash=repair['copy'] if repair else source_hash
            ensure(digest(target)==target_hash and (not repair or repair['original']==source_hash),
                   '候选零件与本次输入不符')
            take=turret_proof.take
            first=take(doc,target,call)
            save_side('generated',first)
            if recipe:
                quality(recipe,first)
            else:
                view_names={k:v.GetName2 for k,v in selected.items()}
                readback(globals(),selected,first,report,profile['inventory'])
                turret_cosmetics.validate(selected,repair,globals())
            event('保存',count=len(first['records']))
            if doc.ActiveView:doc.ActiveView.EnableGraphicsUpdate=True
            doc.SetSaveFlag
            err,warn=v(),v()
            if not doc.GetPathName:
                ok=doc.Extension.SaveAs(str(drawing),0,1,nul,err,warn)
            else:
                ensure(Path(doc.GetPathName)==drawing,'不写入已有的其他工程图')
                ok=doc.Save3(1,err,warn)
            ensure(ok and not err.value and not warn.value and drawing.is_file(),
                   '工程图保存有错误或警告 '+str((err.value,warn.value)))
        except Exception:
            save_side('internal',dict(error=traceback.format_exc()))
            raise
        finally:close_job(outdir,created)
        event('交付核验')
        verify_start=monotonic()
        ensure(digest(original)==source_hash and digest(target)==target_hash and dependency(drawing)==target,'保存后零件引用或内容有变')
        accepted=[]
        def probe(path,raw,relocated):
            ensure(not docs() and digest(raw)==target_hash,'须对当前目录的独立副本测试')
            step='异目录'if relocated else '原目录'
            event(step+'打开')
            try:
                sw.SetCurrentWorkingDirectory(str(path.parent))
                doc=open_for_proof(path)
                check_path(doc,raw)
                event(step+'重建',seconds=prepare_proof(doc))
                current=take(doc,raw,call)
                save_side('portable' if relocated else 'saved',current)
                if recipe:
                    count=quality(recipe,current)
                    # 保存前、重开后分别按本机原生尺寸字体排版核对。
                    # 两次重开必须逐字段相等，不能只对比标注数量或允许浮动。
                    if relocated:turret_proof.compare(accepted[0],current)
                    else:accepted.append(current)
                else:
                    checked=reopen_views(view_names,blank(doc))
                    turret_cosmetics.validate(checked,repair,globals(),read_geometry=not relocated)
                    if relocated:
                        count=turret_proof.compare(accepted[0],current)
                    else:
                        count=turret_proof.compare_written(first,current,(repair or {}).get('repairs',()))
                        accepted.append(current)
                    readback(globals(),checked,current,report,profile['inventory'])
                event(step+'通过',bindings=count)
                return dict(bindings=count,rebuilt=doc.Extension.NeedsRebuild2==0,sheets=len(doc.GetSheetNames),dangling=0,
                            drawing=str(Path(doc.GetPathName).resolve()),model=str(raw.resolve()))
            finally:
                sw.SetCurrentWorkingDirectory(str(outdir))
                close_job(path.parent,[])
        job=Delivery(drawing,target,archive,records,log_folder/'temp',
                     policy=job_policy(key,repair),bindings=len(first['records']))
        class Registry:
            def publish(self,dwg,prt,reference):
                save_side('release',dict(drawing=str(dwg),model=str(prt),source=source_hash,
                                         actual=target_hash,bindings=len(reference['records']),repair=repair))
        class NativeRelease(ReleaseWorkflow):
            def probe(self,dwg,prt,relocated):
                return probe(dwg,prt,relocated)
        proof=NativeRelease(job,dict(managed_copies=Registry()),first,inspect=None).finish()
        ensure(not proof['cached'] and proof['success'] and digest(original)==source_hash and digest(target)==target_hash,
               '两次重建或内容核验未通过')
    review_queue('portable')
    event('完成')
    info=dict(request_key=key,success=True,drawing=str(drawing),model=str(target),record=str(job.record),
              draw_seconds=verify_start-start,verify_seconds=monotonic()-verify_start,draft=not recipe,
              issues=report['issues'],repair=repair)
    result.parent.mkdir(exist_ok=True,parents=True)
    with result.open('x',encoding='utf8')as fp:json.dump(info,fp,ensure_ascii=False,indent=2)
    print('TURRET_OK '+key,flush=True)
    return info
