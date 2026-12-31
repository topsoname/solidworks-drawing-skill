import {standardTechnical,technicalBody,technicalError} from '../public/fixture-technical.mjs';
import { DatabaseSync } from 'node:sqlite';
import { randomUUID,createHash } from 'node:crypto';
import {imageLimit,perImage,totalBytes,acceptedTypes,imageHint,inboxPageSize} from '../public/feedback-limits.mjs';
import { join } from 'node:path';
import { check, Problem } from './access.mjs';
import {blankInfoError,blankStock,isFixture} from '../public/spec.mjs';

// Read old drafts as stored. Enforce the current order shape before any new work.
export function checkIntakeShape(d){
  const {pairs,files,parts}=d,fixture=isFixture(d.spec);
  check(Array.isArray(pairs)&&Array.isArray(files)&&pairs.length&&(!parts||parts.length===pairs.length),'请重新选择成套资料',409);
  check(fixture?pairs.length<=3:pairs.length===1&&files.length===2,
    fixture?'每批最多 3 件夹具':'粗车和板材下料每次只能提交一套原件，请选择一个模型和一张成品工程图',409);
  const used=new Set();
  for(const [i,pair] of pairs.entries()){
    const p=parts?.[i];
    check(pair&&[pair.spec,p?.spec,p?.request].every(s=>!s||isFixture(s)===fixture),'请分开提交粗加和夹具任务',409);
    check(Number.isInteger(pair.part)&&!used.has(pair.part)&&/\.sldprt$/i.test(files[pair.part]?.name)&&
      (fixture?pair.drawing===null:Number.isInteger(pair.drawing)&&/\.slddrw$/i.test(files[pair.drawing]?.name)),
      fixture?'每件夹具只需一个三维模型':'每次请选择一个 .SLDPRT 和一张 .SLDDRW',409);
    used.add(pair.part);
  }
}
export function checkBlankReview(part,plan){
  if(isFixture(part.spec))return;
  const error=blankInfoError(part.request,true);
  check(!error,error,422,{blankMode:error});
  check(part.request.type===part.spec.type,'毛坯适用工序与预检不一致，请重新核对',422);
  const stock=blankStock(part.request);
  check(!stock||+stock===+part.spec.stock,'毛坯板厚与本件预检板厚不一致，请重新核对',422);
  check(plan?.blankConfirmed===true,'请单独勾选确认本件毛坯情况',422,{blankConfirmed:'请勾选毛坯确认'});
}
export function checkDrawingOrder(d,plans){
  checkIntakeShape(d);
  check(Array.isArray(plans)&&Array.isArray(d.parts)&&plans.length===d.parts.length,'请核对预检件数',409);
  plans.forEach((plan,i)=>{if(plan!=null)checkBlankReview(d.parts[i],plan);});
}
export const WINDOWS = [
  {start:8,end:12,max:5,name:'上午'},
  {start:12,end:17,max:5,name:'下午'},
  {start:18,end:21,max:3,name:'晚上'}
];
export const HOUR=60*60*1000;
export const SETUP=2*60*1000;
export const running = ['starting','drawing','checking','publishing','stopping'];
export const phrases = {
  starting:'正在启动分支',drawing:'正在出图',checking:'正在复核',publishing:'正在存入共享目录',
  stopping:'正在停止',complete:'出图完成',timeout:'出图失败 · 超时已停止',failed:'出图失败',
  interrupted:'出图失败 · 服务中断',stopped:'已取消',storage:'出图已通过 · 存放失败'
};
export const uid=()=>randomUUID().replaceAll('-','');
const china = new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'});
export function localTime(time=Date.now()) {
  const parts=Object.fromEntries(china.formatToParts(time).map(t=>[t.type,t.value]));
  const {year,month,day,hour,minute,second}=parts;
  const date=[year,month,day].join('-');
  const block=WINDOWS.find(w=>+hour>=w.start&&+hour<w.end);
  return {date,hour:+hour,minute:+minute,second:+second,block,key:block?date+'-'+block.start:null};
}
const dispatchKey=part=>part.spec?.type==='fixture'
  ? ['fixture',part.file.normalize('NFKC').toUpperCase(),part.config].join('\0') : part.outputId;
