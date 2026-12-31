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


def form_resources(profile, strict):
    """Resolve the exact defaults used by both authoring and acceptance, without writing files."""
    import xml.etree.ElementTree as ET
    require(isinstance(profile,dict),'forms.json 须为对象，请参照 resources/forms.example.json')
    def path(key):
        value=profile.get(key)
        require(isinstance(value,str) and value.strip(),'请在 forms.json 填写 '+key)
        return Path(value).expanduser().resolve()

    root=path('root')
    menu=path('menu') if profile.get('menu') else root
    pattern=profile.get('pattern','A{size}ME')
    require(isinstance(pattern,str) and pattern.count('{size}')==1 and
            not any(c in pattern.replace('{size}','') for c in '{}\\/:*?"<>|'),
            'forms.json 的 pattern 必须含一个 {size}，不带路径或扩展名，例如 A{size}Shop')
    standard=profile.get('standard','drawing.sldstd')
    require(isinstance(standard,str) and Path(standard).name==standard and standard.lower().endswith('.sldstd'),
            '请在 forms.json 的 standard 填写 .sldstd 文件名')
    formats=[pattern.format(size=i)+'.slddrt' for i in range(5)]
    tab=menu/'自定义属性/工艺图属性.drwprp'
    if not tab.is_file():
        tab=root/'自定义属性/工程图属性.drwprp'
    defaults=profile.get('people') or {}
    require(isinstance(defaults,dict),'请按示例将 forms.json 的 people 填为人员字段和默认值')
    people={k:str(defaults.get(k) or '').strip() for k in ROLES}
    required={}
    for n in (4,3):
        stem=pattern.format(size=n)
        doc=root/'文件模板'/(stem+'.drwdot')
        frame=root/'图纸格式'/formats[n]
        required[doc]='文件模板或 pattern'
        required[frame]='图纸格式或 pattern'
        local=menu/'工艺图纸'/(stem+'.DRWDOT')
        linked=menu/'图纸格式'/formats[n]
        if (local.is_file() and linked.is_file() and doc.is_file() and frame.is_file()
                and local.stat().st_mtime_ns>=doc.stat().st_mtime_ns and linked.stat().st_mtime_ns>=frame.stat().st_mtime_ns):
            required[local]='夹具菜单模板'
            required[linked]='夹具菜单图框'
            required[menu/'文档属性'/standard]='同步夹具菜单的文档属性'
    required.update({root/'文档属性'/standard:'standard',tab:'自定义属性',path('part_template'):'part_template',path('material'):'material'})
    if strict:
        errors=[]
        for file,label in required.items():
            try:
                with file.open('rb') as stream:
                    if stream.read(1):
                        continue
            except OSError:
                pass
            errors.append(label+'  '+str(file))
        require(not errors,'以下资源缺失、为空或不可读。请按实际文件名修正 forms.json 或补回文件。\n'+'\n'.join(errors))
    if tab.is_file():
        try:
            controls=ET.parse(tab)
        except (OSError,ET.ParseError,LookupError,ValueError) as e:
            if strict:
                raise SystemExit('无法读取工程图属性页，请检查 .drwprp 和编码  '+str(tab)+'  '+str(e)) from e
        else:
            for item in controls.iter('Control'):
                k=item.get('PropName')
                if k in ROLES and not people[k]:
                    people[k]=(item.get('DefaultValue') or '').strip()
    if strict:
        missing=[k for k in ROLES if not people[k]]
        require(not missing,'请在属性页 DefaultValue 或 forms.json 的 people 补齐 '+'、'.join(missing))
    fixture=dict(shared=str(root),menu=str(menu),pattern=pattern,standard=standard)
    process={**profile,'root':str(root),'menu':str(menu),'tab':tab.name,'properties':str(tab),
             'people':people,'pattern':pattern,'standard':standard,
             'part_template':str(path('part_template')),'material':str(path('material'))}
    return formats,people,fixture,process


def resolve_forms(strict):
    try:
        return form_resources(read(DATA/'forms.json'),strict)
    except (OSError,ValueError,TypeError) as exc:
        raise SystemExit('请检查 '+str(DATA/'forms.json')+' 和本地资源  '+str(exc)) from exc


def setup_forms(settings,enabling):
    formats,people,fixture,process=resolve_forms(enabling)
    if enabling:
        require(Path(settings['codex']).is_file(),'请用 --codex 指定已登录的本机 Codex 可执行文件')
    settings.update(formats=formats,people=people)
    put(FROZEN/'fixture/process-menu.json',fixture)
    put(FROZEN/'forms/profile.json',process)


def check_forms(installed):
    formats,people,fixture,process=resolve_forms(True)
    if installed:
        settings=read(DATA/'settings.json')
        require(settings.get('workerMode')=='local' and Path(settings['codex']).is_file(),
                '请核实正式工位模式和 Codex 路径')
        require(settings.get('formats')==formats and settings.get('people')==people and
                read(FROZEN/'fixture/process-menu.json')==fixture and
                read(FROZEN/'forms/profile.json')==process,
                '本机图框或人员配置已更新，请停止服务、重跑 setup.py 后重启')
        print(json.dumps(dict(formats=formats,people=people),ensure_ascii=False))
    else:
        print('静态检查通过。A4、A3 图纸格式  '+formats[4]+'  '+formats[3])
        print('已核对文件可读性及四项人员默认值。图签链接和原生载入仍须在 SOLIDWORKS 核实。')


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
    mode.add_argument('--check-forms',action='store_true',help='只读检查 A4、A3 图框、材料库和人员默认值')
    mode.add_argument('--check-installed',action='store_true',help='核对当前配置与工作副本')
    mode.add_argument('--enable-codex-workers',action='store_true')
    parser.add_argument('--accept-local-execution',action='store_true')
    args=parser.parse_args()
    if args.check_forms or args.check_installed:
        try:
            check_forms(args.check_installed)
        except (OSError,ValueError,KeyError) as exc:
            raise SystemExit('请检查本机工作站资源并重跑 setup.py  '+str(exc)) from exc
        return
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
