import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdirSync,mkdtempSync,realpathSync,rmSync,existsSync,writeFileSync,readFileSync} from 'node:fs';
import {basename,dirname,join,resolve} from 'node:path';
import {setImmediate as immediate} from 'node:timers/promises';
import {Store,HOUR} from '../lib/store.mjs';
import {Scheduler} from '../lib/scheduler.mjs';
import {Portal} from '../lib/portal.mjs';
import {jobDir,inputs,sourceDir,previewDir,hash} from '../lib/files.mjs';
import {prepare,stationPrompt} from '../lib/assignment.mjs';
import {newBrief} from '../public/instructions.mjs';
import {suggest} from '../public/plan.mjs';

const instant=h=>Date.UTC(2026,11,25,h-8);
const at=instant(9);
const uid=n=>'00000000-0000-0000-0000-'+String(n).padStart(12,'0');
const pool=Array.from({length:5},(_,i)=>({id:uid(i+1),no:i+1,name:'粗加 '+(i+1)}));
const fixturePool={parent:uid(10),projectId:uid(11),workers:Array.from({length:3},(_,i)=>({
  id:uid(i+6),no:i+6,name:'夹具 '+(i+1),group:'fixture'
}))};
const admin={id:'admin',name:'管理员',role:'admin'},user={id:'u1',name:'甲',role:'user'},other={id:'u2',name:'乙',role:'user'};
const status=x=>e=>e.status===x;
const done={status:'ready',summary:'完成',basis:'已核对',visualChecked:true,nativeChecked:true};
function lab(t,options={}){
  t.mock.timers.enable({apis:options.clock?['Date','setTimeout']:['Date'],now:at});
  const top=resolve(process.env.DRAWING_TEST_ROOT||'../workstation-data/checks');
  mkdirSync(top,{recursive:true});
  const home=mkdtempSync(join(top,'routing-'));
  const db=new Store(home,options.limit??5);
  const cfg={parent:uid(9),projectId:fixturePool.projectId,fixturePool:structuredClone(fixturePool),
    station:home,outputRoot:join(home,'unused-share','粗加图'),parallel:db.limit};
  const calls=[],pending=new Map(),released=[],published=[],errors=[];
  const native={
    async closeStation(id){released.push(id);},
    async verify(j,attempt){return options.verify?options.verify(j,attempt):{docs:[1,2,3],metrics:{}};},
    async recheck(...args){return options.recheck(...args);}
  };
  const functions={
    async prepare(cfg,_,input,j){
      const root=jobDir(cfg,j.id);
      mkdirSync(root,{recursive:true});
      return {root,text:j.id,images:[]};
    },
    async stage(cfg,_,input,j){return join(home,'archive',j.id);},
    async publish(_,__,d,j){
      published.push(j.id);
      if(options.publish)await options.publish(j);
      return {path:j.archive,files:[1,2,3,4]};
    },
    async statusFile(_,j){if(options.statusFile)await options.statusFile(j);}
  };
  const factory=(dir,notify,unit)=>{
    const key=basename(dir);
    return {
      async resume(id){
        calls.push({id,key,group:unit.group||'rough'});
        if(options.busy?.includes(unit.no))throw Object.assign(Error('工位占用'),{status:409});
      },
      async run(text){
        calls.find(v=>v.key===key&&v.id===unit.id).text=text;
        notify('started','test-turn-'+key);
        if(options.autoComplete)return done;
        return new Promise((accept,reject)=>pending.set(key,{accept,reject}));
      },
      async interrupt(){pending.get(key)?.reject(Error('已停止'));},
      async close(){}
    };
  };
  const scheduler=new Scheduler(db,cfg,home,native,pool,{factory,functions,onLog:(id,e)=>errors.push(e.message)});
  const portal=new Portal(db,cfg,home,{native});
  portal.scheduler=scheduler;portal.ready=true;
  t.after(async()=>{
    const tracked=[...scheduler.tasks.values()];
    for(const task of tracked)await scheduler.stop(task.id);
    await Promise.allSettled(tracked.map(v=>v.promise));
    db.close();
    assert.equal(realpathSync(dirname(home)),realpathSync(top));
    assert.match(basename(home),/^routing-[a-zA-Z0-9_-]+$/);
    assert.equal(realpathSync(home),join(realpathSync(top),basename(home)));
    rmSync(home,{recursive:true,force:true});
  });
  return {home,db,cfg,scheduler,portal,calls,pending,released,published,errors};
}
function fixture(i,configIndex=0){
  const name='0012345678示例-支撑块'+i,file=name+'.SLDPRT';
  const request=newBrief('fixture'),configOptions=['加工','外协'].map((name,index)=>({index,name}));
  return {id:'0012345678',outputId:'0012345678',name,file,rev:'00',request,brief:request.text,
    config:configOptions[configIndex].name,configIndex,configOptions,configChosen:true,geometryKey:'model-'+i+'-'+configIndex,
    material:'DEMO-12',knownMaterial:true,knownNumber:true,role:'block',autoMount:0,autoContacts:[],spec:{type:'fixture',material:'DEMO-12'},
    extent:[10,20,30],pages:[],block:[],hints:[],sources:[{name:file,digest:'hash-'+i,size:144}],
    rows:[{id:0,mountable:true,surface:4001,normal:[0,-1,0],title:'安装面',label:'Y = 0'},
      {id:1,mountable:true,surface:4001,normal:[0,1,0],title:'顶面',label:'Y = 20'}]};
}
function rough(i){
  const request={type:'shaft',stock:'',surfaces:['outer','end'],allowance:'2',blankMode:'default'};
  return {id:'0123456'+i,outputId:'W123456'+i,name:'轴'+i,config:'默认',request,
    material:'DEMO-'+i,spec:{type:'shaft',material:'DEMO-'+i,heat:'temper',level:'T235',blank:'',outer:'2',inner:'2',end:'2',ra:'6.3',small:'select',taper:'straight'},
    extent:[32,50,32],center:[0,0],axis:'Y',pages:[],block:[],hints:[],rows:[
    {id:0,kind:'end',station:0,sign:-1,boundary:true,allowed:['rough','exact','cast'],title:'左端',label:'Y=0'},
    {id:1,kind:'outer',diameter:32,span:[0,50],allowed:['rough','exact','cast','later'],title:'外圆',label:'Φ32'},
    {id:2,kind:'end',station:50,sign:1,boundary:true,allowed:['rough','exact','cast'],title:'右端',label:'Y=50'}]};
}
function intake(env,parts,actor=user){
  const {db}=env,files=[],pairs=[];
  for(const p of parts){
    const part=files.length,fx=p.spec.type==='fixture';
    if(fx)files.push({...p.sources[0]});
    else files.push(...['SLDPRT','SLDDRW'].map(ext=>({name:p.id+'.'+ext,digest:'test',size:120})));
    pairs.push({part,drawing:fx?null:part+1,title:p.name,spec:p.request});
  }
  const draft=db.newIntake(actor.id,{files,pairs,parts,submitter:actor.name,spec:parts[0].request});
  const d=db.saveIntake(draft.id,{state:'ready',revision:1},'uploading');
  const plans=parts.map(p=>({...suggest(p),confirmed:true,reviewed:true,...(p.spec.type==='fixture'?{}:{blankConfirmed:true})}));
  return {d,plans,actor};
}
function confirmation(env,batch,selected=batch.plans.map(()=>true)){
  const {d,plans}=batch,{portal,db}=env;
  const {revision}=portal.saveDraft(d,{revision:d.revision,plans,selected});
  const saved=db.intake(d.id,d.owner);
  const proof=portal.confirm(saved,{revision});
  return {saved,proof,body:{revision,ticket:proof.ticket,complete:true,acknowledged:proof.items.map(v=>v.code)}};
}
const submit=(e,batch)=>{
  const {saved,body}=confirmation(e,batch);return e.portal.submit(saved,body);
};
async function until(cond){
  for(let i=0;i<40000;i++){if(cond())return;await immediate();}
  assert.fail('等待模拟工位超时');
}
async function finish(env,jobs){
  await until(()=>jobs.every(j=>env.pending.has(j.id)));
  const tasks=jobs.map(j=>env.scheduler.tasks.get(j.id).promise);
  for(const j of jobs)env.pending.get(j.id).accept(done);
  await Promise.all(tasks);
}

