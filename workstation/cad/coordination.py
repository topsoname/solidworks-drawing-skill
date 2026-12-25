"""One cross-process, FIFO admission queue for the workstation's isolated Win32 desktops."""
from contextlib import contextmanager
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import time
from uuid import uuid4

# CLI workers do not inherit the web server's per-request environment.
# Use the installation, not the browser user, job or broker directory, as the scope.
ROOT = Path(os.environ.get('DRAWING_PORTAL_HOME', Path(__file__).resolve().parents[1].with_name('workstation-data'))).resolve()/'native'/'dispatch'
LIMIT = 2
LABELS = {'start':'启动 SOLIDWORKS', 'work':'使用 SOLIDWORKS', 'close':'释放 SOLIDWORKS'}
WAIT = {'start':'等待启动 SOLIDWORKS', 'work':'等待 SOLIDWORKS 读写', 'close':'等待释放 SOLIDWORKS'}


def _try_lock(file):
    file.seek(0)
    try:
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        return True
    except OSError as exc:
        if exc.errno not in (13, 11, 36):
            raise
        return False


@contextmanager
def _guard(root):
    # This lock covers metadata only. Windows releases all ranges on process exit.
    end = time.monotonic()+90
    with (root/'lock').open('a+b') as gate:
        while not _try_lock(gate):
            if time.monotonic() >= end:
                raise TimeoutError('无法读取 SOLIDWORKS 工位队列')
            time.sleep(.04)
        yield


def _live(root, mine):
    active, waiting = [], []
    for ticket in sorted(root.glob('*.ticket')):
        if ticket != mine:
            with ticket.open('r+b') as f:
                stale = _try_lock(f)
            if stale:
                ticket.with_suffix('.active').unlink(missing_ok=True)
                ticket.unlink(missing_ok=True)
                continue
        (active if ticket.with_suffix('.active').exists() else waiting).append(ticket)
    return active, waiting


def _event(root, ticket, event):
    with (root/'events.jsonl').open('a',encoding='utf8') as f:
        f.write(json.dumps(dict(at=time.time(),pid=os.getpid(),event=event,ticket=ticket.stem))+'\n')


def _progress(lane, action, message, key):
    if not lane:
        return
    file = lane/'progress.json'
    tmp = lane/('progress-'+key+'.tmp')
    try:
        if not message:
            if file.exists() and json.loads(file.read_text('utf8')).get('key') == key:
                file.unlink(missing_ok=True)
            return
        tmp.write_text(json.dumps(dict(key=key,action=action,at=time.time(),message=message),
                                  ensure_ascii=False),encoding='utf8')
        os.replace(tmp,file)
    except (OSError,ValueError):
        pass
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


@contextmanager
def admit(action, lane, check=lambda:None, *, root=ROOT, timeout=900):
    """A launch/exit runs alone. At most two leases may run CAD, never twice on one lane."""
    if action not in LABELS:
        raise ValueError('未知的制图操作')
    check()
    root.mkdir(exist_ok=True,parents=True)
    identity=hashlib.sha256(str(lane.resolve()).casefold().encode('utf8')).hexdigest()[:20]
    key=uuid4().hex
    until=time.monotonic()+timeout
    with _guard(root):
        seq=max([time.time_ns()]+[int(f.name.split('.')[0])+1 for f in root.glob('*.ticket')])
        ticket=root/f'{seq:022d}.{action}.{identity}.{key}.ticket'
        handle=ticket.open('x+b')
        if not _try_lock(handle):
            handle.close()
            raise RuntimeError('工位队列登记失败')
    marker=ticket.with_suffix('.active')
    acquired=False
    try:
        _progress(lane,action,WAIT[action],key)
        while True:
            check()
            if time.monotonic() >= until:
                raise TimeoutError('等待 SOLIDWORKS 调度超时，本次操作未执行')
            with _guard(root):
                active,waiting=_live(root,ticket)
                if waiting[0]==ticket and (not active or (
                        action=='work' and len(active)<LIMIT
                        and all(x.name.split('.')[1]=='work' and x.name.split('.')[2]!=identity for x in active))):
                    check()
                    marker.touch(exist_ok=False)
                    acquired=True
                    _event(root,ticket,'begin')
                    break
            time.sleep(.35)
        _progress(lane,action,LABELS[action],key)
        check()
        yield
    finally:
        _progress(lane,action,'',key)
        try:
            with _guard(root):
                handle.close()
                marker.unlink(missing_ok=True)
                ticket.unlink(missing_ok=True)
                _event(root,ticket,'end' if acquired else 'cancel')
        finally:
            handle.close()
