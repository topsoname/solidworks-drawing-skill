"""Exercise the public installer, server and account flow on a disposable checkout."""
from pathlib import Path
import sys
import json
import os
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
from http.cookiejar import CookieJar
from urllib.request import build_opener, HTTPCookieProcessor, Request, ProxyHandler

repo=Path(__file__).resolve().parents[1]


def workspace(base):
    site=base/'workstation'
    def ignore(directory, names):
        return {n for n in names if n in {'__pycache__','frozen','jobs','node_modules','runtime','references','.git'}
                or not (Path(directory)/n).is_dir() and not n.endswith(('.py','.ps1','.md','.mjs','.svg','.css','.html','.cmd','.example.json'))}
    shutil.copytree(repo/'workstation',site,ignore=ignore)
    # Only public sources. No settings, user accounts or company files.
    home=base/'data'
    for skill in ['solidworks-drawing','solidworks-process-drawing','solidworks-fixture-drawing']:
        for f in (repo/'skills'/skill).rglob('*'):
            if (not f.is_file() or f.is_symlink() or f.suffix not in {'.py','.md','.ps1','.cmd','.cs','.psm1'} and
                f.name!='packages.json' and not f.name.endswith('.example.json')):continue
            dest=base/f.relative_to(repo)
            dest.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(f,dest)
    env=dict(os.environ,DRAWING_PORTAL_HOME=str(home),PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',
             PYTHONNOUSERSITE='1',SW_DRAWING_HOME=str(base/'design'),SW_FIXTURE_HOME=str(base/'fixture'),
             SW_PROCESS_HOME=str(base/'process'))
    env.pop('PYTHONPATH',None)
    return site,home,env


def smoke(browser=False):
    with tempfile.TemporaryDirectory(prefix='sw-portal-') as path:
        base=Path(path).resolve()
        site,home,env=workspace(base)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port=sock.getsockname()[1]
        name='qa-'+secrets.token_hex(4)
        def install():
            cp=subprocess.run([sys.executable,'-B','-Xutf8','setup.py','--admin',name,'--port',str(port)],
                cwd=site,env=env,stdout=subprocess.PIPE,encoding='utf8',timeout=60,check=True)
            return cp.stdout
        setup=install()
        password=next(q.split()[-1] for q in setup.splitlines() if q.startswith('初始密码'))
        files=['accounts.json','stations.json','fixture-stations.json','forms.json','cad.json']
        before=[(home/f).read_bytes() for f in files]
        assert '初始密码' not in install()
        assert before==[(home/f).read_bytes() for f in files]
        assert password.encode() not in before[0]
        cfg=json.loads((home/'settings.json').read_text('utf8'))
        assert cfg['workerMode']=='prepare' and not cfg.get('lan')
        assert (site/'frozen/fixture/scripts/engine/common/shop_rules.py').is_file()
        assert (site/'frozen/process/scripts/engine/worker_tasks.py').is_file()
        if os.name=='nt':
            code="""import sys;sys.path.insert(0,'cad');import bridge;bridge.install()
import fixture_source,portal_worker
with fixture_source.fixture_scope():
    import factory_table_pm,factory_profile,factory_holes,fixture_native
    assert fixture_source.template_name(factory_profile) is None
sys.path.insert(0,'frozen/process_lab/rough_unified')
import operations,drawingsw,turnjob,target,trial_native,inspect_stage
"""
            subprocess.run([sys.executable,'-B','-Xutf8','-c',code],cwd=site,env=env,timeout=60,check=True)
        server=subprocess.Popen(['node','server.mjs'],cwd=site,env=env)
        try:
            client=build_opener(ProxyHandler({}),HTTPCookieProcessor(CookieJar()))
            origin='http://127.0.0.1:'+str(port)
            headers={'Origin':origin,'Content-Type':'application/json'}
            def fetch(path,payload=None,raw=False):
                data=None if payload is None else json.dumps(payload).encode()
                with client.open(Request(origin+path,data=data,headers=headers),timeout=5) as r:
                    return r.read() if raw else json.load(r)
            for _ in range(120):
                try:
                    if fetch('/api/health')['ready']:break
                except OSError:pass
                if server.poll() is not None:raise RuntimeError('Workstation stopped')
                time.sleep(.1)
            else:raise RuntimeError('Workstation startup timed out')
            assert b'/app.mjs' in fetch('/',raw=True)
            assert b'fixture' in fetch('/desk.mjs',raw=True)
            auth=fetch('/api/login',dict(name=name,password=password))
            headers['X-RP-Token']=auth['csrf']
            assert auth['user']['name']==name and auth['quota']['prepareOnly']
            state=fetch('/api/status')
            assert state['ready'] and len(state['stations'])==8 and state['quota']['open']
            sample='1. 去毛刺。'
            assert fetch('/api/fixture-technical',dict(text=sample))['text']==sample
            assert fetch('/api/me')['fixtureTechnical']==sample
            assert fetch('/api/logout',{})['ok']
            if browser:
                subprocess.run(['node',str(repo/'tools/check_web.cjs')],env=env,check=True,timeout=90,
                    input=json.dumps(dict(origin=origin,name=name,password=password)).encode('utf8'))
            print('Clean install, repeat setup, native module imports, local login, 5+3 slots and fixture preferences OK')
        finally:
            if server.poll() is None:
                server.terminate()
                server.wait(timeout=15)


if __name__=='__main__':
    smoke('--browser' in sys.argv)