test('粗加 5 和夹具 3 并发，只复用各自的固定对话，按提交人共享时段额度',async t=>{
  const env=lab(t),{portal,scheduler,db,calls}=env;
  const a=[1,2,3,4,5].flatMap(i=>submit(env,intake(env,[rough(i)])));
  assert.deepEqual(a.map(j=>j.slot),[1,2,3,4,5]);
  assert.equal(new Set(a.map(j=>j.intake)).size,5);
  assert.deepEqual(a.map(j=>j.spec.material),['DEMO-1','DEMO-2','DEMO-3','DEMO-4','DEMO-5']);
  assert(a.every(j=>j.item===0&&j.plan.blankConfirmed===true&&j.finalReview.verified));
  assert.equal(portal.status(other).quota.fixtureFree,3);
  const b=submit(env,intake(env,[fixture(1),fixture(2),fixture(3)],other));
  assert.deepEqual(b.map(j=>j.slot),[6,7,8]);
  assert.equal(new Set(b.map(j=>j.intake)).size,1);
  assert(b.every(j=>!Object.hasOwn(j.plan,'blankConfirmed')));
  const state=portal.status(admin);
  assert.equal(state.stations.length,8);
  assert(state.stations.every(s=>s.busy));
  assert.equal(state.quota.free,0);assert.equal(state.quota.fixtureFree,0);
  assert.equal(portal.status(user).quota.left,0);assert.equal(portal.status(other).quota.left,2);
  assert(portal.status(user).jobs.every(j=>j.mine&&!j.thread));
  assert.equal(portal.status(user).stations,undefined);
  assert.throws(()=>submit(env,intake(env,[fixture(4)],admin)),status(409));
  assert.equal(db.quota(admin.id).used,0);
  await finish(env,[...a,...b]);
  assert.equal(new Set(calls.map(v=>v.id)).size,8);
  assert.equal(scheduler.free().length,5);assert.equal(scheduler.free(true).length,3);
  assert.deepEqual(b.map(j=>j.thread),fixturePool.workers.map(s=>s.id));
  assert.throws(()=>submit(env,intake(env,[fixture(5)],user)),status(429));
  const c=[8,9].flatMap(i=>submit(env,intake(env,[rough(i)],other)));
  assert.equal(new Set(c.map(j=>j.intake)).size,2);
  assert.equal(portal.status(other).quota.left,0);
  await finish(env,c);
  assert.equal(db.quota(other.id,instant(12)).left,5);
  assert.equal(db.quota(other.id,instant(18)).left,3);
  assert.throws(()=>db.capacity(other.id,1,instant(17),true),status(403));
  assert.equal(env.published.length,10);
  assert.deepEqual(env.errors,[]);
});

