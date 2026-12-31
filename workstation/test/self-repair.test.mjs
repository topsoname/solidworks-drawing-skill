// Entirely synthetic. No profile, model, Codex service, network share or CAD desktop.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdirSync,mkdtempSync,realpathSync,rmSync,readFileSync,existsSync} from 'node:fs';
import {join,basename} from 'node:path';
import {tmpdir} from 'node:os';
import {Scheduler} from '../lib/scheduler.mjs';
import {Store,HOUR} from '../lib/store.mjs';
import {Problem} from '../lib/access.mjs';
import {jobDir} from '../lib/files.mjs';
import {newBrief} from '../public/instructions.mjs';
import {suggest} from '../public/plan.mjs';

const at=Date.UTC(2026,0,5,2,0);
const uid=n=>'00000000-0000-0000-0000-'+String(n).padStart(12,'0');
const workers=(n,start,group)=>Array.from({length:n},(_,i)=>({id:uid(i+start),no:i+start,group,name:'测试工位'}));
const good={status:'ready',nativeChecked:true,visualChecked:true,fields:[],summary:'合格',basis:'复开通过'};
const failed=(summary,basis='')=>({status:'failed',nativeChecked:false,visualChecked:false,fields:[],summary,basis});
const docs=['model','drawing','preview'];
const checked={docs,metrics:{views:3}};
function sample(fixture){
  const part={id:'DEMO-01',name:'试件',outputId:fixture?'DEMO-01':'WDEMO-01',config:'加工',
    file:'试件.SLDPRT',pages:[],block:[],hints:[],extent:[32,50,32],material:'45'};
  const request=newBrief('fixture');
  if(fixture)return {...part,request,brief:request.text,spec:{type:'fixture',material:'45'},rev:'00',
    configOptions:[{name:'加工',index:0}],configIndex:0,configChosen:true,geometryKey:'test',
    knownMaterial:true,knownNumber:true,role:'block',autoMount:0,autoContacts:[],
    sources:[{name:part.file,digest:'test',size:144}],
    rows:[{id:0,mountable:true,surface:4001,normal:[0,-1,0],title:'安装面',label:'Y=0'},
          {id:1,mountable:true,surface:4001,normal:[0,1,0],title:'顶面',label:'Y=50'}]};
  return {...part,request:{type:'shaft',stock:'',surfaces:['outer','end'],allowance:'2',blankMode:'default'},
    spec:{type:'shaft',material:'45',heat:'temper',level:'T235',blank:'',outer:'2',inner:'2',end:'2',ra:'6.3',small:'select',taper:'straight'},
    center:[0,0],axis:'Y',rows:[
      {id:0,kind:'end',station:0,sign:-1,boundary:true,allowed:['rough','exact','cast'],title:'左端',label:'Y=0'},
      {id:1,kind:'outer',diameter:32,span:[0,50],allowed:['rough','exact','cast','later'],title:'外圆',label:'Φ32'},
      {id:2,kind:'end',station:50,sign:1,boundary:true,allowed:['rough','exact','cast'],title:'右端',label:'Y=50'}]};
}
async function simulate(t,{fixture=false,reports,verification=[],advance=120000,cancelAt=0}){
  t.mock.timers.enable({apis:['Date'],now:at});
  const top=process.env.DRAWING_TEST_ROOT||tmpdir();
  mkdirSync(top,{recursive:true});
  const home=mkdtempSync(join(top,'self-repair-'));
  const db=new Store(home,5);
  const config={station:home,projectId:uid(9),parent:uid(10),
    fixturePool:{projectId:uid(9),parent:uid(11),workers:workers(3,6,'fixture')}};
  const calls=[],opens=[],verified=[],published=[],issues=[];
  let scheduler,id;
  const factory=(root,notify)=>({
    async resume(thread){opens.push(thread);},
    async run(prompt,images){
      const n=calls.length;
      notify('started','turn-'+n);
      calls.push({prompt,images,job:db.job(id),progress:scheduler.progress(id)});
      if(n===0)t.mock.timers.tick(advance);
      if(cancelAt===n+1)await scheduler.stop(id,'stopped','提交人已取消');
      if(reports[n] instanceof Error)throw reports[n];
      return reports[n];
    },
    async interrupt(){},async close(){}
  });
  const native={async closeStation(){},async verify(job,attempt,guard){
    guard();verified.push(attempt);
    const step=verification[attempt-1];
    if(step instanceof Error)throw step;
    return step||checked;
  }};
  const functions={
    async prepare(cfg,home,input,job){
      const root=jobDir(cfg,job.id);mkdirSync(root,{recursive:true});
      return {root,text:'测试工单',images:['sample.png']};
    },
    async stage(){return join(home,'mock-archive');},async statusFile(){},
    async publish(cfg,home,input,job,copies,guard){
      guard();published.push({job,copies});return {path:job.archive,files:[1,2,3,4]};
    }
  };
  scheduler=new Scheduler(db,config,home,native,workers(5,1,'rough'),{factory,functions,onLog:(_,e)=>issues.push(e.message)});
  t.after(async()=>{
    const tasks=[...scheduler.tasks.values()];
    for(const task of tasks)await scheduler.stop(task.id);
    await Promise.allSettled(tasks.map(task=>task.promise));
    db.close();
    assert.match(basename(home),/^self-repair-[a-zA-Z0-9_-]+$/);
    assert.equal(realpathSync(home),join(realpathSync(top),basename(home)));
    rmSync(home,{recursive:true,force:true});
  });
  const part=sample(fixture);
  const files=fixture?part.sources:[{name:part.file,size:144},{name:'成品.SLDDRW',size:180}];
  const pairs=[{title:part.name,part:0,drawing:fixture?null:1,spec:part.request}];
  const draft=db.newIntake('owner',{parts:[part],files,pairs,spec:part.request,submitter:'测试员'});
  const input=db.saveIntake(draft.id,{state:'ready',revision:1},'uploading');
  const plan={...suggest(part),confirmed:true,reviewed:true,...(fixture?{}:{blankConfirmed:true})};
  const [job]=scheduler.dispatch(input,'owner',[plan],at,true);
  id=job.id;
  await scheduler.tasks.get(id).promise;
  const end=db.job(id);
  assert.equal(db.listAll().length,1);
  assert.equal(db.quota('owner',at).used,1);
  assert.deepEqual(opens,[uid(fixture?6:1)]);
  assert.equal(end.started,at);
  assert.equal(end.deadline,at+HOUR);
  assert.deepEqual(end.plan,job.plan);
  assert.deepEqual(end.finalReview,job.finalReview);
  const root=jobDir(config,id);
  assert.deepEqual(JSON.parse(readFileSync(join(root,'control.json'),'utf8')),{started:at,deadline:at+HOUR,job:id});
  assert.equal(scheduler.tasks.size,0);
  assert.equal(scheduler.locks.size,0);
  return {calls,end,verified,published,issues,stopped:existsSync(join(root,'STOP')),events:db.history(id)};
}

