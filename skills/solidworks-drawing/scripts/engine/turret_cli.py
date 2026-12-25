"""刀塔箱批量入口：复用双验收结果，或独占租约调用本机 SW2021 作业。"""
import argparse
from hashlib import sha256
from itertools import count
import json
import math
import re
import os
from pathlib import Path
import sys
import time
from uuid import uuid4

from deliver_turret import POOL, LEASE, ROOT, BROKER, invoke
from turret_boot import startup, guard_exit
from drawing_copies import digest
from drawing_delivery import ensure, identity
from turret_cache import TurretCache, job_policy
from turret_monitor import observe,retire,stale
from concurrent.futures import ThreadPoolExecutor
from turret_delivery import BASE, HOST, TEMPLATES


RUNS = ROOT / 'history'
TARGET_SECONDS = 600


def _read(path):
    return json.loads(Path(path).read_text('utf-8-sig'))


def _write_new(path, data):
    body = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False).encode('utf8')
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as f:
        f.write(body)
        f.flush()
        os.fsync(f.fileno())
    return sha256(body).hexdigest()


def _input(path, suffix):
    p = Path(os.path.abspath(path))
    ensure(p.suffix.lower() == suffix and p.is_file() and not p.is_symlink()
           and p.resolve(strict=True) == p and p.stat().st_size > 0, f'需要有效的 {suffix} 文件：{p}')
    return p


def _dependencies(include_recipe=False):
    from turret_delivery import dependencies
    return dependencies(include_recipe)


def _candidate(model, drawing, output, started, inputs=None):
    templates, policy = _dependencies(drawing is not None)
    parent = ROOT / '刀塔箱出图'
    for index in count(1):
        # 每个保留的旧版本使用独立登记，命中仍须重新核对原生对、凭证和包。
        config = dict(version=1, target=str(output or parent), explicit=output is not None,
                      slot=index, program='turret_job', host='SOLIDWORKS')
        if inputs:config['inputs']=identity(inputs)
        cache = TurretCache(RUNS / 'index', model, drawing=drawing, templates=templates,
                            policy=policy, settings=config)
        target = (parent / f'{model.stem}_{cache.key[:10]}' if output is None else
                  output if index == 1 else output.with_name(f'{output.name}_{index}'))
        result = RUNS / 'results' / (cache.key + '.json')
        request = dict(request_key=cache.key, model=str(model),
                       drawing=str(drawing) if drawing is not None else None,
                       output=str(target), cache=str(RUNS / 'proofs'), started=started,
                       policy=identity(['turret_job', cache.key]), result=str(result))
        if inputs:request['inputs']=inputs
        hit = cache.lookup()
        if hit is not None:
            try:
                return cache, request, _confirm(cache, request, hit)
            except (RuntimeError, OSError, ValueError, TypeError, KeyError):
                pass
        if not any(os.path.lexists(p) for p in (target, Path(str(target) + '.zip'),
                                                cache.index, result)):
            return cache, request, None


def _confirm(cache, request, hit=None):
    """桥接进程成功不等同于子任务成功，必须有本次结果和原始双验收凭证。"""
    result = Path(request['result'])
    ensure(not result.is_symlink() and result.is_file(), '缺少本次结果记录')
    info = _read(result)
    ensure(info['success'] is True and info['request_key'] == request['request_key'],
           '作业没有通过本次双验收')
    paths = {key: Path(info[key]) for key in ('drawing', 'model', 'record')}
    target = Path(request['output'])
    ensure(paths['drawing'].parent == paths['model'].parent == target
           and paths['record'].parent == Path(request['cache']), '作业结果位于非指定目录')
    proof = _read(paths['record'])
    ensure(proof['signature']['policy'] == job_policy(request['request_key'],info.get('repair')),
           '验收策略与请求不一致')
    for key in ('draw_seconds', 'verify_seconds'):
        ensure(type(info[key]) in (float, int) and math.isfinite(info[key]) and info[key] >= 0,
               '作业缺少有效耗时记录')
    if hit is None:
        hit = cache.publish(**paths, result=result)
    ensure(all(hit[k] == p for k, p in paths.items()), '本次作业与登记文件不匹配')
    # 工艺待审与文件关联校核是不同结论。无明确工艺结论的派生件始终显示为初稿。
    return dict(hit, bindings=proof['original']['bindings'], source='job',
                draft=info.get('draft') is not False or bool(info.get('issues')),
                issues=info.get('issues') or [], draw_seconds=info['draw_seconds'],
                verify_seconds=info['verify_seconds'])


