import {test} from 'node:test';
import assert from 'node:assert/strict';
import {tmpdir} from 'node:os';
import {mkdirSync, mkdtempSync,rmSync,existsSync,readFileSync,writeFileSync,realpathSync} from 'node:fs';
import {resolve,basename,dirname,join} from 'node:path';
import {setImmediate as immediate} from 'node:timers/promises';
import {HOUR,Store,localTime,uid} from '../lib/store.mjs';
import {Scheduler} from '../lib/scheduler.mjs';
import {Portal} from '../lib/portal.mjs';
import {Agent} from '../lib/codex.mjs';
import {suggest,planErrors} from '../public/plan.mjs';
import {requestErrors,pairFiles,drawingId} from '../public/spec.mjs';
import {stage,sourceDir,previewDir,archivePath,hash,publish,statusFile,order,jobDir,inputs} from '../lib/files.mjs';

const date=(hh,mm=0,ss=0,day=24)=>Date.UTC(2026,11,day,hh-8,mm,ss);
const at=date(10), owner='a', other='b';
const pool=Array.from({length:5},(_,i)=>({no:i+1,name:'工位 '+(i+1),id:'00000000-0000-0000-0000-'+String(i+1).padStart(12,'0')}));
const request={type:'shaft',stock:'',surfaces:['outer','end'],allowance:'2'};
const file=n=>({name:n,size:120});
const spec={type:'shaft',material:'40Cr',heat:'temper',level:'T235',blank:'',outer:'2',inner:'2',end:'2',ra:'6.3',small:'select',taper:'straight'};
const makePart=i=>({id:'0'+String(i).padStart(10,'0'),rev:'0',name:'轴'+i,material:'40Cr',outputId:'W'+String(i).padStart(10,'0'),config:'默认',axis:'Y',
  extent:[32,50,32],center:[0,0],request,spec,block:[],hints:[],pages:[],rows:[
   {kind:'end',id:0,station:0,sign:-1,boundary:true,allowed:['rough','exact','cast'],title:'左端',label:'Y=0'},
   {kind:'outer',id:1,diameter:32,span:[0,50],allowed:['rough','exact','cast','later'],title:'外圆',label:'Φ32'},
   {kind:'end',id:2,station:50,sign:1,boundary:true,allowed:['rough','exact','cast'],title:'右端',label:'Y=50'}
]});
function lab(t){
  const top=resolve(process.env.DRAWING_TEST_ROOT||'../workstation-data/checks');
  mkdirSync(top,{recursive:true});
  const home=mkdtempSync(join(top,'isolated-'));
  const db=new Store(home,5),cfg={station:home,outputRoot:join(home,'share'),parallel:5};
  mkdirSync(cfg.outputRoot);
  t.after(()=>{
    db.close();
    assert.equal(realpathSync(dirname(home)),realpathSync(top));
    assert.match(basename(home),/^isolated-[a-zA-Z0-9_-]+$/);
    if(realpathSync(home)===join(realpathSync(top),basename(home)))rmSync(home,{recursive:true,force:true});
  });
  return {db,home,cfg};
}
function prep(db,n=1,user=owner,initial=0){
  const parts=Array.from({length:n},(_,i)=>makePart(i+initial+1));
  const pairs=parts.map((p,i)=>({title:p.id,part:i*2,drawing:i*2+1}));
  const files=parts.flatMap(p=>['SLDPRT','SLDDRW'].map(ext=>file(p.id+'.'+ext)));
  let d=db.newIntake(user,{spec:request,pairs,parts,files,submitter:'本机验收'},at);
  d=db.saveIntake(d.id,{state:'ready',revision:1},'uploading');
  const plans=parts.map(p=>({...suggest(p),confirmed:true,reviewed:true}));
  return {d,plans};
}
async function until(fn){
  for(let i=0;i<25000;i++){if(fn())return;await immediate();}
  assert.fail('等待状态切换超时');
}
function mocks(env,extra={}){
  const {db,cfg,home}=env;
  const trace={published:0,closed:[],interrupted:[],jobs:[],started:[],pending:new Map(),errors:[]};
  const native={
    closeStation:async id=>{trace.closed.push(id);},
    verify:async job=>({docs:['part','drawing','preview'],metrics:{native:true}}),
    ...extra.native
  };
  const functions={
    prepare:async (settings,h,input,job)=>{
      const root=jobDir(cfg,job.id);mkdirSync(root,{recursive:true});
      if(extra.preparing)await extra.preparing;
      return {root,text:job.id,images:[]};
    },
    stage:async (settings,h,d,j)=>archivePath(settings,j),
    statusFile:async ()=>{},
    publish:async (settings,h,d,j)=>{trace.published++;return {files:[1,2,3,4],path:j.archive};},
    ...extra.functions
  };
  const factory=(root,notify)=>{
    const id=basename(root);
    let done;
    return {
      async resume(thread){
        trace.jobs.push({thread,id});
        if(extra.external?.includes(thread))throw Error('already has an active writer');
      },
      async run(){
        trace.started.push(id);notify('started','fixed-turn-'+trace.started.length);
        if(extra.answer)return extra.answer;
        return new Promise((resolve,reject)=>{
          done=reject;trace.pending.set(id,resolve);
        });
      },
      async interrupt(){trace.interrupted.push(id);done?.(Error('stopped'));},
      async close(){}
    };
  };
  const scheduler=new Scheduler(db,cfg,home,native,pool,{factory,functions,onLog:(id,e)=>trace.errors.push(e.message)});
  return {scheduler,trace};
}
const success={status:'ready',visualChecked:true,nativeChecked:true,summary:'合格',basis:'实测'};
const isStatus=status=>e=>e.status===status;

