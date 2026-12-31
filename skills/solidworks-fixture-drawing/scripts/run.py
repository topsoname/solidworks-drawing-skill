"""Read the factory profile and preflight production inputs without opening SOLIDWORKS."""
import sys,json,argparse
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'engine'))
import factory_profile as fp


def _vision():
    """Use the configured local image library when the host Python lacks it."""
    import importlib.util
    if all(importlib.util.find_spec(m) is not None for m in ('cv2','shapely')):return
    local=fp.HOME/'vision.json'
    if local.is_file():
        path=Path(json.loads(local.read_text('utf-8-sig'))['packages'])
        if path.is_absolute() and not path.drive.startswith('\\\\') and any((path/m/'__init__.py').is_file() for m in ('cv2','shapely')):
            sys.path.append(str(path))

def execute(argv=None):
    p=argparse.ArgumentParser(description='本厂工艺夹具二维图')
    sub=p.add_subparsers(dest='cmd',required=True)
    q=sub.add_parser('rules',help='读取本厂规则和指定配置的例外')
    q.add_argument('--model',type=Path);q.add_argument('--config')
    q.add_argument('--input',type=Path)
    g=q.add_mutually_exclusive_group()
    g.add_argument('--approved',action='store_true')
    g.add_argument('--derived',action='store_true')
    q=sub.add_parser('templates',help='查原生 ME 模板及共享图框')
    q.add_argument('--paper',type=int,choices=range(5),nargs='+',default=[4,3,2,1,0])
    q=sub.add_parser('review',help='从实体自动推导工序和孔系，仅返回未决点及本机截图')
    q.add_argument('file',type=Path)
    q.add_argument('--point')
    q.add_argument('--choice',choices=['contour','drill'])
    q.add_argument('--evidence')
    sub.add_parser('check',help='运行本地合成用例')
    if 'factory_job.py' in [f.name for f in (HERE/'engine').glob('*.py')]:
        q=sub.add_parser('plan',help='核对本件工艺、同类参考方向、图幅、总尺寸和原生视图约束')
        q.add_argument('file',type=Path)
    a=p.parse_args(argv)
    if a.cmd=='rules':
        if a.model and (not a.model.is_file() or a.model.suffix.lower()!='.sldprt'):p.error('需要实际 SLDPRT')
        if a.input:
            if not a.model or not(a.approved or a.derived):p.error('规则变更需要本件和确认依据')
            out=fp.save(a.model,json.loads(a.input.read_text('utf-8-sig')),approved=a.approved,derived=a.derived)
        else:out=fp.status(a.model,a.config)
    elif a.cmd=='review':
        _vision()
        import factory_loop
        if any([a.point,a.choice,a.evidence]) and not all([a.point,a.choice,a.evidence]):p.error('判断需同时给检查点、处理方式和依据')
        out=factory_loop.run(a.file,select=a.point,choice=a.choice,evidence=a.evidence)
        out['spacing']=[]
        if out['state']=='measured':
            from leader_spacing import advise
            out['spacing']=advise(a.file)
        factory_loop.save(Path(out['file']).with_name('spacing.json'),out['spacing'])
    elif a.cmd=='check':
        _vision()
        import fixture_regression
        out={'passed':fixture_regression.suite(),
             'scope':'夹具合成用例，含孔表变量、显示值和方向检查。未打开 CAD 或验收实际工程图。'}
    elif a.cmd=='plan':
        from factory_job import preflight
        out=preflight(json.loads(a.file.read_text('utf-8-sig')))
    else:
        out={'A'+str(n):vars(fp.menu(n)) for n in a.paper}
    print(json.dumps(out,ensure_ascii=False,indent=2,default=str))
if __name__=='__main__':
    try:
        execute()
    except ModuleNotFoundError as exc:
        if exc.name.split('.')[0] not in ('shapely','numpy','cv2','PIL','win32com','pythoncom','OCP'):
            raise
        raise SystemExit(f"Missing dependency {exc.name}. Run workstation/install.cmd or install "
                         "requirements.txt with your active Python environment.") from None
