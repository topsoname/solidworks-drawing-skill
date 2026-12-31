import {readFileSync} from 'node:fs';
import {readFile,writeFile,mkdir,appendFile} from 'node:fs/promises';
import {join} from 'node:path';
import {check,Problem} from './access.mjs';
import {Agent} from './codex.mjs';
import {running,holdsStation,SETUP,checkDrawingOrder} from './store.mjs';
import {planErrors} from '../public/plan.mjs';
import {stage,statusFile,publish,archivePath,jobDir} from './files.mjs';
import {prepare,jsonFile,stationPrompt} from './assignment.mjs';

const readable=v=>String(v||'').replace(/\s+/g,' ').replace(/(?:[A-Z]:\\|\\\\)[^\s。，；]*/gi,'本机路径').slice(0,400);
const terminal=j=>!running.includes(j.state);
const quiet=async promise=>{try{await promise;}catch{}};
const timeoutReason='开画已满 60 分钟，绘图已停止。本次任务失败，没有发布未验收的图纸。';
const threadId=id=>typeof id==='string'&&/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id);
const distinct=rows=>new Set(rows.map(w=>w.id.toLowerCase())).size===rows.length;

// Reuse the existing correction turn, never dispatch a second job. Older
// stations may describe a temporary failure without the explicit basis tag.
const repairWindow=4*60000;
const blocked=text=>
  /权限|授权不足|未授权|拒绝访问|需要交互|EACCES|EPERM|permission denied|access (?:is )?denied|unauthorized|forbidden/i.test(text)||
  /取消|已终止|已停止|已截止|已到期|时限已到|工单超时|cancelled|canceled/i.test(text)||
  /资料冲突|物理冲突|缺料|无法加工|(?:来料|毛坯|材料).{0,8}(?:不足|不够|冲突)|待确认|不可修/.test(text)||
  /缺件|缺少(?:原件|原始|输入|源文件|模型|图纸)|(?:原件|原图|原始模型|输入文件|源文件|原模型|源模型).{0,10}(?:缺失|丢失|不存在|未提供|损坏|被替换)|ENOENT/i.test(text);
const transient=text=>
  /RPC_E_(?:CALL_REJECTED|SERVERCALL_RETRYLATER|DISCONNECTED)|0x80010(?:001|10a|108)|EBUSY|EAGAIN|ETIMEDOUT/i.test(text)||
  /(?:原生|接口|COM|SOLIDWORKS|SW|服务|文件).{0,12}(?:忙|占用|暂不可用|暂时失败|无响应|未响应|断开|超时)/i.test(text)||
  /(?:生成|制图|出图|保存|绘制|重建|复开|读回|导出|渲染).{0,8}(?:中断|临时失败|暂时失败|超时)|(?:临时|暂时).{0,10}(?:复开|重建|读回|生成)失败/.test(text);
