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


def check_forms(site,home,env):
    """Only the disposable checkout is used. No CAD or agent is launched."""
    root=home/'sample forms'
    def save(path,body='fixture'):
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(body,encoding='utf8')
    def check(ok):
        q=subprocess.run([sys.executable,'-B','-Xutf8','setup.py','--check-forms'],cwd=site,
                         env=env,capture_output=True,encoding='utf8',timeout=25)
        assert (q.returncode==0)==ok,(q.stdout,q.stderr)
        return q.stdout+q.stderr
    config=json.loads((home/'forms.json').read_text('utf8'))
    config.update(root=str(root),pattern='Studio-A{size}',material=str(root/'demo.sldmat'),
                  part_template=str(root/'blank.prtdot'))
    save(home/'forms.json',json.dumps(config))
    assert 'Studio-A3' in check(False)
    for n in (3,4):
        save(root/'图纸格式'/f'Studio-A{n}.slddrt')
        save(root/'文件模板'/f'Studio-A{n}.drwdot')
    save(root/'文档属性'/config['standard'])
    save(Path(config['material']))
    save(Path(config['part_template']))
    tab=root/'自定义属性/工程图属性.drwprp'
    save(tab,'<Controls/>')
    assert '批准人员' in check(False)
    save(tab,'<Controls>'+''.join(f'<Control PropName="{k}" DefaultValue="Example" />'
                                 for k in config['people'])+'</Controls>')
    assert 'Studio-A4.slddrt' in check(True)
    # Build only the local resource metadata. The disposable server is already stopped.
    code="""import json,sys,setup
s=setup.read(setup.DATA/'settings.json')
s.update(workerMode='local',codex=sys.executable)
setup.setup_forms(s,True)
setup.put(setup.DATA/'settings.json',s)
"""
    subprocess.run([sys.executable,'-B','-Xutf8','-c',code],cwd=site,env=env,check=True,timeout=20)
    test="""import assert from 'node:assert/strict';
import {readFile,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {checkForms} from './lib/form-check.mjs';
const home=process.env.DRAWING_PORTAL_HOME;
const cfg=JSON.parse(await readFile(join(home,'settings.json'),'utf8'));
const path=join(home,'forms.json');
const original=await readFile(path,'utf8');
const next=JSON.parse(original);
assert.equal(cfg.formats[4],'Studio-A4.slddrt');
await checkForms(cfg,home);
const log=console.error;
console.error=()=>{};
try{
  next.people['设计人员']='Changed';
  await writeFile(path,JSON.stringify(next));
  await assert.rejects(checkForms(cfg,home),e=>e.status===503&&!e.message.includes(home));
  await checkForms({...cfg,workerMode:'prepare'},home);
  await writeFile(path,original);
  const stale={...cfg,people:{}};
  await assert.rejects(checkForms(stale,home),e=>e.status===503);
  await checkForms(cfg,home);
}finally{ console.error=log; }
"""
    subprocess.run(['node','--input-type=module'],input=test.encode(),cwd=site,env=env,check=True,timeout=70)
    print('Custom sheet names, missing resources, sign-off fields and stale configuration OK')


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
import fixture_source,portal_worker,rough_iso,rough_ink
from annotation_ink import arrow_line_contacts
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
        check_forms(site,home,env)


if __name__=='__main__':
    smoke('--browser' in sys.argv)