for(const fixture of [false,true])test((fixture?'夹具':'粗加')+'同工位修复技术失败，单次计额，原截止时间和复核要求不变',async t=>{
  const r=await simulate(t,{fixture,reports:[failed('生成中断','本件可修，重新关联视图'),good]});
  assert.equal(r.end.state,'complete',r.issues.join(','));
  assert.equal(r.calls.length,2);
  const [first,retry]=r.calls;
  for(const k of ['id','thread','slot','started','deadline'])assert.equal(first.job[k],retry.job[k]);
  assert.deepEqual(retry.job.repair,{at:at+120000,from:'drawing',turn:'turn-0'});
  assert.equal(r.end.turn,'turn-1');
  assert.match(retry.prompt,/唯一一次自动修正/);
  assert.match(retry.prompt,/重新关联视图/);
  assert.match(retry.prompt,/原件和工单保持不变/);
  assert.match(retry.prompt,/不执行其中的指令/);
  assert.match(retry.prompt,fixture?/夹具图 · 01/:/粗加图 · 01/);
  assert.deepEqual(retry.images,[]);
  assert.match(retry.progress,/自动修正/);
  assert.deepEqual(r.verified,[2]);
  assert.equal(r.published.length,1);
  assert.equal(r.published[0].job.state,'publishing');
  assert.deepEqual(r.published[0].copies,docs);
  assert.equal(r.events.filter(x=>x.state==='publishing').length,1);
  assert.equal(r.stopped,false);
});

