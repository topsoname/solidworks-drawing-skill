"""沿用本机 2021 调度器的启动项临时交接方式。只在新建后台实例时跳过无关的 Marketplace。
守护子进程在启动完成、主程序意外退出或 45 秒到期时恢复，用户另行改动的值不覆盖。
"""
import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time


ADDIN='{219180B0-7183-4FE2-B167-4E2BFE534004}'
CURRENT='Software\\SolidWorks\\AddInsStartup\\'+ADDIN
INSTALLED='Software\\SolidWorks\\AddIns\\'+ADDIN
TITLE='3DEXPERIENCE Marketplace'


def _state(reg,key):
    return reg.QueryValueEx(key,'')


@contextlib.contextmanager
def _temporary(reg):
    try:
        with reg.OpenKey(reg.HKEY_LOCAL_MACHINE,INSTALLED)as machine:
            known=reg.QueryValueEx(machine,'Title')[0]==TITLE
        key=reg.OpenKey(reg.HKEY_CURRENT_USER,CURRENT,0,reg.KEY_QUERY_VALUE|reg.KEY_SET_VALUE) if known else None
    except OSError:
        yield False
        return
    if key is None:
        yield False
        return
    with key as opened:
        key=opened
        initial=_state(reg,key)
        if initial!=(1,reg.REG_DWORD):
            yield False
            return
        try:
            reg.SetValueEx(key,'',0,reg.REG_DWORD,0)
            yield True
        finally:
            if _state(reg,key)==(0,reg.REG_DWORD):
                reg.SetValueEx(key,'',0,initial[1],initial[0])
                if _state(reg,key)!=initial:raise OSError('加载项启动状态未恢复')


def _ticks():
    # Windows FILETIME, in units of 100 ns.
    import time
    return time.time_ns()//100+116444736000000000


@contextlib.contextmanager
def guard_exit(paused, *, registry=None):
    """SW 有时会在 ExitApp 时再次写回启动快照。只还原本次临时改动的启动项。"""
    record={}
    if not paused:
        yield record
        return
    if registry is None:
        import winreg as registry
    reg=registry
    with reg.OpenKey(reg.HKEY_LOCAL_MACHINE,INSTALLED)as machine:
        if reg.QueryValueEx(machine,'Title')[0]!=TITLE:
            yield record
            return
    with reg.OpenKey(reg.HKEY_CURRENT_USER,CURRENT,0,reg.KEY_QUERY_VALUE|reg.KEY_SET_VALUE)as key:
        initial=_state(reg,key)
        if initial!=(1,reg.REG_DWORD):
            yield record
            return
        before=reg.QueryInfoKey(key)[2]
        start=_ticks()
        try:
            yield record
        finally:
            if record.get('closed'):
                item=_state(reg,key)
                last=reg.QueryInfoKey(key)[2]
                if (item==(0,reg.REG_DWORD) and last>before and start<=last<=_ticks()
                        and _state(reg,key)==item and reg.QueryInfoKey(key)[2]==last):
                    reg.SetValueEx(key,'',0,initial[1],initial[0])
                    if _state(reg,key)!=initial:raise OSError('退出后加载项启动状态未恢复')
                record['restored']=_state(reg,key)==initial


def _owner():
    import winreg
    # 父进程未接通，本进程不写启动设置。父进程断开管道时立即恢复。
    if sys.stdin.buffer.read(1)!=b'1':return
    done=threading.Event()
    def read():
        try:os.read(0,1)
        finally:done.set()
    threading.Thread(target=read,daemon=True).start()
    with _temporary(winreg)as changed:
        print('paused' if changed else 'original',flush=True)
        if changed:done.wait(45.)
    print('restored',flush=True)


def _allowed(runtime):
    try:
        state=json.loads((runtime/'state.json').read_text(encoding='utf-8-sig'))
        if any(s['state']!='closed' for s in state['sessions'].values()):return False
        if sum(time.time()-f<600 for f in state.get('failures',()))>=2:return False
        return True
    except (OSError,KeyError,ValueError,AttributeError,TypeError):
        return False


@contextlib.contextmanager
def startup(runtime):
    if os.name!='nt' or not _allowed(runtime):
        yield False
        return
    proc=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--guard'],
                           stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                           creationflags=0x08000000)
    try:
        proc.stdin.write(b'1')
        proc.stdin.flush()
        started=proc.stdout.readline().strip()
        if started not in (b'paused',b'original'):raise RuntimeError('启动设置交接未完成')
        yield started==b'paused'
    finally:
        try:
            if proc.poll() is None:
                proc.stdin.write(b'0')
                proc.stdin.flush()
        except BrokenPipeError:
            pass
        proc.stdin.close()
        code=proc.wait(timeout=50)
        confirmation=proc.stdout.read().strip()
        proc.stdout.close()
        proc.stderr.close()
        if code!=0 or confirmation!=b'restored':raise RuntimeError('未能核对临时启动项的恢复状态')


if __name__=='__main__' and sys.argv[1:]==['--guard']:_owner()