def _release_closed():
    """调度器检测到提前退出时，已退出的会话可能仍占用租约。只交还本目录自己的空会话。"""
    if not LEASE.is_file():
        return False
    try:
        lease = _read(LEASE)
        owner = lease['owner']
        if (not re.fullmatch(r'turret_(?:lab_)?[0-9a-f]{32}', owner)
                or Path(lease['workroot']).resolve() != POOL.resolve()
                or Path(lease['broker_root']).resolve() != (BROKER/'runtime').resolve()):
            return False
        state = _read(BROKER/'runtime'/'state.json')
        item = state['leases'][lease['lease_id']]
        session = state['sessions'][item['session_id']]
        if (item['owner'] != owner or item['state'] != 'active'
                or Path(item['workroot']).resolve() != POOL.resolve()
                or session['state'] != 'closed' or session.get('documents') or session.get('worker')
                or session.get('lease_id') != lease['lease_id']
                or _read(LEASE).get('lease_id') != lease['lease_id']):
            return False
    except (OSError,KeyError,ValueError,TypeError):
        return False
    answer = invoke('release','--lease',LEASE,'--wait',4)
    return bool(answer.get('released') or answer.get('lease_state')=='released')


def _close(lease, timing, *, startup_failed=False):
    """仅请求调度器关闭本次空实例，在实际进程退出后核对启动项。"""
    from turret_delivery import OPTIONS
    monitor=observe(LEASE.with_name('session.json'),lease,HOST) if OPTIONS.get('clean_session_monitor',True) else None
    key='startup_monitor' if startup_failed else 'monitor'
    with guard_exit(timing.get('temporary_startup',False)) as guard:
        done=invoke('shutdown','--lease',LEASE,'--wait',60)
        timing[key]=retire(monitor,lease,done)
        guard['closed']=done.get('state')=='closed' or timing[key] in ('retired','gone')
    if guard['closed'] and done.get('lease_state')!='released' and _release_closed():
        done['lease_state']='released'
    if 'restored' in guard:timing['startup_restored']=guard['restored']
    return done


def _request_lease(owner, timing):
    """A client read can fail after a successful acquisition. Do not enqueue again."""
    from drawing_delivery import DeliveryError
    try:
        return invoke('acquire', '--owner', owner, '--workroot', POOL, '--wait', 150)
    except (DeliveryError,PermissionError) as exc:
        if 'heartbeat.json' not in str(exc).casefold() or not LEASE.is_file():raise
        lease=_read(LEASE)
        if (lease.get('owner')!=owner or not lease.get('lease_id') or
                Path(lease.get('workroot','')).resolve()!=POOL.resolve()):
            raise
        for attempt in range(4):
            time.sleep(.05*(attempt+1))
            try:
                check=invoke('lease','--lease',LEASE,'--wait',60)
            except (DeliveryError,PermissionError) as retry:
                if 'heartbeat.json' not in str(retry).casefold() or attempt==3:raise
                continue
            ensure(check.get('lease_id')==lease['lease_id'] and _read(LEASE)==lease,
                   '恢复连接时独立桌面租约发生变化')
            timing['reconnected']=True
            return check


def _acquire(timing):
    """若另一个实例同时启动，先重连本次租约。未提交任何出图任务前才允许换新租约。"""
    if _release_closed():timing["closed_lease_recovered"]=True
    for attempt in range(2):
        owner = 'turret_' + uuid4().hex
        from contextlib import nullcontext
        from turret_delivery import OPTIONS
        with (startup(BROKER/'runtime') if OPTIONS.get('optimize_startup') else nullcontext(False)) as paused:
            check = _request_lease(owner, timing)
        timing['temporary_startup'] = paused
        while check.get('state') in ('starting', 'checking'):
            check = invoke('lease', '--lease', LEASE, '--wait', 60)
        lease = _read(LEASE)
        ensure(lease['owner'] == owner and lease.get('lease_id') and
               lease['lease_id'] == check.get('lease_id') and
               Path(lease['workroot']).resolve() == POOL.resolve(), '租约不属于本次任务')
        if check.get('state') == 'startup_failed':
            check = invoke('recheck', '--lease', LEASE, '--wait', 30)
        if check.get('state') == 'ready':
            return owner,lease
        if check.get('state') == 'startup_failed':
            ensure(_read(LEASE).get('lease_id') == lease['lease_id'], '启动租约已改变')
            done = _close(lease, timing, startup_failed=True)
            if not attempt and (done.get('state')=='closed' or
                    timing['startup_monitor'] in ('retired','gone')):
                timing['startup_retry'] = 1
                continue
        if check.get('state') == 'closed' and not attempt:
            timing['startup_retry'] = 1
            continue
        break
    raise RuntimeError('指定的独立桌面暂不可用，已保留其他会话')


