"""Lease-bound shared start, work and close operations for both the reader and drawing jobs."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import threading
import time
from uuid import uuid4

from coordination import admit
from desktop_tasks import run_task
from turret_cli import _acquire, _close, _release_closed, LEASE, invoke
from deliver_turret import BROKER, POOL, ROOT

RECORD=ROOT/'owned.json'
STATE=BROKER/'runtime/state.json'


def read(path):
    for n in range(12):
        try:
            return json.loads(path.read_text('utf-8-sig'))
        except PermissionError:
            if n==11:
                raise
            time.sleep(.05)


def current(lease):
    if (not lease['owner'].startswith('turret_') or Path(lease['workroot']).resolve()!=POOL.resolve()
            or Path(lease['broker_root']).resolve()!=STATE.parent.resolve()):
        raise RuntimeError('当前工位不是本任务的专属桌面')
    actual=read(LEASE)
    if any(actual[k]!=lease[k] for k in ('lease_id','owner','token')):
        raise RuntimeError('独立桌面已换用其他任务，停止操作')
    state=read(STATE)
    rec=state['leases'][lease['lease_id']]
    s=state['sessions'][rec['session_id']]
    if (rec['owner']!=lease['owner'] or rec['token']!=lease['token']
            or Path(rec['workroot']).resolve()!=POOL.resolve() or not s['desktop'].startswith('SW2021_')
            or (rec['state']=='active' and s.get('lease_id')!=lease['lease_id'])):
        raise RuntimeError('桌面记录不匹配')
    return s,rec['state']


def bound():
    info=read(RECORD)
    s,state=current(info['lease'])
    if info['owner']!=info['lease']['owner'] or state!='active' or s['state']!='ready' or s.get('worker'):
        raise RuntimeError('专属工位尚未就绪')
    return info


def _cleanup(lease,timing):
    # Never send another shutdown while a worker is running or the OS is retiring it.
    until=time.monotonic()+130
    sent=False
    reconciled=False
    while True:
        s,state=current(lease)
        if not reconciled and state=='active' and s['state']!='closed':
            try:
                age=time.time()-float(read(STATE.parent/'heartbeat.json').get('time') or 0)
            except (ValueError,OSError):
                age=999
            if age>8:
                # A restarted broker reconciles the recorded PID and creation time
                # before retiring a dead worker. Never retire a live one by timeout.
                invoke('status','--wait',20)
                reconciled=True
                continue
        if s['state']=='closed' and not s.get('worker'):
            if state!='released':
                _release_closed()
                _,state=current(lease)
            if state=='released':
                break
        elif (not sent and not s.get('worker') and state=='active'
              and s['state'] not in ('stopping','releasing','starting','checking')):
            if s.get('documents'):
                raise RuntimeError('专属实例仍有打开的文档，保留现场')
            sent=True
            try:
                _close(lease,timing)
            except Exception:
                s,state=current(lease)
                if state!='released' and s['state'] not in ('stopping','closed'):
                    raise
            continue
        if time.monotonic()>=until:
            raise RuntimeError('等待本件桌面完成退出超时')
        time.sleep(.35)
    if RECORD.exists() and read(RECORD)['lease']['lease_id']==lease['lease_id']:
        RECORD.replace(RECORD.with_name('closed-'+lease['owner']+'.json'))
    # Every lane has a dedicated small broker. Do not leave one Python service per drawing.
    state=read(STATE)
    if (all(d['state']=='closed' and not d.get('worker') for d in state['sessions'].values())
            and all(d['state']=='released' for d in state['leases'].values())):
        try:
            invoke('stop-service')
            for _ in range(30):
                if not read(STATE.parent/'heartbeat.json').get('time'):
                    break
                time.sleep(.1)
        except (RuntimeError,OSError,ValueError):
            pass


def occupied():
    if RECORD.is_file():
        return True
    if not LEASE.is_file():
        return False
    if not STATE.is_file():
        return True
    s,st=current(read(LEASE))
    return st!='released' or s['state']!='closed' or bool(s.get('worker'))


def close():
    if not RECORD.exists() and not LEASE.exists():
        return
    with admit('close',ROOT):
        if RECORD.is_file():
            info=read(RECORD)
            _cleanup(info['lease'],info['timing'])
        elif LEASE.is_file() and STATE.is_file():
            # A process may have been cancelled after acquire, before the receipt was saved.
            lease=read(LEASE)
            s,st=current(lease)
            if st=='active' or s['state']!='closed':
                _cleanup(lease,{})


def start(watcher,check):
    with admit('start',ROOT,check):
        if RECORD.exists():
            return bound()
        if LEASE.is_file() and STATE.is_file():
            last=read(LEASE)
            s,st=current(last)
            if st=='active' or s['state']!='closed':
                _cleanup(last,{})
        check()
        stop=threading.Event()
        thread=threading.Thread(target=watcher,args=(stop,),daemon=True)
        thread.start()
        timing={}
        prev=read(LEASE)['lease_id'] if LEASE.is_file() else None
        try:
            try:
                owner,lease=_acquire(timing)
            except Exception:
                # Recheck the same lease after a late probe. No second acquisition or draw.
                if not LEASE.is_file() or not STATE.is_file():
                    raise
                lease=read(LEASE)
                if lease['lease_id']==prev:
                    raise
                s,st=current(lease)
                if st!='active' or s.get('worker') or s.get('documents'):
                    raise
                if s['state']=='quarantined' and s.get('error')=='PROBE_FINISHED_AFTER_TIMEOUT_RECHECK_REQUIRED':
                    invoke('recheck','--lease',LEASE,'--wait',45)
                    s,st=current(lease)
                if s['state']!='ready' or st!='active' or s.get('worker'):
                    raise
                owner=lease['owner']
            finally:
                stop.set()
                thread.join(3)
            receipt=dict(owner=owner,lease=lease,timing=timing)
            tmp=ROOT/(uuid4().hex+'.tmp')
            tmp.write_text(json.dumps(receipt,ensure_ascii=False),encoding='utf8')
            tmp.rename(RECORD)
            check()
            return bound()
        except Exception:
            if LEASE.is_file() and STATE.is_file():
                lease=read(LEASE)
                if lease['lease_id']!=prev:
                    _cleanup(lease,timing)
            raise


def work(check,**request):
    with admit('work',ROOT,check):
        info=bound()
        result=run_task('views',owner=info['owner'],**request)
        check()
        return result


@contextmanager
def reader(watcher,check):
    if RECORD.exists():
        close()
    start(watcher,check)
    try:
        yield
    finally:
        close()
