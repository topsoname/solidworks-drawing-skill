"""跨零件复用的交付流程，使用调用方当前独立桌面，不创建新的应用实例。"""
from pathlib import Path
from drawing_delivery import Delivery,ensure,policy_fingerprint
from drawing_batch import compare_verified


def project_job(drawing,part,zipfile,cache,scratch,reference,*,rules,templates,host,checks=()):
    base=Path(__file__).resolve().parent
    files=[base/n for n in ('release_workflow.py','drawing_delivery.py','drawing_copies.py','drawing_rules.py',
                            'drawing_batch.py','sheet_layout.py','auto_associate.py','association_guard.py',
                            'smart_dimensions.py','native_holes.py','turret_moves.py','turret_witness.py',
                            'turret_proof.py','turret_verify.py','turret_scan.py','turret_compact.py')]
    policy=policy_fingerprint([*files,rules,*templates,host,*checks],reference)
    return Delivery(drawing,part,zipfile,cache,scratch,policy=policy,bindings=len(reference['records']))


class ReleaseWorkflow:
    """一轮正式出图只调一次 finish。先复用已验证交付，否则自动保存、重开、异目录试开和发布。"""
    def __init__(self,job,api,reference,*,inspect,validate=None):
        self.job=job
        self.api=api
        self.reference=reference
        self.inspect=inspect
        self.validate=validate
        ensure(job.bindings==len(reference['records']),'交付绑定数量与本件意图不符')

    def probe(self,drawing,model,relocated):
        api=self.api
        ensure(not api['docs'](),'验证前调度实例应为空，以免错用已加载模型')
        if not relocated:
            ensure(api['refs0'](drawing)==model,'工程图的保存引用不是同目录零件')
        try:
            doc=api['get'](drawing,True)
            ensure(doc is not None and Path(doc.GetPathName)==drawing,'未打开指定的工程图')
            # inspect 必须强制重建、激活图纸、登记实际视图并进行本零件的图框和工艺校验。
            block=self.inspect(doc,model,relocated)
            paths={Path(v.ReferencedDocument.GetPathName)if v.ReferencedDocument else None for v in api['blank'](doc)}
            ensure(paths=={model},'视图没有引用同目录零件')
            bindings=compare_verified(block,api,self.reference)
            actual_model=next(iter(paths))
            evidence=dict(bindings=bindings,sheets=len(doc.GetSheetNames),rebuilt=doc.Extension.NeedsRebuild2==0,
                          dangling=sum(int(bool(a.IsDangling))for v in block.V.values()for a in v.GetAnnotations or ()),
                          drawing=str(Path(doc.GetPathName).resolve()),model=str(actual_model.resolve()))
            print('portable' if relocated else 'saved',bindings,'bindings',actual_model,flush=True)
        finally:
            # 异目录验证失败时，可能读到本轮原目录的只读模型，也要随本轮关闭。
            api['closearea']([drawing.parent,self.job.model.parent] if relocated else [drawing.parent])
        ensure(not api['docs'](),'未关闭本轮验证文档')
        if not relocated:
            ensure(api['refs0'](drawing)==model,'重建后引用路径改变')
            if self.validate:self.validate()
        return evidence

    def finish(self,save=None,*,force=False):
        """旧成果不覆盖。变更在已登记的工作副本出图，指定新交付目录。"""
        job=self.job
        if not all(p.exists() for p in job.pair):
            ensure(save is not None and not any(p.exists()for p in (*job.pair,job.archive)),
                   '已有不完整的同名交付，保留现有文件')
            save()
        result=job.run(self.probe,force=force)
        if not result['cached']:
            self.api['managed_copies'].publish(job.drawing,job.model,self.reference)
        return result
