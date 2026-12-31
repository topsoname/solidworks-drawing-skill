import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdirSync,mkdtempSync,rmSync,existsSync,readFileSync,writeFileSync,realpathSync} from 'node:fs';
import {resolve,basename,dirname,join} from 'node:path';
import {setImmediate as immediate} from 'node:timers/promises';
import {HOUR,Store,localTime} from '../lib/store.mjs';
import {Scheduler} from '../lib/scheduler.mjs';
import {Portal} from '../lib/portal.mjs';
import {Agent} from '../lib/codex.mjs';
import {resolveIntake} from '../lib/evidence.mjs';
import {newBrief} from '../public/instructions.mjs';
import {suggest,planErrors} from '../public/plan.mjs';
import {requestErrors,pairFiles,drawingId} from '../public/spec.mjs';
import {sourceDir,previewDir,archivePath,jobDir,inputs,order} from '../lib/files.mjs';

const date=(hh,mm=0,ss=0,day=24)=>Date.UTC(2026,11,day,hh-8,mm,ss);
const at=date(10), owner='a', other='b';
const pool=Array.from({length:5},(_,i)=>({no:i+1,name:'工位 '+(i+1),id:'00000000-0000-0000-0000-'+String(i+1).padStart(12,'0')}));
const request={type:'shaft',stock:'',surfaces:['outer','end'],allowance:'2',blankMode:'default'};
const plate={type:'plate',allowance:'',stock:'8',surfaces:[],blankMode:'default'};
const file=n=>({name:n,size:120});
const spec={type:'shaft',heat:'temper',level:'T235',blank:'',outer:'2',inner:'2',end:'2',ra:'6.3',small:'select',taper:'straight'};
const makePart=i=>({id:'0'+String(i).padStart(10,'0'),rev:'0',name:'示例轴'+i,material:'DEMO-'+i,outputId:'W'+String(i).padStart(10,'0'),config:'默认',axis:'Y',
  extent:[32,50,32],center:[0,0],request,spec:{...spec,material:'DEMO-'+i},block:[],hints:[],pages:[],rows:[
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
function prep(db,index=1,user=owner){
  const p=makePart(index);
  const pairs=[{title:p.id,part:0,drawing:1,spec:request}];
  const files=[file(p.id+'.SLDPRT'),file(p.name+' 成品图.SLDDRW')];
  let d=db.newIntake(user,{spec:request,pairs,parts:[p],files,submitter:'本机验收'},at);
  d=db.saveIntake(d.id,{state:'ready',revision:1},'uploading');
  const plans=[{...suggest(p),confirmed:true,reviewed:true,blankConfirmed:true}];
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
  const jobs=pool.map((slot,i)=>{
    const {d,plans}=prep(db,i+1);
    return db.admit(d.id,owner,plans,date(11,59,59),[slot])[0];
  });
  assert.equal(new Set(jobs.map(j=>j.intake)).size,5);
  assert.equal(db.quota(owner,date(11,59,59)).left,0);
  assert.equal(db.quota(other,date(11,59,59)).left,5);
  assert.throws(()=>db.capacity(other,1,at),isStatus(409));
  for(const j of jobs)db.move(j.id,'starting',{state:'stopped'});
  assert.throws(()=>db.capacity(owner,1,at),isStatus(429));
  assert.equal(db.quota(owner,date(12)).left,5);
  assert.throws(()=>db.capacity(owner,4,date(18)),isStatus(429));
  assert.equal(db.quota(owner,date(8,0,0,25)).left,5);
});

test('通用匹配器保留批量与手动绑定，工艺字段仍需有效',()=>{
  const ok=[file('00000000001.SLDPRT'),file('00000000001.slddrw')];
  assert.equal(pairFiles(ok).errors.length,0);
  const more=[...ok,file('轴成品.SLDDRW'),file('轴模型.SLDPRT')];
  const manual=pairFiles(more,[{part:3,drawing:2}]);
  assert.deepEqual(manual.errors,[]);
  assert.deepEqual(manual.pairs.map(p=>[p.part,p.drawing]),[[0,1],[3,2]]);
  for(const fs of [[ok[0]],[...ok,ok[0]],[...ok,file('a.pdf')],[file('../x.SLDPRT'),ok[1]],[file('NUL.SLDPRT'),ok[1]],[file('a.SLDPRT'),file('b.SLDDRW')],[{...ok[0],size:0},ok[1]],Array(6).fill(ok).flat()])
    assert(pairFiles(fs).errors.length);
  assert.equal(drawingId('00000000001'),'W0000000001');
  assert.equal(drawingId('ABC'),'');
  for(const r of [request,plate])assert.deepEqual(requestErrors(r),{});
  for(const r of [{...request,allowance:'-1'},{...request,allowance:0},{...request,surfaces:[]},{...request,surfaces:['other']},{...plate,stock:''},{...plate,stock:'NaN'},{...request,script:'x'}])
    assert(Object.keys(requestErrors(r)).length);
});

test('资料核对、恶意改参、重复图号和越权归属',t=>{
  const env=lab(t),{scheduler}=mocks(env),{db}=env;
  const {d,plans}=prep(db);
  for(const edit of [p=>{p.confirmed=false;},p=>{p.datum='1';},p=>{delete p.picks[1];},p=>{p.picks[1].allow='-2';},p=>{p.picks[1].mode='bogus';},p=>{p.picks[1].extra=1;}]){
    const bad=structuredClone(plans);edit(bad[0]);
    assert.throws(()=>scheduler.dispatch(d,owner,bad,at),isStatus(422));
    assert.equal(db.active().length,0);
  }
  assert.throws(()=>db.intake(d.id,other),isStatus(404));
  assert.throws(()=>scheduler.dispatch(d,other,plans,at),isStatus(404));
  const dup=prep(db,1,other);
  const [live]=db.admit(d.id,owner,plans,at,[pool[0]]);
  assert.throws(()=>scheduler.dispatch(dup.d,other,dup.plans,at),e=>e.status===409&&e.message.includes(live.part.outputId));
  assert.equal(db.quota(other,at).used,0);
  assert.equal(db.quota(owner,at).used,1);
  assert.deepEqual(db.active().map(j=>j.id),[live.id]);
});

test('并行 5 个单件工位，重复点击幂等，第 6 件繁忙且不扣额',async t=>{
  const env=lab(t),{db}=env,{scheduler,trace}=mocks(env);
  const drafts=pool.map((_,i)=>prep(db,i+1));
  const jobs=drafts.flatMap(({d,plans})=>scheduler.dispatch(d,owner,plans,at));
  assert.equal(new Set(jobs.map(j=>j.intake)).size,5);
  assert(jobs.every((j,i)=>j.intake===drafts[i].d.id&&j.item===0&&j.part.id===drafts[i].d.parts[0].id));
  assert.deepEqual(jobs.map(j=>j.thread),pool.map(s=>s.id));
  assert.deepEqual(jobs.map(j=>j.spec.material),drafts.map(({d})=>d.parts[0].material));
  assert.equal(new Set(jobs.map(j=>j.spec.material)).size,5);
  assert.equal(scheduler.free().length,0);
  const again=drafts.flatMap(({d,plans})=>scheduler.dispatch(db.intake(d.id),owner,plans,at));
  assert.deepEqual(again.map(j=>j.id),jobs.map(j=>j.id));
  assert.equal(db.quota(owner,at).used,5);
  const extra=prep(db,6,other);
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
    const {d,plans}=prep(db,n);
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
test('三份单件草稿独立保存，交错提交后各自的原件、预览、材料和单边余量不串件',async t=>{
  t.mock.timers.enable({apis:['Date'],now:at});
  const env=lab(t),{db,home,cfg}=env,{scheduler,trace}=mocks(env,{answer:success});
  const portal=new Portal(db,cfg,home);
  portal.scheduler=scheduler;
  const tasks=[];
  const drafts=[1,2,3].map(i=>{
    const {d,plans}=prep(db,i);
    plans[0].picks[1].allow='2.'+i;
    mkdirSync(sourceDir(home,d,0),{recursive:true});
    mkdirSync(previewDir(home,d,0),{recursive:true});
    for(const f of inputs(home,d,0))writeFileSync(f.path,f.name);
    writeFileSync(join(previewDir(home,d,0),'scan.json'),JSON.stringify({id:d.parts[0].id}));
    const body={revision:1,selected:[true],plans};
    assert.equal(portal.saveDraft(d,body).revision,2);
    assert.throws(()=>portal.saveDraft(d,body),isStatus(409));
    return d;
  });
  assert.equal(db.listDrafts(owner).length,3);
  assert.equal(db.quota(owner,at).used,0);
  for(const [slot,i] of [1,0,2].entries()){
    const d=db.intake(drafts[i].id,owner);
    const proof=portal.confirm(d,{revision:d.revision});
    assert.deepEqual(proof.items[0].files,drafts[i].files.map(f=>f.name));
    const [job]=portal.submit(d,{revision:proof.revision,ticket:proof.ticket,complete:true,
      acknowledged:proof.items.map(item=>item.code)});
    tasks.push(scheduler.tasks.get(job.id).promise);
    const saved=db.intake(job.intake,owner);
    assert.equal(saved.remaining,null);
    assert.equal(job.slot,pool[slot].no);
    assert(job.finalReview.verified&&job.plan.confirmed&&job.plan.reviewed&&job.plan.blankConfirmed);
    const record=order(job);
    assert.equal(record.material,'DEMO-'+(i+1));
    assert.deepEqual(record.faces.map(f=>f.allowance),[2,Number('2.'+(i+1)),2]);
    assert.equal(job.plan.picks[1].allow,'2.'+(i+1));
    assert.equal(job.part.id,drafts[i].parts[0].id);
    const scan=JSON.parse(readFileSync(join(previewDir(home,saved,job.item),'scan.json'),'utf8'));
    assert.equal(scan.id,job.part.id);
    assert.deepEqual(inputs(home,saved,job.item).map(f=>readFileSync(f.path,'utf8')),proof.items[0].files);
    assert.equal(db.quota(owner,at).used,slot+1);
    assert.equal(db.listDrafts(owner).length,2-slot);
  }
  await Promise.all(tasks);
  assert.equal(trace.published,3);
  assert.deepEqual(trace.errors,[]);
  assert.equal(db.active().length,0);
});

test('仅预检模式下载单件粗车工单，保留异名配对、毛坯与逐面留量，不能重复使用确认票据',t=>{
  t.mock.timers.enable({apis:['Date'],now:at});
  const {db,home,cfg}=lab(t),portal=new Portal(db,{...cfg,workerMode:'prepare'},home);
  const {d,plans}=prep(db);
  plans[0].picks[1].allow='1.5';
  const proof=portal.confirm(d,portal.saveDraft(d,{revision:d.revision,selected:[true],plans}));
  assert.equal(proof.prepareOnly,true);
  const body={revision:proof.revision,ticket:proof.ticket,complete:true,acknowledged:proof.items.map(i=>i.code)};
  const {orders}=portal.submit(d,body);
  assert.equal(orders.length,1);
  const [item]=orders;
  assert.equal(item.dispatched,false);
  assert.deepEqual(item.files.map(f=>f.name),d.files.map(f=>f.name));
  assert.equal(item.outputId,d.parts[0].outputId);
  assert.deepEqual([item.manufacturing.blankMode,item.manufacturing.blankConfirmed],['default',true]);
  assert.deepEqual(item.manufacturing.faces.map(f=>f.allowance),[2,1.5,2]);
  assert.throws(()=>portal.submit(d,body),isStatus(409));
  assert.equal(db.active().length,0);
  assert.equal(db.quota(owner,at).used,0);
});

for(const [label,spec,note] of [['粗车',request,'实心圆钢 Φ40×60'],['板材下料',plate,'板厚 8 mm']]){
  test(label+' 每次只收一个模型和一张工程图，允许异名和逆序，毛坯模式必选',t=>{
    t.mock.timers.enable({apis:['Date'],now:at});
    const {db,home,cfg}=lab(t),portal=new Portal(db,cfg,home);
    const user={id:owner,name:'甲'},files=[file('成品图.SLDDRW'),file('异名模型.sldprt')];
    const open=body=>portal.create(user,body);
    const extra=[file('另一件.SLDPRT'),file('另一件.SLDDRW')];
    for(const fs of [[],[files[0]],[files[1]],[...files,extra[0]],[...files,extra[1]],[...files,...extra]]){
      assert.throws(()=>open({files:fs,spec}),isStatus(409));
    }
    const binding={part:1,drawing:0,spec};
    assert.throws(()=>open({files:[...files,...extra],sets:[binding,{part:2,drawing:3,spec}]}),isStatus(409));
    assert.throws(()=>open({files,sets:[binding,binding]}),isStatus(409));
    for(const fs of [[files[0],extra[1]],[files[1],extra[0]],[files[1],file('成品图.pdf')]]){
      assert.throws(()=>open({files:fs,spec}),isStatus(422));
    }
    assert.throws(()=>open({files,sets:[{part:0,drawing:1,spec}]}),isStatus(422));
    const {blankMode,...absent}=spec;
    const custom={...spec,blankMode:'custom'};
    for(const bad of [absent,{...absent,blankInfo:note},{...spec,blankMode:'other'},custom,
      {...custom,blankInfo:'   '},{...spec,blankInfo:note}]){
      assert.throws(()=>open({files,spec:bad}),isStatus(422));
      assert.throws(()=>open({files,sets:[{...binding,spec:bad}]}),isStatus(422));
    }
    assert.equal(db.openIntakes(owner),0);
    const first=open({files,spec});
    const second=open({files,sets:[{...binding,spec:{...custom,blankInfo:' '+note+' '}}]});
    for(const [result,mode] of [[first,'default'],[second,'custom']]){
      const d=db.intake(result.id,owner),[pair]=d.pairs;
      assert.deepEqual([d.pairs.length,pair.part,pair.drawing,pair.spec.blankMode],[1,1,0,mode]);
      assert.deepEqual(inputs(home,d,0).map(f=>f.name),[files[1].name,files[0].name]);
      if(mode==='custom')assert.equal(pair.spec.blankInfo,note);
      else assert(!Object.hasOwn(pair.spec,'blankInfo'));
    }
    assert.equal(db.quota(owner,at).used,0);
  });
}

test('旧批量草稿可读，选中其中一件或全部均不能绕开单件限制',t=>{
  const env=lab(t),{db,cfg,home}=env,{scheduler,trace}=mocks(env);
  const portal=new Portal(db,cfg,home);
  const a=prep(db),b=prep(db,2);
  const d=db.saveIntake(a.d.id,{files:[...a.d.files,...b.d.files],parts:[...a.d.parts,...b.d.parts],
    pairs:[a.d.pairs[0],{...b.d.pairs[0],part:2,drawing:3}]});
  const old=[a.plans[0],b.plans[0]];
  for(const plans of [old,[old[0],null]]){
    assert.throws(()=>portal.saveDraft(d,{revision:d.revision,plans,selected:plans.map(Boolean)}),isStatus(409));
    assert.throws(()=>scheduler.dispatch(d,owner,plans,at),isStatus(409));
    assert.throws(()=>db.admit(d.id,owner,plans,at,pool),isStatus(409));
  }
  assert.equal(db.intake(d.id).parts.length,2);
  assert.equal(db.quota(owner,at).used,0);
  assert.deepEqual(trace.jobs,[]);
});

test('毛坯确认和资料总确认独立，旧草稿和直接派单均不能跳过毛坯核对',t=>{
  const env=lab(t),{db,cfg,home}=env,{scheduler,trace}=mocks(env);
  const portal=new Portal(db,cfg,home);
  const {d,plans}=prep(db);
  const [part]=d.parts,[ready]=plans;
  const draft=plan=>portal.saveDraft(d,{revision:db.intake(d.id).revision,plans:[plan],selected:[true]});
  const unconfirmed={...ready};delete unconfirmed.blankConfirmed;
  assert.notEqual(suggest(part).blankConfirmed,true);
  for(const plan of [unconfirmed,{...ready,blankConfirmed:false},{...ready,blankConfirmed:'true'}]){
    assert.ok(planErrors(plan,part,part.spec).blankConfirmed);
    if(typeof plan.blankConfirmed==='string')assert.throws(()=>draft(plan),isStatus(422));
    else{
      const saved=draft(plan);
      assert.throws(()=>portal.confirm(d,{...saved,blankConfirmed:true}),isStatus(422));
    }
    const current=db.intake(d.id);
    assert.throws(()=>scheduler.dispatch(current,owner,[plan],at,true),isStatus(422));
    assert.throws(()=>db.admit(d.id,owner,[plan],at,pool,true),isStatus(422));
  }
  const proof=portal.confirm(d,draft(ready));
  assert.equal(proof.items[0].blankConfirmed,true);
  assert.equal(proof.items[0].blankMode,'default');
  assert.throws(()=>portal.submit(d,{revision:proof.revision,ticket:proof.ticket,complete:false,
    acknowledged:proof.items.map(i=>i.code)}),isStatus(422));
  const legacy=structuredClone(part);
  delete legacy.request.blankMode;
  const old=db.saveIntake(d.id,{parts:[legacy]});
  assert.throws(()=>portal.confirm(old,{revision:old.revision}),isStatus(422));
  assert.throws(()=>scheduler.dispatch(old,owner,plans,at),isStatus(422));
  assert.throws(()=>db.admit(old.id,owner,plans,at,pool),isStatus(422));
  assert.equal(db.quota(owner,at).used,0);
  assert.deepEqual(trace.jobs,[]);
});

test('下料按已确认的实际板厚派单，换板厚或毛坯说明后原确认失效',async t=>{
  t.mock.timers.enable({apis:['Date'],now:at});
  const env=lab(t),{db,home,cfg}=env,{scheduler,trace}=mocks(env,{answer:success});
  const portal=new Portal(db,cfg,home);
  portal.scheduler=scheduler;
  const model='000000000990.SLDPRT',user={id:owner,name:'甲'};
  const scan={ok:true,model:{config:'默认',material:'DEMO-22',cylindrical_axes:[],
    planes:[{face:0,axis:'Z',sign:-1,station:0},{face:1,axis:'Z',sign:1,station:8}]},
    bounds:[0,0,0,195,110,8],flags:[],sheets:[{name:'图纸1'}],triangles:1,
    faces:[{j:0,code:[4001,21450,[0,0,0,195,110,0]]},{j:1,code:[4001,21450,[0,0,8,195,110,8]]},
      {j:2,code:[4001,1560,[0,0,0,195,0,8]]}],
    finished:{views:[{}],marks:[{kind:4,display:['8.2（含调整量0.2）'],model_mm:8}]},
    partProps:{图号:'00000000099',版本:'0',名称:'示例板'}};
  for(const [mode,stock] of [['default','10'],['custom','12']]){
    const spec={...newBrief('plate'),blankMode:mode,...(mode==='custom'?{blankInfo:'板厚 12 mm'}:{})};
    const {id}=portal.create(user,{files:[file(model),file('板件成品图.SLDDRW')],spec});
    const part=resolveIntake(scan,model,db.intake(id).pairs[0].spec,{},()=>[]);
    assert.equal(part.spec.stock,stock);
    const d=db.saveIntake(id,{state:'ready',revision:1,parts:[part]},'uploading');
    const plan=suggest(part);
    const save=blankConfirmed=>portal.saveDraft(d,{revision:db.intake(id).revision,
      selected:[true],plans:[{...plan,blankConfirmed}]});
    assert.throws(()=>portal.confirm(d,save(false)),isStatus(422));
    const proof=portal.confirm(d,save(true)),[item]=proof.items;
    assert.deepEqual([item.blankMode,item.blankConfirmed,item.stock,item.blankInfo],[mode,true,stock,spec.blankInfo]);
    const send=()=>portal.submit(d,{revision:proof.revision,ticket:proof.ticket,complete:true,acknowledged:[item.code]});
    const changed=structuredClone(part);
    changed.spec.stock='14';
    db.saveIntake(id,{parts:[changed]});
    assert.throws(send,isStatus(mode==='default'?409:422));
    db.saveIntake(id,{parts:[{...part,blankSummary:'来料条件变化'}]});
    assert.throws(send,isStatus(409));
    assert.equal(db.active().length,0);
    db.saveIntake(id,{parts:[part]});
    const [job]=send(),record=order(job);
    await scheduler.tasks.get(job.id).promise;
    assert.equal(db.job(job.id).state,'complete');
    assert.deepEqual([record.blankMode,record.blankConfirmed,record.confirmed.stock,record.blankInfo],
      [mode,true,stock,spec.blankInfo]);
    assert.equal(record.faces.find(f=>f.kind==='outline').mode,'laser');
    assert(record.faces.filter(f=>f.kind==='skin').every(f=>f.mode==='stock'));
  }
  assert.equal(db.quota(owner,at).used,2);
  assert.equal(trace.published,2);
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
