"""Execute the local branch's one-off draw.py only in its own leased CAD desktop."""
from pathlib import Path
import sys,os,time,traceback,json,runpy
from drawing_delivery import ensure


def run(req,api):
    station=Path(req['station']).resolve(strict=True)
    site=Path(__file__).resolve().parents[1]
    ensure(station.parent==site/'jobs' and Path(os.environ['SW_PROCESS_HOME']).resolve()==station/'session',
           '工位与本件任务不一致')
    script=station/'work/draw.py'
    ensure(script.resolve(strict=True)==script and not script.is_symlink(),'本件作图入口无效')
    limit=json.loads((station/'control.json').read_text('utf8'))['deadline']
    ensure(not (station/'STOP').exists() and time.time()*1000<limit,'本件任务已停止')
    ensure(not api.docs() and api.sw.RevisionNumber.startswith('29.'),'需要空白专属工位')
    import runner
    previous_sw=runner.sw
    runner.sw=api.sw
    before=api.sw.CommandInProgress
    api.sw.CommandInProgress=True
    os.chdir(station/'work')
    sys.path[1:1]=[str(station/'work'),str(site/'frozen/process_lab/rough_unified')]
    try:
        order=station/'order.json'
        if order.is_file() and json.loads(order.read_text('utf-8-sig')).get('kind')=='fixture':
            from fixture_source import fixture_scope
            scope=fixture_scope()
        else:
            from contextlib import nullcontext
            scope=nullcontext()
        with scope:
            job=runpy.run_path(str(script),run_name='single_drawing')
            job['run'](api,station)
        return dict(success=True)
    except Exception:
        err=traceback.format_exc()
        (station/'work/error.txt').write_text(err,'utf8')
        print(err[-3000:])
        return dict(success=False,detail=err[-1700:])
    finally:
        try:
            while api.docs():
                docs=api.docs()
                m=max(docs,key=lambda d:d.GetType)
                name=m.GetPathName
                ensure(not name or Path(name).resolve().is_relative_to(station) or m.IsOpenedReadOnly,'检测到本件以外的文档，停止关闭')
                api.sw.CloseDoc(m.GetTitle)
                if len(api.docs())>=len(docs):
                    break
        finally:
            runner.sw=previous_sw
            api.sw.CommandInProgress=before