test('外部占用仅改派本组，夹具全忙时不接管粗加，未开画不耗额度',async t=>{
  const env=lab(t,{busy:[6,7],limit:1}),{scheduler,db,portal,calls}=env;
  assert.equal(scheduler.free().length,1);assert.equal(scheduler.free(true).length,3);
  const j=submit(env,intake(env,[fixture(1)]))[0];
  await until(()=>env.pending.has(j.id));
  assert.equal(db.job(j.id).slot,8);assert.equal(db.job(j.id).thread,uid(8));
  assert.deepEqual(calls.map(v=>v.id),[uid(6),uid(7),uid(8)]);
  assert.match(calls.at(-1).text,/夹具图 · 03 号工位/);
  assert.equal(portal.status(user).quota.fixtureFree,0);
  const body={files:[{name:'夹具模型.SLDPRT',size:48}],sets:[{part:0,drawing:null,spec:newBrief('fixture')}]};
  assert.throws(()=>portal.create(other,body),status(409));
  const r=submit(env,intake(env,[rough(1)],other));
  assert.equal(r[0].slot,1);
  await finish(env,[j,...r]);
  assert.equal(portal.status(user).quota.fixtureFree,1);
  assert.equal(portal.status(user).quota.free,1);
  t.mock.timers.tick(30001);
  assert.equal(portal.status(user).quota.fixtureFree,3);
});

test('三条夹具会话都在执行时，本次失败不扣额，粗加不受影响',async t=>{
  const env=lab(t,{busy:[6,7,8]}),{scheduler,db}=env;
  const [j]=submit(env,intake(env,[fixture(1)]));
  await scheduler.tasks.get(j.id).promise;
  assert.equal(db.job(j.id).state,'failed');assert.equal(db.job(j.id).started,null);
  assert.match(db.job(j.id).reason,/繁忙/);
  assert.equal(db.quota(user.id).used,0);
  assert.deepEqual(env.calls.map(w=>w.id),[uid(6),uid(7),uid(8)]);
  assert.equal(scheduler.free().length,5);
  assert.equal(scheduler.free(true).length,0);
});