def _launch(cache, request, timing, session=None):
    begin = time.perf_counter()
    from turret_delivery import OPTIONS
    if session is None:
        with ThreadPoolExecutor(max_workers=1)as pool:
            cleanup=pool.submit(stale,HOST,clean=True) if OPTIONS.get('clean_stale_monitors') else pool.submit(list)
            owner,lease = _acquire(timing)
            timing['prior_orphans']=len(cleanup.result())
    else:
        owner,lease=session,_read(LEASE)
        ensure(lease['owner']==owner and Path(lease['workroot']).resolve()==POOL.resolve(),'非本次空会话')
    timing['cold_start_seconds'] = time.perf_counter() - begin
    bridge = POOL / 'scripts' / 'bridge.ps1'
    key = uuid4().hex
    program = 'turret_job-'+key
    payload = bridge.with_name(owner+'-'+key+'.json')
    task = bridge.with_name(program+'.json')
    owned = {}
    finished = True
    try:
        # 等待租约期间另一进程可能已完成同件，避免重复出图。
        hit = cache.lookup()
        if hit:
            return _confirm(cache, request, hit)
        target = Path(request['output'])
        ensure(not any(os.path.lexists(p) for p in (target, Path(str(target) + '.zip'),
                                                   request['result'], cache.index)),
               '等待期间目标已出现，保留已有文件')
        target.parent.mkdir(parents=True, exist_ok=True)
        Path(request['result']).parent.mkdir(parents=True, exist_ok=True)
        Path(request['cache']).mkdir(parents=True, exist_ok=True)
        owned[task] = _write_new(task, request)
        owned[payload] = _write_new(payload, dict(source=str(ROOT), program=program))
        finished = False
        status = invoke('run', '--lease', LEASE, '--script', bridge,
                        '--payload', payload, '--timeout', 7200, '--wait', 240)
        while status.get('state') in ('running', 'busy', 'queued', 'checking'):
            status = invoke('job', '--lease', LEASE, '--job-id', status['id'], '--wait', 120)
        finished = status.get('state') in ('succeeded', 'failed', 'cancelled')
        ensure(status.get('state') == 'succeeded', f'未完成。详细原因见 {POOL / "task-err.txt"}')
        log = (POOL / 'task-out.txt').read_text('utf-8-sig')
        err = (POOL / 'task-err.txt').read_text('utf-8-sig')
        ensure(not err.strip() and 'TURRET_OK ' + request['request_key'] in log.splitlines(),
               f'作业子进程未确认成功，请查看 {POOL / "task-err.txt"}')
        return _confirm(cache, request)
    finally:
        if finished:
            current = _read(LEASE)
            if current.get('owner') == owner and current.get('lease_id') == lease['lease_id']:
                for path, checksum in owned.items():
                    if path.is_file() and not path.is_symlink() and digest(path) == checksum:
                        path.unlink()
                if session is None:
                    begin = time.perf_counter()
                    done = _close(lease, timing)
                    timing['shutdown_seconds'] = time.perf_counter() - begin
                    ensure(done.get('lease_state') == 'released' or done.get('state') == 'closed',
                           '独立桌面尚未释放，没有强制关闭')


