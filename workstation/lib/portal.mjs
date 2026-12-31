import {bindEndBands} from './end-bands.mjs';
import {buildHoleSides,fixtureScope} from './fixture-scope.mjs';
import {applySteps,applyRouteDefaults,turningCuts,plateCuts,suggest} from '../public/plan.mjs';
import {intentVersion} from '../public/process-intent.mjs';
import {readFeedback} from './feedback-upload.mjs';
import {readTechnicalUpload} from './fixture-technical-reader.mjs';
import {technicalBody,technicalError} from '../public/fixture-technical.mjs';
import {sanitizeFixture} from '../public/fixture.mjs';
import {join,basename,extname} from 'node:path';
import {readFile,writeFile,rename,stat,mkdir,copyFile,lstat} from 'node:fs/promises';
import {createReadStream} from 'node:fs';
import {pipeline} from 'node:stream/promises';
import {check,Problem} from './access.mjs';
import {requestErrors,pairFiles,validMaterial,numeric,isPlate,isFixture,blankInfoError,blankStock} from '../public/spec.mjs';
import {uid,phrases,running,checkIntakeShape,checkDrawingOrder,checkBlankReview} from './store.mjs';
import {Native} from './native.mjs';
import {checkForms} from './form-check.mjs';
import {choices,planErrors,plateOrigin,sideModes} from '../public/plan.mjs';
import {Scheduler} from './scheduler.mjs';
import {sourceDir,previewDir,receive,regular,hash,exactCopy,verifiedInputs,order,inputText} from './files.mjs';

const read=async p=>JSON.parse((await readFile(p,'utf8')).replace(/^\uFEFF/,''));
const brief=d=>({id:d.id,created:d.created,state:d.state,updated:d.updated,progress:d.progress||'',spec:d.spec,reason:d.reason||'',
  pairs:d.pairs.map(({title})=>title),count:d.pairs.length,revision:d.revision||0});
