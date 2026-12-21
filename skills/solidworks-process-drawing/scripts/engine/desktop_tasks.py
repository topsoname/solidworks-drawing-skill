"""共用队列协议，使用专属会话。只重试状态查询，不重复提交 CAD 作业。"""
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4
import json
from deliver_turret import invoke, LEASE, POOL, ROOT
from drawing_delivery import ensure
from drawing_copies import digest
from turret_cli import _read, _write_new, _acquire, _close


@contextmanager
def owned_session():
    timing={}
    owner, lease=_acquire(timing)
    try:
        yield owner
    finally:
        current=_read(LEASE)
        if current.get("owner")==owner and current.get("lease_id")==lease.get("lease_id"):
            result=_close(lease,timing)
            ensure(result.get('lease_state')=='released' or result.get('state')=='closed',
                   '会话仍在运行，保留本次现场')


def run_task(action, *, owner=None, **request):
    ensure(action in ("sample","audit","assembly","register","inspect","views"),"无此任务")
    if owner is None:
        with owned_session() as session:
            return run_task(action,owner=session,**request)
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
                      "--timeout",1800,"--wait",180)
        while status.get("state") in ("running","busy","queued","checking"):
            status=invoke("job","--lease",LEASE,"--job-id",status["id"],"--wait",90)
        finished=status.get("state") in ("succeeded","failed","cancelled")
        ensure(status.get("state")=="succeeded",f"本机任务未完成，请查阅 {POOL/'task-err.txt'}")
        lines=(POOL/'task-out.txt').read_text("utf-8-sig").splitlines()
        ensure("DONE "+key in lines and dest.is_file(),"未读到本次结果")
        return dest, _read(dest)
    finally:
        if finished and _read(LEASE).get("owner")==owner:
            for path,checksum in owned.items():
                if path.is_file() and not path.is_symlink() and digest(path)==checksum:
                    path.unlink()