test('配置、模型和要求绑定，确认缺项、过期、换人或旧版本均不派单，重复提交幂等',async t=>{
  const env=lab(t),{portal,db}=env;
  const batch=intake(env,[fixture(1),fixture(2,1)]);
  const bad=structuredClone(batch.plans);bad[1].configuration=0;
  assert.throws(()=>portal.saveDraft(batch.d,{plans:bad,revision:1,selected:[true,true]}),status(422));
  const a=confirmation(env,batch);
  assert.deepEqual(a.proof.items.map(i=>i.files),batch.d.files.map(f=>[f.name]));
  assert.throws(()=>portal.submit(a.saved,{...a.body,complete:false}),status(422));
  assert.throws(()=>portal.submit(a.saved,{...a.body,acknowledged:a.body.acknowledged.slice(1)}),status(422));
  assert.throws(()=>portal.submit(a.saved,{...a.body,acknowledged:a.body.acknowledged.slice().reverse()}),status(422));
  assert.throws(()=>portal.submit(a.saved,{...a.body,plans:batch.plans}),status(422));
  assert.throws(()=>portal.submit({...a.saved,owner:other.id},a.body),status(404));
  t.mock.timers.tick(600001);
  assert.throws(()=>portal.submit(a.saved,a.body),status(409));
  const b=confirmation(env,{...batch,d:a.saved});
  const c=confirmation(env,{...batch,d:b.saved});
  assert.throws(()=>portal.submit(b.saved,b.body),status(409));
  assert.equal(db.active().length,0);
  const jobs=portal.submit(c.saved,c.body),again=portal.submit(c.saved,c.body);
  assert.deepEqual(jobs.map(j=>[j.part.file,j.plan.configuration]),batch.d.files.map((f,i)=>[f.name,i]));
  assert.deepEqual(jobs.map(j=>j.id),again.map(j=>j.id));
  await finish(env,jobs);
  assert.equal(env.calls.length,2);assert.equal(db.quota(user.id).used,2);
  assert(jobs.every(j=>j.finalReview.verified));
});

test('粗加与夹具共用正式工单约束，改派和复核都显示最终工位且不沿用连通性验收',async t=>{
  const {home,cfg}=lab(t);
  cfg.nativePython=join(home,'example-python.exe');
  const common=[];
  for(const part of [rough(1),fixture(1,1)]){
    const fx=part.spec.type==='fixture';
    const id=uid(fx?8:2).replaceAll('-','');
    const files=fx?[part.file]:['零件.SLDPRT','成品图.SLDDRW'];
    const d={id,files:[],pairs:[{part:0,drawing:fx?null:1}]};
    const source=sourceDir(home,d,0);
    const evidence=join(previewDir(home,d,0),fx?'cfg-1':'');
    mkdirSync(source,{recursive:true});mkdirSync(evidence,{recursive:true});
    for(const name of files){
      const path=join(source,name);
      writeFileSync(path,'placeholder');
      d.files.push({name,size:11,digest:await hash(path)});
    }
    writeFileSync(join(evidence,'scan.json'),'{}');
    const job={id,part,item:0,slot:fx?6:1,created:at,submitter:user.name,spec:part.spec,
      plan:fx?suggest(part):{...suggest(part),blankConfirmed:true}};
    const prepared=await prepare(cfg,home,d,job);
    const guide=readFileSync(join(prepared.root,'work-instructions.txt'),'utf8');
    const cmd=readFileSync(join(prepared.root,'run.cmd'),'utf8');
    assert.deepEqual(JSON.parse(readFileSync(join(prepared.root,'order.json'),'utf8')).files,files);
    assert.match(cmd,/not "%~1"=="run" exit \/b 2/);
    assert(cmd.includes('"'+prepared.root+'" run'));
    const final={...job,slot:fx?8:2};
    const start=stationPrompt(final,prepared),repair=stationPrompt(final,prepared,'重核关联');
    for(const note of [start,repair,guide]){
      for(const key of [id,prepared.root,'禁止向用户提问','共享盘','cmd.exe','login false','run.cmd run','write_stdin','60 分钟','调度器统一释放','nativeChecked=true','visualChecked=true','conflict','failed']){
        assert(note.includes(key),key);
      }
      assert.doesNotMatch(note,/NATIVE TEST OK|8 分钟|不计额度|run\.cmd close|run\.cmd open/);
    }
    for(const note of [start,repair]){
      assert(note.includes(fx?'夹具图 · 03 号工位':'粗加图 · 02 号工位'));
      assert(!note.includes('01 号工位'));
      assert(note.includes('work-instructions.txt'));
    }
    assert(repair.includes('重核关联')&&repair.includes('原工单及开画截止时间'));
    assert.throws(()=>stationPrompt({...job,slot:fx?1:6},prepared),status(409));
    assert(guide.includes('work/draw.py')&&guide.includes('order.outputStem'));
    if(fx){
      assert(guide.includes('原模型不变')&&guide.includes('configuration'));
      const record=JSON.parse(readFileSync(join(prepared.root,'order.json'),'utf8'));
      assert.equal(record.confirmed.role,'block');
      assert.match(record.confirmed.holes,/连续尺寸链/);
      assert.doesNotMatch(guide+JSON.stringify(record),/孔表|底板|背面沉孔|originalText/);
      assert(!guide.includes('创建全新的可编辑工艺模型'));
    }else{
      assert(guide.includes('创建全新的可编辑工艺模型')&&!guide.includes('原生四列孔表'));
    }
    common.push(prepared.text.split('\n').slice(1,-1));
  }
  assert.deepEqual(common[0],common[1]);
});

