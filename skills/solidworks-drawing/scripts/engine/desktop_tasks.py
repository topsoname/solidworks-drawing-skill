"""共用队列协议，使用专属会话。只重试状态查询，不重复提交 CAD 作业。"""
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4
import json
from deliver_turret import invoke, LEASE, POOL, ROOT
from drawing_delivery import DeliveryError, ensure
from time import sleep
from drawing_copies import digest
from turret_cli import _read, _write_new, _acquire, _close


@contextmanager
def owned_session():
    timing={}
    owner, lease=_acquire(timing)
    failure=None
    try:
        yield owner
    except Exception as exc:
        failure=exc
        raise
    finally:
        try:
            current=_read(LEASE)
            if current.get("owner")==owner and current.get("lease_id")==lease.get("lease_id"):
                result=_close(lease,timing)
                ensure(result.get('lease_state')=='released' or result.get('state')=='closed',
                       '会话仍在运行，保留本次现场')
        except (DeliveryError, OSError) as exc:
            if failure is None:
                raise
            raise DeliveryError(f'作业出错 {failure}。收尾时 {exc}') from failure


@contextmanager
def lazy_session():
    """Acquire at most one desktop on the first CAD miss across the whole batch."""
    from contextlib import ExitStack
    with ExitStack() as stack:
        current=None
        def acquire():
            nonlocal current
            if current is None:current=stack.enter_context(owned_session())
            return current
        yield acquire


def assembly_reports(models,document,*,instances=None,owner=None,fresh=False):
    """Batch ordered targets in one read-only task and return individual report paths."""
    from inspection_sources import lookup_many,register,_path
    models=[Path(p).resolve(strict=True) for p in models]
    if isinstance(instances,str):instances=[instances]
    names=list(instances) if instances else [None]*len(models)
    if len(models)>1 and len(names)==1 and not names[0]:names=[None]*len(models)
    ensure(models and len(models)==len(names),"请按目标顺序给出 --instance，唯一实例可填 -")
    document=Path(document).resolve(strict=True)
    specs=[dict(part=str(p),document=str(document),instance=name if name!='-' else None)
            for p,name in zip(models,names)]
    identities={(_path(s['part']),s['instance']) for s in specs}
    ensure(len(identities)==len(specs),'同一实例不能重复提交')
    hits=lookup_many(specs) if not fresh else [None]*len(models)
    pending=[i for i,pair in enumerate(hits) if not pair]
    if pending:
        extra=[dict(part=specs[i]['part'],instance=specs[i]['instance']) for i in pending[1:]]
        path,report=run_task('assembly',owner=owner,fresh=True,**specs[pending[0]],additional=extra)
        hits[pending[0]]=path,report
        for n,i in enumerate(pending[1:],1):
            other=path.with_name(path.stem+'-'+str(n)+'.json')
            ensure(other.is_file() and not other.is_symlink(),"装配批次的关联报告缺失")
            value=_read(other)
            hits[i]=other,value
    sources=None
    selected=set()
    for i,(path,report) in enumerate(hits):
        name=report['evidence']['instance']
        ensure(report['action']=='assembly' and _path(report['assembly_path'])==_path(document)
               and (not specs[i]['instance'] or specs[i]['instance']==name)
               and name not in selected,"配合证据与本次装配目标不匹配")
        selected.add(name)
        meta=report.get('sources')
        if meta:
            ensure(meta['scope'][2]==_path(models[i]) and meta['scope'][3]==_path(document)
                   and report['model_digest']==meta['files'][meta['scope'][2]]
                   and report['assembly_digest']==meta['files'][meta['scope'][3]],
                   '配合证据与零件或装配来源不符')
            if sources is None:sources=meta['files']
            ensure(sources==meta['files'],'同批读取时装配源发生变化，请重新分析')
        else:
            ensure(report['model_digest']==digest(models[i]) and report['assembly_digest']==digest(document),
                   '配合证据与零件或装配不符')
        if meta and i in pending[1:]:
            try:register(path,report)
            except OSError:pass
    return hits


def _await_job(status, owner):
    """Poll the acknowledged job ID. Never retry a submission on a transport error."""
    job = status.get('id')
    ensure(isinstance(job, str) and job, '调度器未返回作业号，请先核对原作业')
    retries = 0
    while status.get('state') in ('running', 'busy', 'queued', 'checking'):
        try:
            ensure(_read(LEASE)['owner'] == owner, '原作业租约已变更')
            result = invoke('job', '--lease', LEASE, '--job-id', job, '--wait', 90)
        except (DeliveryError, PermissionError, TimeoutError) as exc:
            if retries >= 3 or (isinstance(exc, DeliveryError) and not any(
                    msg in str(exc) for msg in ('Broker response timeout', 'Broker did not become healthy', 'Permission denied',
                                                'WinError 32', 'WinError 5', 'Errno 13'))):
                raise
            retries += 1
            sleep(.25*retries)
            continue
        ensure(result.get('id') == job, '调度器返回另一作业，保留原作业现场')
        retries = 0
        status = result
    return status


def run_task(action, *, owner=None, fresh=False, **request):
    ensure(action in ("sample","audit","assembly","register","inspect"),"无此任务")
    if not fresh and not request.get('additional') and action in ('inspect','assembly'):
        from inspection_sources import lookup
        hit=lookup(action,request)
        if hit:return hit
    if owner is None:
        with owned_session() as session:
            return run_task(action,owner=session,fresh=True,**request)
    if callable(owner):owner=owner()
    ensure(_read(LEASE)['owner']==owner,"租约不匹配")
    key=uuid4().hex
    dest=ROOT/"reports"/(action+"-"+key+".json")
    dest.parent.mkdir(parents=True,exist_ok=True)
    bridge=POOL/"scripts"/"bridge.ps1"
    name=action+"-"+key
    payload=bridge.with_name(owner+"-"+key+".json")
    task=bridge.with_name(name+".json")
    owned={}
    finished=True
    try:
        info=dict(request,action=action,result=str(dest),key=key)
        owned[task]=_write_new(task,info)
        owned[payload]=_write_new(payload,dict(source=str(ROOT),program=name))
        finished=False
        status=invoke("run","--lease",LEASE,"--script",bridge,"--payload",payload,
                      "--timeout",1800)
        status=_await_job(status,owner)
        finished=status.get("state") in ("succeeded","failed","cancelled")
        ensure(status.get("state")=="succeeded",f"本机任务未完成，请查阅 {POOL/'task-err.txt'}")
        lines=(POOL/'task-out.txt').read_text("utf-8-sig").splitlines()
        ensure("DONE "+key in lines and dest.is_file(),"未读到本次结果")
        report=_read(dest)
        if report.get("sources"):
            from inspection_sources import register
            try:register(dest,report)
            except OSError:pass
        return dest,report
    finally:
        if finished and _read(LEASE).get("owner")==owner:
            for path,checksum in owned.items():
                if path.is_file() and not path.is_symlink() and digest(path)==checksum:
                    path.unlink()
