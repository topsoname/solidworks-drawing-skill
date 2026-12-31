"""Local file-queue broker. COM work always runs on the selected Win32 desktop.

This is an ownership/scheduling boundary for trusted local scripts, not a security
sandbox. Never adopts arbitrary existing SOLIDWORKS processes.
"""
import argparse,json,os,secrets,subprocess,sys,time,uuid,traceback
from pathlib import Path
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE))

def atomic(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    for attempt in range(20):
        try:os.replace(tmp,path);return
        except PermissionError:
            if attempt==19:raise
            time.sleep(.025)
def read(path):
    # Windows may deny a concurrent open while the service replaces the heartbeat.
    # Only retry the file read. Never create a second acquisition or job.
    for i in range(10):
        try:return json.loads(Path(path).read_text(encoding='utf-8-sig'))
        except PermissionError:
            if i==9:raise
            time.sleep(.025)
def bounded(path,root):
    p=Path(path).resolve();r=Path(root).resolve()
    if not p.is_relative_to(r):raise ValueError('Path outside configured workspace')
    return str(p)

def validate_config(c):
    expected=Path(c['solidworks']).resolve(strict=True)
    if expected.name.lower()!='sldworks.exe' or not expected.is_file():raise ValueError('Choose the SOLIDWORKS executable')
    expected_interop=expected.parent/'api/redist/SolidWorks.Interop.sldworks.dll'
    if Path(c['interop']).resolve()!=expected_interop.resolve():raise ValueError('Use the interop DLL of this SOLIDWORKS installation')
    if not 512<=c['desktop_heap_kb']<=20480:raise ValueError('desktop_heap_kb outside512..20480')
    for k in ['max_desktops','max_sessions','sessions_per_desktop','startup_timeout_seconds','probe_timeout_seconds','poll_seconds']:
        if not isinstance(c[k],int) or c[k]<1:raise ValueError('Invalid '+k)
    if c['process_gdi_soft']>=20000 or c['process_user_soft']>=10000:raise ValueError('Process thresholds must retain quota headroom')
    if c['session_gdi_soft']>=65536 or c['session_user_soft']>=65536:raise ValueError('Session thresholds must retain headroom')

class Policy:
    def __init__(self,c):self.c=c
    def global_reason(self,m):
        c=self.c
        for key,reserve,limit in [('gdi',c['new_session_gdi_reserve'],c['session_gdi_soft']),('user',c['new_session_user_reserve'],c['session_user_soft'])]:
            if m[key]+reserve>=limit:return 'WINDOWS_SESSION_'+key.upper()+'_PRESSURE'
        if m['free_ram_gib']<c['minimum_free_ram_gib']:return 'PHYSICAL_MEMORY_PRESSURE'
        if m['commit_headroom_gib']<c['minimum_commit_headroom_gib']:return 'COMMIT_PRESSURE'
        return None
    def desktop_accepts(self,d,sessions,m):
        rows=[s for s in sessions if s['desktop']==d['name']and s['state']!='closed']
        if d.get('closed')or d.get('unavailable')or d.get('draining')or len(rows)>=self.c['sessions_per_desktop']:return False
        if any(str(s['process']['pid'])not in m['processes']for s in rows):return False
        g=sum(m['processes'][str(s['process']['pid'])]['gdi']for s in rows)
        u=sum(m['processes'][str(s['process']['pid'])]['user']for s in rows)
        return g+self.c['new_session_gdi_reserve']<self.c['desktop_gdi_soft']and u+self.c['new_session_user_reserve']<self.c['desktop_user_soft']
    def process_pressure(self,s,m):
        row=m['processes'].get(str(s['process']['pid']))
        return row is None or row['gdi']>=self.c['process_gdi_soft']or row['user']>=self.c['process_user_soft']

class Broker:
    def __init__(self,root,config,native):
        validate_config(config)
        self.root=Path(root);self.c=config;self.n=native;self.policy=Policy(config)
        for d in ['inbox','outbox','workers','jobs']:(self.root/d).mkdir(parents=True,exist_ok=True)
        self.s=dict(desktops={},sessions={},leases={},jobs={},failures=[],started=time.time())
        self.metrics=self.n.resources()
        saved=self.root/'state.json'
        if saved.exists():
            self.s=read(saved)
            # Reopen ONLY our recorded desktop handles. PID reuse never implies ownership.
            for d in self.s['desktops'].values():
                try:self.n.desktop(d['name'],d['heap_kb'],existing=True)
                except Exception:d['draining']=True;d['unavailable']=True
            for session in self.s['sessions'].values():
                if not self.n.matches(session['process']):self.recover_missing_recorded_process(session)
                elif session.get('worker'):
                    # Persisted workers are reconciled by their creation identity/result file.
                    session['recovered_after_broker_restart']=True
                elif session['state']in ['ready','idle','starting']:
                    session.update(state='checking',error='BROKER_RESTART_IDENTITY_RECHECK',next_probe=0)
                else:session.update(state='quarantined',error='BROKER_RESTART_REQUIRES_RECHECK',next_probe=0)
        self.persist()
    def recover_missing_recorded_process(self,session):
        # Reconcile jobs before clearing the worker: closed sessions are skipped
        # by tick. A surviving worker must remain owned until its actual exit.
        worker=session.get('worker')
        if worker and self.n.matches(worker['process']):
            session.update(state='quarantined',error='SOLIDWORKS_GONE_WAITING_FOR_OWN_WORKER',recovered_after_broker_restart=True)
            return
        reason='RECORDED_PROCESS_GONE_OR_PID_REUSED'
        if worker:
            self.worker_result(session,dict(ok=False,startup=False,error=reason))
        # Also repair records left orphaned by an earlier broker version.
        for job in self.s['jobs'].values():
            if job.get('session_id')==session['id'] and job['state']in ['running','timed_out']:
                job.update(state='failed',finished=time.time(),error=reason,
                           result=dict(ok=False,operation='run',startup=False,error=reason))
        session.update(state='closed',error=reason,worker=None)
    def event(self,name,**data):
        with(self.root/'events.jsonl').open('a',encoding='utf-8')as f:f.write(json.dumps(dict(time=time.time(),event=name,**data),ensure_ascii=False)+'\n')
    def persist(self):atomic(self.root/'state.json',self.s)
    def _lease(self,r):
        lease=self.s['leases'].get(r.get('lease_id'))
        if not lease or not secrets.compare_digest(lease['token'],str(r.get('token',''))):raise ValueError('Invalid lease credential')
        return lease,self.s['sessions'][lease['session_id']]
    def public(self):
        return dict(time=time.time(),metrics=self.metrics,desktops=list(self.s['desktops'].values()),sessions=[{k:v for k,v in s.items()if k!='worker'}for s in self.s['sessions'].values()],jobs=[{k:v for k,v in j.items()if k not in ['payload','token']}for j in self.s['jobs'].values()],limits=self.c,warning='Desktop heap use is not measured; GDI/USER counts are conservative proxies. Global session pools remain shared.')
    def launch_worker(self,s,op,**extra):
        if s.get('worker'):raise RuntimeError('Session already has a serialized worker')
        wid=uuid.uuid4().hex;folder=self.root/'workers'/wid;folder.mkdir()
        request=dict(operation=op,session=s['process'],desktop=s['desktop'],interop=self.c['interop'],result_file=str(folder/'result.json'),**extra)
        atomic(folder/'request.json',request)
        proc=self.n.launch(s['desktop'],self.c['powershell'],['-NoProfile','-NonInteractive','-ExecutionPolicy','RemoteSigned','-STA','-File',str(BASE/'worker.ps1'),'-RequestFile',str(folder/'request.json')],self.c['workspace'],console=True)
        s['worker']=dict(id=wid,operation=op,process=proc,started=time.time(),folder=str(folder),job_id=extra.get('job_id'))
        self.persist()
    def acquire(self,r):
        owner=str(r.get('owner','')).strip()
        if not owner or len(owner)>160:raise ValueError('Owner required, <=160 characters')
        workroot=bounded(r['workroot'],self.c['workspace'])
        if not Path(workroot).is_dir():raise ValueError('Create the task workroot before acquiring')
        for lease in self.s['leases'].values():
            if lease['state']=='released':continue
            if lease['owner']==owner and lease['workroot']==workroot:return self.lease_response(lease)
            a,b=Path(lease['workroot']),Path(workroot)
            if a.is_relative_to(b)or b.is_relative_to(a):raise ValueError('Workroot overlaps another active lease')
        self.metrics=self.n.resources()
        reason=self.policy.global_reason(self.metrics)
        if reason:raise RuntimeError(reason+'; a new desktop cannot provide a new Windows session resource pool')
        s=next((x for x in self.s['sessions'].values()if x['state']=='idle'and not x.get('lease_id')and not x.get('worker')and not self.policy.process_pressure(x,self.metrics)and not self.s['desktops'][x['desktop']].get('draining')),None)
        if s is None:
            failures=[t for t in self.s['failures']if time.time()-t<600]
            if len(failures)>=self.c['startup_failures_per_10min']:raise RuntimeError('STARTUP_CIRCUIT_OPEN; inspect startup failures before spawning more processes')
            active=[x for x in self.s['sessions'].values()if x['state']!='closed']
            if len(active)>=self.c['max_sessions']:raise RuntimeError('CONFIGURED_SESSION_CEILING')
            d=next((d for d in self.s['desktops'].values()if not d.get('unavailable')and self.policy.desktop_accepts(d,active,self.metrics)),None)
            if d is None:
                live=[d for d in self.s['desktops'].values()if not d.get('closed')]
                if len(live)>=self.c['max_desktops']:raise RuntimeError('CONFIGURED_DESKTOP_CEILING')
                name='SW2021_'+uuid.uuid4().hex[:12];heap=self.n.desktop(name,self.c['desktop_heap_kb'])
                d=dict(name=name,heap_kb=heap,draining=False,created=time.time());self.s['desktops'][name]=d;self.persist()
                self.event('desktop_created',desktop=name,heap_kb=heap)
            if self.c.get('journal_handoff',False) and hasattr(self.n,'prepare_journal'):self.n.prepare_journal(self.root/'journals'/uuid.uuid4().hex)
            try:proc=self.n.launch(d['name'],self.c['solidworks'],[],str(Path(self.c['solidworks']).parent))
            except Exception:
                if hasattr(self.n,'restore_journal'):self.n.restore_journal(force=True)
                raise
            sid=uuid.uuid4().hex;s=dict(id=sid,desktop=d['name'],process=proc,state='starting',created=time.time(),next_probe=0,worker=None,initialized=False,documents=[],lease_id=None,error=None)
            self.s['sessions'][sid]=s;self.persist();self.event('solidworks_started',session_id=sid,process=proc,desktop=d['name'])
        lid=uuid.uuid4().hex;lease=dict(id=lid,token=secrets.token_hex(24),owner=owner,workroot=workroot,session_id=s['id'],state='active',created=time.time())
        self.s['leases'][lid]=lease;s['lease_id']=lid
        if s['state']=='idle':s['state']='ready'
        leasefile=Path(workroot)/'.sw-broker/lease.json';lease['file']=str(leasefile)
        atomic(leasefile,dict(lease_id=lid,token=lease['token'],broker_root=str(self.root),owner=owner,workroot=workroot));self.persist()
        return self.lease_response(lease)
    def lease_response(self,lease):
        s=self.s['sessions'][lease['session_id']]
        return dict(lease_id=lease['id'],lease_file=lease.get('file'),session_id=s['id'],state=s['state'],lease_state=lease['state'],identity=s.get('binding'),error=s.get('error'),desktop=s['desktop'])
    def request(self,r):
        action=r['action']
        if action=='status':return self.public()
        if action=='stop-service':
            if any(x.get('worker') for x in self.s['sessions'].values()):raise RuntimeError('Wait for workers before stopping broker')
            self.stopping=True;self.persist();return dict(state='service_stopping')
        if action=='acquire':return self.acquire(r)
        lease,s=self._lease(r)
        if action=='lease':return self.lease_response(lease)
        if action=='job':
            job=self.s['jobs'].get(r['job_id'])
            if not job or job['lease_id']!=lease['id']:raise ValueError('Job does not belong to lease')
            return job
        if action=='run':
            if lease['state']!='active' or s['state']!='ready' or s.get('worker'):raise RuntimeError('SESSION_NOT_READY_OR_BUSY')
            self.metrics=self.n.resources()
            reason=self.policy.global_reason(self.metrics)
            if reason:raise RuntimeError(reason+'; new jobs paused, existing jobs preserved')
            if self.policy.process_pressure(s,self.metrics):s.update(state='draining',error='PROCESS_RESOURCE_PRESSURE');self.persist();raise RuntimeError('PROCESS_RESOURCE_PRESSURE; save/close/release before replacement')
            script=bounded(r['script'],self.c['workspace'])
            if Path(script)!=Path(lease['workroot'])/'scripts'/'bridge.ps1' or not Path(script).is_file():raise ValueError('Trusted local .ps1 script required')
            timeout=int(r.get('timeout',self.c['job_timeout_seconds']))
            if timeout<1 or timeout>86400:raise ValueError('Job timeout outside1..86400seconds')
            jid=uuid.uuid4().hex;job=dict(id=jid,lease_id=lease['id'],session_id=s['id'],state='running',started=time.time(),timeout=timeout,script=script,log_file=str(self.root/'jobs'/f'{jid}.log'),result=None)
            self.s['jobs'][jid]=job;s['state']='busy'
            try:self.launch_worker(s,'run',script=script,workroot=lease['workroot'],payload=r.get('payload',{}),binding_file=str(Path(lease['workroot'])/'.sw-broker/session.json'),lease_id=lease['id'],log_file=job['log_file'],job_id=jid)
            except Exception:job['state']='failed';s['state']='quarantined';self.persist();raise
            return job
        if action=='recheck':
            if lease['state']!='active' or s.get('worker') or s['state']=='closed':raise RuntimeError('RECHECK_REQUIRES_ACTIVE_LEASE_AND_NO_WORKER')
            s.update(state='checking',error=None);self.launch_worker(s,'probe');return self.lease_response(lease)
        if action=='release':
            if lease['state']=='released':return dict(state=s['state'],lease_state='released')
            if s.get('lease_id')!=lease['id']:raise RuntimeError('Lease no longer owns session')
            if s.get('worker'):raise RuntimeError('Wait for current worker before release')
            if s['state']=='closed':lease['state']='released';self.persist();return dict(released=True)
            s['state']='releasing';self.launch_worker(s,'release',workroot=lease['workroot']);return dict(state='releasing')
        if action=='shutdown':
            if s['state']=='closed':return dict(state='closed',lease_state=lease['state'])
            if s.get('lease_id')!=lease['id']:raise RuntimeError('Shutdown requires current lease; released leases cannot affect reused sessions')
            if s.get('worker'):raise RuntimeError('Wait for current worker before shutdown')
            s['state']='stopping';self.launch_worker(s,'shutdown');return dict(state='stopping')
        raise ValueError('Unknown action')
    def worker_result(self,s,result):
        if result.get('startup') and hasattr(self.n,'restore_journal'):self.n.restore_journal(force=True)
        w=s.pop('worker');op=w['operation'];s['worker']=None;s['documents']=result.get('documents',[]);s['last_check']=time.time()
        if result.get('rot'):
            s['binding']=dict(**s['process'],rot=result['rot'],start_utc=result['start_utc'],desktop=s['desktop'])
            if s.get('lease_id'):
                lease=self.s['leases'][s['lease_id']];atomic(Path(lease['workroot'])/'.sw-broker/session.json',s['binding'])
        if op=='run':
            job=self.s['jobs'][w['job_id']];job.update(state='succeeded'if result['ok']else'failed',finished=time.time(),result=result)
            # A timed out job cannot silently return the session to service.
            if job.get('timed_out'):s.update(state='quarantined',error='JOB_FINISHED_AFTER_TIMEOUT_REVIEW_REQUIRED')
            else:s.update(state='ready'if result['ok']else'quarantined',error=result.get('error'))
        elif op=='release':
            if result['ok']and not s['documents']:
                lease=self.s['leases'][s['lease_id']];lease['state']='released';s.update(state='idle',lease_id=None,error=None)
            else:s.update(state='quarantined',error=result.get('error')or'RELEASE_DOCUMENTS_REMAIN')
        elif op=='shutdown':
            if result['ok']:
                if s.get('lease_id'):self.s['leases'][s['lease_id']]['state']='released'
                s.update(state='stopping',lease_id=None,error=None)
            else:s.update(state='quarantined',error=result.get('error'))
        elif w.get('timed_out'):
            s.update(state='quarantined',error='PROBE_FINISHED_AFTER_TIMEOUT_RECHECK_REQUIRED')
        elif result.get('ok'):
            if op=='initialize':s['initialized']=True
            if result.get('startup'):
                if s.get('lease_id'):s['state']='ready'
                elif not s['documents']:s['state']='idle'
                else:s.update(state='quarantined',error='UNLEASED_SESSION_HAS_DOCUMENTS')
                s['error']=None if s['state']in ['ready','idle']else s['error']
            elif s['state']not in ['startup_failed','quarantined']:s['state']='starting'
        else:
            s['last_probe_error']=result.get('error')
            if s['state']=='checking':s.update(state='quarantined',error=result.get('error'))
        s['next_probe']=time.time()+self.c['poll_seconds'];self.event('worker_result',session_id=s['id'],operation=op,ok=result.get('ok'),startup=result.get('startup'),error=result.get('error'));self.persist()
    def tick(self):
        now=time.time()
        if hasattr(self.n,'restore_journal'):self.n.restore_journal()
        if now-self.metrics.get('time',0)>=self.c['poll_seconds']:self.metrics=self.n.resources()
        for s in self.s['sessions'].values():
            if s['state']=='closed':continue
            if not self.n.matches(s['process']):
                w=s.get('worker')
                if w and self.n.matches(w['process']):
                    s.update(state='quarantined',error='SOLIDWORKS_GONE_WAITING_FOR_OWN_WORKER');continue
                if w:
                    path=Path(w['folder'])/'result.json'
                    self.worker_result(s,read(path) if path.exists() else dict(ok=False,startup=False,error='WORKER_EXITED_WITHOUT_RESULT'))
                    if w.get('job_id'):self.s['jobs'][w['job_id']].update(state='failed',error='SOLIDWORKS_EXITED_OR_IDENTITY_CHANGED')
                s.update(state='closed',error='PROCESS_EXITED_OR_IDENTITY_CHANGED',worker=None);self.persist();continue
            w=s.get('worker')
            if w:
                path=Path(w['folder'])/'result.json'
                # The worker may publish its file immediately before exiting. Check once
                # for exit first. A still-running worker must retain the session.
                if not self.n.matches(w['process']):
                    result = read(path) if path.is_file() else dict(
                        ok=False, startup=False, error='WORKER_EXITED_WITHOUT_RESULT')
                    self.worker_result(s, result)
                else:
                    if w.get('job_id'):
                        timeout = self.s['jobs'][w['job_id']]['timeout']
                    elif w.get('operation')=='initialize':
                        # Initial binding competes with CAD startup. Respect the
                        # original session deadline, not the shorter probe budget.
                        timeout = self.c['startup_timeout_seconds'] - (w['started'] - s['created'])
                    else:
                        timeout = self.c['probe_timeout_seconds']
                    if now-w['started']>timeout:
                        w['timed_out']=True
                        s.update(state='quarantined',error='WORKER_TIMEOUT_PROCESS_PRESERVED')
                        if w.get('job_id'):self.s['jobs'][w['job_id']].update(state='timed_out',timed_out=True)
                        self.persist()
                continue
            if s['state']=='checking':
                self.launch_worker(s,'probe');continue
            if s['state']=='starting':
                if now-s['created']>self.c['startup_timeout_seconds']:
                    s.update(state='startup_failed',error='STARTUP_NOT_COMPLETED; no modeling lease is usable')
                    if not s.get('failure_recorded'):self.s['failures'].append(now);s['failure_recorded']=True
                    self.persist();continue
                if now>=s['next_probe']:self.launch_worker(s,'initialize'if not s['initialized']else'probe')
            elif s['state']in ['idle','ready']:
                if self.policy.process_pressure(s,self.metrics):self.s['desktops'][s['desktop']]['draining']=True;s.update(state='draining',error='PROCESS_RESOURCE_PRESSURE');self.persist()
            # Quarantined sessions are never blindly reprobed while an abandoned worker lives.
        for d in self.s['desktops'].values():
            active=[s for s in self.s['sessions'].values()if s['desktop']==d['name']and s['state']!='closed']
            g=sum(self.metrics['processes'].get(str(s['process']['pid']),{}).get('gdi',0)for s in active);u=sum(self.metrics['processes'].get(str(s['process']['pid']),{}).get('user',0)for s in active)
            d.update(observed_gdi=g,observed_user=u,heap_used_unknown=True)
            if g>=self.c['desktop_gdi_soft']or u>=self.c['desktop_user_soft']:d['draining']=True
            if not active and not d.get('closed'):
                self.n.close_desktop(d['name']);d.update(closed=True,draining=True)
        self.persist();atomic(self.root/'heartbeat.json',dict(pid=os.getpid(),time=now))

def serve(root,config):
    import msvcrt
    from native import Windows
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    lock=(root/'broker.lock').open('a+b');lock.seek(0)
    if lock.read(1)==b'':lock.write(b'0');lock.flush()
    lock.seek(0)
    try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:return
    broker=Broker(root,read(config),Windows())
    while True:
        try:
            broker.tick()
            for p in sorted((root/'inbox').glob('*.json')):
                try:
                    req=read(p);result=dict(ok=True,result=broker.request(req))
                except Exception as e:result=dict(ok=False,error=str(e))
                atomic(root/'outbox'/p.name,result);p.unlink()
        except Exception as e:broker.event('broker_tick_error',error=str(e),trace=traceback.format_exc())
        if getattr(broker,'stopping',False):
            if hasattr(broker.n,'restore_journal'):broker.n.restore_journal(force=True)
            atomic(root/'heartbeat.json',dict(pid=os.getpid(),time=0));break
        time.sleep(.25)

def ensure_server(root,config):
    heartbeat=Path(root)/'heartbeat.json'
    if heartbeat.exists()and time.time()-read(heartbeat)['time']<8:return
    log=Path(root)/'service.log';log.parent.mkdir(parents=True,exist_ok=True)
    with log.open('ab')as f:subprocess.Popen([sys.executable,str(BASE/'broker.py'),'serve','--root',str(root),'--config',str(config)],stdin=subprocess.DEVNULL,stdout=f,stderr=f,creationflags=0x08000000,close_fds=True)
    deadline=time.time()+15
    while time.time()<deadline:
        if heartbeat.exists()and time.time()-read(heartbeat)['time']<3:return
        time.sleep(.2)
    raise RuntimeError('Broker did not become healthy; see service.log')
def call(root,config,r):
    ensure_server(root,config);rid=uuid.uuid4().hex;atomic(Path(root)/'inbox'/f'{rid}.json',r);out=Path(root)/'outbox'/f'{rid}.json';deadline=time.time()+20
    while time.time()<deadline:
        if out.exists():
            result=read(out)
            if not result['ok']:raise RuntimeError(result['error'])
            return result['result']
        time.sleep(.15)
    raise TimeoutError('Broker response timeout; request ID '+rid+' retained; do not blindly repeat run')

def finished_wait(action, result):
    # A shutdown worker can outlive the shorter probe timeout. Keep polling
    # the original lease within --wait, without another shutdown request.
    state = result.get('state')
    if result.get('lease_state') == 'released':
        return True
    if action == 'shutdown' and state == 'quarantined' and result.get('error') in (
            'WORKER_TIMEOUT_PROCESS_PRESERVED', 'SOLIDWORKS_GONE_WAITING_FOR_OWN_WORKER'):
        return False
    return state in ('ready','succeeded','failed','timed_out','quarantined','startup_failed','closed','idle')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['serve','status','acquire','lease','run','job','release','shutdown','recheck','stop-service']);p.add_argument('--root',default=str(BASE/'runtime'));p.add_argument('--config',default=str(BASE/'config.json'));p.add_argument('--owner');p.add_argument('--workroot');p.add_argument('--lease');p.add_argument('--script');p.add_argument('--payload');p.add_argument('--job-id');p.add_argument('--timeout',type=int);p.add_argument('--wait',type=int,default=0)
    a=p.parse_args()
    if a.action=='serve':return serve(a.root,a.config)
    r=dict(action=a.action)
    if a.lease:r.update({k:v for k,v in read(a.lease).items()if k in ['lease_id','token']})
    for arg in ['owner','workroot','script','job_id','timeout']:
        if getattr(a,arg) is not None:r[arg]=getattr(a,arg)
    if a.payload:r['payload']=read(a.payload)
    result=call(a.root,a.config,r)
    if a.wait:
        deadline=time.time()+a.wait
        while time.time()<deadline:
            if finished_wait(a.action,result):break
            if a.action=='acquire':r=dict(action='lease',**{k:v for k,v in read(result['lease_file']).items()if k in ['lease_id','token']})
            elif a.action=='run':r=dict(action='job',lease_id=r['lease_id'],token=r['token'],job_id=result['id'])
            elif a.action in ['release','shutdown','recheck']:r=dict(action='lease',lease_id=r['lease_id'],token=r['token'])
            time.sleep(1);result=call(a.root,a.config,r)
    print(json.dumps(result,ensure_ascii=True,indent=2))
    if result.get('lease_state')=='released' or (a.action=='shutdown' and result.get('state')=='closed'):return 0
    if a.wait and result.get('state')in ['starting','checking','busy','running','releasing','stopping']:return 3
    if result.get('state')in ['failed','timed_out','quarantined','startup_failed','closed']:return 2
    return 0
if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:print(json.dumps(dict(ok=False,error=str(e)),ensure_ascii=True));sys.exit(1)
