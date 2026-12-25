"""在调度器指定的空会话执行固定的本地任务。"""
import base64
import json
import os
from pathlib import Path
import sys

sys.path[:0]=[str(Path(__file__).resolve().parent),str(Path(__file__).resolve().parents[1])]
import pythoncom as c
from win32com.client.dynamic import Dispatch
import runner
import lib
import mark
import turret_job
from turret_delivery import ROOT, TEMPLATES, HOST
from drawing_delivery import ensure


def connect():
    blob = os.environ.pop("REVIEW_COM", "")
    ensure(blob and os.environ.get("REVIEW_PID"), "使用 run.py 或 turret_cli.py 进入独立桌面")
    stream = c.CreateStreamOnHGlobal()
    stream.Write(base64.b64decode(blob,validate=True))
    stream.Seek(0,0)
    app = Dispatch(c.CoUnmarshalInterface(stream,c.IID_IDispatch))
    ensure(app.GetProcessID == int(os.environ["REVIEW_PID"]), "进程已变更")
    ensure(not app.GetDocumentCount, "调度实例已有文件")
    return app


def main(task):
    import re
    name,_,key=task.partition('-')
    ensure(re.fullmatch(r'[0-9a-f]{32}',key),'任务编号不符')
    pool=Path(os.environ['REVIEW_ROOT']).resolve()
    ensure(pool==ROOT/'worker' and name in ('sample','turret_job','assembly','audit','register','inspect','views'),
           "未知的任务或工作目录")
    request=json.loads((pool/'scripts'/(task+'.json')).read_text('utf-8-sig'))
    if name!='turret_job':ensure(request['key']==key,'任务与请求不匹配')
    runner.sw=app=connect()
    for mod in (runner,lib,mark):
        for key,value in vars(mod).items():
            if not key.startswith('_') and key not in vars(turret_job):
                setattr(turret_job,key,value)
    turret_job.sw=app
    turret_job.ts=TEMPLATES
    print("SOLIDWORKS",app.RevisionNumber,app.GetProcessID,flush=True)
    if name=='turret_job':
        turret_job.submit_native(request)
    else:
        from worker_tasks import perform
        perform(name,request,turret_job)
    ensure(not app.GetDocumentCount,'作业后发现未关闭的文档，保留现场')


if __name__=='__main__':
    main(sys.argv[1])
