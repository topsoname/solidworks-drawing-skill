"""Command line and drag-and-drop entry point. Everything sensitive stays local."""
import argparse
import importlib
import json
import os
from pathlib import Path
import sys
import time
from uuid import uuid4

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'engine'),str(HERE)]
sys.dont_write_bytecode=True
if sys.version_info < (3,10):
    raise SystemExit('Please run start.cmd or use Python 3.10+')
from turret_delivery import ROOT, CONFIG, TEMPLATES, HOST, OPTIONS, check_paths, validate_options
from drawing_delivery import ensure


def pick(title,extension):
    import win32gui
    try:
        path,_,_=win32gui.GetOpenFileNameW(
            Title=title,Filter=f"{extension} (*.{extension})\0*.{extension}\0\0",
            Flags=0x00001000|0x00000800|0x00000008|0x00080000)
        return Path(path).resolve()
    except Exception as exc:
        if getattr(exc,'winerror',None)==0 or (exc.args and exc.args[0]==0):
            raise KeyboardInterrupt from exc
        raise


def setup(options):
    data=dict(OPTIONS)
    for key,value in options.items():
        if value is None:continue
        if value=='-':
            data.pop(key,None)
        elif key=='language':data[key]=value
        else:
            p=Path(value).expanduser().resolve(strict=True)
            ensure(p.is_file(),f'需要本地文件 {p}')
            data[key]=str(p)
    validate_options(data)
    ROOT.mkdir(parents=True,exist_ok=True)
    tmp=ROOT/('settings-'+uuid4().hex+'.tmp')
    tmp.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
    os.replace(tmp,CONFIG)
    import turret_delivery as settings
    importlib.reload(settings)
    return settings


def doctor(sample=False,interactive=False):
    import turret_delivery as settings
    if os.name!='nt' or sys.maxsize<=2**32:
        print('原生绘图使用 Windows x64。离线自检可用 python run.py demo')
        return 2
    missing=[]
    for package in ('pythoncom','win32gui','win32com.client.dynamic','numpy'):
        try:importlib.import_module(package)
        except ImportError:missing.append(package)
    if missing:
        print('请使用 start.cmd 自动准备依赖。缺少 '+'、'.join(missing))
        return 2
    if interactive:
        if not settings.HOST.is_file():
            settings=setup({'solidworks':pick('选择 SOLIDWORKS 主程序 SLDWORKS.exe','exe')})
        if not settings.TEMPLATES.template or not settings.TEMPLATES.template.is_file():
            settings=setup({'template':pick('请选择空白 A0 横向第一角工程图模板','drwdot')})
        if sample and (not settings.TEMPLATES.part_template or not settings.TEMPLATES.part_template.is_file()):
            settings=setup({'part_template':pick('请选择示例使用的零件模板','prtdot')})
    errors=settings.check_paths(sample=sample)
    if not interactive or errors:
        print('SOLIDWORKS ',settings.HOST)
        print('工程图模板 ',settings.TEMPLATES.template)
        print('本地目录   ',settings.ROOT)
    if errors:
        for item in errors:print(' •',item)
        return 2
    if not interactive:print('文件和依赖齐全。未启动 CAD。')
    return 0


def result(job):
    if job is None:
        print('没有匹配的本地核验结果。')
        return 2
    tm=job['timing']
    title='工艺待审' if job['draft'] else '已按核准依据核验'
    print('复用' if job['cached'] else '出图',title,
          f"{job['bindings']} 项关联  {tm['total_seconds']:.1f} 秒")
    report=ROOT/'history/runs'/job['key']/'plan.json'
    if report.is_file():
        trace=json.loads(report.read_text('utf8')).get('loop')
        if trace:
            print(f"排版保留 {trace['accepted']} 轮调整，剩余读图问题 {len(trace['remaining'])} 项")
    print(job['drawing'])
    queue=report.with_name('review.json')
    if queue.is_file():
        summary=json.loads(queue.read_text('utf8'))
        if summary['count']:
            print('AI 复核',summary['count'],'项',queue)
    elif job['issues']:
        print('待核实',len(job['issues']),'项。详见',report.parent)
    return 3 if job['draft'] else 4 if tm['within_target'] is False else 0


def print_scope(report):
    print('本次检查', '、'.join(report['scope']['checked']))
    for size in report['sizes']:
        print(size['label'], f"{size['mm']:g} mm", '已关联' if size['matches'] else '未核实')
    print('专项待处理',len(report['issues']),'项。'+report['scope']['limit'])