test('夹具技术条目按账号保存，上传和修改只取该件内容',async t=>{
  const env=lab(t,{recheck:async(d,i,request)=>({...d.parts[i],request,brief:request.text})});
  const {db,portal}=env;
  const preset=db.fixtureTechnical(other.id);
  assert.match(preset,/锐角倒钝/);assert.doesNotMatch(preset,/技术要求/);
  const save=text=>portal.route({method:'POST',path:'/api/fixture-technical',u:user,
    json:async()=>({text,owner:other.id}),send:obj=>obj});
  const entry='1. 去除毛刺。\n2. 清理残屑。';
  assert.deepEqual(await save('技术要求：\r\n'+entry),{text:entry});
  assert.equal(db.fixtureTechnical(user.id),entry);
  assert.equal(db.fixtureTechnical(other.id),preset);
  await assert.rejects(save('技术要求'),status(422));
  await assert.rejects(save(['a']),status(422));
  const model=fixture(1),spec={...model.request,technical:'技术要求\n'+entry};
  const body={files:[{name:model.file,size:144}],sets:[{part:0,drawing:null,spec}]};
  const opened=portal.create(user,body);
  assert.equal(db.intake(opened.id,user.id).pairs[0].spec.technical,entry);
  spec.technical={};assert.throws(()=>portal.create(user,body),status(422));
  model.request.technical=entry;
  const batch=intake(env,[model,fixture(2)]);
  const next=await portal.revise(batch.d,{index:0,revision:1,request:{...model.request,technical:'技术要求\n1. 本件条目。'}});
  assert.equal(next.parts[0].request.technical,'1. 本件条目。');
  assert.equal(next.parts[1].request.technical,undefined);
  assert.equal(db.fixtureTechnical(user.id),entry);
});

test('预检模式可全天下载逐件工单，不派单、不扣额度、票据只用一次',t=>{
  const env=lab(t);
  env.cfg.workerMode='prepare';
  const batch=intake(env,[fixture(1),fixture(2,1)]);
  const {saved,proof,body}=confirmation(env,batch);
  assert.equal(proof.prepareOnly,true);
  const {orders}=env.portal.submit(saved,body);
  assert.deepEqual(orders.map(o=>o.configuration),['加工','外协']);
  assert.ok(orders.every(o=>!o.dispatched&&o.files.length===1&&o.plan.confirmed&&o.plan.reviewed));
  assert.equal(env.portal.quota(user).open,true);
  assert.equal(env.calls.length,0);
  assert.equal(env.db.active().length,0);
  assert.throws(()=>env.portal.submit(saved,body),status(409));
});

test('本机预检不消耗绘图工位，公开安装的工位编号不能当作会话链接',t=>{
  const env=lab(t,{limit:1});
  const {cfg,portal}=env;
  for(const mode of ['prepare','local']){
    cfg.workerMode=mode;
    const state=portal.status(admin);
    assert.equal(state.stations.length,8);
    assert.ok(state.stations.every(slot=>!Object.hasOwn(slot,'id')));
    assert.equal(state.quota.free,mode==='prepare'?5:1);
    assert.equal(state.quota.fixtureFree,3);
    assert.equal(portal.status(user).stations,undefined);
    assert.equal(portal.jobView({owner:user.id,part:{},spec:{},thread:uid(1)},admin).thread,undefined);
  }
  delete cfg.workerMode;
  assert.equal(portal.status(admin).stations[0].id,uid(1));
});