def run(model, *, drawing=None, out=None, cache_only=False, session=None, assembly_report=None, scope=None):
    started, begin = time.time(), time.perf_counter()
    model = _input(model, '.sldprt')
    drawing = _input(drawing, '.slddrw') if drawing is not None else None
    output = Path(os.path.abspath(out)) if out is not None else None
    ensure(output is None or (output.name and output.resolve() == output), '输出不能是盘根或重定向目录')
    timing = dict(started=started, cold_start_seconds=0., draw_seconds=0., verify_seconds=0.,
              shutdown_seconds=0., target_seconds=TARGET_SECONDS)
    from shop_rules import status, BOOK
    inputs={}
    if (BOOK.is_file() or scope) and drawing is None:
        state=status(scope,model)
        if (scope or state['pending']) and not cache_only:
            ensure(state['state']=='resolved','尚未确认加工与标注的关系、基准或精度。先用 inspect 和 rules 补全本件决定')
        if state['case']:inputs['case']=state['case']
    if assembly_report:
        report=Path(assembly_report).resolve(strict=True)
        inputs['assembly']=[str(report),digest(report)]
    if inputs:
        ensure(drawing is None,'用户确认的本件方案不与同族旧图混用')
        inputs['model']=digest(model)
    cache, request, job = _candidate(model, drawing, output, started,inputs)
    if job is None:
        if cache_only:
            return None
        if callable(session):session=session()
        job = _launch(cache, request, timing) if session is None else _launch(cache, request, timing, session)
    if not job['cached']:
        timing.update(draw_seconds=job['draw_seconds'], verify_seconds=job['verify_seconds'])
    timing['total_seconds'] = time.perf_counter() - begin
    timing['mode'] = 'reuse' if job['cached'] else 'rebuild'
    timing['complete'] = not job['draft'] and not job.get('issues')
    timing['within_target'] = (None if job['cached'] else
                               timing['complete'] and timing['total_seconds'] <= TARGET_SECONDS)
    if not job['cached'] and not timing['complete']:
        timing['draft_seconds'] = timing['total_seconds']
    timing['key'] = job['key']
    if not cache_only:
        _write_new(RUNS / 'timings' / (uuid4().hex + '.json'), timing)
    return dict(job, timing=timing)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='用本机模板在独立桌面出刀塔箱工程图，实测 SOLIDWORKS 2021',
        epilog='退出码 0 为完整交付或复用正式结果，1 为作业失败，2 为参数错误或无缓存，'
               '3 为工艺待审，4 为完整出图超过 600 秒。')
    parser.add_argument('model', type=Path, nargs='?', help='原生 SLDPRT 零件')
    parser.add_argument('--interactive',action='store_true',help='从桌面选择零件并在完成后显示交付目录')
    parser.add_argument('--drawing', type=Path, help='可选的同系列 SLDDRW 参考图')
    parser.add_argument('--out', type=Path, help='新建输出目录，已有文件将保留并另选目录')
    parser.add_argument('--cache-only', action='store_true', help='仅检查结果，不启动 CAD，不写文件')
    args = parser.parse_args(argv)
    try:
        if args.interactive and args.model is None and not args.cache_only:
            from tkinter import Tk,filedialog
            ui=Tk()
            ui.withdraw()
            try:
                chosen=filedialog.askopenfilename(title='选择刀塔箱三维零件',parent=ui,
                     filetypes=[('SOLIDWORKS 零件','*.SLDPRT')])
            finally:ui.destroy()
            if not chosen:return 2
            args.model=Path(chosen)
        if not args.model:parser.error('请指定原生三维零件')
        result = run(args.model, drawing=args.drawing, out=args.out, cache_only=args.cache_only)
        if result is None:
            print('暂无可复用的验收结果。')
            return 2
        timing = result['timing']
        if result['cached']:
            print(f"复用已核验文件，本次用时 {timing['total_seconds']:.2f} 秒。")
        elif not timing['complete']:
            print(f"初稿用时 {timing['draft_seconds']:.1f} 秒。")
        else:
            outcome = '达标' if timing['within_target'] else '超时'
            print(f"独立桌面启动及等待 {timing['cold_start_seconds']:.1f} 秒，"
                  f"出图 {timing['draw_seconds']:.1f} 秒，复核 {timing['verify_seconds']:.1f} 秒，"
                  f"总计 {timing['total_seconds']:.1f} 秒，600 秒目标{outcome}。")
        print('已验收。' if timing['complete'] else '工艺待审，尚未完整交付。', f"关联核验 {result['bindings']} 项。")
        print(result['drawing'])
        print(result['archive'])
        if args.interactive and not args.cache_only:
            os.startfile(str(result['drawing'].parent))
        if not timing['complete']:
            return 3
        return 4 if timing['within_target'] is False else 0
    except (RuntimeError, OSError, ValueError, TypeError, KeyError) as exc:
        print('未完成出图，保留已有文件。', exc, file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
