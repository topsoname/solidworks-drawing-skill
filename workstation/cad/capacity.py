"""Cap resident SOLIDWORKS instances independently of the fixed Codex workers.

A slot is held across native calls. A drawing may keep its *empty*, idle
desktop between edits when there is no waiting work. Only the broker for the
original job is allowed to release it. All changes to a lane take an OS lock.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from uuid import uuid4

from coordination import ROOT, _try_lock, _guard, _live, _progress

HERE = Path(__file__).resolve().parent
SEATS = ROOT / 'seats'
LIMIT = 2
COOLDOWN = 8
VALID = re.compile(r'(?:reader|[a-f0-9]{32})\Z')


def _save(file, value):
    tmp=file.with_suffix('.'+uuid4().hex+'.tmp')
    try:
        tmp.write_text(json.dumps(value),'utf8')
        os.replace(tmp,file)
    finally:
        tmp.unlink(missing_ok=True)


def _log(root,name,action):
    with (root/'changes.jsonl').open('a',encoding='utf8') as f:
        f.write(json.dumps({'time':time.time(),'lane':name,'action':action,
                            'resident':len(list(root.glob('*.seat')))})+'\n')


def _oldest_idle(root,now):
    candidates=[]
    for marker in root.glob('*.seat'):
        name=marker.stem
        if not VALID.fullmatch(name):
            continue
        try:
            record=json.loads(marker.read_text('utf8'))
            if now-record['at']<COOLDOWN:
                continue
            with (root/(name+'.lock')).open('a+b') as guard:
                if _try_lock(guard):
                    candidates.append((record['at'],name,record['key']))
        except (OSError,ValueError,KeyError):
            continue
    return min(candidates) if candidates else None


def _retire(name,key):
    # The token identifies one particular idle interval. If a run has since
    # been requested the child does nothing. No PID or path is taken from a form.
    if not VALID.fullmatch(name) or not re.fullmatch('[0-9a-f]{32}',key):
        raise ValueError('无效的工位记录')
    if name=='reader':
        args=[HERE/'bridge.py','--park',key]
    else:
        args=[HERE/'job.py',HERE.parent/'jobs'/name,'park',key]
    response=subprocess.run([sys.executable,'-B','-Xutf8',*args],cwd=HERE,
                            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
                            capture_output=True)
    if response.returncode:
        raise RuntimeError('空闲 SOLIDWORKS 工位未安全退出，请核对该工位记录')


@contextmanager
def exclusive(name,check,*,blocking=True,root=SEATS):
    if not VALID.fullmatch(name):
        raise ValueError('工位编号无效')
    root.mkdir(parents=True,exist_ok=True)
    with (root/(name+'.lock')).open('a+b') as fd:
        while not _try_lock(fd):
            if not blocking:
                yield False
                return
            check()
            time.sleep(.18)
        check()
        yield True


def _reserve(name,lane,check,root,retire):
    key=uuid4().hex
    marker=root/(name+'.seat')
    with _guard(root):
        seq=max([time.time_ns()]+[int(p.name.split('.')[0])+1 for p in root.glob('*.ticket')])
        ticket=root/f'{seq:022d}.seat.{name}.{key}.ticket'
        fd=ticket.open('x+b')
        if not _try_lock(fd):
            fd.close()
            raise RuntimeError('无法登记工位')
    try:
        _progress(lane,'seat','等待空闲 SOLIDWORKS 实例',key)
        while True:
            check()
            candidate=None
            with _guard(root):
                _,waiting=_live(root,ticket)
                if marker.exists() or (waiting[0]==ticket and len(list(root.glob('*.seat')))<LIMIT):
                    check()
                    _save(marker,dict(at=time.time(),key=key))
                    _log(root,name,'reserve')
                    return
                if waiting[0]==ticket:
                    candidate=_oldest_idle(root,time.time())
            if candidate:
                retire(*candidate[1:])
            else:
                time.sleep(.23)
    finally:
        with _guard(root):
            fd.close()
            ticket.unlink(missing_ok=True)
        _progress(lane,'seat','',key)


def _finish(name,root,occupied):
    marker=root/(name+'.seat')
    with _guard(root):
        if occupied():
            _save(marker,dict(at=time.time(),key=uuid4().hex))
            _log(root,name,'idle')
        elif marker.exists():
            marker.unlink()
            _log(root,name,'release')


@contextmanager
def access(name,lane,action,check,close,occupied,*,root=SEATS,retire=_retire):
    """Keep a lane serialized even across the boundary between two native commands."""
    with exclusive(name,check,root=root):
        if action!='close':
            _reserve(name,lane,check,root,retire)
        try:
            yield
        finally:
            try:
                if action=='run' and occupied():
                    with _guard(root):
                        pressure=bool(_live(root,None)[1])
                    if pressure:
                        close()
            finally:
                _finish(name,root,occupied)


def park(name,key,close,occupied,*,root=SEATS):
    with exclusive(name,lambda:None,blocking=False,root=root) as available:
        if not available:
            return
        with _guard(root):
            marker=root/(name+'.seat')
            if not marker.exists() or json.loads(marker.read_text('utf8'))['key']!=key:
                return
        try:
            if occupied():
                close()
        finally:
            _finish(name,root,occupied)
