"""Process planning and read-only inspection. No implicit design drawing."""
import argparse
import importlib
import json
import os
from pathlib import Path
import sys
from decimal import Decimal
from uuid import uuid4

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'engine'),str(HERE)]
sys.dont_write_bytecode=True
if sys.version_info < (3,10):
    raise SystemExit('Please run start.cmd or use Python 3.10+')


def setup(options):
    from turret_delivery import ROOT, CONFIG, OPTIONS, validate_options
    from drawing_delivery import ensure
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


def doctor():
    import turret_delivery as settings
    if os.name!='nt' or sys.maxsize<=2**32:
        print('原生绘图使用 Windows x64。离线自检可用 python process.py --help')
        return 2
    missing=[]
    for package in ('pythoncom','win32gui','win32com.client.dynamic','numpy'):
        try:importlib.import_module(package)
        except ImportError:missing.append(package)
    if missing:
        print('请使用仓库根目录的 process.cmd 或本 Skill 下的 start.cmd 自动准备依赖。缺少 '+'、'.join(missing))
        return 2
    errors=settings.check_paths()
    print('SOLIDWORKS ',settings.HOST)
    print('工程图模板 ',settings.TEMPLATES.template)
    print('本地目录   ',settings.ROOT)
    if errors:
        for item in errors:print(' •',item)
        return 2
    print('文件和依赖齐全。未启动 CAD。')
    return 0


def load(path, exact=False):
    def unique(items):
        obj = dict(items)
        if len(obj) != len(items):
            raise ValueError("JSON 有重复键")
        return obj

    def invalid(_):
        raise ValueError("JSON 中有非有限数字")

    return json.loads(path.read_text("utf-8-sig"), object_pairs_hook=unique,
                      parse_float=Decimal if exact else float, parse_constant=invalid)


def emit(result):
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 3 if result.get('status') == 'hold' or result.get('feasible') is False else 0