function canRepairReport(answer){
  if(answer?.status!=='failed'||answer.fields?.length)return false;
  const report=[answer.summary,answer.basis].join(' ');
  if(blocked(report))return false;
  return /^\s*本件可修/.test(answer.basis)||transient(report)||
    /尚需修图|仍需修图|(?:标注|尺寸线|箭头|文字|引线|图面|视图).{0,10}(?:重叠|相交|压线|碰撞|错位|需调整|需修正|悬空)/.test(report);
}
function canRepairVerification(e){
  const text=String(e?.code||'')+' '+String(e?.message||'');
  if(blocked(text))return false;
  if(e instanceof Problem&&e.status===422)return true;
  return (!e?.status||e.status===503)&&transient(text);
}
export class Scheduler {
  constructor(db,cfg,home,native,pool,options={}){
    this.db=db;this.cfg=cfg;this.home=home;this.native=native;this.registry=pool;
    check(Array.isArray(pool)&&pool.length===5&&pool.every((a,i)=>a?.no===i+1&&[undefined,'rough'].includes(a.group)&&
      threadId(a.id)&&a.id.toLowerCase()!==cfg.parent?.toLowerCase())&&distinct(pool),'请先登记固定的 5 个独立工位');
    const fixtures=cfg.fixturePool;
    if(fixtures){
      const list=fixtures.workers;
      check(threadId(fixtures.parent)&&fixtures.parent.toLowerCase()!==cfg.parent?.toLowerCase()&&
        fixtures.projectId&&fixtures.projectId===cfg.projectId&&Array.isArray(list)&&list.length===3&&
        list.every((s,i)=>s?.no===i+6&&s.group==='fixture'&&threadId(s.id)&&s.id.toLowerCase()!==cfg.parent?.toLowerCase())&&
        distinct([...pool,...list,{id:fixtures.parent}]),'请核对独立的 3 个夹具工位与所属项目');
      this.registry=[...pool,...list];
    }
    this.tasks=new Map();
    this.locks=new Set();this.external=new Map();this.statusWrites=new Map();
    this.factory=options.factory||((dir,notify,unit)=>new Agent(unit?.group==='fixture'?{...cfg,parent:cfg.fixturePool.parent,group:'fixture'}:{...cfg,group:'rough'},dir,notify));
    this.functions={prepare,stage,publish,statusFile, ...options.functions};
    this.live=true;
    this.onLog=options.onLog||((id,e)=>appendFile(join(home,'errors.log'),new Date().toISOString()+' '+id+' '+String(e?.stack||e).slice(0,1700)+'\n').catch(()=>{}));
  }
  slots(){
    const active=this.db.active().filter(holdsStation);
    return this.registry.map(s=>{
      const j=active.find(t=>t.slot===s.no);
      const hold=this.locks.has(s.no),occupied=this.external.get(s.no)>Date.now();
      const enabled=s.group==='fixture'||s.no<=this.db.limit;
      return {...s,busy:!!j||occupied,enabled,hold,progress:j&&this.progress(j.id),state:j?.state||(occupied?'external':hold?'closing':enabled?'idle':'disabled'),
        drawing:j?.part.outputId||'',user:j?.submitter||'',started:j?.started||null,deadline:j?.deadline||null};
    });
  }
  free(fixture=false,stations=this.slots()){
    return stations.filter(w=>(w.group==='fixture')===fixture&&w.enabled&&!w.busy&&!w.hold);
  }
  dispatch(input,owner,plans,at=Date.now(),reviewed=false){
    check(this.live,'工位服务暂不可用',503);
    const current=this.db.intake(input.id,owner);
    if(current.state==='submitted')return current.jobs.map(id=>this.db.job(id,owner));
    check(current.revision===input.revision,'本批资料已变化，请重新核对',409);
    input=current;
    checkDrawingOrder(input,plans);
    check(input.state==='ready'&&Array.isArray(plans)&&plans.length===input.parts.length,'请完成本批资料预检',409);
    let n=0;
    plans.forEach((plan,i)=>{
      if(plan==null)return;
      n++;
      const part=input.parts[i];
      check(!part.invalid,'请更换未能打开的成品资料');
      const e=planErrors(plan,part,part.spec);
      check(!Object.keys(e).length,(part.name||part.id)+' · '+Object.values(e)[0],422,{item:i,...e});
    });
    check(n>0,'请勾选本次提交的零件');
    const fixture=input.parts[plans.findIndex(Boolean)].spec?.type==='fixture';
    check(plans.every((v,i)=>!v||(input.parts[i].spec?.type==='fixture')===fixture),'请将夹具与粗加分批提交');
    this.db.capacity(owner,n,at,fixture);
    const units=this.free(fixture);
    check(n<=units.length,'繁忙中，空闲工位不足。已填内容将保留',409);
    const records=this.db.admit(input.id,owner,plans,at,units.slice(0,n),reviewed);
    records.forEach(job=>this.begin(job,input));
    return records;
  }
  begin(job,input){
    const id=job.id;
    const task={id,worker:null,started:false,done:false,ending:false,input,progress:'保存原始资料',folder:false};
    this.tasks.set(id,task);
    task.setup=setTimeout(()=>{this.stop(id,'failed','未能在准备时限内启动工位，任务已停止，未进入开画计时。').catch(e=>this.onLog(id,e));},SETUP+180000);
    task.promise=this.perform(task,job,input).catch(e=>this.onLog(id,e));
  }
  guard(t) {
    if(t.done||t.ending)throw Error('任务已结束');
    if(t.until&&Date.now()>=t.until)throw new Problem(408,timeoutReason);
  }
  progress(id){
    const task=this.tasks.get(id);
    if(!task)return '';
    if(!task.ending&&task.started)try{
      const x=JSON.parse(readFileSync(join(jobDir(this.cfg,id),'session','progress.json'),'utf8'));
      if(typeof x.message==='string'&&x.message.length<80&&x.at*1000>=(task.repairAt||0)&&Math.abs(Date.now()-x.at*1000)<3600000)return x.message;
    }catch{}
    return task.progress||'';
  }
  async archiveStatus(job){
    if(!job.archive)return;
    const prev=this.statusWrites.get(job.id)||Promise.resolve();
    const write=prev.then(()=>this.functions.statusFile(this.cfg,job)).catch(e=>this.onLog(job.id,e));
    this.statusWrites.set(job.id,write);
    try{await write;}finally{if(this.statusWrites.get(job.id)===write)this.statusWrites.delete(job.id);}
  }
  startClock(t,turn) {
    if(t.done||t.ending)return;
    if(t.started){
      this.db.move(t.id,'drawing',{turn});
      return;
    }
    const now=Date.now();
    const job=this.db.move(t.id,'starting',{state:'drawing',turn},now);
    t.started=true;t.until=job.deadline;t.progress='读取工单与模型';
    clearTimeout(t.setup);
    t.timer=setTimeout(()=>{this.stop(t.id,'timeout',timeoutReason).catch(e=>this.onLog(t.id,e));},Math.max(1,job.deadline-Date.now()));
    t.clock=writeFile(join(jobDir(this.cfg,t.id),'control.json'),JSON.stringify({deadline:job.deadline,started:now,job:t.id}),'utf8');
    t.clock.catch(e=>this.stop(t.id,'failed','计时记录写入失败，任务已停止').catch(()=>this.onLog(t.id,e)));
    void this.archiveStatus(job);
  }
  async connect(t,job,prepared){
    const tried=new Set();
    while(true){
      this.guard(t);
      const unit=this.registry[job.slot-1];
      check(unit&&unit.no===job.slot&&unit.id===job.thread&&(unit.group==='fixture')===(job.spec.type==='fixture'),'工位与工序不匹配，已停止派单',409);
      tried.add(unit.no);
      const worker=t.worker=this.factory(prepared.root,(what,info)=>{
        if(t.ending||t.done||t.worker!==worker)return;
        if(what==='started')this.startClock(t,info);
        if(what==='activity')t.progress=({commandExecution:'执行本件制图与检查',fileChange:'准备本件绘图操作',imageView:'查看原生图纸'})[info]||'正在出图';
      },unit);
      try{
        await worker.resume(unit.id,unit.name+' · '+job.part.outputId+' · '+job.submitter);
        return {worker,job};
      }catch(e){
        if(e.status!==409&&!/active writer|already in use|already active|turn in progress/i.test(String(e)))throw e;
        this.external.set(unit.no,Date.now()+30000);
        await quiet(worker.close());
        this.guard(t);
        const next=this.free(unit.group==='fixture').find(slot=>!tried.has(slot.no));
        if(!next)throw new Problem(409,'繁忙中，固定工位均被占用。本次没有开画，未扣额度。');
        job=this.db.move(t.id,'starting',{slot:next.no,thread:next.id});
      }
    }
  }
  async perform(t,job,input) {
    const id=job.id;
    const checkLive=()=>this.guard(t);
    let output;
    try {
      const prepared=await this.functions.prepare(this.cfg,this.home,input,job);
      checkLive();
      const archive=await this.functions.stage(this.cfg,this.home,input,job);
      checkLive();
      job=this.db.move(id,'starting',{archive});
      t.folder=true;t.progress='连接固定工位';
      const connection=await this.connect(t,job,prepared);
      job=connection.job;
      const worker=connection.worker;
      checkLive();
      await jsonFile(join(prepared.root,'control.json'),{job:id,deadline:0,started:null});
      let answer;
      let prompt=stationPrompt(job,prepared),pics=prepared.images;
      const repair=(attempt,from,detail)=>{
        checkLive();
        if(attempt!==1||!Number.isFinite(t.until)||t.until-Date.now()<repairWindow)return false;
        const at=Date.now();
        const reason=from==='checking'?'本件复核需修正，仍按原开画时间计时':'本件制作未完成，原工位正在自动修正，仍按原开画时间计时';
        job=this.db.move(id,from,{state:'drawing',reason,repair:{at,from,turn:this.db.job(id).turn}});
        t.repairAt=at;
        t.progress='原工位自动修正本件';
        prompt=stationPrompt(job,prepared,readable(detail));
        pics=[];
        void this.archiveStatus(job);
        return true;
      };
      for(let attempt=1;attempt<=2;attempt++){
        checkLive();
        answer=await worker.run(prompt,pics);
        checkLive();
        check(t.started,'未收到开画事件，已停止出图',503);
        await t.clock;
        t.progress='释放专属绘图窗口';
        await this.native.closeStation(id);
        checkLive();
        if(answer.status!=='ready'){
          if(canRepairReport(answer)&&repair(attempt,'drawing',[answer.summary,answer.basis].join(' ')))continue;
          const flags=Array.isArray(answer.fields)?answer.fields.map(v=>readable(v).slice(0,100)).slice(0,10):[];
          const text=readable(answer.summary)||'本件原生图纸未通过复核';
          job=this.db.move(id,'drawing',{issue:answer.status==='conflict'?'input':'cad',fields:flags,basis:readable(answer.basis)});
          throw new Problem(422,(answer.status==='conflict'?'资料冲突，':'')+text);
        }
        job=this.db.move(id,'drawing',{state:'checking',basis:readable(answer.basis)});
        t.progress='异目录复开与尺寸检查';
        try{
          check(answer.visualChecked===true&&answer.nativeChecked===true,'尚未完成整张图原生显示与复开检查');
          output=await this.native.verify(job,attempt,checkLive);
          check(output?.docs?.length>=3,'没有合格的工程图和预览');
          break;
        }catch(e){
          // Keep native logs, paths and other low-level exception text out of the prompt.
          if(!canRepairVerification(e)||!repair(attempt,'checking',e instanceof Problem?e.message:
            '原生复核遇到临时故障。先复查现有两件和关联，确认无误后可沿用原文件。'))throw e;
        }
      }
      checkLive();
      check(output?.docs?.length>=3,'没有合格的工程图和预览');
      clearTimeout(t.timer);
      t.until=null;
      job=this.db.move(id,'checking',{state:'publishing',reason:'',verified:Date.now(),metrics:output.metrics,copies:output.docs,summary:readable(answer.summary)});
      t.progress='复制文件并逐份核验';
      // Keep this slot reserved through the final archive write and thread shutdown.
      this.locks.add(job.slot);
      await this.deliver(job,input,checkLive);
      t.done=true;
    } catch(e){
      if(t.done||t.ending)return;
      this.onLog(id,e);
      if((t.until&&Date.now()>=t.until)||e.status===408)return this.stop(id,'timeout',timeoutReason);
      const current=this.db.job(id);
      if(terminal(current))return;
      const message=e instanceof Problem?e.message:/active writer|already in use/.test(String(e))?'固定工位正被其他会话占用，本次没有继续出图':
        !t.folder?'原始资料未能存入指定目录，出图已停止，请检查共享位置':
        t.started?'绘图或验证程序异常，已停止。未发布未通过验收的文件。':'固定工位启动失败，已停止本次任务';
      await this.stop(id,'failed',message);
    } finally {
      clearTimeout(t.setup);clearTimeout(t.timer);
      if(!t.ending||t.done)await this.dispose(t);
    }
  }
  async deliver(job,input,guard=()=>{}){
    let end;
    try{
      const data=await this.functions.publish(this.cfg,this.home,input,job,job.copies,guard);
      guard();
      end=this.db.move(job.id,'publishing',{state:'complete',reason:'',output:data});
    }catch(e){
      this.onLog(job.id,e);
      end=this.db.move(job.id,'publishing',{state:'storage',reason:'图纸已核验，写入共享目录失败。可重新存放，不必重新画图。'});
    }
    await this.archiveStatus(end);
    return end;
  }
  async republish(job){
    check(job.state==='storage'&&job.copies?.length,'本任务不能重新存放',409);
    const j=this.db.move(job.id,'storage',{state:'publishing',republish:true,stopped:null});
    return this.deliver(j,this.db.intake(j.intake));
  }
  async stop(id,code='stopped',reason='任务已由提交人或管理员取消'){
    const t=this.tasks.get(id);
    if(!t||t.done||t.ending)return;
    const old=this.db.job(id);
    if(terminal(old)||old.state==='publishing')return;
    t.ending=true;
    t.progress='停止绘图';
    clearTimeout(t.timer);clearTimeout(t.setup);
    this.db.move(id,['starting','drawing','checking'],{state:'stopping',reason,stopCode:code});
    await quiet(writeFile(join(jobDir(this.cfg,id),'STOP'),String(Date.now()),{flag:'wx'}));
    if(t.worker)await quiet(t.worker.interrupt());
    if(t.worker)await quiet(t.worker.close());
    this.locks.add(old.slot);
    const end=this.db.move(id,'stopping',{state:code,reason});
    t.done=true;
    try{await this.archiveStatus(end);}
    finally{await this.dispose(t);}
  }
  async dispose(t){
    if(t.disposing)return t.disposing;
    const job=this.db.job(t.id);
    this.locks.add(job.slot);
    t.disposing=(async()=>{
      try{
        if(t.worker)await quiet(t.worker.close());
        await this.native.closeStation(t.id);
      }catch(e){this.onLog(t.id,e);}
      finally{this.locks.delete(job.slot);this.tasks.delete(t.id);}
    })();
    return t.disposing;
  }
  async recover(){
    this.db.recoverInputs();
    for(const job of this.db.active()){
      if(job.state==='publishing'&&job.copies?.length){
        await this.deliver(job,this.db.intake(job.intake));continue;
      }
      await quiet(writeFile(join(jobDir(this.cfg,job.id),'STOP'),'recovery',{flag:'wx'}));
      const r=job.deadline&&job.deadline<=Date.now();
      const end=this.db.move(job.id,job.state,{state:job.stopCode||(r?'timeout':'interrupted'),
        reason:job.stopCode?job.reason:r?timeoutReason:'服务中断，任务已经停止，请重新提交。本次未发布未验收的图纸。'});
      await this.archiveStatus(end);
      await quiet(this.native.closeStation(job.id));
    }
  }
}