test('北京时间严格执行三档时段，午夜清零',t=>{
  const {db}=lab(t);
  for(const [h,m,s,max] of [[7,59,59,0],[8,0,0,5],[11,59,59,5],[12,0,0,5],[16,59,59,5],[17,0,0,0],[17,59,59,0],[18,0,0,3],[20,59,59,3],[21,0,0,0],[23,59,59,0],[0,0,0,0]]){
    const time=date(h,m,s);
    assert.equal(db.quota(owner,time).max,max);
    if(!max)assert.throws(()=>db.capacity(owner,1,time),isStatus(403));
  }
  assert.equal(localTime(date(0)).date,'2026-12-24');
  const {d,plans}=prep(db,5);
  const jobs=db.admit(d.id,owner,plans,date(11,59,59),pool);
  assert.equal(db.quota(owner,date(11,59,59)).left,0);
  assert.equal(db.quota(other,date(11,59,59)).left,5);
  assert.throws(()=>db.capacity(other,1,at),isStatus(409));
  for(const j of jobs)db.move(j.id,'starting',{state:'stopped'});
  assert.throws(()=>db.capacity(owner,1,at),isStatus(429));
  assert.equal(db.quota(owner,date(12)).left,5);
  assert.throws(()=>db.capacity(owner,4,date(18)),isStatus(429));
  assert.equal(db.quota(owner,date(8,0,0,25)).left,5);
});

test('仅收同名配套原件和有效的最小工艺字段',()=>{
  const ok=[file('00000000001.SLDPRT'),file('00000000001.slddrw')];
  assert.equal(pairFiles(ok).errors.length,0);
  for(const fs of [[ok[0]],[...ok,ok[0]],[...ok,file('a.pdf')],[file('../x.SLDPRT'),ok[1]],[file('NUL.SLDPRT'),ok[1]],[file('a.SLDPRT'),file('b.SLDDRW')],[{...ok[0],size:0},ok[1]],Array(6).fill(ok).flat()])
    assert(pairFiles(fs).errors.length);
  assert.equal(drawingId('00000000001'),'W0000000001');
  assert.equal(drawingId('ABC'),'');
  const plate={type:'plate',allowance:'',stock:'8',surfaces:[]};
  for(const r of [request,plate])assert.deepEqual(requestErrors(r),{});
  for(const r of [{...request,allowance:'-1'},{...request,allowance:0},{...request,surfaces:[]},{...request,surfaces:['other']},{...plate,stock:''},{...plate,stock:'NaN'},{...request,script:'x'}])
    assert(Object.keys(requestErrors(r)).length);
});