def execute(argv=None):
    parser = argparse.ArgumentParser(prog="process.py", description="工序图 · 只读提取、工序内容规划和极限校核",
                                     allow_abbrev=False)
    actions = parser.add_subparsers(dest="action")
    for name, desc in (('review', '根据来料和有序工步核对每道工序'),
                       ('rough-deferred', '按成品实际锥面和粗车直径、台阶跨度、圆角核对推迟加工的锥段'),
                       ('printed-chain', '按最后标出的公称值与偏差回算尺寸链'),
                       ('rough-limits', '按图框和真实标注核对工序模型、轮廓、实面余量及尺寸变化影响'),
                       ('rough-lands', '核对圆柱直段和台肩平面的实际宽度、尺寸极限与本序指定接触长度'),
                       ('rough-turn-paper', '按粗车轮廓、模板和尺寸占位比较图幅、比例与投影位置'),
                       ('rough-turn-scope', '在建图前核对已确认的外径、内径、留实范围和工序轮廓'),
                       ('rough-turn-layout', '按本序纵向视图规划尺寸、中心线或复核整组原生证据'),
                       ('rough-turn-choices', '按工序给定的起算端、槽宽及接触要求比较肩距与实际直长'),
                       ('rough-turn-plan', '按粗车轮廓与指定起算方式规划轴向控制面、孔深和直径'),
                       ('rough-blank-paper', '按本序孔槽和短臂比较板件图幅、投影、板面符号及原生对齐'),
                       ('rough-slot-plan', '规划开口槽、短臂和贯穿孔的两向定位、成组孔径及板厚尺寸'),
                       ('rough-blank', '核对板件留实、预孔和贯穿孔、开口槽、两向定位、中心连线及板厚投影'),
                       ('rough-print', '按原生视图逐项复核粗车、下料图的可见尺寸和主值'),
                       ('rough-gap', '按同一对位的实体求交和逐面最近点核对名义余量'),
                       ('rough-readback', '沿粗车图原生关联核对轴向尺寸、台阶起止面和折弯界线'),
                       ('rough-layout', '按粗加或板类下料分别校核可见视图、工序信息与外形尺寸'),
                       ('chain', '计算一维封闭环或反算工序尺寸'),
                       ('recheck', '按工序与工步核对要素状态，或复核间接测量与复测条件'),
                       ('parting', '核对单根或整批下料、末件夹持与切后留尾'),
                       ('access', '核对槽底测头、刀具通过、法兰孔出口、盲孔刀端坐标、台阶余厚与预钻余量'),
                       ('fit', '核对正弦规高差、尺寸抽样、单个公差带、孔轴配合、冲裁刃口、单环修配或按实测间隙选择垫片')):
        p = actions.add_parser(name, help=desc)
        p.add_argument('input', type=Path, metavar="FILE.json")
    p = actions.add_parser('rough-ink', help='复查原生尺寸、粗糙度与剖切文字是否粘连')
    p.add_argument('input', type=Path, metavar="FILE.json")
    p.add_argument('--bitmap', type=Path, required=True, help='同次重建后完整图幅的原生 BMP')
    p = actions.add_parser('rough-radii', help='按实际粗车轮廓合标、选择圆角引线位置，或复核原生关联')
    p.add_argument('input', type=Path, metavar="FILE.json")
    p.add_argument('--bitmap', type=Path, help='选位时提供未标圆角的原生 BMP，复核时省略')
    p = actions.add_parser('allowance', help='核对回转件轴向位置、偏心毛坯借料、轮廓、各道径向余量与直径、等厚板留量与孔、斜放切角、V 形块镗孔高度或翻面重切余量')
    p.add_argument('input', type=Path, metavar='PLAN.json')
    p.add_argument('--source', type=Path, metavar='ROUGH.json', help='等厚板所需的原生只读详单')
    p = actions.add_parser('sequence', help='按来料及每序结果连续核对整条路线')
    p.add_argument('route', type=Path, metavar='ROUTE.json')
    p.add_argument('reports', type=Path, nargs='+', metavar='SCAN.json')
    p.add_argument('--intermediate', action='append', nargs=2, default=[], metavar=('OP', 'SCAN.json'),
                   help='同一装夹内按工步顺序重复给出工序号与中间读回')
    p.add_argument('--same-frame', action='store_true', required=True,
                   help='已核实全部模型的坐标系、方向和单位一致')
    p = actions.add_parser('project', help='核对直边体、等厚轮廓及相贯孔投影，定位直边实体间的材料差异，检查纵剖及半剖')
    p.add_argument('scan', type=Path, metavar='SCAN.json')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--profile', action='store_true', help='核对等厚轮廓的直线、圆弧过渡和圆孔')
    p.add_argument('--level-direction', choices=('horizontal', 'vertical'),
                   help='单侧相切时，指定过肩部端点的图面构造线方向')
    mode.add_argument('--keyseat-section', action='store_true',
                      help='键槽轴向纵剖，核对槽侧交线、槽底、跨距和剩余孔口')
    mode.add_argument('--channel-section', action='store_true',
                      help='核对通过圆凹轴线的直槽纵剖，区分剖切面与后方可见轮廓')
    mode.add_argument('--half-section', choices=('left', 'right', 'top', 'bottom'),
                      help='核对同轴通孔件的轴向半剖，按图面指定剖开侧')
    mode.add_argument('--bodies', action='store_true', help='分开核实两直边实体的接触和共同投影')
    mode.add_argument('--flange', action='store_true', help='沿轴比较两份法兰模型的分层孔壁、缺口和空隙')
    mode.add_argument('--bores', action='store_true', help='核对单件两个相贯孔的外口和侧向投影')
    p.add_argument('--native', type=Path, metavar='MODEL.SLDPRT',
                   help='核对无标注原生投影，或用临时实体核实剖切几何')
    p.add_argument('--six-views', action='store_true', help='与 --native 合用，复核所有六向投影')
    p.add_argument('other', type=Path, nargs='?', metavar='OTHER.json')
    p.add_argument('--front', required=True, help='主视观察端，如 --front=-Y')
    p.add_argument('--up', required=True, help='图面朝上方向，如 --up=+Z')
    p.add_argument('--same-frame', action='store_true', help='两份读回的原点、方向与单位已核对一致')
    p = actions.add_parser('compare', help="比较两份已对齐的工序模型读回报告")
    p.add_argument('before', type=Path)
    p.add_argument('after', type=Path)
    p.add_argument('--same-frame', action='store_true', required=True, help='已核对两模型的坐标系、方向与单位一致')
    for action, desc in [('stage', '将指定工序与前、后两份模型实测逐项核对'),
                         ('views', '核对工序后建未标注的待审原生视图')]:
        p = actions.add_parser(action, help=desc)
        p.add_argument('route', type=Path, metavar='ROUTE.json')
        p.add_argument('stage', metavar='OP')
        p.add_argument('before', type=Path, metavar='BEFORE.json')
        p.add_argument('after', type=Path, metavar='AFTER.json')
        p.add_argument('--intermediate', action='append', type=Path, default=[], metavar='SCAN.json',
                       help='按工步顺序重复给出中间读回')
        p.add_argument('--for-tap', metavar='NEXT_OP', help='用本序底孔核对紧接的攻丝工序，不创建螺纹')
        if action == 'views':
            p.add_argument('model', type=Path, metavar='STAGE.SLDPRT')
        p.add_argument('--same-frame', action='store_true', required=True,
                       help='已核对两模型的坐标系、方向与单位一致')
    p = actions.add_parser('rough', help='只读核对粗加工所需的成品几何及当前成品图')
    p.add_argument('model', type=Path, metavar='PART.SLDPRT')
    p.add_argument('--finished', type=Path, metavar='FINISHED.SLDDRW',
                   help='仅限明确指定的本版成品设计图')
    p = actions.add_parser('inspect', help="只读分析工序 SLDPRT，不创建工程图")
    p.add_argument('model', type=Path)
    p = actions.add_parser('setup', help="单独设置工艺模块的本机路径")
    p.add_argument('--sw', dest='solidworks')
    for key in ('template', 'part-template', 'frame', 'standard', 'language'):
        p.add_argument('--'+key)
    actions.add_parser('doctor', help='检查本机 CAD 环境')
    actions.add_parser('rules', help='查看本机工艺规则状态')
    args = parser.parse_args(argv)
    cmd = args.action
    if cmd is None:
        parser.print_help()
        return 0
    if cmd == 'rough-ink':
        from process_printed_ink import review
        return emit(review(load(args.input),args.bitmap))
    if cmd == 'rough-radii':
        from process_rough_radii import evaluate
        return emit(evaluate(load(args.input),args.bitmap))
    if cmd == 'rough-deferred':
        from process_deferred_cone import deferred_cone
        return emit(deferred_cone(load(args.input)))
    if cmd == 'printed-chain':
        from process_printed_chain import printed_chain
        return emit(printed_chain(load(args.input,exact=True)))
    if cmd == 'rough-limits':
        from process_rough_limits import rough_limits
        return emit(rough_limits(load(args.input)))
    if cmd == 'rough-lands':
        from process_turning_lands import land_review
        return emit(land_review(load(args.input)))
    if cmd == 'rough-turn-paper':
        from process_turning_paper import review_paper
        return emit(review_paper(load(args.input)))
    if cmd == 'rough-turn-scope':
        from process_turning_scope import assessment
        return emit(assessment(load(args.input)))
    if cmd == 'rough-turn-layout':
        from process_turning_sheet import turn_layout
        return emit(turn_layout(load(args.input)))
    if cmd == 'rough-turn-choices':
        from process_turning_choices import review_alternatives
        return emit(review_alternatives(load(args.input)))
    if cmd == 'rough-turn-plan':
        from process_turning_controls import turn_plan
        return emit(turn_plan(load(args.input)))
    if cmd == 'rough-slot-plan':
        from process_slot_plan import slot_plan
        return emit(slot_plan(load(args.input)))
    if cmd == 'rough-blank-paper':
        from process_slot_paper import review_plate_paper
        return emit(review_plate_paper(load(args.input)))
    if cmd == 'rough-blank':
        from process_blank_review import blank_review
        return emit(blank_review(load(args.input)))
    if cmd == 'rough-print':
        from process_printed_size import printed_sizes
        return emit(printed_sizes(load(args.input)))
    if cmd == 'rough-gap':
        from process_surface_gap import surface_gap
        return emit(surface_gap(load(args.input)))
    if cmd == 'rough-readback':
        from process_rough_stations import readback
        return emit(readback(load(args.input)))
    if cmd == 'rough-layout':
        from process_rough_layout import review_layout
        return emit(review_layout(load(args.input)))
    if cmd == 'review':
        from process_route import review
        return emit(review(load(args.input, exact=True)))
    if cmd == 'allowance':
        from process_allowance import allowance
        return emit(allowance(load(args.input, exact=True), load(args.source) if args.source else None))
    if cmd == 'chain':
        from process_chain import chain
        return emit(chain(load(args.input, exact=True)))
    if cmd == 'recheck':
        from process_recheck import recheck
        return emit(recheck(load(args.input, exact=True)))
    if cmd == 'access':
        from process_access import access
        return emit(access(load(args.input, exact=True)))
    if cmd == 'parting':
        from process_parting import parting
        return emit(parting(load(args.input, exact=True)))
    if cmd == 'fit':
        from process_fitting import fit
        return emit(fit(load(args.input, exact=True)))
    if cmd == 'sequence':
        from process_sequence import sequence
        checkpoints = {}
        for op, path in args.intermediate:
            checkpoints.setdefault(op, []).append(load(Path(path)))
        return emit(sequence(load(args.route, exact=True), [load(p) for p in args.reports],
                             same_frame=args.same_frame, intermediate=checkpoints))
    if cmd == 'project':
        if args.six_views and not args.native:
            raise ValueError('--six-views 需要 --native 和原生模型')
        if args.level_direction and not args.profile:
            raise ValueError('--level-direction 只用于 --profile')
        if args.profile and (args.other is not None or args.same_frame):
            raise ValueError('等厚轮廓只核对一份实体报告')
        if args.half_section or args.channel_section or args.keyseat_section:
            if args.six_views or args.other is not None or args.same_frame:
                raise ValueError('纵向剖切只核对一份实体报告，不生成六视图')
            first = load(args.scan)
            setup_view = dict(front=args.front, up=args.up)
            if args.keyseat_section:
                from process_keyseat_section import project
                analysis = project(first, setup_view)
                options = dict(section='keyseat')
            elif args.channel_section:
                from process_channel_section import project
                analysis = project(first, setup_view)
                options = dict(section='channel')
            else:
                from process_half_section import project
                analysis = project(first, setup_view, args.half_section)
                options = dict(cut_side=args.half_section)
            if args.native:
                from process_views import binding
                from desktop_tasks import run_task
                spec = binding('SECTION', first, args.native.resolve(strict=True))
                request = dict(setup=setup_view, expected=analysis, **options)
                path, saved = run_task('inspect', part=spec['part'], section=request)
                proof = saved['native_section']
                if (proof['status'] != 'geometry_checked' or proof['released'] is not False or
                        any(proof[k] != analysis[k] for k in ('source', 'basis', *options))):
                    raise ValueError('原生剖切结果与指定模型、方向或剖开侧不一致')
                analysis['native'] = dict(report=str(path), **proof)
            return emit(analysis)
        if args.flange:
            if args.native or not args.other or not args.same_frame:
                raise ValueError('法兰分层投影需两份同坐标读回与 --same-frame，不生成原生图')
            from process_flange_projection import project
            return emit(project(load(args.scan), dict(front=args.front, up=args.up),
                                load(args.other), same_frame=args.same_frame))
        if args.bores:
            if args.native:
                raise ValueError('交叉孔原生图需经工序核对，请用 views')
            if args.other is not None or args.same_frame:
                raise ValueError('相贯孔投影需要单件读回')
            from process_cross import project
            return emit(project(load(args.scan), dict(front=args.front, up=args.up)))
        first = load(args.scan)
        setup_view = dict(front=args.front, up=args.up)
        if args.profile:
            from process_profile import plan, project
            analysis = project(first, setup_view, args.level_direction)
            target, options = first, {}
        else:
            if args.bodies:
                from process_body_pair import project
            else:
                from process_visibility import project
            from process_facet_view import plan
            other = load(args.other) if args.other is not None else None
            if args.other is not None and not isinstance(other, dict):
                raise ValueError('第二份读回无效')
            analysis = project(first, setup_view, other, same_frame=args.same_frame)
            target = other if other is not None else first
            options = dict(two_bodies=args.bodies)
        if args.native:
            from process_views import binding
            proof = plan(target, setup_view, analysis, six=args.six_views, **options)
            spec = binding(proof['stage'], target, args.native.resolve(strict=True))
            from desktop_tasks import run_task
            path, saved = run_task('views', operation=proof, preview=True, **spec)
            analysis['native'] = dict(report=str(path), preview=str(path.with_suffix('.bmp')),
                                      **{k: saved[k] for k in ('drawing', 'model', 'status', 'views',
                                                               'reopened', 'relocated', 'released')})
        return emit(analysis)
    if cmd == 'compare':
        from process_compare import compare
        return emit(compare(load(args.before), load(args.after), same_frame=args.same_frame))
    if cmd == 'rules':
        from shop_rules import status
        return emit(status())
    if cmd in ('stage', 'views'):
        from process_stage import stage
        before, after = load(args.before), load(args.after)
        proof = stage(load(args.route, exact=True), args.stage, before, after,
                      same_frame=args.same_frame, intermediate=[load(p) for p in args.intermediate],
                      for_tap=args.for_tap)
        if cmd == 'stage' or proof['status'] == 'hold':
            return emit(proof)
        from desktop_tasks import run_task
        from process_views import binding
        spec = binding(args.stage, after, args.model.resolve(strict=True))
        spec['operation'] = proof
        path, result = run_task('views', **spec)
        print('未标注工作副本，已复开核对。尚未批准加工。', result['drawing'], path)
        return 0
    if cmd == 'rough':
        from process_source import overview
        from desktop_tasks import run_task
        model = args.model.resolve(strict=True)
        drawing = args.finished.resolve(strict=True) if args.finished is not None else None
        if model.suffix.lower() != '.sldprt' or not model.is_file():
            raise ValueError('需要 SLDPRT 零件')
        if drawing and (drawing.suffix.lower() != '.slddrw' or not drawing.is_file()):
            raise ValueError('请明确指定成品设计 SLDDRW')
        path, report = run_task('inspect', purpose='rough', part=str(model),
                                finished=str(drawing) if drawing else None)
        return emit(dict(overview(report), report_path=str(path)))
    if cmd == 'inspect':
        from desktop_tasks import run_task
        model = args.model.resolve(strict=True)
        if model.suffix.lower() != '.sldprt' or not model.is_file():
            raise ValueError('需要 SLDPRT 零件')
        path, report = run_task('inspect', part=str(model))
        print('工序模型只读分析完成', report['config'], path)
        return 0
    if cmd == 'setup':
        settings = setup({k: v for k, v in vars(args).items() if k != 'action'})
        print(settings.CONFIG)
    return doctor()


if __name__ == '__main__':
    try:
        raise SystemExit(execute())
    except (ValueError, OSError, KeyboardInterrupt) as exc:
        print('未完成', exc, file=sys.stderr)
        raise SystemExit(2)
    except Exception as exc:
        print('运行失败', exc, file=sys.stderr)
        raise SystemExit(1)