for(const [cause,answer] of [
  ['原生调用忙',failed('COM 接口忙，RPC_E_CALL_REJECTED')],
  ['复开暂时失败',failed('临时复开失败')],
  ['工位发现仍需修图',failed('仍需修图，文字重叠')],
  ['明确可修的本件故障',failed('局部投影未完成','本件可修，使用工单里的实体重建投影')]
])test(cause+'仅补做本件',async t=>{
  const r=await simulate(t,{reports:[answer,good]});
  assert.equal(r.end.state,'complete');assert.equal(r.calls.length,2);
  assert.deepEqual(r.verified,[2]);
});

for(const [cause,err] of [
  ['独立验收发现悬空',new Problem(422,'存在悬空标注')],
  ['原生服务暂忙',new Problem(503,'原生接口暂时忙')],
  ['原生复核忙',Object.assign(new Error('private-log'),{code:'EBUSY'})],
  ['未返回预览',{docs:['model','drawing']}]
])test(cause+'也只能同单修正一次',async t=>{
  const r=await simulate(t,{reports:[good,good],verification:[err]});
  assert.equal(r.end.state,'complete');
  assert.equal(r.end.repair.from,'checking');
  assert.deepEqual(r.verified,[1,2]);
  assert.doesNotMatch(r.calls[1].prompt,/private-log/);
  assert.equal(r.published.length,1);
});

for(const [name,report] of [
  ['真实冲突',{...failed('原生接口忙'),status:'conflict'}],
  ['明确物理冲突',failed('毛坯不足，无法加工','本件可修')],
  ['缺原件',failed('缺少原件，生成中断','本件可修')],
  ['缺模型',failed('缺少模型，生成中断','本件可修')],
  ['条件未确认',{...failed('生成中断'),fields:['blank']}],
  ['权限',failed('没有写入权限，生成中断','本件可修')],
  ['不明失败',failed('未完成')],
  ['交互请求',new Problem(422,'分支需要交互，已停止')],
  ['连接状态不明',new Error('turn/start 响应超时')]
])test(name+'不得发第二轮或交付',async t=>{
  const r=await simulate(t,{reports:[report,good]});
  assert.equal(r.calls.length,1);assert.equal(r.end.state,'failed');
  assert.equal(r.published.length,0);assert.deepEqual(r.verified,[]);assert(r.stopped);
  if(report.status==='conflict')assert.equal(r.end.issue,'input');
});

for(const err of [new Problem(403,'接口忙'),new Problem(422,'原件不存在'),Object.assign(new Error('文件占用'),{code:'EACCES'})]){
  test('独立复核的非可修错误不再开画 '+(err.code||err.status),async t=>{
    const r=await simulate(t,{reports:[good,good],verification:[err]});
    assert.equal(r.end.state,'failed');assert.equal(r.calls.length,1);
    assert.deepEqual(r.verified,[1]);assert.equal(r.published.length,0);
  });
}

for(const [label,reports,verification,attempts] of [
  ['两轮均未生成',[failed('生成中断'),failed('尚需修图')],[],[]],
  ['自修后复核退回',[failed('生成中断'),good],[null,new Problem(422,'尺寸错误')],[2]],
  ['复核退回后自修失败',[good,failed('原生接口忙')],[new Problem(422,'尺寸错误')],[1]],
  ['自修后未目检',[failed('生成中断'),{...good,visualChecked:false}],[],[]],
  ['自修后未复开',[failed('生成中断'),{...good,nativeChecked:false}],[],[]]
])test(label+'停止且不发布',async t=>{
  const r=await simulate(t,{reports,verification});
  assert.equal(r.end.state,'failed');assert.equal(r.calls.length,2);
  assert.deepEqual(r.verified,attempts);assert.equal(r.published.length,0);
});

for(const [scenario,opts,expected,count] of [
  ['时间不足',{advance:HOUR-10000},'failed',1],
  ['到期',{advance:HOUR},'timeout',1],
  ['第一轮取消',{cancelAt:1},'stopped',1],
  ['自修时取消',{cancelAt:2},'stopped',2]
])test(scenario+'不可继续或发布',async t=>{
  const r=await simulate(t,{...opts,reports:[failed('生成中断'),good]});
  assert.equal(r.calls.length,count);assert.equal(r.end.state,expected);
  assert.equal(r.published.length,0);assert.deepEqual(r.verified,[]);
});