// Re-publishing an already checked pair only copies files. Its old worker may now have another job.
export const holdsStation=job=>running.includes(job.state)&&!(job.state==='publishing'&&job.republish);
function checkSlots(slots,fixture,limit,live){
  const occupied=live.filter(holdsStation);
  const positions=new Set(occupied.map(j=>j.slot)),threads=new Set(occupied.map(j=>j.thread));
  for(const unit of slots){
    check(unit&&Number.isInteger(unit.no)&&typeof unit.id==='string'&&unit.id.length>0&&
      (unit.group==='fixture')===fixture&&(fixture?unit.no>=6&&unit.no<=8:unit.no>=1&&unit.no<=limit),
      '工位与工序不符或已停用',409);
    check(!positions.has(unit.no)&&!threads.has(unit.id),'繁忙中，指定的固定工位已被占用',409);
    positions.add(unit.no);threads.add(unit.id);
  }
}
export class Store {
  constructor(home,limit=5) {
    check(Number.isInteger(limit)&&limit>=1&&limit<=5,'并发设置应为 1 至 5');
    this.limit=limit;
    this.db=new DatabaseSync(join(home,'portal.sqlite'));
    this.db.exec('PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL; PRAGMA busy_timeout=3000; PRAGMA foreign_keys=ON;');
    this.db.exec(
      'CREATE TABLE IF NOT EXISTS intakes (id TEXT PRIMARY KEY,owner TEXT NOT NULL, created INTEGER, state TEXT NOT NULL, body TEXT NOT NULL);'+
      'CREATE INDEX IF NOT EXISTS intake_owner ON intakes(owner,created);'+
      'CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY,owner TEXT NOT NULL,intake TEXT NOT NULL REFERENCES intakes(id),item INTEGER NOT NULL,'+
        'window TEXT NOT NULL,created INTEGER NOT NULL,state TEXT NOT NULL,body TEXT NOT NULL,UNIQUE(intake,item));'+
      'CREATE INDEX IF NOT EXISTS job_owner ON jobs(owner,window);'+
      'CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, job TEXT NOT NULL REFERENCES jobs(id), at INTEGER NOT NULL,state TEXT NOT NULL, detail TEXT NOT NULL);'+
      'CREATE TABLE IF NOT EXISTS fixture_technical_defaults (owner TEXT PRIMARY KEY, items TEXT NOT NULL) WITHOUT ROWID;'+
      'CREATE TABLE IF NOT EXISTS drawing_feedback ('+
        'job TEXT NOT NULL REFERENCES jobs(id),version INTEGER NOT NULL CHECK(version>0),'+
        'owner TEXT NOT NULL,author TEXT NOT NULL,at INTEGER NOT NULL,text TEXT NOT NULL,PRIMARY KEY(job,version)) WITHOUT ROWID;'+
      'CREATE TABLE IF NOT EXISTS feedback_images ('+
        'job TEXT NOT NULL REFERENCES jobs(id),id TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,'+
        'data BLOB NOT NULL,PRIMARY KEY(job,id)) WITHOUT ROWID;'+
      'CREATE TABLE IF NOT EXISTS feedback_links ('+
        'job TEXT NOT NULL,version INTEGER NOT NULL,pos INTEGER NOT NULL,image TEXT NOT NULL,'+
        'PRIMARY KEY(job,version,pos),UNIQUE(job,version,image),'+
        'FOREIGN KEY(job,version) REFERENCES drawing_feedback(job,version),'+
        'FOREIGN KEY(job,image) REFERENCES feedback_images(job,id)) WITHOUT ROWID;'+
      'CREATE TABLE IF NOT EXISTS feedback_reads ('+
        'reader TEXT NOT NULL,job TEXT NOT NULL,version INTEGER NOT NULL,PRIMARY KEY(reader,job),'+
        'FOREIGN KEY(job,version) REFERENCES drawing_feedback(job,version)) WITHOUT ROWID;'
    );
    this.lastFeedback=this.db.prepare('SELECT text,author,at,version FROM drawing_feedback WHERE job=? ORDER BY version DESC LIMIT 1');
    this.linkedImages=this.db.prepare('SELECT i.id,i.mime,i.size FROM feedback_links l JOIN feedback_images i '+
      'ON i.job=l.job AND i.id=l.image WHERE l.job=? AND l.version=? ORDER BY l.pos');
    this.latestInbox=' FROM drawing_feedback f JOIN jobs j ON j.id=f.job '+
      'LEFT JOIN feedback_reads r ON f.job=r.job AND r.reader=? '+
      "WHERE j.state='complete' AND f.version=(SELECT max(version) FROM drawing_feedback WHERE job=f.job)";
    this.inboxCounts=this.db.prepare('SELECT COUNT(*) AS total,COALESCE(SUM(f.version),0) AS changes,'+
      'COALESCE(SUM(CASE WHEN COALESCE(r.version,0)<f.version THEN 1 ELSE 0 END),0) AS unread'+this.latestInbox);
  }
  close(){this.db.close();}
  fixtureTechnical(owner){
    return this.db.prepare('SELECT items FROM fixture_technical_defaults WHERE owner=?').get(owner)?.items??standardTechnical;
  }
  setFixtureTechnical(owner,value){
    const problem=technicalError(value),body=technicalBody(value);
    check(!problem&&body,problem||'请填写要保存的技术条目',422);
    this.db.prepare('INSERT INTO fixture_technical_defaults(owner,items) VALUES(?,?) ON CONFLICT(owner) DO UPDATE SET items=excluded.items').run(owner,body);
    return body;
  }
  atomic(fn){
    this.db.exec('BEGIN IMMEDIATE');
    try{const result=fn();this.db.exec('COMMIT');return result;}
    catch(e){this.db.exec('ROLLBACK');throw e;}
  }
  newIntake(owner,body,now=Date.now()) {
    const obj={...body,id:uid(),owner,state:'uploading',created:now,updated:now};
    this.db.prepare('INSERT INTO intakes VALUES(?,?,?,?,?)').run(obj.id,owner,now,obj.state,JSON.stringify(obj));
    return obj;
  }
  fetch(table,id,owner){
    check(table==='intakes'||table==='jobs','查询无效');
    const row=this.db.prepare('SELECT body FROM '+table+' WHERE id=?').get(id);
    const obj=row?JSON.parse(row.body):null;
    check(obj&&(!owner||owner===obj.owner),'找不到该任务',404);
    return obj;
  }
  intake(id,owner){return this.fetch('intakes',id,owner);}
  job(id,owner){return this.fetch('jobs',id,owner);}
  feedback(id,full=true){
    const found=this.lastFeedback.get(id);
    if(!found)return null;
    return full?{...found,images:this.linkedImages.all(id,found.version).map(i=>({...i}))}:{...found};
  }
  feedbackImage(id,image,user) {
    // A saved URL only serves an image still attached to this order's current feedback.
    const row=this.db.prepare(
      "SELECT i.mime,i.data FROM jobs j JOIN feedback_links l ON l.job=j.id JOIN feedback_images i ON i.job=l.job AND i.id=l.image "+
      "WHERE j.id=? AND j.state='complete' AND (j.owner=? OR ?=1) AND i.id=? "+
      "AND l.version=(SELECT max(version) FROM drawing_feedback WHERE job=j.id)"
    ).get(id,user.id,Number(user.role==='admin'),image);
    check(row,'评价图片不存在或已移除',404);
    return row;
  }
  feedbackCounts(user){
    check(user.role==='admin','仅管理员可以查看用户评价',403);
    return {...this.inboxCounts.get(user.id)};
  }
  feedbackInbox(user,onlyUnread,page){
    const counts=this.feedbackCounts(user);
    check(Number.isSafeInteger(page)&&page>=0&&page<=1000000,'页码无效');
    const pages=Math.max(1,Math.ceil((onlyUnread?counts.unread:counts.total)/inboxPageSize));
    page=Math.min(page,pages-1);
    const items=this.db.prepare(
      "SELECT f.job AS id,f.version,f.at,f.author,substr(f.text,1,180) AS excerpt,"+
      "json_extract(j.body,'$.part.name') AS name,json_extract(j.body,'$.part.outputId') AS outputId,"+
      "json_extract(j.body,'$.part.id') AS number,json_extract(j.body,'$.spec.type') AS process,"+
      "(SELECT COUNT(*) FROM feedback_links WHERE job=f.job AND version=f.version) AS imageCount,"+
      "COALESCE(r.version,0)<f.version AS unread"+this.latestInbox+(onlyUnread?' AND COALESCE(r.version,0)<f.version':'')+
      ' ORDER BY f.at DESC,f.job DESC LIMIT ? OFFSET ?'
    ).all(user.id,inboxPageSize,page*inboxPageSize).map(r=>({...r,unread:!!r.unread}));
    return {...counts,page,pages,items};
  }
  markFeedbackRead(user,id,version){
    check(user.role==='admin','仅管理员可标记已读',403);
    check(typeof id==='string'&&/^[a-f0-9]{32}$/.test(id)&&Number.isSafeInteger(version)&&version>0,'评价编号无效');
    return this.atomic(()=>{
      const f=this.lastFeedback.get(id);
      check(f,'评价不存在',404);
      check(f.version===version,'评价已更新，最新内容仍为未读',409);
      this.db.prepare('INSERT INTO feedback_reads(reader,job,version) VALUES(?,?,?) '+
        'ON CONFLICT(reader,job) DO UPDATE SET version=excluded.version').run(user.id,id,version);
      return this.feedbackCounts(user);
    });
  }
  writeFeedback(id,u,body,uploads=[]){
    return this.atomic(()=>{
      const job=this.db.prepare('SELECT owner,state FROM jobs WHERE id=?').get(id);
      check(job&&(job.owner===u.id||u.role==='admin'),'找不到该任务',404);
      check(job.owner===u.id,'只有本件提交人可以填写评价',403);
      check(job.state==='complete','图纸交付后才能评价',409);
      check(body&&typeof body.text==='string'&&Number.isSafeInteger(body.version)&&body.version>=0&&
        Object.keys(body).every(k=>['text','version','keep'].includes(k)),'评价内容或版本无效');
      const old=this.feedback(id);
      check(body.version===(old?.version??0),'评价已在别处更新，请先查看最新内容',409);
      const text=body.text.replace(/\r\n?/g,'\n').trim();
      const prior=old?.images||[];
      // Existing text-only clients preserve attached images unless explicitly removed.
      const keep=body.keep===undefined?prior.map(f=>f.id):body.keep;
      check(Array.isArray(keep)&&keep.length+uploads.length<=imageLimit,imageHint,413);
      const images=keep.map(key=>{
        const entry=prior.find(f=>f.id===key);
        check(entry,'评价图片已失效，请刷新后重试',409);
        return entry;
      });
      for(const {data,mime} of uploads){
        check(Buffer.isBuffer(data)&&data.length>0&&data.length<=perImage&&acceptedTypes.includes(mime),imageHint);
        images.push({id:createHash('sha256').update(data).digest('hex'),mime,size:data.length});
      }
      check(new Set(images.map(f=>f.id)).size===images.length,'请移除重复的图片');
      check(images.reduce((acc,f)=>acc+f.size,0)<=totalBytes,imageHint,413);
      check((text.length||images.length)&&text.length<=2000&&!/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/.test(text),
        '请填写评价或添加图片，文字最多 2000 字');
      if(old?.text===text&&images.length===prior.length&&images.every((v,i)=>v.id===prior[i].id))return old;
      const updated={text,author:u.name,at:Date.now(),version:body.version+1,images};
      this.db.prepare('INSERT INTO drawing_feedback(job,version,owner,author,at,text) VALUES(?,?,?,?,?,?)')
        .run(id,updated.version,u.id,u.name,updated.at,text);
      const put=this.db.prepare('INSERT INTO feedback_images(job,id,mime,size,data) VALUES(?,?,?,?,?) ON CONFLICT(job,id) DO NOTHING');
      const link=this.db.prepare('INSERT INTO feedback_links(job,version,pos,image) VALUES(?,?,?,?)');
      for(const [pos,image]of images.entries()){
        if(pos>=keep.length)put.run(id,image.id,image.mime,image.size,uploads[pos-keep.length].data);
        link.run(id,updated.version,pos,image.id);
      }
      return updated;
    });
  }
  saveIntake(id,data,expected){
    const old=this.intake(id);
    if(expected)check([expected].flat().includes(old.state),'资料状态已经变化，请刷新',409);
    const obj={...old,...data,updated:Date.now()};
    this.db.prepare('UPDATE intakes SET state=?,body=? WHERE id=?').run(obj.state,JSON.stringify(obj),id);
    return obj;
  }
  listDrafts(owner){
    return this.db.prepare("SELECT body FROM intakes WHERE owner=? AND state IN ('reading','ready','invalid','error') ORDER BY created DESC LIMIT 12").all(owner).map(x=>JSON.parse(x.body));
  }
  openIntakes(owner){
    return this.db.prepare("SELECT COUNT(*) AS n FROM intakes WHERE owner=? AND state IN ('uploading','reading') AND created>?").get(owner,Date.now()-30*60*1000).n;
  }
  quota(owner,at=Date.now()) {
    const local=localTime(at);
    const active=this.db.prepare("SELECT json_extract(body,'$.spec.type') AS kind FROM jobs WHERE state IN (?,?,?,?,?) AND (state!='publishing' OR COALESCE(json_extract(body,'$.republish'),0)=0)").all(...running);
    const fixtureOccupied=active.filter(row=>row.kind==='fixture').length,occupied=active.length-fixtureOccupied;
    const periods=WINDOWS.map(w=>{
      const key=local.date+'-'+w.start;
      const used=this.db.prepare("SELECT COUNT(*) n FROM jobs WHERE owner=? AND window=? AND (state NOT IN ('failed','interrupted') OR json_extract(body,'$.started') IS NOT NULL)").get(owner,key).n;
      return {...w,used,remaining:Math.max(0,w.max-used),open:key===local.key};
    });
    const current=periods.find(p=>p.open);
    return {periods,serverTime:at,date:local.date,open:!!current,left:current?.remaining||0,
      used:current?.used||0,max:current?.max||0,parallel:this.limit,occupied,free:Math.max(0,this.limit-occupied),fixtureOccupied,fixtureFree:Math.max(0,3-fixtureOccupied)};
  }
  capacity(owner,n,at=Date.now(),fixture=false){
    const q=this.quota(owner,at);
    check(q.open,'当前不在提交时段，已填写的资料可保留',403);
    check(n<=q.left,'本时段剩余 '+q.left+' 张，无法提交 '+n+' 张',429);
    const free=fixture?q.fixtureFree:q.free;
    check(n<=free,'繁忙中，空闲'+(fixture?'夹具':'')+'出图名额 '+free+' 个。请稍后提交，已填资料会保留',409);
    return q;
  }
  admit(id,owner,plans,at=Date.now(),slots=[],reviewed=false){
    return this.atomic(()=>{
      const input=this.intake(id,owner);
      if(input.state==='submitted')return input.jobs.map(id=>this.job(id,owner));
      checkDrawingOrder(input,plans);
      check(input.state==='ready'&&Array.isArray(plans)&&plans.length===input.parts.length&&plans.length>0,'请先通过资料预检',409);
      const chosen=plans.map((x,i)=>x==null?null:i).filter(i=>i!=null);
      check(chosen.length>0,'请选择至少一个已确认的零件');
      const fixture=input.parts[chosen[0]].spec?.type==='fixture';
      check(chosen.every(i=>(input.parts[i].spec?.type==='fixture')===fixture),'请分开提交粗加和夹具任务');
      if(fixture||slots.length)check(slots.length>=chosen.length,'空闲工位不足',409);
      this.capacity(owner,chosen.length,at,fixture);
      const live=this.active();
      checkSlots(slots.slice(0,chosen.length),fixture,this.limit,live);
      const numbers=new Set(live.map(j=>dispatchKey(j.part)));
      const records=chosen.map((i,j)=>{
        const part=input.parts[i];
        check(!numbers.has(dispatchKey(part)),part.outputId+' 正在出图或在本批重复，请勿重复提交',409);
        numbers.add(dispatchKey(part));
        const obj={id:uid(),owner,intake:id,item:i,window:localTime(at).key,created:at,
          ...(fixture&&input.pairs[i].spec?.technical!==undefined?{originalTechnical:input.pairs[i].spec.technical}:{}),
          ...(!fixture&&input.pairs[i].spec?.blankMode&&input.pairs[i].spec.blankMode!==part.request?.blankMode?
            {originalBlankMode:input.pairs[i].spec.blankMode}:{}),
          ...(!fixture&&input.pairs[i].spec?.blankInfo&&input.pairs[i].spec.blankInfo!==part.request?.blankInfo?
            {originalBlankInfo:input.pairs[i].spec.blankInfo}:{}),
          originalText:input.pairs[i].spec?.text??part.brief??'',finalReview:reviewed?{at,revision:input.revision,verified:true}:undefined,
          submitter:input.submitter,part,plan:plans[i],spec:part.spec||input.spec,slot:slots[j]?.no??null,state:'starting',reason:'',started:null,deadline:null,
          stopped:null,thread:slots[j]?.id||null,turn:null,output:null};
        this.db.prepare('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?)')
          .run(obj.id,owner,id,i,obj.window,at,obj.state,JSON.stringify(obj));
        this.log(obj,at);
        return obj;
      });
      const rest=input.parts.map((_,i)=>i).filter(i=>!chosen.includes(i));
      let remaining=null;
      if(rest.length){
        // Reuse immutable, verified input bytes. Preserve the original index through any split.
        const draft=this.newIntake(owner,{
          spec:input.spec,submitter:input.submitter,files:input.files,
          sourceId:input.sourceId||input.id,itemMap:rest.map(i=>input.itemMap?.[i]??i),
          pairs:rest.map(i=>input.pairs[i]),parts:rest.map(i=>input.parts[i]),
          saved:rest.map(i=>input.saved?.[i]||null),revision:1
        },at);
        remaining=this.saveIntake(draft.id,{state:'ready'},'uploading').id;
      }
      this.saveIntake(id,{state:'submitted',jobs:records.map(r=>r.id),remaining},'ready');
      return records;
    });
  }
  log(obj,now) {
    this.db.prepare('INSERT INTO events (job,at,state,detail) VALUES(?,?,?,?)').run(obj.id,now,obj.state,obj.reason||'');
  }
  move(id,allowed,patch,now=Date.now()) {
    return this.atomic(()=>{
      const job=this.job(id);
      if(![allowed].flat().includes(job.state))throw new Problem(409,'任务状态已变化');
      if(Object.hasOwn(patch,'slot')||Object.hasOwn(patch,'thread')){
        check(job.state==='starting'&&job.started==null,'已开画的任务不能改派工位',409);
        const fixture=job.spec?.type==='fixture';
        checkSlots([{no:patch.slot,id:patch.thread,group:fixture?'fixture':'rough'}],fixture,this.limit,this.active().filter(j=>j.id!==id));
      }
      const next={...job,...patch};
      if(job.started!=null){next.started=job.started;next.deadline=job.deadline;}
      if(next.state==='drawing'&&job.started==null){next.started=now;next.deadline=now+HOUR;}
      if(!running.includes(next.state))next.stopped=now;
      if(next.state==='complete')check(next.output?.files?.length>=4&&next.output?.path,'交付文件未验证');
      this.db.prepare('UPDATE jobs SET state=?,body=? WHERE id=?').run(next.state,JSON.stringify(next),id);
      if(next.state!==job.state||next.reason!==job.reason)this.log(next,now);
      return next;
    });
  }
  active(){return this.db.prepare('SELECT body FROM jobs WHERE state IN (?,?,?,?,?)').all(...running).map(x=>JSON.parse(x.body));}
  history(id){return this.db.prepare('SELECT at,state,detail FROM events WHERE job=? ORDER BY seq').all(id);}
  listAll(){return this.db.prepare('SELECT body FROM jobs ORDER BY created DESC,item LIMIT 500').all().map(x=>JSON.parse(x.body));}
  list(owner){
    return this.db.prepare('SELECT body FROM jobs WHERE owner=? ORDER BY created DESC,item LIMIT 250').all(owner).map(x=>JSON.parse(x.body));
  }
  recoverInputs(){
    for(const row of this.db.prepare("SELECT id FROM intakes WHERE state IN ('reading','uploading')").all())
      this.saveIntake(row.id,{state:'error',reason:'资料预检被中断，请重新上传。未扣出图额度。'});
  }
}
