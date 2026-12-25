"""指定实例的入口。配置、任务和结果留在用户的独立工作目录。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

from drawing_delivery import ensure, DeliveryError
from turret_delivery import BASE, HOST, INTEROP, ROOT, OPTIONS

POOL = ROOT/'worker'
BROKER = ROOT/'broker'
DESKTOP = BASE/'desktop'
LEASE = POOL/'.sw-broker'/'lease.json'
SETTINGS = BROKER/'config.json'
DEFAULTS = dict(
    desktop_heap_kb=20480, max_desktops=1, max_sessions=1, sessions_per_desktop=1,
    desktop_gdi_soft=10000, desktop_user_soft=6000, process_gdi_soft=8000,
    process_user_soft=7500, session_gdi_soft=48000, session_user_soft=48000,
    new_session_gdi_reserve=2500, new_session_user_reserve=2000,
    minimum_free_ram_gib=4, minimum_commit_headroom_gib=8,
    startup_timeout_seconds=120, probe_timeout_seconds=30, job_timeout_seconds=1800,
    startup_failures_per_10min=2, poll_seconds=2)


def _refresh(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    ensure(path.absolute()==path.resolve() and not path.is_symlink(), "工作路径不能是链接")
    if path.is_file() and path.read_bytes()==data:
        return
    tmp = path.parent/(uuid4().hex+'.tmp')
    with tmp.open("xb") as fil:
        fil.write(data)
    os.replace(tmp, path)


def _encoded(data):
    return (json.dumps(data, ensure_ascii=True, indent=2)+'\n').encode('ascii')


def prepare_pool():
    ensure(os.name == 'nt', '原生制图需要 Windows')
    powershell = Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    ensure(powershell.is_file() and HOST.is_file() and INTEROP.is_file(), '缺少 SOLIDWORKS、Interop 或 Windows PowerShell')
    settings = dict(DEFAULTS, workspace=str(ROOT), solidworks=str(HOST), interop=str(INTEROP),
                    powershell=str(powershell), journal_handoff=OPTIONS.get('journal_handoff',False))
    heartbeat = BROKER/'runtime'/'heartbeat.json'
    if SETTINGS.exists() and SETTINGS.read_bytes()!=_encoded(settings) and heartbeat.is_file():
        if time.time()-json.loads(heartbeat.read_text("utf-8-sig"))["time"]<8:
            raise DeliveryError("调度器仍在使用旧配置。请在任务结束后用 run.py stop，再运行一次。")
    _refresh(SETTINGS, _encoded(settings))
    _refresh(POOL/'scripts'/'bridge.ps1', (DESKTOP/'bridge.ps1').read_bytes())
    _refresh(POOL/'scripts'/'interpreter.json', _encoded(dict(
        python=sys.executable, entry=str(BASE/'review'/'desk.py'), home=str(ROOT))))


def invoke(*args):
    if args[0] in ('acquire','status'):
        prepare_pool()
    cmd = [sys.executable, '-B', str(DESKTOP/'broker.py'), *map(str,args),
           '--root', str(BROKER/'runtime'), '--config', str(SETTINGS)]
    proc = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:
        info=json.loads(proc.stdout.decode('utf-8-sig'))
    except (ValueError,UnicodeError) as exc:
        raise DeliveryError('调度器异常，检查工作目录的 broker/runtime/service.log') from exc
    ensure(proc.returncode in (0,2,3),str(info.get('error') or '独立桌面调度失败')[:320])
    return info
