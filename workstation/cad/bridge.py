"""Portal batch client. One isolated broker and lease per batch, no foreground CAD access."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback
from uuid import uuid4

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
if __name__=='__main__':
    sys.modules['bridge']=sys.modules[__name__]
HOME = Path(os.environ.get('DRAWING_PORTAL_HOME', HERE.parent.with_name('workstation-data'))).resolve(strict=True)
SETTINGS = json.loads((HOME/'settings.json').read_text('utf-8-sig'))
LANE = HOME/'native'/'reader'
os.environ['SW_PROCESS_HOME'] = str(LANE)
LANE.mkdir(parents=True, exist_ok=True)


def apply_cad_settings():
    # Explicit local application/template overrides, independent of design-side approvals.
    prefs=HOME/'cad.json'
    if not prefs.is_file():return
    opts=json.loads(prefs.read_text('utf-8-sig'))
    allowed={'solidworks','template','part_template','frame','standard','language','views'}
    if not isinstance(opts,dict) or not set(opts)<=allowed:
        raise ValueError('请检查 cad.json 的本机 CAD 配置')
    path=LANE/'settings.json'
    if not path.exists() or json.loads(path.read_text('utf-8-sig'))!=opts:
        tmp=LANE/(uuid4().hex+'.tmp')
        tmp.write_text(json.dumps(opts,ensure_ascii=False),'utf8')
        tmp.replace(path)


def install():
    """Use a private snapshot of the active process skill without modifying its files."""
    apply_cad_settings()
    origin = Path(SETTINGS['skill']).resolve(strict=True)
    tree = origin/'scripts'/'engine'
    h = hashlib.sha256(Path(__file__).read_bytes() + str(HERE).encode())
    for p in sorted(tree.rglob('*')):
        if p.is_file() and '__pycache__' not in p.parts and p.suffix.lower() in ('.py','.ps1','.json','.psm1'):
            h.update(str(p.relative_to(tree)).encode())
            h.update(p.read_bytes())
    dest = HOME/'driver'/h.hexdigest()[:16]
    if not dest.exists():
        staging = dest.with_name(uuid4().hex)
        shutil.copytree(origin, staging, ignore=shutil.ignore_patterns('__pycache__','*.pyc','.git'))
        file = staging/'scripts/engine/worker_tasks.py'
        marker = '    if action=="sample":'
        t = file.read_text('utf8')
        if t.count(marker) != 1:
            raise ValueError('工艺入口版本已变化，需要重新核对只读接口')
        extra = '''    if action=="views" and req.get("mode")=="portal":
        import sys
        sys.path.insert(0, %r)
        import portal_worker
        report.update(portal_worker.run(req, api))
    elif action=="views" and req.get("mode")=="station_job":
        import sys
        sys.path.insert(0, %r)
        import draw_worker
        report.update(draw_worker.run(req, api))
    elif action=="sample":''' % (str(HERE),str(HERE))
        file.write_text(t.replace(marker, extra), 'utf8')
        try:
            staging.rename(dest)
        except FileExistsError:
            if not (dest/'scripts/engine/worker_tasks.py').is_file():
                raise
    eng = dest/'scripts/engine'
    sys.path[:0] = [str(eng), str(eng.parent)]


def read(path):
    return json.loads(path.read_text('utf-8-sig'))


def journal_ack(seen):
    # With a second 2021 instance only the new blank worker may have this warning.
    import ctypes as C
    import ctypes.wintypes as W
    state = read(LANE/'broker/runtime/state.json')
    lease = read(LANE/'worker/.sw-broker/lease.json')
    binding = read(LANE/'worker/.sw-broker/session.json')
    session = state['sessions'][state['leases'][lease['lease_id']]['session_id']]
    if (session['state'] != 'starting' or not session['initialized'] or session.get('documents')
        or session['lease_id'] != lease['lease_id'] or lease['owner'] != state['leases'][lease['lease_id']]['owner']
        or not lease['owner'].startswith('turret_') or Path(lease['workroot']).resolve() != LANE/'worker'
        or session['binding']['pid'] != binding['pid'] or not binding['desktop'].startswith('SW2021_')
        or binding['desktop'] != session['binding']['desktop']):
        return False
    u = C.windll.user32
    u.OpenDesktopW.restype = W.HANDLE
    u.GetThreadDesktop.restype = W.HANDLE
    u.GetParent.restype = W.HANDLE
    u.GetWindowTextW.argtypes = [W.HWND,W.LPWSTR,C.c_int]
    u.GetClassNameW.argtypes = [W.HWND,W.LPWSTR,C.c_int]
    fd = u.OpenDesktopW(binding['desktop'], 0, 0, 0x41)
    if not fd:
        return False
    old = u.GetThreadDesktop(C.windll.kernel32.GetCurrentThreadId())
    callback = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    found = []
    @callback
    def collect(hwnd, parent):
        pid = W.DWORD()
        u.GetWindowThreadProcessId(hwnd, C.byref(pid))
        if pid.value == binding['pid'] and u.IsWindowVisible(hwnd):
            val = C.create_unicode_buffer(512)
            u.GetClassNameW(hwnd, val, 512)
            kind = val.value
            u.GetWindowTextW(hwnd, val, 512)
            if kind in ('#32770','Static','Button'):
                found.append((hwnd, parent, kind, val.value))
            if not parent and kind == '#32770':
                u.EnumChildWindows(hwnd, collect, hwnd)
        return True
    try:
        if not u.SetThreadDesktop(W.HANDLE(fd)):
            return False
        u.EnumDesktopWindows(W.HANDLE(fd), collect, 0)
        dialogs = [i for i,p,c,t in found if not p and c=='#32770']
        if len(dialogs) != 1 or (dialogs[0],0,'#32770','SOLIDWORKS') not in found:
            return False
        h = dialogs[0]
        buttons = [(i,t) for i,p,c,t in found if p==h and c=='Button']
        signature=(lease['lease_id'],h,tuple(buttons))
        if signature in seen:
            return False
        # Never change the add-in preference. Only continue the unchanged add-in on this new desktop.
        for addin in ('SOLIDWORKS CAM 2021','FeatureWorks'):
            if [name for _,name in buttons]!=[f'是，继续加载 {addin}(&Y)',f'否，禁用 {addin}(&N)。']:
                continue
            from sessions import current
            owned,status=current(lease)
            yes=buttons[0][0]
            pid=W.DWORD()
            u.GetWindowThreadProcessId(yes,C.byref(pid))
            if (status=='active' and owned['state']=='starting' and not owned.get('documents')
                    and owned['binding']==binding and pid.value==binding['pid']
                    and u.IsChild(h,yes) and u.IsWindowEnabled(yes) and u.IsWindowVisible(yes)
                    and u.PostMessageW(yes,0xF5,0,0)):
                seen.add(signature)
                with (LANE/'startup.jsonl').open('a',encoding='utf8') as f:
                    f.write(json.dumps(dict(at=time.time(),pid=pid.value,continued=addin))+'\n')
                return True
            return False
        if [t for i,p,c,t in found if p==h and c=='Static' and t] != [
                '无法生成日志文件。自动恢复将不可使用。另外一个 SOLIDWORKS 程序可能已经在此机器上运行中。']:
            return False
        if len(buttons) != 1 or buttons[0][1] != '确定':
            return False
        b = buttons[0][0]
        ident = u.GetDlgCtrlID(b)
        if (ident in (1,2) and u.GetParent(b)==h and u.IsWindowEnabled(b)
            and lease['lease_id']==read(LANE/'worker/.sw-broker/lease.json')['lease_id']):
            if u.PostMessageW(h,273,ident,b):
                seen.add(signature)
                return True
        return False
    finally:
        u.SetThreadDesktop(W.HANDLE(old))
        u.CloseDesktop(W.HANDLE(fd))


def watch(stop):
    seen=set()
    while not stop.wait(.75):
        try:
            journal_ack(seen)
        except (KeyError, OSError, ValueError, TypeError, AttributeError):
            pass


def main():
    import capacity
    if sys.argv[1]=='--park':
        install()
        import sessions
        capacity.park('reader',sys.argv[2],sessions.close,sessions.occupied)
        return
    manifest = Path(sys.argv[1]).resolve(strict=True)
    if not manifest.is_relative_to(HOME) or manifest.suffix != '.json':
        raise ValueError('任务单路径无效')
    batch = read(manifest)
    if not 1 <= len(batch) <= 5:
        raise ValueError('每批最多五件')
    for item in batch:
        model_only=item.get('fixture') is True and item['op']=='inspect'
        fields=('drawing','out') if item['op']=='technical' else ('part','out') if model_only else ('part','drawing','out')
        if item['op'] not in ('inspect','verify','technical') or not all(
                Path(item[k]).resolve().is_relative_to(HOME) for k in fields):
            raise ValueError('任务范围无效')
    install()
    import sessions
    def check():
        if manifest.with_suffix('.stop').exists():
            raise RuntimeError('已停止本次读取')
    with capacity.access('reader',LANE,'reader',check,sessions.close,sessions.occupied),sessions.reader(watch,check):
        for i, item in enumerate(batch):
            check()
            print('SCAN',i,flush=True)
            target = Path(item['out'])
            target.mkdir(exist_ok=True,parents=True)
            _,report = sessions.work(check,mode='portal',job=item)
            if item['op']=='technical' and report.get('ok'):
                report.update(read(target/'notes.json'))
            with (target/'scan.json').open('x',encoding='utf8') as f:
                json.dump(report,f,ensure_ascii=False,allow_nan=False)
            print('READ',i,report.get('ok'),flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        traceback.print_exc()
        for name in ('task-err.txt','task-out.txt'):
            path = LANE/'worker'/name
            if path.is_file():
                print(path.read_text('utf-8-sig',errors='replace')[-1600:],file=sys.stderr)
        sys.exit(1)