test('资料核对、恶意改参、重复图号和越权归属',t=>{
  const env=lab(t),{scheduler}=mocks(env),{db}=env;
  const {d,plans}=prep(db,2);
  for(const edit of [p=>{p.confirmed=false;},p=>{p.datum='1';},p=>{delete p.picks[1];},p=>{p.picks[1].allow='-2';},p=>{p.picks[1].mode='bogus';},p=>{p.picks[1].extra=1;}]){
    const bad=structuredClone(plans);edit(bad[1]);
    assert.throws(()=>scheduler.dispatch(d,owner,bad,at),isStatus(422));
    assert.equal(db.active().length,0);
  }
  assert.throws(()=>db.intake(d.id,other),isStatus(404));
  assert.throws(()=>scheduler.dispatch(d,other,plans,at),isStatus(404));
  const dup=db.saveIntake(d.id,{parts:[d.parts[0],d.parts[0]]});
  assert.throws(()=>scheduler.dispatch(dup,owner,plans,at),isStatus(409));
  assert.equal(db.quota(owner,at).used,0);
});

test('并行 5 个单件工位，重复点击幂等，第 6 件繁忙且不扣额',async t=>{
  const env=lab(t),{db}=env,{scheduler,trace}=mocks(env);
  const {d,plans}=prep(db,5);
  const jobs=scheduler.dispatch(d,owner,plans,at);
  assert.deepEqual(jobs.map(j=>j.thread),pool.map(s=>s.id));
  assert.equal(scheduler.free().length,0);
  assert.deepEqual(scheduler.dispatch(db.intake(d.id),owner,plans,at).map(j=>j.id),jobs.map(j=>j.id));
  const extra=prep(db,1,other,6);
  assert.throws(()=>scheduler.dispatch(extra.d,other,extra.plans,at),isStatus(409));
  assert.equal(db.quota(other,at).used,0);
  await until(()=>trace.started.length===5);
  assert.equal(new Set(trace.started).size,5);
  const pending=[...scheduler.tasks.values()].map(t=>t.promise);
  for(const j of jobs)trace.pending.get(j.id)(success);
  await Promise.all(pending);
  assert.equal(trace.published,5);
  assert.equal(db.active().length,0);
  assert.equal(scheduler.free().length,5);
  for(const job of jobs)assert.equal(db.job(job.id).state,'complete');
});
test('工位被占先换另一固定工位，全部被占则无扣额、无开画',async t=>{
  const env=lab(t),{db}=env;
  for(const n of [1,5]){
    const {scheduler,trace}=mocks(env,{external:pool.slice(0,n).map(w=>w.id),answer:success});
    const {d,plans}=prep(db,1,owner,n);
    const [j]=scheduler.dispatch(d,owner,plans,at);
    await scheduler.tasks.get(j.id).promise;
    const result=db.job(j.id);
    assert.equal(trace.jobs.length,Math.min(5,n+1));
    assert.equal(result.state,n===1?'complete':'failed');
    if(n===1)assert.equal(result.thread,pool[1].id);
    else{assert.equal(result.started,null);assert.equal(trace.published,0);assert.match(result.reason,/繁忙/);}
  }
  assert.equal(db.quota(owner,at).used,1);
});
test('按实际开画起算 60 分钟，超时通知分支，停止并禁止发布',async t=>{
  t.mock.timers.enable({apis:['Date','setTimeout'],now:at});
  let ready;
  const preparing=new Promise(r=>{ready=r;});
  const env=lab(t),{db,cfg}=env,{scheduler,trace}=mocks(env,{preparing});
  const {d,plans}=prep(db);
  const [j]=scheduler.dispatch(d,owner,plans);
  const task=scheduler.tasks.get(j.id);
  t.mock.timers.tick(90000);
  assert.equal(db.job(j.id).started,null);
  ready();
  await until(()=>trace.started.length===1);
  const started=db.job(j.id);
  assert.equal(started.started,at+90000);
  assert.equal(started.deadline,at+90000+HOUR);
  t.mock.timers.tick(HOUR-1);
  assert.equal(db.job(j.id).state,'drawing');
  t.mock.timers.tick(1);
  await until(()=>!scheduler.tasks.has(j.id));
  await task.promise;
  assert.equal(db.job(j.id).state,'timeout');
  assert.equal(db.job(j.id).stopped,started.deadline);
  assert(existsSync(join(jobDir(cfg,j.id),'STOP')));
  assert.match(db.job(j.id).reason,/60 分钟/);
  assert.deepEqual(trace.interrupted,[j.id]);
  assert.equal(trace.published,0);
  assert.equal(scheduler.free().length,5);
});
test('分支拒绝交互请求并中断当前绘图，不等待网页回答',async()=>{
  const agent=new Agent({},'.');
  const sent=[];
  agent.thread=pool[2].id;
  agent.send=x=>sent.push(x);
  agent.rpc=async(method,args)=>{sent.push({method,...args});return {};};
  const result=agent.run('测试');
  agent.receive(JSON.stringify({method:'turn/started',params:{threadId:agent.thread,turn:{id:'start'}}}));
  agent.receive(JSON.stringify({id:3,method:'item/tool/requestUserInput',params:{threadId:agent.thread}}));
  await assert.rejects(result,isStatus(422));
  assert(sent.some(m=>m.id===3&&m.error));
  assert(sent.some(m=>m.method==='turn/interrupt'&&m.turnId==='start'));
});
test('资料提交前保持草稿，拆批后源文件、预览和修改值对应原件',async t=>{
  const env=lab(t),{db,home,cfg}=env;
  const portal=new Portal(db,cfg,home);
  const {d,plans}=prep(db,3);
  plans[1].picks[1].allow='2.1';
  const body={revision:1,selected:[true,false,false],plans};
  assert.equal(portal.saveDraft(d,body).revision,2);
  assert.throws(()=>portal.saveDraft(d,body),isStatus(409));
  const saved=db.intake(d.id);
  const [first]=db.admit(d.id,owner,[plans[0],null,null],at,pool);
  const split=db.intake(db.intake(d.id).remaining);
  assert.equal(split.saved[0].picks[1].allow,'2.1');
  assert.equal(sourceDir(home,split,0),sourceDir(home,saved,1));
  assert.equal(previewDir(home,split,1),previewDir(home,saved,2));
  assert.equal(db.quota(owner,at).used,1);
  assert.equal(inputs(home,split,1)[0].name,d.files[4].name);
  db.admit(split.id,owner,[split.saved[0],null],at,pool.slice(1));
  const last=db.intake(db.intake(split.id).remaining);
  assert.equal(previewDir(home,last,0),previewDir(home,saved,2));
  assert.equal(db.quota(owner,at).used,2);
  assert.equal(db.job(first.id).part.id,d.parts[0].id);
});

test('公开版新建独立工位会话，只读取本地登录状态和本件目录',async()=>{
  for (const group of ['rough','fixture']){
    const settings={workerMode:'local',group};
    const calls=[];
    const rpc=async(method,params)=>{
      calls.push(method);
      if(method==='account/read')return {account:{type:'local'}};
      assert.equal(method,'thread/start');
      assert.equal(params.cwd,resolve('.'));
      assert.equal(params.ephemeral,true);
      assert.equal(params.developerInstructions.includes('夹具图工作分支'),group==='fixture');
      assert.ok(!params.threadId&&!params.projectId);
      return {thread:{id:group+'-example'},cwd:params.cwd,approvalPolicy:params.approvalPolicy,
              sandbox:{type:'dangerFullAccess'}};
    };
    const probe=new Agent(settings,'.');
    probe.init=async()=>{};
    probe.rpc=rpc;
    assert.equal(await probe.check(),true);
    const job=new Agent(settings,'.');
    job.init=async()=>{};
    job.rpc=rpc;
    assert.equal(await job.resume('slot-1','example'),group+'-example');
    assert.deepEqual(calls,['account/read','thread/start']);
  }
});