def reproduce(out=None,case='plate'):
    from desktop_tasks import owned_session,run_task
    from turret_cli import run
    from sample_part import EXPECTED, verify_readback
    count,sample_diameter,pitch,_,_=EXPECTED[case]
    from zipfile import ZipFile
    key='Practice-'+uuid4().hex[:8]
    model=ROOT/'sample'/(key+'.SLDPRT')
    target=Path(out) if out else ROOT/'examples'/key
    started=time.perf_counter()
    with owned_session() as owner:
        _,part=run_task('sample',owner=owner,output=str(model),case=case)
        job=run(model,out=target,session=owner)
        info=ROOT/'history/runs'/job['key']
        plan=json.loads((info/'plan.json').read_text('utf8'))
        inv=plan['inventory']
        ensure(inv['holes']==part['openings']==count and inv['rings']==1 and
               not any(inv[k] for k in ('absent','duplicates','rings_left','rings_extra')),
               '示例孔系覆盖不完整')
        ensure(len(plan['groups'])==1 and len(plan['groups'][0][1])==inv['holes'],
               '需要对整组同规格孔合标')
        dims=plan['dimensions']
        ensure(all(sum(kind=='d' and abs(value-d)<.001 for _,_,kind,value in dims)==1
                   for d in [sample_diameter,pitch]),'孔径或分布圆未独立量取')
        for name in ('saved.json','portable.json'):
            verified=verify_readback(case,json.loads((info/name).read_text('utf8')))
        ensure(plan['loop']['stop']=='stable' and not plan['loop']['remaining'],'排版仍有待处理项')
        with ZipFile(job['archive']) as package:
            ensure(len(package.namelist())==2 and not package.testzip(),'交付包内容或校验失败')
        report,review=run_task('audit',owner=owner,part=str(job['model']),document=str(job['drawing']))
        print_scope(review)
        if case=='flange':
            ensure({r['role']:r['mm'] for r in review['sizes']} ==
                   {'outside':156.,'inside':64.,'thickness':22.},
                   f'平法兰总尺寸未纳入检查，请查看 {report}')
        ensure(not review['issues'] and len(review['bores']['pitch_circles'])==1
               and review['bores']['pitch_circles'][0]['status']=='keep',
               f'独立读回还有待确认问题，请查看 {report}')
    print(f"虚构件专项复核完成。含启动、出图、复开和审查共 {time.perf_counter()-started:.1f} 秒。")
    print(job['drawing'])
    print(case, json.dumps(verified,ensure_ascii=False))
    pending=json.loads((info/'review.json').read_text('utf8'))['tasks']
    print('另有制图待审',len(pending),'项',info/'review.json')
    for task in pending:
        print(' •',task['reason'])
    print('练习图保留工艺待审状态，不可直接投产。')
    return 0


def parse(argv):
    parser=argparse.ArgumentParser(description='把 SLDPRT 拖到 start.cmd，或使用以下命令')
    p=parser.add_subparsers(dest='action')
    p.add_parser('demo',help='演示孔标注审查和尺寸链排版，不需要 CAD')
    p.add_parser('doctor',help='检查运行环境，不启动 CAD').add_argument('--sample',action='store_true')
    sample=p.add_parser('reproduce',help='创建虚拟零件，原生出图，双复开和独立审查')
    sample.add_argument('--out',type=Path)
    sample.add_argument('--case',choices=('plate','flange','interrupted'),default='plate')
    q=p.add_parser('setup',help='保存本机配置。单项传 - 恢复自动选择')
    q.add_argument('--sw',dest='solidworks')
    for name in ('template','part-template','frame','standard','plan','language'):
        q.add_argument('--'+name)
    for name,desc in [('audit','只读复核工程图'),('register','登记经用户核准的同族图'),('assembly','分析装配接口')]:
        q=p.add_parser(name,help=desc)
        q.add_argument('model',type=Path)
        q.add_argument('document',type=Path)
        if name=='register':q.add_argument('--approved',action='store_true',required=True)
        if name=='assembly':
            q.add_argument('--instance')
            q.add_argument('--fresh',action='store_true')
    q=p.add_parser('step',help='可选 OCP 只读预判，支持一批单实体 STEP，无需启动 CAD')
    q.add_argument('models',nargs='+',type=Path)
    q.add_argument('--details',action='store_true',help='显示本地几何明细，含敏感尺寸')
    projections=q.add_mutually_exclusive_group()
    projections.add_argument('--views',help='用逗号分隔视图代号，自动抽查实体分层，如 U,F,R')
    projections.add_argument('--view-checks',type=Path,help='单件视图探针和要素线型核对 JSON')
    q=p.add_parser('inspect',help='只读提取本件几何、孔口和候选基准，不创建工程图')
    q.add_argument('model',type=Path,nargs='+')
    q.add_argument('--assembly',type=Path,help='从同一装配会话提取配合和目标零件信息')
    q.add_argument('--instance',action='append',help='多件时依次重复 --instance，唯一实例可填 -')
    q.add_argument('--fresh',action='store_true',help='忽略已有只读分析')
    q=p.add_parser('fit',help='离线复算 GB/T 1800.2-2020 的常用孔、轴公差和配合')
    q.add_argument('nominal',type=float,help='公称尺寸 mm')
    q.add_argument('designation',nargs='+',help='孔、轴或孔/轴配合代号，保留大小写')
    q=p.add_parser('rules',help='读取本机规则，保存已确认的规则或本件决定')
    q.add_argument('--scope')
    q.add_argument('--model',type=Path)
    q.add_argument('--config')
    q.add_argument('--input',type=Path)
    mode=q.add_mutually_exclusive_group()
    mode.add_argument('--approved',action='store_true')
    mode.add_argument('--derived',action='store_true')
    q=p.add_parser('draw',aliases=['loop'],help='自动规划、出图、自查、修复和原生复核')
    q.add_argument('model',type=Path,nargs='+')
    q.add_argument('--out',type=Path)
    q.add_argument('--drawing',type=Path,help='仅明确许可的已登记同族件')
    q.add_argument('--cache-only',action='store_true')
    q.add_argument('--assembly',type=Path)
    q.add_argument('--instance',action='append',help='多件时依次重复 --instance，唯一实例可填 -')
    q.add_argument('--scope')
    p.add_parser('status',help='显示本地调度状态')
    p.add_parser('stop',help='停止本地空闲调度器')
    return parser.parse_args(argv)


