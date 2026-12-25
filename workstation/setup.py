"""Build the workstation from checked-out source only. Never load another installation."""
from argparse import ArgumentParser
from pathlib import Path
from uuid import uuid4
import json
import os
import re
import secrets
import shutil
import subprocess
import sys

SITE = Path(__file__).resolve().parent
DATA = Path(os.environ.get('DRAWING_PORTAL_HOME') or SITE.with_name('workstation-data')).expanduser().resolve()
SOURCE = SITE.parent/'skills'
FROZEN = SITE/'frozen'
ROLES = ('设计人员','工艺人员','标准化人员','批准人员')
EMPTY = dict(version=1, scopes={}, parts={})


def read(path):
    return json.loads(Path(path).read_text('utf-8-sig'))


def put(path, data, *, fresh=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if fresh and path.exists():
        return
    scratch = path.with_name(uuid4().hex+'.tmp')
    with scratch.open('x',encoding='utf8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
    os.replace(scratch,path)


def require(ok,reason):
    if not ok:
        raise SystemExit(reason)


def copy_source(src, dest):
    # Never clone datasets, local settings, environments, credentials or CAD assets.
    for f in src.rglob('*'):
        rel=f.relative_to(src)
        if (f.is_symlink() or not f.is_file() or any(x.startswith('.') or x in
                {'__pycache__','runtime','jobs','history','reports','libs','node_modules'} for x in rel.parts)):
            continue
        if f.suffix.lower() not in {'.md','.py','.ps1','.psm1','.cs','.cmd','.yaml'} and f.name!='packages.json':
            continue
        out=dest/rel
        out.parent.mkdir(parents=True,exist_ok=True)
        if not out.is_file() or f.read_bytes()!=out.read_bytes():
            shutil.copyfile(f,out)


def assemble():
    design=SOURCE/'solidworks-drawing/scripts/engine'
    process=SOURCE/'solidworks-process-drawing'
    fixture=SOURCE/'solidworks-fixture-drawing'
    for p in (design/'shop_rules.py',process/'scripts/engine/worker_tasks.py',
              fixture/'scripts/engine/factory_table_pm.py',SITE/'resources/rough_unified/operations.py'):
        require(p.is_file(),'源码不完整，请解压整个仓库。缺少 '+str(p))
    copy_source(process,FROZEN/'process')
    copy_source(fixture,FROZEN/'fixture')
    copy_source(design,FROZEN/'fixture/scripts/engine/common')
    copy_source(design,FROZEN/'rev16')
    copy_source(SITE/'resources/rough_unified',FROZEN/'process_lab/rough_unified')
    shutil.copyfile(process/'AGENTS.md',FROZEN/'制图规则.md')
    put(FROZEN/'rules.json',EMPTY,fresh=True)
    put(FROZEN/'fixture/rules.json',read(fixture/'references/rules.example.json'),fresh=True)
    put(DATA/'forms.json',read(SITE/'resources/forms.example.json'),fresh=True)
    put(DATA/'cad.json',{},fresh=True)


def user(name,role):
    require(0<len(name)<=60 and name.isprintable(),'用户名长度为 1 至 60 个可见字符')
    account_file=DATA/'accounts.json'
    existing=read(account_file) if account_file.is_file() else []
    require(not any(x['name']==name for x in existing),'已有同名账号，未修改')
    password=secrets.token_urlsafe(18)
    salt=secrets.token_hex(16)
    # Use the production verifier to create hashes on every platform. No secret in argv.
    code="""import {accountHash} from './lib/access.mjs';
let value='';for await (const s of process.stdin)value+=s;
process.stdout.write(await accountHash(value,process.argv[1]));"""
    digest=subprocess.run([node,'--input-type=module','-e',code,salt],input=password,text=True,
                          cwd=SITE,capture_output=True,check=True,timeout=20).stdout
    require(re.fullmatch('[a-f0-9]{128}',digest),'无法建立本机账号')
    existing.append(dict(id=secrets.token_hex(12),role=role,name=name,salt=salt,hash=digest))
    put(account_file,existing)
    print('本机账号  '+name)
    print('初始密码  '+password)
    print('请现在保管好密码，重新安装不会重新显示。')


def setup_forms(settings, enabling):
    profile=read(DATA/'forms.json')
    root=Path(profile['root']).expanduser().resolve()
    menu=Path(profile.get('menu') or root).expanduser().resolve()
    pattern=profile.get('pattern','A{size}ME')
    require(pattern.count('{size}')==1 and not any(c in pattern.replace('{size}','') for c in '{}\\/:'),
            '图幅文件名应包含一个 {size}')
    standard=profile.get('standard','drawing.sldstd')
    require(Path(standard).name==standard and standard.lower().endswith('.sldstd'),'请核实文档属性文件名')
    settings['formats']=[pattern.format(size=i)+'.slddrt' for i in range(5)]
    tab=menu/'自定义属性/工艺图属性.drwprp'
    if not tab.is_file():
        tab=root/'自定义属性/工程图属性.drwprp'
    people={k:str((profile.get('people') or {}).get(k) or '').strip() for k in ROLES}
    if tab.is_file():
        import xml.etree.ElementTree as ET
        for item in ET.parse(tab).iter('Control'):
            k=item.get('PropName')
            if k in ROLES and not people[k]:
                people[k]=(item.get('DefaultValue') or '').strip()
    if enabling:
        for n in (4,3):
            stem=pattern.format(size=n)
            for file in (root/'文件模板'/(stem+'.drwdot'),root/'图纸格式'/(stem+'.slddrt'),
                         root/'文档属性'/standard,tab,Path(profile['part_template']),Path(profile['material'])):
                require(file.is_file(),'请在 '+str(DATA/'forms.json')+' 指定可用的本地图纸资源，缺少 '+str(file))
        require(all(people.values()),'请先在本机属性页或 forms.json 中配置实际签署人员')
        require(Path(settings['codex']).is_file(),'请用 --codex 指定已登录的本机 Codex 可执行文件')
    settings['people']=people
    put(FROZEN/'fixture/process-menu.json',dict(shared=str(root),menu=str(menu),pattern=pattern,standard=standard))
    put(FROZEN/'forms/profile.json',{**profile,'root':str(root),'menu':str(menu),'tab':tab.name,
                                    'properties':str(tab),'people':people,'pattern':pattern,'standard':standard})


def enable(args,cfg):
    if args.prepare:
        cfg['workerMode']='prepare'
    if args.codex:
        cfg['codex']=str(Path(args.codex).expanduser().resolve(strict=True))
    if args.enable_codex_workers:
        require(os.name=='nt','正式工位需 Windows 和 SOLIDWORKS')
        require(args.accept_local_execution,
                '正式工位将以当前 Windows 用户权限执行 AI 生成的本机代码，工单和预览会由所配置的模型服务处理。'
                '仅允许在受控、已授权的专用环境中运行。确认后加 --accept-local-execution。')
        cfg['workerMode']='local'
    setup_forms(cfg,cfg.get('workerMode')=='local')


def main():
    global node
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--admin',default='admin')
    parser.add_argument('--port',type=int)
    parser.add_argument('--add-user',metavar='NAME')
    parser.add_argument('--codex')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--prepare',action='store_true')
    mode.add_argument('--enable-codex-workers',action='store_true')
    parser.add_argument('--accept-local-execution',action='store_true')
    args=parser.parse_args()
    node=shutil.which('node')
    require(node and int(subprocess.check_output([node,'-p','process.versions.node.split(".")[0]'],text=True))>=24,
            '需要 Node.js 24 或更高版本。请安装后重新打开终端。')
    require(not DATA.is_relative_to(SITE) and not SITE.is_relative_to(DATA),'数据区必须与网页源码分开存放')
    DATA.mkdir(parents=True,exist_ok=True)
    path=DATA/'settings.json'
    if args.add_user:
        require(path.is_file() and (DATA/'accounts.json').is_file(),'请先初始化工作站')
        user(args.add_user.strip(),'user')
        return
    if path.is_file():
        cfg=read(path)
        require(cfg.get('publicSetup')==1,'检测到其他安装的配置。请用 DRAWING_PORTAL_HOME 指定新的空目录。')
    else:
        require(not any(p.name in {'accounts.json','portal.sqlite','stations.json','fixture-stations.json'} for p in DATA.iterdir()),
                '检测到已有账号或工单，请选择独立目录')
        cfg=dict(publicSetup=1,port=8787,parallel=5,parent=str(uuid4()),projectId=str(uuid4()),
                 workerMode='prepare',codex='',outputRoot=str(DATA/'output/工艺图'),lan=None)
    cfg.update(station=str(SITE),skill=str(FROZEN/'process'),snapshot='public-source',
               node=node,python=sys.executable,nativePython=sys.executable)
    if args.port is not None:
        require(1024<=args.port<=65535,'端口应在 1024 至 65535 之间')
        cfg['port']=args.port
    assemble()
    enable(args,cfg)
    for folder in [SITE/'jobs',SITE/'references',Path(cfg['outputRoot']),Path(cfg['outputRoot']).with_name('夹具图'),DATA/'checks']:
        folder.mkdir(parents=True,exist_ok=True)
    def slot(no,group):
        return dict(no=no,group=group,name=('夹具 ' if group=='fixture' else '工序 ')+str(no if no<6 else no-5),id=str(uuid4()))
    put(DATA/'stations.json',[slot(i,'rough') for i in range(1,6)],fresh=True)
    put(DATA/'fixture-stations.json',dict(projectId=cfg['projectId'],parent=str(uuid4()),
        workers=[slot(i,'fixture')for i in range(6,9)]),fresh=True)
    if not (DATA/'accounts.json').is_file():
        user(args.admin.strip(),'admin')
    put(path,cfg)
    print('数据目录  '+str(DATA))
    print('运行方式  '+('本机预检和工单下载' if cfg['workerMode']=='prepare' else '本机工位'))
    print('运行 node workstation/server.mjs 后访问 http://127.0.0.1:'+str(cfg['port']))


if __name__=='__main__':
    main()
