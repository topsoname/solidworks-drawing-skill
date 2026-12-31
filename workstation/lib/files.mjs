import {technicalItems} from '../public/fixture-technical.mjs';
import {fixtureScope} from './fixture-scope.mjs';
import {fixtureDecisions,fixtureText} from '../public/fixture.mjs';
import {join,resolve,basename,extname} from 'node:path';
import {createReadStream,createWriteStream,constants} from 'node:fs';
import {readFile,writeFile,mkdir,lstat,copyFile,rename,unlink,rmdir,readdir,stat} from 'node:fs/promises';
import {pipeline} from 'node:stream/promises';
import {createHash} from 'node:crypto';
import {Transform} from 'node:stream';
import {Problem,check} from './access.mjs';
import {uid,localTime,phrases} from './store.mjs';
import {blanks,types,heat,isPlate,isFixture,stem,work,requestSummary} from '../public/spec.mjs';
import {stepPlan,deferredIds,processOrder,roughnessLabel,sideModes,plateOrigin} from '../public/plan.mjs';

export const inputDir=(home,id)=>join(home,'intakes',id);
export const sourceDir=(home,input,i)=>join(inputDir(home,input.sourceId||input.id),'source',String(input.itemMap?.[i]??i));
export const previewDir=(home,input,i)=>join(inputDir(home,input.sourceId||input.id),'evidence',String(input.itemMap?.[i]??i));
export const jobDir=(cfg,id)=>join(cfg.station,'jobs',id);
export const inspectDir=(home,id,run='1')=>join(home,'verify',id,String(run));
const format=time=>{
  if(!time)return '—';
  const {date,hour,minute,second}=localTime(time);
  return date+' '+[hour,minute,second].map(i=>('0'+i).slice(-2)).join(':');
};
export const safeName=s=>String(s||'').replace(/[\x00-\x1f<>:"/\\|?*%&!\x7F]/g,'').trim().replace(/[. ]+$/,'').slice(0,52);
export const resultStem=part=>isFixture(part.spec)?stem(part.file):part.outputId+(safeName(part.name)?' '+safeName(part.name):'')+(isPlate(part.spec)?'（下料图）':'（粗加图）');
export async function hash(path){
  const digest=createHash('sha256');
  for await(const chunk of createReadStream(path))digest.update(chunk);
  return digest.digest('hex');
}
export async function regular(path) {
  const st=await lstat(path);
  check(!st.isSymbolicLink()&&st.isFile()&&st.size>0,'文件不完整或不是普通文件');
  return st;
}
export async function exactCopy(src,path,expected){
  const st=await regular(src);
  await copyFile(src,path,constants.COPYFILE_EXCL);
  check((await regular(path)).size===st.size,'复制前后长度不一致');
  const digest=await hash(path);
  check(digest===(expected||await hash(src)),'文件校验未通过，请检查资料是否被修改');
  return {name:basename(path),size:st.size,digest};
}
export async function receive(req,file,path){
  check(req.headers['content-type']==='application/octet-stream'&&
    Number(req.headers['content-length'])===file.size,'文件类型或长度发生变化，请重新选择',400);
  const tmp=path+'.'+uid()+'.pending';
  const dig=createHash('sha256');let n=0;
  await mkdir(resolve(path,'..'),{recursive:true});
  try{
    const meter=new Transform({transform(chunk,enc,done){
      n+=chunk.length;
      if(n>file.size)return done(new Problem(413,'文件长度超出登记值'));
      dig.update(chunk);done(null,chunk);
    }});
    await pipeline(req,meter,createWriteStream(tmp,{flags:'wx'}));
    check(n===file.size,'文件未传完');
    await rename(tmp,path);
    return dig.digest('hex');
  } catch(e) {
    await unlink(tmp).catch(()=>{});throw e;
  }
}
export function inputs(home,input,i){
  const pair=input.pairs[i],root=sourceDir(home,input,i);
  return [pair.part,pair.drawing].filter(Number.isInteger).map(k=>({...input.files[k],path:join(root,input.files[k].name)}));
}
export async function verifiedInputs(home,input,i){
  const files=inputs(home,input,i);
  for(const f of files){
    check((await regular(f.path)).size===f.size&&f.digest&&await hash(f.path)===f.digest,'原文件与预检时不一致，须重新上传');
  }
  return files;
}
function fixtureSources(job,files){
  if(!isFixture(job.spec))return;
  const p=job.part,f=files[0],src=p.sources?.[0];
  check(files.length===1&&p.sources?.length===1&&src&&/\.sldprt$/i.test(f.name)&&f.name===p.file&&
    f.name===src.name&&src.size===f.size&&src.digest===f.digest,'夹具工单与原始模型不符');
  check(p.id&&p.id===p.outputId&&p.configChosen&&job.plan.configuration===p.configIndex&&p.config,
    '夹具图号或加工配置未确认');
}
function fixtureCopies(job,copies){
  const file=job.part.file.toUpperCase(),drawing=stem(file)+'.SLDDRW';
  const names=new Set();
  const models=copies.filter(c=>c.role==='model'),drawings=copies.filter(c=>c.role==='drawing');
  check(models.length===1&&drawings.length===1&&models[0].name.toUpperCase()===file&&
    drawings[0].name.toUpperCase()===drawing,'夹具须交付原三维模型及同名工程图各一份');
  for(const c of copies){
    const n=c.name.toUpperCase();
    check(!names.has(n)&&(c.role==='drawing'||c.role==='model'||c.role==='preview'&&n.endsWith('.PNG')),
      '夹具交付文件名重复或类型与工单不符');
    names.add(n);
  }
}
async function storedFile(path,expected){
  return (await regular(path)).size===expected.size&&await hash(path)===expected.digest;
}
function fixtureOrderScope(part,plan){
  const choices=fixtureDecisions(part,plan);
  const {omitted,summary}=fixtureScope(part,plan);
  if(omitted.length){
    choices.holeScope=summary;
    choices.deferredHoles=omitted.map(h=>({entryFace:h.entry+1,wallFaces:h.faces.map(id=>id+1),xyz:h.xyz}));
  }
  return choices;
}
export function order(job){
  const {part:p,plan,spec:s}=job;
  if(isFixture(s))return {task:job.id,created:format(job.created),submitter:job.submitter,kind:'fixture',process:types[s.type],
    number:p.id,version:p.rev,name:p.name,configuration:p.config,material:s.material,modelDimensions:p.extent,units:'mm',
    sources:p.sources,requirements:fixtureText(p,plan.role),originalText:job.originalText||p.brief,finalReview:job.finalReview,
    ...(p.request?.technical!==undefined?{technicalItems:technicalItems(p.request.technical)}:{}),
    ...(job.originalTechnical!==undefined&&job.originalTechnical!==p.request?.technical?
      {originalTechnicalItems:technicalItems(job.originalTechnical)}:{}),
    confirmed:fixtureOrderScope(p,plan)};
  const datum=p.rows.find(r=>String(r.id)===plan.datum);
  return {task:job.id,created:format(job.created),submitter:job.submitter,process:types[s.type],
    number:p.id,version:p.rev,name:p.name,configuration:p.config,roughNumber:p.outputId,roughVersion:'00',
    material:s.material,blank:blanks[s.blank]||'按实际毛坯',heat:heat[s.heat]+(s.level?' '+s.level:''),finishRequirement:p.finishNotes,
    ...(p.request?.blankMode?{blankMode:p.request.blankMode,blankConfirmed:plan.blankConfirmed===true}:{}),
    ...(p.blankSummary?{blankSummary:p.blankSummary}:{}),
    ...(p.blankFacts?{blankFacts:p.blankFacts}:{}),
    ...(p.request?.blankInfo?{blankInfo:p.request.blankInfo}:{}),
    ...(job.originalBlankMode&&job.originalBlankMode!==p.request?.blankMode?{originalBlankMode:job.originalBlankMode}:{}),
    ...(job.originalBlankInfo&&job.originalBlankInfo!==p.request?.blankInfo?
      {originalBlankInfo:job.originalBlankInfo}:{}),
    modelDimensions:p.extent,axis:p.axis,center:p.center,units:'mm',initial:p.request,notes:p.hints,
    sourcePair:p.sourcePair,sources:p.sources,requirements:p.brief||'',originalText:job.originalText||p.brief||'',
    finalReview:job.finalReview,
    ...processOrder(p,plan),
    ...(!isPlate(s)&&p.shoulders?.length?{smallSteps:stepPlan(p,plan).map(t=>({
      kind:t.kind,height:t.height,retainFace:t.keep+1,deferFaces:deferredIds(t).map(id=>id+1),deferredFace:t.drop+1,
      transitionFace:t.join+1,target:t.to,description:t.label,...t.stock
    }))}:{}),
    datum:datum?datum.title:plateOrigin[plan.origin],outline:sideModes[plan.outline]||'',corner:plan.radius};
}
export function inputText(job){
  const o=order(job),s=job.spec;
  if(isFixture(s)){
    const c=o.confirmed,describe=v=>[v.title,v.location].join(' · ');
    const original=o.originalText!==o.requirements?['','预检前原始文字（仅存档）',o.originalText]:[];
    if(o.originalTechnicalItems?.length)original.push('','预检前技术条目（仅存档）',...o.originalTechnicalItems);
    const tech=o.technicalItems?.length?['','技术要求',...o.technicalItems]:[];
    return '\uFEFF'+['夹具出图工艺输入单','任务编号  '+o.task,'提交人  '+o.submitter+'    '+o.created,
      '原始模型  '+o.sources[0].name,'图号  '+o.number+'    版本 '+o.version,'名称  '+o.name,
      '加工配置  '+o.configuration,'材料  '+o.material+'    最大外形 '+o.modelDimensions.join(' × ')+' mm',
      '图类  工装图 · '+c.category,'安装面  '+(c.mount?describe(c.mount):'无'),
      ...(c.contacts.length||c.noContact?['主要接触面  '+(c.contacts.map(describe).join('、')||'无')]:[]),
      '定位基准  '+c.datum+' '+c.datumFaces.map(describe).join('、'),'加工范围  '+c.machining,'孔  '+c.holes,
      ...(c.holeScope?['本序孔范围  '+c.holeScope]:[]),
      '','本件最终要求',o.requirements,...tech,'','提交前完整性核对  '+(o.finalReview?.verified?'已确认':'未确认'),...original,''].join('\r\n');
  }
  const trace=o.interpretation;
  const basis={explicit:'按原要求',manual:'按逐面选择',default:'工序默认',incoming:'按来料',step:'台阶合并',groove:'环槽后做'};
  const cited=(d)=>!d?'':basis[d.reason]+(d.rule?' #'+d.rule:'')+(d.clarified?' 已选 #'+d.clarified:'')+
    (d.conflictingRules?' 已裁定冲突 #'+d.conflictingRules.join('、#'):'')+
    (d.excludedBy?.length?' 排除 #'+d.excludedBy.join('、#'):'');
  const data=['粗加工工艺输入单','单位  mm','',
    '原图号  '+o.number+'    版次 '+(o.version||'未注明')+'    '+o.name,
    '工艺图号  '+o.roughNumber+'    版本 00    '+o.process,
    '提交人  '+o.submitter+'    提交时间 '+o.created+'（北京时间）',
    '任务号  '+o.task,'模型配置  '+o.configuration,
    '材料  '+o.material+'    毛坯  '+o.blank+'    '+o.heat,
    ...(o.blankMode?['毛坯选择  '+(o.blankMode==='default'?'使用默认毛坯':'自行填写毛坯'),
      '毛坯单独确认  '+(o.blankConfirmed?'已确认':'未确认')]:[]),
    ...(o.blankSummary?['毛坯复核  '+o.blankSummary]:[]),
    ...(o.blankInfo?['毛坯情况  '+o.blankInfo]:[]),
    ...(o.originalBlankMode?['预检前毛坯选择（仅存档）  '+(o.originalBlankMode==='default'?'使用默认毛坯':'自行填写毛坯')]:[]),
    ...(o.originalBlankInfo?['预检前毛坯情况（仅存档，'+(o.blankInfo?'已更新':'已清空')+'）  '+o.originalBlankInfo]:[]),
    '模型外形  '+o.modelDimensions.join(' × ')+'    基准  '+o.datum,
    ...(o.sources||[]).map(f=>'配套原件  '+f.name),
    o.originalText&&o.originalText!==o.requirements?'最初填写（仅存档）  '+o.originalText:'',
    o.requirements?'本件工艺要求\r\n'+o.requirements:'',
    isPlate(s)?'基础厚度 '+s.thickness+'    调整量 '+s.adjustment+'    本次板厚 '+s.stock:
      '初选加工面（以最终逐面确认值为准）  '+requestSummary(o.initial),
    ...(roughnessLabel(o.confirmed)?['本序粗糙度  '+roughnessLabel(o.confirmed)]:[]),
    ...(o.plate?['下料范围  '+o.plate.summary]:[]),
    o.finalReview?'提交前完整性确认  '+o.submitter+'    '+format(o.finalReview.at):'',
    o.outline?'外形  '+o.outline:'',o.corner?'根部处理  '+({R3:'深台阶 R3，已有大圆角保留',keep:'保留原有大圆角',sharp:'本序不另加圆角'}[o.corner]):'',
    ...(o.turning?.grooves||[]).map(g=>'环槽  '+g.label+'。对应面 '+g.faces.join('、')),
    ...(o.smallSteps||[]).map(t=>'台阶合并  '+t.description+'。保留面 '+t.retainFace+'，面 '+t.deferFaces.join('、')+' 留后序，粗车模型与图不留此台阶。'),
    ...(o.smallSteps?.length?['实际单边余量已含正常留量和台阶多留量，仅作复核，不重复加量，不在粗加图另标。']:[]),
    ...o.notes.map(n=>'核对  '+n),
    ...(trace?.rules.length?['','原文依据（以后面的逐面选择为准）',...trace.rules.map(v=>
      '#'+v.id+(v.stage==='later'?' 后序资料，本序不用':'')+'  '+v.quote)]:[]),
    '','本次确认的逐面要求','面序号  |  模型位置  |  加工方式  |  单边余量  |  结果'+(trace?'  |  依据':''),
    ...o.faces.map((r,i)=>[r.face,r.name+' '+r.location,r.action,r.allowance??'—',r.target,
      ...(trace?[cited(trace.decisions[i])]:[])].join('  |  ')),
    '','逐面要求已由提交人在网站确认。坐标为该配置下模型坐标。'];
  return '\uFEFF'+data.join('\r\n')+'\r\n';
}
export function archiveName(job){
  return [job.part.outputId,safeName(job.part.name),format(job.created).replaceAll(/[-:]/g,'').replace(' ','-'),safeName(job.submitter),job.id.slice(0,8)].filter(Boolean).join('_');
}
export const outputRoot=(cfg,job)=>isFixture(job.spec)?join(cfg.outputRoot,'..','夹具图'):cfg.outputRoot;
export function archivePath(cfg,job){return join(outputRoot(cfg,job),archiveName(job));}
async function assertFolder(folder) {
  const st=await lstat(folder);
  check(st.isDirectory()&&!st.isSymbolicLink(),'共享文件夹状态异常');
}
async function atomicText(where,s,owned=false){
  const tmp=where+'.'+uid()+'.tmp';
  await writeFile(tmp,s,{encoding:'utf8',flag:'wx'});
  try{
    if(!owned)await copyFile(tmp,where,constants.COPYFILE_EXCL);
    else await rename(tmp,where);
  }finally{await unlink(tmp).catch(()=>{});}
}
export async function statusFile(cfg,job) {
  const dir=archivePath(cfg,job);
  await assertFolder(dir);
  const stamp=JSON.parse((await readFile(join(dir,'工艺输入.json'),'utf8')).replace(/^\uFEFF/,''));
  check(stamp.task===job.id,'输出任务号不符');
  const lines=['任务状态  '+phrases[job.state],'工艺图号  '+job.part.outputId,'提交人  '+job.submitter,'提交时间  '+format(job.created),
    '开始出图  '+format(job.started),'结束时间  '+format(job.stopped),job.reason,job.basis||''].filter(Boolean);
  await atomicText(join(dir,'任务状态.txt'),'\uFEFF'+lines.join('\r\n')+'\r\n',true);
}
export async function stage(cfg,home,input,job){
  const dir=archivePath(cfg,job);
  const files=await verifiedInputs(home,input,job.item);
  fixtureSources(job,files);
  const parent=outputRoot(cfg,job);
  if(isFixture(job.spec)){
    await assertFolder(join(cfg.outputRoot,'..'));
    try{await mkdir(parent);}catch(e){if(e.code!=='EEXIST')throw e;}
  }
  await assertFolder(parent);
  const temp=join(parent,'.接收中_'+job.id);
  await mkdir(temp);
  try{
    for(const f of files)await exactCopy(f.path,join(temp,f.name),f.digest);
    await writeFile(join(temp,'工艺输入单.txt'),inputText(job),{flag:'wx'});
    await writeFile(join(temp,'工艺输入.json'),JSON.stringify(order(job),null,2),{flag:'wx'});
    await writeFile(join(temp,'任务状态.txt'),'\uFEFF已接单，尚未开始计时。\r\n',{flag:'wx'});
    check(JSON.parse(await readFile(join(temp,'工艺输入.json'),'utf8')).task===job.id,'输入单校验失败');
    await rename(temp,dir);
    return dir;
  }catch(e){
    // Only our newly created directory and its known files, never the destination folder.
    for(const name of [...files.map(f=>f.name),'工艺输入单.txt','工艺输入.json','任务状态.txt'])
      await unlink(join(temp,name)).catch(()=>{});
    await rmdir(temp).catch(()=>{});
    throw e;
  }
}
export async function publish(cfg,home,input,job,copies,checkLive){
  const dir=archivePath(cfg,job);
  await assertFolder(dir);
  const stamp=JSON.parse(await readFile(join(dir,'工艺输入.json'),'utf8'));
  check(stamp.task===job.id&&JSON.stringify(stamp)===JSON.stringify(order(job))&&
    await readFile(join(dir,'工艺输入单.txt'),'utf8')===inputText(job),'共享目录工艺输入单与提交记录不符');
  const all=[],files=await verifiedInputs(home,input,job.item);
  fixtureSources(job,files);
  if(isFixture(job.spec))fixtureCopies(job,copies);
  for(const f of files){
    check(await storedFile(join(dir,f.name),f),'共享目录原始资料已变动');
    all.push({name:f.name,digest:f.digest,size:f.size,role:'source'});
  }
  const dest=[],cleanup=[];
  try{
    for(const c of copies){
      checkLive();
      check(basename(c.name)===c.name&&c.digest,'交付文件缺少校验值');
      const name=c.name;
      if(isFixture(job.spec)&&c.role==='model'){
        const source=all.find(f=>f.role==='source'&&f.name.toUpperCase()===name.toUpperCase());
        check(source&&source.digest===c.digest&&await storedFile(c.path,source),'交付夹具模型须和原件一致');
        source.role='model';
        continue;
      }
      const pending=join(dir,'.'+job.id+'-'+uid()+'.tmp');
      cleanup.push(pending);
      const entry=await exactCopy(c.path,pending,c.digest);
      dest.push({file:join(dir,name),pending,entry:{...entry,name,role:c.role}});
    }
    // Test all existing destinations before making a new drawing visible. Retrying
    // a partial network write is safe only if every existing byte still matches.
    if(isFixture(job.spec))for(const {file,entry} of dest){
      try{check(await storedFile(file,entry),'共享目录已存在同名但内容不同的文件');}
      catch(e){if(e.code!=='ENOENT')throw e;}
    }
    for(const {file,pending,entry} of dest){
      checkLive();
      try{await copyFile(pending,file,constants.COPYFILE_EXCL);}
      catch(e){if(e.code!=='EEXIST')throw e;}
      check(await storedFile(file,entry),'共享目录交付校验未通过');
      all.push(entry);
    }
    if(isFixture(job.spec)){
      check(await storedFile(join(dir,files[0].name),files[0]),'共享目录中的原模型在交付期间发生改变');
      check(await readFile(join(dir,'工艺输入单.txt'),'utf8')===inputText(job)&&
        JSON.stringify(JSON.parse(await readFile(join(dir,'工艺输入.json'),'utf8')))===JSON.stringify(order(job)),
        '工艺输入单在交付期间发生改变');
    }
    for(const name of ['工艺输入单.txt','工艺输入.json']){
      const file=join(dir,name);
      all.push({role:'order',name,size:(await regular(file)).size,digest:await hash(file)});
    }
    checkLive();
    return {path:dir,files:all};
  }finally{
    for(const p of cleanup)await unlink(p).catch(()=>{});
  }
}