def direct_answer(previous):
    """Only collect this part's explicit answers. Leave inference to the Skill."""
    from shop_rules import FIELDS,MACHINING
    answer=dict(previous)
    if type(answer.get('machining_link')) is not bool:
        choice=input('标注是否随加工内容变化？请输入 是 或 否，暂不确定请按回车。 ').strip().lower()
        if choice not in ('是','否','y','n'):return
        answer['machining_link']=choice in ('是','y')
    questions=[]
    if answer['machining_link']:
        questions.extend(zip(MACHINING,('本件的哪些标注随加工内容变化，具体如何变化',
                                      '本件的加工内容、加工面和未加工范围，以及识别依据',
                                      '本件的重要加工面和判定依据')))
    questions.extend(zip(FIELDS,('实际基准与顺序','配合与精度等级','形位公差与基准引用','孔组位置度','粗糙度 Ra')))
    for key,label in questions:
        if answer.get(key):continue
        suffix=' ' if key in MACHINING else '（含单位，确无要求可写不适用） '
        value=input(label+suffix).strip()
        if not value:return
        answer[key]=value
    return answer


def execute(argv=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    interactive=not argv or argv[0].lower().endswith('.sldprt')
    if interactive:
        if doctor(interactive=True):return 1
        models=argv or [str(pick('选择要出工程图的三维零件','SLDPRT'))]
        assemblies=[p for p in models if str(p).lower().endswith('.sldasm')]
        parts=[p for p in models if p not in assemblies]
        ensure(len(assemblies)<=1 and parts,'请选择零件及可选的一个装配体')
        argv=['draw',*map(str,parts)]
        if assemblies:argv+=['--assembly',str(assemblies[0])]
    args=parse(argv)
    cmd=args.action
    if cmd=='step':
        from step_preflight import command
        views=None
        if args.views is not None:
            views={k.strip().upper():{} for k in args.views.split(',')}
        if args.view_checks is not None:
            if len(args.models)!=1:return 2
            try:
                views=json.loads(args.view_checks.read_text('utf-8-sig'))
            except (OSError,ValueError):
                print('无法读取本地投影检查项',file=sys.stderr)
                return 2
            if not isinstance(views,dict) or not views:return 2
        return command(args.models,args.details,views=views)
    if cmd=='fit':
        from fit_standard import assess
        print(json.dumps([assess(args.nominal,code) for code in args.designation],ensure_ascii=False,indent=2))
        return 0
    if cmd=='rules':
        from shop_rules import status,save
        if args.input:
            ensure(args.model and args.scope,'写入本地规则需要范围与零件')
            payload=json.loads(args.input.read_text('utf-8-sig'))
            state=save(args.scope,args.model,payload,approved=args.approved,derived=args.derived)
        else:
            state=status(args.scope,args.model,args.config)
        print(json.dumps(state,indent=2,ensure_ascii=False))
        return 0
    if cmd=='inspect':
        from desktop_tasks import run_task,assembly_reports,lazy_session
        if args.instance and not args.assembly:raise ValueError('请指定装配文件')
        with lazy_session() as owner:
            if args.assembly:
                jobs=assembly_reports(args.model,args.assembly,instances=args.instance,
                                      owner=owner,fresh=args.fresh)
            else:
                jobs=(run_task('inspect',owner=owner,part=str(model.resolve(strict=True)),
                               fresh=args.fresh) for model in args.model)
            for model,(path,payload) in zip(args.model,jobs):
                report=payload['brief'] if args.assembly else payload
                print('仅分析，未创建或改动标注。',model.name,report['config'],path)
                if report['ai_review']['count']:print('AI 复核',report['ai_review']['count'],'项')
        return 0
    if cmd=='setup':
        config=setup({k:v for k,v in vars(args).items() if k!='action'})
        print(config.CONFIG)
        return doctor()
    if cmd=='demo':
        from loop_example import example
        return example()
    if cmd=='doctor':return doctor(args.sample)
    if cmd in ('status','stop'):
        from deliver_turret import invoke,SETTINGS
        if not SETTINGS.exists():
            print('尚无运行中的本地任务。')
            return 0
        data=invoke('status' if cmd=='status' else 'stop-service')
        print(json.dumps([s['state'] for s in data.get('sessions',[])] if cmd=='status'
                         else data,ensure_ascii=False))
        return 0
    if cmd=='reproduce':
        if doctor(sample=True):return 2
        return reproduce(args.out,args.case)
    if cmd in ('draw','loop'):
        from turret_cli import run
        from contextlib import nullcontext
        from desktop_tasks import lazy_session,run_task,assembly_reports
        from shop_rules import status as rule_state,save as record_case
        if not interactive and not args.cache_only and doctor():return 2
        if args.drawing and len(args.model)>1:
            raise ValueError('一次只对一个目标应用已登记工艺')
        if args.instance and not args.assembly:raise ValueError('请指定装配文件')
        if args.assembly and args.cache_only:raise ValueError('装配分析需要读取本次装配，不能只查缓存')
        scope=lazy_session() if (len(args.model)>1 or args.assembly or interactive) and not args.cache_only else nullcontext(None)
        status=[]
        if args.out and len({m.stem.casefold() for m in args.model})!=len(args.model):
            raise ValueError('指定同一输出目录时同名零件会冲突，可用 inspect 同批读取多个实例')
        with scope as owner:
            reports=None
            def assembly_at(i):
                nonlocal reports
                if reports is None:
                    reports=assembly_reports(args.model,args.assembly,instances=args.instance,owner=owner)
                return reports[i]
            for i,model in enumerate(args.model):
                out=args.out/model.stem if args.out and len(args.model)>1 else args.out
                print('正在处理',model.name,flush=True)
                instance=args.scope
                evidence=None
                state=rule_state(instance,model)
                if state['state']!='resolved' and not args.cache_only and not args.drawing:
                    if not interactive:
                        print('请先通过 Skill 确认本件加工与标注的关系、装夹基准和精度。只读准备命令为 inspect，读取规则用 rules。')
                        print(json.dumps(dict(scope=state['scope'],state=state['state'],available=state['available'],missing=state['answer_missing']),ensure_ascii=False))
                        return 5
                    print('请先确认加工与标注的关系、基准和精度。仅有规则时，由 Skill 读模型并推导本件答案。')
                    choice=input('直接给本件明确答案请输入 1。交给 Skill 推导请按回车。 ').strip()
                    if args.assembly:
                        evidence,payload=assembly_at(i)
                        path,brief=evidence,payload['brief']
                    else:
                        path,brief=run_task('inspect',owner=owner,part=str(model.resolve(strict=True)))
                    if choice!='1':
                        print('只读分析结果',path)
                        print('请让 Skill 按规则推导，确认结果后再标注。')
                        input('按回车关闭。')
                        return 5
                    current=rule_state(instance,model,brief['config'])
                    pending=current['pending']
                    answer=direct_answer(pending.get('answer',{}))
                    if not answer:
                        print('已停在只读分析。请让 Skill 根据本件资料拟出方案并向你确认。',path)
                        return 5
                    instance=current['scope'] or '单件'
                    record_case(instance,model,dict(config=brief['config'],answer=answer,
                                targets=pending.get('targets',{})),approved=True)
                if args.assembly and evidence is None:
                    evidence,_=assembly_at(i)
                job=run(model,out=out,session=owner,cache_only=args.cache_only,drawing=args.drawing,
                        scope=instance,assembly_report=evidence)
                status.append(result(job))
                if interactive and job:os.startfile(str(job['drawing'].parent))
        return max(status)
    if cmd in ('audit','assembly','register'):
        from desktop_tasks import run_task
        path,info=run_task(cmd,part=str(args.model.resolve(strict=True)),fresh=getattr(args,'fresh',False),
                           document=str(args.document.resolve(strict=True)),
                           instance=getattr(args,'instance',None),approved=getattr(args,'approved',False))
        print(path)
        if cmd=='audit':
            print_scope(info)
            if info['issues']:
                return 3
        return 0
    return 2


if __name__=='__main__':
    try:
        raise SystemExit(execute())
    except KeyboardInterrupt:
        raise SystemExit(2)
    except Exception as exc:
        print('未完成',exc,file=sys.stderr)
        raise SystemExit(1)