const detail=d=>({...brief(d),parts:d.parts||[],saved:d.saved||null,selected:d.selected||null,jobs:d.jobs||[]});
// Tie the proof to the exact process data visible at confirmation. The
// snapshot remains in memory and never trusts resubmitted client fields.
function processSnapshot(d,index){
  const p=d.parts[index];
  if(isFixture(p.spec))return;
  return JSON.stringify([p.request,p.brief,p.spec,p.faceRules,p.plateRules,p.holes,p.intent,d.saved[index],
    isPlate(p.spec)&&plateCuts(p,d.saved[index])]);
}
function canonicalRequest(r){
  if(!r)return r;
  const error=blankInfoError(r,true);
  check(!error,error,422,{blankInfo:error});
  const request=Object.hasOwn(r,'text')?{type:r.type,text:r.text}:{...r};
  if(r.blankMode)request.blankMode=r.blankMode;
  const blankInfo=r.blankInfo?.trim();
  if(blankInfo)request.blankInfo=blankInfo;
  else delete request.blankInfo;
  if(!Object.hasOwn(r,'text'))return request;
  if(isFixture(r)&&r.technical!==undefined){
    const issue=technicalError(r.technical);
    check(!issue,issue,422);
    request.technical=technicalBody(r.technical);
    if(['preset','manual','drawing'].includes(r.technicalMode))request.technicalMode=r.technicalMode;
  }
  return request;
}
const verifyRequest=r=>{
  const errors=requestErrors(r);
  const blank=blankInfoError(r,true);
  if(blank)errors.blankMode=blank;
  check(!Object.keys(errors).length,Object.values(errors)[0]||'请填写实际加工条件',422,errors);
};
const auditVersion=(record,v)=>check(Number.isInteger(v)&&(record.revision||0)===v,'本件资料已更新，请重新载入后核对',409);
function accessible(d,user){
  check(user.role==='admin'||d.owner===user.id,'找不到该任务',404);
  return d;
}
async function serveFile(res,path,type,name,verify){
  const st=await regular(path);
  if(verify)check(await hash(path)===verify,'文件自核验后已变化，请管理员核对',409);
  if(name)res.setHeader('Content-Disposition',"attachment; filename*=UTF-8''"+encodeURIComponent(name).replace(/['()*]/g,c=>'%'+c.charCodeAt(0).toString(16)));
  res.writeHead(200,{'Content-Type':type,'Content-Length':st.size});
  await pipeline(createReadStream(path),res);
}
export class Portal{
  constructor(db,cfg,home,opts={}) {
    this.db=db;this.cfg=cfg;this.home=home;this.pending=new Set();
    this.native=opts.native||new Native(cfg,home);
    this.schedulerFactory=opts.schedulerFactory||((pool)=>new Scheduler(db,cfg,home,this.native,pool));
    this.ready=false;
    this.limitPending=false;
    this.checks=new Set();this.proofs=new Map();
  }
  async init(){
    const pool=await read(join(this.home,'stations.json'));
    try{this.cfg.fixturePool=await read(join(this.home,'fixture-stations.json'));}
    catch(e){if(e.code!=='ENOENT')throw e;}
    this.scheduler=this.schedulerFactory(pool);
    await this.scheduler.recover();
    this.ready=true;
  }
  jobView(job,user,full=false){
    const mine=user.id===job.owner;
    const admin=user.role==='admin';
    const feedback=job.state==='complete'?this.db.feedback(job.id,full):null;
    const response={
      canFeedback:mine&&job.state==='complete',
      feedback:feedback&&!full?{at:feedback.at,author:feedback.author,version:feedback.version}:feedback,
      id:job.id,mine,created:job.created,state:job.state,label:phrases[job.state],started:job.started,deadline:job.deadline,
      name:job.part.name,number:job.part.id,outputId:job.part.outputId,process:job.spec.type,slot:job.slot,
      stopped:job.stopped,verified:job.verified,reason:job.reason||'',progress:this.scheduler.progress(job.id),issue:job.issue,
      submitter:job.submitter,summary:job.summary,fields:job.fields||[],path:job.output?.path||job.archive||'',
      files:job.output?.files?.map(({name,role,size})=>({name,role,size}))||[],
      canCancel:['starting','drawing','checking'].includes(job.state),canEdit:mine&&!running.includes(job.state),
      thread:admin&&!['prepare','local'].includes(this.cfg.workerMode)?job.thread:undefined
    };
    if(full)Object.assign(response,{basis:job.basis,metrics:job.metrics,history:this.db.history(job.id),order:order(job),intake:job.intake,item:job.item});
    return response;
  }
  quota(user){
    const q=this.db.quota(user.id);
    if(this.cfg.workerMode==='prepare')Object.assign(q,{open:true,left:5,prepareOnly:true});
    return q;
  }
  status(user) {
    const jobs=user.role==='admin'?this.db.listAll():this.db.list(user.id);
    const q=this.quota(user),stations=this.scheduler.slots();
    q.fixtureCount=this.cfg.fixturePool?.workers?.length||0;
    // Local preflight never occupies a drawing worker. Limit by intake size only.
    q.free=q.prepareOnly?5:Math.min(q.free,this.scheduler.free(false,stations).length);
    q.fixtureFree=q.prepareOnly?q.fixtureCount:this.cfg.fixturePool?Math.min(q.fixtureFree,this.scheduler.free(true,stations).length):0;
    // Public slots reserve capacity, not previously saved conversations.
    const showLinks=!['prepare','local'].includes(this.cfg.workerMode);
    const visible=showLinks?stations:stations.map(({id,...slot})=>slot);
    return {ready:this.ready,quota:q,jobs:jobs.map(j=>this.jobView(j,user)),drafts:this.db.listDrafts(user.id).map(brief),
      inbox:user.role==='admin'?this.db.feedbackCounts(user):undefined,
      stations:user.role==='admin'?visible:undefined};
  }
  create(user,body){
    check(body&&typeof body==='object'&&!Array.isArray(body),'请选择出图原件');
    const files=Array.isArray(body.files)?body.files.map(f=>({name:f?.name,size:f?.size})):[];
    const isTool=isFixture(body.spec)||Array.isArray(body.sets)&&body.sets.some(v=>isFixture(v?.spec));
    if(!isTool)check(files.length===2&&(body.sets===undefined||body.sets?.length===1),
      '粗车和板材下料每次只能提交一套原件，请选择一个模型和一张成品工程图',409);
    // With exactly one drawing and one model their filenames do not have to match.
    const bindings=body.sets===undefined&&!isTool?[{part:files.findIndex(f=>/\.sldprt$/i.test(f.name)),
      drawing:files.findIndex(f=>/\.slddrw$/i.test(f.name))}]:body.sets;
    const {errors,pairs}=pairFiles(files,bindings,body.spec);
    check(!errors.length&&pairs.length,errors[0]||'资料不齐');
    if(body.sets!==undefined){
      check(Array.isArray(body.sets)&&body.sets.length===pairs.length,pairs[0].drawing===null?
        '每件夹具模型都要配一份工艺要求':'每个零件都必须配一张成品图和一份工艺要求');
      for(const pair of pairs){
        const bind=body.sets.filter(v=>v&&v.part===pair.part&&v.drawing===pair.drawing);
        check(bind.length===1,pair.title+' 的图纸、模型与工艺要求未正确配套');
        verifyRequest(bind[0].spec);
        pair.spec=canonicalRequest(bind[0].spec);
      }
    }else{
      verifyRequest(body.spec);
      for(const pair of pairs)pair.spec=canonicalRequest(body.spec);
    }
    const fixture=isFixture(pairs[0].spec);
    checkIntakeShape({files,pairs,spec:pairs[0].spec});
    check(pairs.every(p=>isFixture(p.spec)===fixture&&(p.drawing===null)===fixture)&&
      (body.spec===undefined||isFixture(body.spec)===fixture),'请分开提交粗加和夹具任务');
    if(fixture){
      check(this.cfg.fixturePool,'夹具工位尚未就绪，请检查工位设置',503);
      check(pairs.length<=3,'每批可交 3 件夹具，其余模型请留到下一批');
    }
    if(this.cfg.workerMode!=='prepare')this.db.capacity(user.id,pairs.length,Date.now(),fixture);
    if(this.scheduler)check(this.scheduler.free(fixture).length>=pairs.length,'繁忙中，当前可用工位不足，请稍后预检',409);
    check(this.db.openIntakes(user.id)<2,'已有预检在进行，请先完成或等待当前操作',429);
    const obj=this.db.newIntake(user.id,{files,pairs,spec:pairs[0].spec,submitter:user.name});
    return brief(obj);
  }
  async upload(req,record,index){
    checkIntakeShape(record);
    const id=record.id,k=id+':'+index;
    const f=record.files[index];
    check(record.state==='uploading'&&f&&!f.digest&&!this.pending.has(k),'该文件已收到或资料状态已变化',409);
    for(const pair of record.pairs)verifyRequest(pair.spec||record.spec);
    check(Date.now()-record.created<1800000,'本次资料接收已过期，请重新选择文件',409);
    const item=record.pairs.findIndex(p=>[p.part,p.drawing].includes(index));
    check(item>=0,'找不到该文件对应的零件',404);
    this.pending.add(k);
    try{
      const path=join(sourceDir(this.home,record,item),f.name);
      const digest=await receive(req,f,path);
      const current=this.db.intake(id,record.owner);
      current.files[index].digest=digest;
      this.db.saveIntake(id,{files:current.files},'uploading');
      return {ok:true,index};
    }finally{this.pending.delete(k);}
  }
  async inspect(record){
    checkIntakeShape(record);
    for(const pair of record.pairs)verifyRequest(pair.spec||record.spec);
    const {id,owner}=record;
    check(record.state==='uploading'&&record.files.every(f=>f.digest),'所有配套文件上传后才能读取',409);
    if(this.cfg.workerMode!=='prepare')this.db.capacity(owner,record.pairs.length,Date.now(),isFixture(record.spec));
    const d=this.db.saveIntake(id,{state:'reading',progress:'准备只读模型核对'},'uploading');
    const apply=text=>this.db.saveIntake(id,{progress:text},'reading');
    const promise=(async()=>{
      try{
        const parts=await this.native.preflight(d,i=>apply('SOLIDWORKS 核对第 '+(i+1)+' / '+d.pairs.length+' 件'));
        this.db.saveIntake(id,{state:'ready',parts,progress:'',revision:1},'reading');
      }catch(e){
        this.scheduler.onLog(id,e);
        this.db.saveIntake(id,{state:'error',reason:e instanceof Problem?e.message:'原生预检未完成，请检查配套文件或稍后重试。未占用出图额度。',progress:''},'reading');
      }
    })();
    this.checks.add(promise);
    void promise.finally(()=>this.checks.delete(promise));
    return brief(d);
  }
  // Older drafts contain face choices but lack some derived geometry. Use the
  // local scan from that exact intake, never geometry supplied by a client.
  async draftGeometry(d){
    if(d.state!=='ready')return d;
    for(const [i,p] of (d.parts||[]).entries()){
      if(!p||p.invalid||!p.spec)continue;
      const dir=previewDir(this.home,d,i);
      if(isFixture(p.spec)){
        if(p.holeSides?.version===2||!Number.isInteger(p.configIndex)||!p.geometryKey)continue;
        const row=await read(join(dir,'cfg-'+p.configIndex,'scan.json'));
        check(row.config===p.config&&row.geometryKey===p.geometryKey&&row.faces?.length===p.rows.length,
          '夹具配置或模型已变化，请重新预检',409);
        p.holeSides=buildHoleSides(row,p);
      }else if((!isPlate(p.spec)&&!p.turnScope||p.request?.text&&p.intentVersion!==intentVersion)&&
               p.sources?.length===2&&p.request&&this.native.recheck){
        const next=await this.native.recheck(d,i,p.request,{material:p.spec.material,temper:p.temperOverride});
        if(next.invalid&&p.request.text){
          // Keep the editable original and its mesh when the old parser
          // accepted a now ambiguous instruction. Revising it rechecks locally.
          p.block=[...new Set([...p.block,...next.block])];
          continue;
        }
        check(!next.invalid&&(isPlate(p.spec)||next.turnScope)&&p.id===next.id&&p.rev===next.rev&&p.config===next.config&&
          next.sources.every((s,k)=>s.digest===p.sources[k]?.digest)&&next.rows.length===p.rows.length,
          '资料已变化，请重新预检',409);
        const saved=d.saved?.[i];
        if(saved?.picks){
          const byId=new Map(p.rows.map(r=>[r.id,r])),before=suggest(p),after=suggest(next);
          for(const r of next.rows){
            const prev=byId.get(r.id),q=saved.picks[r.id];
            if(next.intent?.pending?.[r.id]){
              saved.picks[r.id]={mode:'',allow:''};continue;
            }
            // Migrate auto-filled choices only. Keep explicit edits such as
            // an original face marked as incoming stock by the submitter.
            const old=before.picks[r.id];
            if(old&&q?.mode===old.mode&&Number(q.allow)===Number(old.allow))
              saved.picks[r.id]={...after.picks[r.id]};
            if(prev?.kind==='end'&&r.kind==='hole'&&q?.mode==='rough'&&Number(q.allow)===Number(p.spec.end))
              saved.picks[r.id]={mode:'later',allow:''};
          }
          applySteps(next,applyRouteDefaults(next,saved));
          saved.blankConfirmed=false;
        }
        d.parts[i]=next;
      }else if(!isPlate(p.spec)&&!p.rows.some(r=>r.radialBand)){
        await bindEndBands(p,dir);
      }
    }
    return d;
  }
  saveDraft(record,body,derived=false){
    const d=this.db.intake(record.id,record.owner);
    checkIntakeShape(d);
    auditVersion(d,body.revision);
    check(d.state==='ready','资料已提交或状态已变化',409);
    const {plans,selected}=body;
    check(Array.isArray(plans)&&plans.length===d.parts.length&&Array.isArray(selected)&&selected.length===plans.length&&
      selected.every(v=>typeof v==='boolean'),'零件数量与预检不一致');
    const saved=plans.map((v,i)=>{
      const p=derived?record.parts[i]:d.parts[i];
      if(p.invalid||v===null)return null;
      if(isFixture(p.spec)){
        const plan=sanitizeFixture(p,v);
        check(plan,'夹具配置或选面无效，请重新核对');
        return plan;
      }
      // A tab left open through an upgrade can still submit an old
      // suggestion. Require the new editor only for an actual migration.
      if(derived&&p.intentVersion===intentVersion&&d.parts[i]?.intentVersion!==intentVersion&&p.request?.text)
        check(body.intentVersion===intentVersion,'工艺预检已更新，请刷新后继续原草稿，无需重新上传',409);
      check(v&&typeof v==='object'&&v.picks&&typeof v.picks==='object'&&!Array.isArray(v.picks),'面选择无效');
      check(v.blankConfirmed===undefined||typeof v.blankConfirmed==='boolean','毛坯确认须单独勾选',422);
      const out={picks:{},confirmed:false,reviewed:false,blankConfirmed:v.blankConfirmed===true};
      for(const [k,options] of Object.entries({origin:Object.keys(plateOrigin),outline:Object.keys(sideModes),radius:['R3','keep','sharp'],
          datum:p.rows.filter(r=>r.kind==='end').map(r=>String(r.id))})){
        check(v[k]===''||options.includes(v[k]),'当前零件的基准或选项无效');
        out[k]=v[k];
      }
      for(const r of p.rows){
        const q=v.picks[r.id];
        const need=p.intent?.pending?.[r.id];
        if(need&&q?.mode===''&&q.allow===''){
          out.picks[r.id]={mode:'',allow:''};continue;
        }
        check(q&&choices(r,p.spec).includes(q.mode)&&typeof q.allow==='string'&&/^\d{0,5}(?:\.\d{0,4})?$/.test(q.allow),'请填写有效的加工方式和余量');
        out.picks[r.id]={mode:q.mode,allow:q.allow,...(need&&q.decided===true?{decided:true}:{})};
      }
      return out;
    });
    const revision=d.revision+1;
    if(derived)auditVersion(d,record.revision);
    this.db.saveIntake(d.id,{saved,selected,revision,...(derived?{parts:record.parts}:{})},'ready');
    return {revision};
  }
  confirm(d,body){
    d=this.db.intake(d.id,d.owner);
    checkIntakeShape(d);
    auditVersion(d,body.revision);
    check(d.state==='ready'&&d.saved?.length===d.parts.length&&d.selected?.some(Boolean),'请保存本次预检结果',409);
    const items=[];
    const plans=d.parts.map((p,i)=>{
      if(!d.selected[i])return null;
      const pair=d.pairs[i],plan=d.saved[i];
      check(!p.invalid&&plan,'本件尚未通过预检');
      if(!isFixture(p.spec)&&p.request?.text&&p.sources?.length===2)
        check(p.intentVersion===intentVersion,'工艺要求已更新，请重新打开原草稿核对加工面',409);
      if(isFixture(p.spec)){
        const source=d.files[pair.part];
        check(pair.drawing===null&&isFixture(pair.spec||d.spec)&&p.sources?.length===1&&
          source?.digest&&p.file===source.name&&p.sources[0].digest===source.digest&&
          p.configOptions?.some(c=>c.index===p.configIndex&&c.name===p.config&&!c.error),
          '夹具模型或加工配置已变化，请重新预检',409);
      }
      checkBlankReview(p,plan);
      const verified={...plan,reviewed:true,confirmed:true};
      const e=planErrors(verified,p,p.spec);
      check(!Object.keys(e).length,(p.id||p.name)+' · '+Object.values(e)[0],422,{item:i,...e});
      const scope=isFixture(p.spec)?fixtureScope(p,verified).summary:'';
      const turning=turningCuts(p,verified),plate=plateCuts(p,verified);
      items.push({index:i,code:uid(),files:[pair.part,pair.drawing].filter(Number.isInteger).map(v=>d.files[v].name),
        ...(turning?{turning}:{}),
        ...(plate?{plate}:{}),
        ...(scope?{holeScope:scope}:{}),
        ...(!isFixture(p.spec)?{blankMode:p.request.blankMode,blankSummary:p.blankSummary,blankConfirmed:true,
          ...(isPlate(p.spec)?{stock:p.spec.stock}:{}),...(p.request.blankInfo?{blankInfo:p.request.blankInfo}:{})}:{})});
      return verified;
    });
    const now=Date.now(),ticket=uid(),revision=d.revision;
    for(const [id,v]of this.proofs)if(v.expires<=now||v.id===d.id)this.proofs.delete(id);
    const snapshot=items.map(({index})=>processSnapshot(d,index));
    this.proofs.set(ticket,{id:d.id,owner:d.owner,revision,plans,items,snapshot,expires:now+600000});
    return {ticket,revision,items,...(this.cfg.workerMode==='prepare'?{prepareOnly:true}:{})};
  }
  submit(d,body){
    d=this.db.intake(d.id,d.owner);
    checkIntakeShape(d);
    auditVersion(d,body.revision);
    const token=this.proofs.get(body.ticket);
    check(token&&token.owner===d.owner&&token.id===d.id&&token.revision===d.revision&&token.expires>Date.now(),
      '请重新打开提交前确认，逐件核对最新要求',409);
    checkDrawingOrder(d,token.plans);
    for(const [pos,item] of token.items.entries()){
      const p=d.parts[item.index];
      check(JSON.stringify(item.turning)===JSON.stringify(turningCuts(p,token.plans[item.index])),
        '本序加工面已更新，请再次核对加工范围',409);
      checkBlankReview(p,d.saved?.[item.index]);
      if(isFixture(p.spec))check((item.holeScope||'')===(fixtureScope(p,token.plans[item.index]).summary||''),
        '本序孔范围已变化，请重新核对后提交',409);
      if(!isFixture(p.spec))check(item.blankMode===p.request.blankMode&&item.blankInfo===p.request.blankInfo&&
        item.blankSummary===p.blankSummary&&(!isPlate(p.spec)||item.stock===p.spec.stock),
        '毛坯信息已更新，请重新核对后提交',409);
      check(token.snapshot[pos]===processSnapshot(d,item.index),'加工要求或逐面选择已更新，请重新核对后提交',409);
    }
    check(body.complete===true&&Array.isArray(body.acknowledged)&&body.acknowledged.length===token.items.length&&
      token.items.every((v,i)=>v.code===body.acknowledged[i])&&Object.keys(body).every(k=>['ticket','complete','revision','acknowledged'].includes(k)),
      '请逐件确认本次图纸、模型和工艺要求完整');
    if(this.cfg.workerMode==='prepare'){
      this.proofs.delete(body.ticket);
      const confirmedAt=Date.now();
      return {orders:token.items.map(({index})=>{
        const p=d.parts[index],pair=d.pairs[index];
        const files=[pair.part,pair.drawing].filter(Number.isInteger).map(i=>{
          const {name,digest}=d.files[i];return {name,digest};
        });
        return {confirmedAt,files,configuration:p.config,outputId:p.outputId,name:p.name,
          request:p.request||pair.spec||d.spec,requirements:p.spec,plan:token.plans[index],
          rows:p.rows,fixture:p.fixture,source:'preflight',dispatched:false,
          manufacturing:order({created:confirmedAt,part:p,spec:p.spec,plan:token.plans[index]})};
      })};
    }
    return this.scheduler.dispatch(d,d.owner,token.plans,Date.now(),true);
  }
  async revise(record,body){
    checkIntakeShape(record);
    auditVersion(record,body.revision);
    const i=body.index;
    check(record.state==='ready'&&Number.isInteger(i)&&record.parts[i],'当前资料不可修改',409);
    const old=record.parts[i],candidate={...(body.request||old.request||record.pairs[i].spec||record.spec)};
    if(body.stock!=null){
      check(isPlate(candidate)&&numeric(body.stock,.01,1000),'请填有效板厚');
      check(candidate.blankMode==='custom','请先选择自行填写毛坯，再修改板厚',422);
      if(body.request)check(+blankStock(candidate)===+body.stock,'修改板厚与所选毛坯不一致',422);
      else Object.assign(candidate,{blankMode:'custom',blankInfo:'板厚 '+body.stock+' mm'});
    }
    const req=canonicalRequest(candidate);
    verifyRequest(req);
    const fixture=isFixture(old.spec);
    check(fixture===isFixture(req)&&!old.invalid,'夹具和粗加需重新选件，不能在预检后互换');
    // Changing only the stock description does not supersede reviewed face choices.
    const stockEdit=!fixture&&(body.request||body.stock!=null)&&
      req.type===old.request?.type&&typeof req.text==='string'&&req.text===old.request.text&&
      body.material==null&&body.temper==null;
    if(fixture&&req.technical===undefined&&old.request?.technical!==undefined)req.technical=old.request.technical;
    if(fixture&&old.request?.technicalMode){
      if(req.technical!==old.request.technical)req.technicalMode='manual';
      else if(old.request.technicalMode==='model'){
        req.technical=old.request.technicalFallback;
        req.technicalMode='preset';
      }else req.technicalMode=old.request.technicalMode;
    }
    if(fixture)check(Object.keys(body).every(k=>['index','revision','request','configIndex','number','material'].includes(k)),'请核对夹具配置和工艺要求');
    else check(body.configIndex===undefined&&body.number===undefined,'请核对工序');
    const correction={material:old.spec?.material,temper:old.temperOverride};
    if(fixture){
      if(body.configIndex!==undefined)check(Number.isInteger(body.configIndex)&&old.configOptions.some(c=>c.index===body.configIndex&&!c.error),'该加工配置不可用');
      if(body.number!==undefined)check(typeof body.number==='string'&&/^[0-9]{1,32}$/.test(body.number),'图号请填写数字并保留前导零');
      correction.configIndex=body.configIndex??(old.configChosen?old.configIndex:undefined);
      // The previous configuration's entered identity and material are not properties of a new one.
      const changed=body.configIndex!==undefined&&body.configIndex!==old.configIndex;
      correction.number=body.number??(changed?undefined:old.manualNumber);
      correction.material=changed?undefined:old.manualMaterial;
    }
    if(body.temper!=null){
      check(!isPlate(req)&&typeof body.temper==='string'&&/^(?:none|auto|T[1-9][0-9]{2})$/.test(body.temper),'调质需要有效代号，例如 T235');
      correction.temper=body.temper;
    }
    if(isPlate(req)&&blankStock(req))correction.stock=blankStock(req);
    if(body.request&&!stockEdit)delete correction.temper;
    if(body.material!=null){check(validMaterial(body.material),'材料牌号无效');correction.material=body.material;}
    const part=await this.native.recheck(record,i,req,correction);
    const fresh=this.db.intake(record.id,record.owner);
    auditVersion(fresh,body.revision);
    fresh.parts[i]=part;
    const sameRows=stockEdit&&!part.invalid&&old.intentVersion===part.intentVersion&&part.rows.length===old.rows.length&&
      part.rows.every((r,j)=>r.id===old.rows[j].id&&r.kind===old.rows[j].kind);
    if(fresh.saved&&!sameRows)fresh.saved[i]=null;
    if(!fixture&&fresh.saved?.[i])fresh.saved[i].blankConfirmed=false;
    if(fresh.selected)fresh.selected[i]=!part.invalid&&!part.block.length&&(!sameRows||fresh.selected[i]);
    return detail(this.db.saveIntake(record.id,{parts:fresh.parts,saved:fresh.saved||null,selected:fresh.selected||null,revision:body.revision+1},'ready'));
  }
  async duplicate(job,user){
    check(job.owner===user.id&&!running.includes(job.state),'进行中的任务不可修改',409);
    check(this.db.openIntakes(user.id)<2,'请等待当前预检完成',429);
    const original=this.db.intake(job.intake,user.id);
    const files=await verifiedInputs(this.home,original,job.item);
    const spec=job.part.request;
    const next=this.db.newIntake(user.id,{files:files.map(({name,digest,size})=>({name,digest,size})),
      spec,submitter:user.name,pairs:[{title:original.pairs[job.item].title,part:0,drawing:isFixture(spec)?null:1,spec}]});
    try{
      const src=sourceDir(this.home,next,0),dest=previewDir(this.home,next,0);
      await mkdir(src,{recursive:true});await mkdir(dest,{recursive:true});
      for(const f of files)await exactCopy(f.path,join(src,f.name),f.digest);
      if(isFixture(spec)){
        const dir=previewDir(this.home,original,job.item);
        await exactCopy(join(dir,'scan.json'),join(dest,'scan.json'));
        for(const c of job.part.configOptions.filter(v=>!v.error)){
          const key='cfg-'+c.index;
          await mkdir(join(dest,key));
          for(const k of ['mesh.bin','scan.json'])await exactCopy(join(dir,key,k),join(dest,key,k));
        }
      }else for(const k of ['scan.json','mesh.bin',...job.part.pages.map((_,i)=>'page-'+i+'.png')])
        await exactCopy(join(previewDir(this.home,original,job.item),k),join(dest,k));
      const part=structuredClone(job.part);
      const saved={...structuredClone(job.plan),confirmed:false,reviewed:false};
      if(!isFixture(spec))saved.blankConfirmed=false;
      const refreshed=await this.draftGeometry({...next,state:'ready',parts:[part],saved:[saved]});
      return detail(this.db.saveIntake(next.id,{state:'ready',revision:1,parts:refreshed.parts,saved:refreshed.saved},'uploading'));
    }catch(e){
      this.db.saveIntake(next.id,{state:'error',reason:'原始文件校验失败，请重新选择文件'});throw e;
    }
  }
  async route({req,res,path,method,u,json,send}){
    const get=method==='GET',post=method==='POST';
    const admin=u.role==='admin';
    check(this.ready,'工作站正在启动',503);
    if(path==='/api/status'&&get)return send(this.status(u));
    if(path==='/api/fixture-technical/read'&&post){
      const key='technical:'+u.id;
      check(!this.pending.has(key),'已有工程图在读取，请稍候',409);
      this.pending.add(key);
      const reading=readTechnicalUpload(req,this.home,this.native);
      this.checks.add(reading);
      try{return send(await reading);}
      finally{this.pending.delete(key);this.checks.delete(reading);}
    }
    if(path==='/api/fixture-technical'&&post){
      const {text}=await json(req,16384);
      return send({text:this.db.setFixtureTechnical(u.id,text)});
    }
    if(path==='/api/intakes'&&post){
      const body=await json(req,65536);
      await checkForms(this.cfg,this.home);
      return send(this.create(u,body),201);
    }
    if(path.startsWith('/api/admin/')){
      check(admin,'仅管理员可以访问',403);
      const list=/^\/api\/admin\/feedback\/(all|unread)\/(\d{1,7})$/.exec(path);
      if(get&&list)return send(this.db.feedbackInbox(u,list[1]==='unread',Number(list[2])));
      if(post&&path==='/api/admin/feedback/read'){
        const {id,version}=await json(req,256);
        return send(this.db.markFeedbackRead(u,id,version));
      }
      if(path==='/api/admin/limit'&&post){
        const {limit}=await json(req,128);
        check(Number.isInteger(limit)&&limit>=1&&limit<=5,'并发上限只能为 1～5');
        check(!this.limitPending,'正在保存上限，请稍候',409);
        this.limitPending=true;
        try{
          const p=join(this.home,'settings.json'),cfg=await read(p);
          cfg.parallel=limit;
          await writeFile(p+'.'+process.pid+'.tmp',JSON.stringify(cfg,null,2));
          await rename(p+'.'+process.pid+'.tmp',p);
          this.db.limit=this.cfg.parallel=limit;
          return send(this.status(u));
        }finally{this.limitPending=false;}
      }
    }
    const item=/^\/api\/intakes\/([a-f0-9]{32})(?:\/([a-z]+)(?:\/(\d+)(?:\/(\d+))?)?)?$/.exec(path);
    if(item){
      const [,id,operation,n,k]=item,idx=Number(n),d=this.db.intake(id,u.id);
      if(!operation&&get)return send(detail(await this.draftGeometry(d)));
      if(operation==='files'&&method==='PUT')return send(await this.upload(req,d,idx));
      if(operation==='inspect'&&post)return send(await this.inspect(d),202);
      if(operation==='save'&&post){
        const body=await json(req,2097152);
        return send(this.saveDraft(await this.draftGeometry(d),body,true));
      }
      if(operation==='revise'&&post)return send(await this.revise(d,await json(req,24576)));
      if(operation==='discard'&&post){
        this.db.saveIntake(id,{state:'closed'},['uploading','ready','error','invalid']);
        return send({ok:true});
      }
      if(operation==='confirm'&&post){
        const body=await json(req,1024);
        return send(this.confirm(this.db.intake(id,u.id),body));
      }
      if(operation==='submit'&&post){
        const body=await json(req,4096);
        await checkForms(this.cfg,this.home);
        const current=this.db.intake(id,u.id);
        const tasks=this.submit(current,body);
        if(tasks.orders)return send(tasks);
        const remaining=this.db.intake(id,u.id).remaining;
        return send({jobs:tasks.map(j=>this.jobView(j,u)),remaining},202);
      }
      if(get&&['mesh','preview'].includes(operation)){
        const p=d.parts?.[idx];
        check(p&&!p.invalid,'缺少预览',404);
        const dir=previewDir(this.home,d,idx);
        if(operation==='mesh')return serveFile(res,join(dir,isFixture(p.spec)?'cfg-'+p.configIndex:'.','mesh.bin'),'application/octet-stream');
        check(p.pages[+k],'无此图纸页',404);
        return serveFile(res,join(dir,'page-'+Number(k)+'.png'),'image/png');
      }
    }
    const picture=/^\/api\/jobs\/([a-f0-9]{32})\/feedbackimage\/([a-f0-9]{64})$/.exec(path);
    if(get&&picture){
      const {mime,data}=this.db.feedbackImage(picture[1],picture[2],u);
      res.writeHead(200,{'Content-Type':mime,'Content-Length':data.byteLength,
        'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff',
        'Content-Security-Policy':"default-src 'none'; frame-ancestors 'none'"});
      res.end(data);return;
    }
    const jt=/^\/api\/jobs\/([a-f0-9]{32})(?:\/([a-z]+)(?:\/(\d+))?)?$/.exec(path);
    if(jt){
      const [,id,operation,n]=jt;
      const job=accessible(this.db.job(id),u);
      if(!operation&&get)return send(this.jobView(job,u,true));
      if(operation==='feedback'&&n===undefined&&post){
        check(job.owner===u.id,'只有本件提交人可以填写评价',403);
        check(job.state==='complete','图纸交付后才能评价',409);
        const {body,images}=/^multipart\/form-data\s*;/i.test(req.headers['content-type']||'')
          ?await readFeedback(req,this.cfg.nativePython):{body:await json(req,16384),images:[]};
        return send({feedback:this.db.writeFeedback(id,u,body,images)});
      }
      if(operation==='cancel'&&post){
        check(['starting','drawing','checking'].includes(job.state),'任务已经停止或已进入存放阶段',409);
        await this.scheduler.stop(id,'stopped',admin?'管理员已停止本件出图':'提交人已取消本件出图');
        return send(this.jobView(this.db.job(id),u));
      }
      if(operation==='duplicate'&&post)return send(await this.duplicate(job,u));
      if(operation==='publish'&&post)return send(this.jobView(await this.scheduler.republish(job),u));
      if(operation==='input'&&get){
        res.writeHead(200,{'Content-Type':'text/plain; charset=utf-8'});res.end(inputText(job));return;
      }
      if(operation==='original'&&get){
        const source=this.db.intake(job.intake);
        const pair=await verifiedInputs(this.home,source,job.item);
        check(pair[+n],'原文件不存在',404);
        return serveFile(res,pair[+n].path,'application/octet-stream',pair[+n].name);
      }
      if(operation==='files'&&get){
        const file=job.output?.files[Number(n)];
        check(job.state==='complete'&&file&&basename(file.name)===file.name&&job.output.path===job.archive,'该文件尚未交付',404);
        return serveFile(res,join(job.archive,file.name),file.role==='preview'?'image/png':'application/octet-stream',
          file.role==='preview'?undefined:file.name,file.digest);
      }
    }
    throw new Problem(404,'找不到该操作');
  }
}
