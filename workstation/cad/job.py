"""Interactive-free, job-local SOLIDWORKS session for an assigned production fork."""
from pathlib import Path
import os
import sys
import json
import time
import traceback
import re

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import bridge
ROOT = Path(sys.argv[1]).resolve(strict=True)
ACTION = sys.argv[2]
if (ROOT.parent != HERE.parent/'jobs' or not re.fullmatch('[0-9a-f]{32}', ROOT.name) or
        ACTION not in ('open','close','run','status','park')):
    raise ValueError('请选择本件独立工位')
lane = ROOT/'session'
bridge.LANE = lane
os.environ['SW_PROCESS_HOME'] = str(lane)
lane.mkdir(exist_ok=True)
bridge.install()
import sessions
import capacity


def check_time():
    if (ROOT/'STOP').exists() or time.time()*1000 >= sessions.read(ROOT/'control.json')['deadline']:
        raise RuntimeError('本任务已结束，拒绝继续运行')


def start():
    info=sessions.start(bridge.watch,check_time)
    print('独占工位已打开',info['owner'])


def execute():
    check_time()
    if not sessions.RECORD.exists():
        start()
    dest,report=sessions.work(check_time,mode='station_job',station=str(ROOT),script='draw.py')
    print('结果',dest.name)
    print((lane/'worker/task-out.txt').read_text('utf-8-sig',errors='replace')[-4000:])
    if not report.get('success'):
        raise RuntimeError(str(report.get('detail','未完成'))[:1800])
    print('单件操作完成')


if __name__=='__main__':
    try:
        if ACTION=='status':
            print('本件工位',sessions.bound()['owner'] if sessions.RECORD.exists() else '未开启')
        elif ACTION=='park':
            capacity.park(ROOT.name,sys.argv[3],sessions.close,sessions.occupied)
        else:
            check=check_time if ACTION!='close' else lambda:None
            with capacity.access(ROOT.name,lane,ACTION,check,sessions.close,sessions.occupied):
                if ACTION=='open':
                    start()
                elif ACTION=='close':
                    sessions.close()
                    print('本件工位已释放')
                else:
                    execute()
    except Exception:
        debug=lane/'worker/task-err.txt'
        if debug.is_file():
            print(debug.read_text('utf-8-sig',errors='replace')[-2400:],file=sys.stderr)
        traceback.print_exc()
        sys.exit(1)
