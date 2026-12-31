import {FeedbackInbox} from './feedback-inbox.mjs';
import {readDrawings,isDrawing,matchNotes,setDrawingNotes} from './fixture-import.mjs';
import {standardTechnical,technicalBody,maxTechnical} from './fixture-technical.mjs';
import {Review,blankData,blankField,syncBlank,blankProblem,clearBlank} from './review.mjs';
import {Monitor} from './monitor.mjs';
import {app,$,$$,esc,brand,session,api,toast,logout} from './app.mjs';
import {part,icon} from './art.mjs';
import {types,isPlate,isFixture,matchFiles,fileProblem,requestErrors,maxBytes,stem} from './spec.mjs';
import {fixtureRole} from './fixture-profile.mjs';
import {fixtures} from './fixture.mjs';
import {newBrief,templateText,detectProcess,describe,parseBrief} from './instructions.mjs';

let viewer,watch,inbox,clock,offset=0,pending=null;
let tab='new',step=1,files=[],state,poll,busy=false,active=null;
const available=fixture=>fixture?{...state.quota,free:state.quota.fixtureFree||0}:state.quota;
const isAdmin=()=>session.user.role==='admin';
const section=(title,html)=>'<section class="section"><h3>'+title+'</h3>'+html+'</section>';
const pad=x=>String(x).padStart(2,'0');
function quota(){
  const q=state.quota;
  if(q.prepareOnly)return '<section class="card quota"><h3>'+icon('clock')+'本机预检</h3><div class="periods"><div class="now"><span>下载确认工单</span><b>全天</b></div></div><small>当前未启用 AI 派单，不会发送模型或预览。</small></section>';
  return '<section class="card quota"><h3>'+icon('clock')+'今日提交额度</h3><div class="periods">'+q.periods.map(w=>'<div class="'+(w.open?'now':'')+'"><span>'+w.name+' '+pad(w.start)+':00–'+pad(w.end)+':00</span><b>'+w.remaining+' / '+w.max+'</b></div>').join('')+'</div><small>按图计数，各时段独立计算</small></section>';
}
function draw(){
  viewer?.close();
  const nav={new:'新建任务',jobs:'任务管理',...(isAdmin()?{inbox:'用户评价',admin:'工位管理'}:{})};
  app.innerHTML='<header><div class="wrap top">'+brand+'<nav>'+Object.entries(nav).map(([v,k])=>'<button data-tab="'+v+'" class="'+(tab===v?'active':'')+'">'+k+(v==='inbox'?'<span id="feedbackBadge" hidden></span>':'')+'</button>').join('')+'</nav><div class="profile"><span class="mode">'+(state.ready?(location.hostname==='127.0.0.1'?'本机访问':'局域网'):'预览模式')+'</span><b>'+esc(session.user.name.slice(0,1))+'</b><div>'+esc(session.user.name)+'<small>'+(isAdmin()?'管理员':'普通用户')+'</small></div><button class="flat" title="退出登录" aria-label="退出登录" id="logout">'+icon('logout')+'</button></div></div></header><main class="wrap main" id="view"></main>';
  $('#logout').onclick=logout;
  $$('[data-tab]').forEach(b=>b.onclick=()=>{tab=b.dataset.tab;draw();});
  if(tab==='new')create();
  else if(tab==='jobs')watch.jobs();
  else if(tab==='inbox'&&inbox)inbox.show();
  else watch.admin();
  inbox?.counts(state.inbox);
}
function create(){
  $('#view').innerHTML='<div class="title"><h1>新建出图任务</h1><div class="steps">'+[(step===2?isFixture(active?.spec):isFixture(initial))?'填写要求与选件':'填写要求与配对','核对加工面'].map((t,i)=>'<button data-step="'+(i+1)+'" class="'+(step===i+1?'current':step>i+1?'past':'')+'" '+(step<=i+1?'disabled':'')+'><b>'+(step>i+1?icon('tick',15):i+1)+'</b>'+t+'</button>').join('')+'</div></div><div class="layout"><div id="panel" class="card"></div><aside><div id="summary"></div>'+quota()+'</aside></div>';
  $$('[data-step]').forEach(b=>b.onclick=()=>{viewer?.close();step=+b.dataset.step;create();});
  if(step===1){form();summary();}else if(step===2)viewer?.mount();
  if(busy&&step===1)loading();
}
let otherMode=null;
let initial=newBrief(),linked=new Map(),pairNotes=new Map(),excluded=new Set(),working=null,batch=[],sentPairs=[];
let sentId=null;
function resetFiles(){
  sentId=null;
  otherMode=null;
  initial=newBrief();linked=new Map();pairNotes=new Map();excluded=new Set();working=null;batch=[];sentPairs=[];
}
const specOf=f=>f?pairNotes.get(f):initial;
const activeSpec=()=>specOf(working);
const defaultTechnical=()=>session.fixtureTechnical??standardTechnical;
const techOf=r=>r.technical??defaultTechnical();
// A draft owns its own pending imports. Switching tabs, part or process
// while SOLIDWORKS is reading must not redirect the result to a different part.
const reads=new WeakMap();
function reading(draft=initial){
  if(!reads.has(draft))reads.set(draft,{busy:false,parts:[],queued:[],pending:[],message:''});
  return reads.get(draft);
}
function placeNotes(draft,state,docs){
  state.message='';state.queued=[];
  if(!state.parts.length&&docs.length===1&&docs[0].options.length===1){
    const d=docs[0];
    if(setDrawingNotes(draft,d,d.options[0].body)){
      state.queued=docs;state.pending=[];return;
    }
  }
  const {assignments,pending}=matchNotes(docs,state.parts);
  for(const {part,source,body} of assignments){
    if(!setDrawingNotes(part.spec,source,body))
      pending.push({...source,reason:'已有条目，已保留原内容'});
  }
  state.queued=pending;
  state.pending=pending;
}
function showReads(){
  const root=$('#techRead');
  if(!root)return;
  const state=reading(),r=activeSpec();
  $('#readTech').disabled=state.busy;
  $('#readTech').textContent=state.busy?'正在读取…':'从工程图读取';
  const source=r.technicalMode==='drawing'?'已读入 '+technicalBody(r.technical).split('\n').length+' 条 · '+r.technicalSource:'';
  const info=state.busy?'正在读取工程图，可以继续选模型。':state.message||source;
  root.innerHTML=(info?'<small>'+esc(info)+'</small>':'')+state.pending.map((d,i)=>{
    const title=esc(d.name)+' · '+esc(d.reason);
    return d.options.length?'<details><summary>'+title+'</summary>'+d.options.map((o,k)=>
      '<div class="techoption"><p>'+esc(o.body)+'</p><button type="button" class="flat" data-source="'+i+'" data-option="'+k+'">'+
      (o.page?'第 '+o.page+' 页':'图纸属性')+' · 用于'+(working?'当前件':'当前条目')+'</button></div>').join('')+'</details>':
      '<small>'+title+'</small>';
  }).join('');
  root.querySelectorAll('[data-source]').forEach(b=>b.onclick=()=>{
    const i=Number(b.dataset.source),d=state.pending[i];
    setDrawingNotes(activeSpec(),d,d.options[Number(b.dataset.option)].body,true);
    state.pending.splice(i,1);state.message='';
    state.queued=working?state.pending:[{...d,options:[d.options[Number(b.dataset.option)]]},...state.pending];
    selection();
  });
}
async function importNotes(docs){
  if(!docs.length)return;
  const draft=initial,state=reading(draft);
  if(state.busy)return toast('正在读取上一批工程图，请稍后再添加图纸');
  state.busy=true;showReads();validate();
  try{
    const results=await readDrawings(docs,session.csrf);
    placeNotes(draft,state,results);
  }catch(error){
    state.message=error.message||'工程图读取失败，原有条目已保留';
  }finally{
    state.busy=false;
    if(initial===draft&&$('#technical')){
      const el=$('#technical'),value=techOf(activeSpec());
      if(el.value!==value)el.value=value;
      techState();showReads();validate();
    }
  }
}
function technicalField(){
  return '<div class="fixturetech"><div class="rowhead"><h3><label for="technical">技术要求</label></h3>'+
    '<div class="techbuttons"><button type="button" class="flat" id="readTech">从工程图读取</button><input type="file" hidden multiple id="techFiles" accept=".slddrw"><button type="button" class="flat" id="standardTech">用通用条目</button>'+
    '<button type="button" class="flat" id="saveTech" title="保存到当前账号，供以后新建夹具任务使用">设为默认</button></div></div>'+
    '<textarea id="technical" rows="3" maxlength="'+maxTechnical+'" spellcheck="false" placeholder="每行一条，无需填写标题"></textarea>'+
    '<div class="error" id="techError" role="alert"></div><div id="techRead" aria-live="polite"></div><small>每行一条，自动加标题。可拖入 .SLDDRW 读取，设为默认后新任务沿用。</small></div>';
}
function techState(){
  const el=$('#technical');
  if(!el)return;
  const value=technicalBody(el.value);
  $('#saveTech').disabled=!value||value===defaultTechnical();
  $('#standardTech').hidden=value===standardTechnical;
}
function bindTechnical(){
  const el=$('#technical');
  const edit=()=>{
    const r=activeSpec(),wasImported=r.technicalMode==='drawing';
    r.technical=el.value;r.technicalMode='manual';delete r.technicalSource;
    if(!working)reading().queued=[];
    if(wasImported)showReads();
    techState();validate();
  };
  el.oninput=edit;
  el.onchange=()=>{el.value=technicalBody(el.value);edit();};
  $('#readTech').onclick=()=>$('#techFiles').click();
  $('#techFiles').onchange=e=>{const docs=[...e.target.files];e.target.value='';importNotes(docs);};
  const area=$('.fixturetech');
  area.ondragover=e=>{if(e.dataTransfer.types.includes('Files'))e.preventDefault();};
  area.ondrop=e=>{if(e.dataTransfer.files.length){e.preventDefault();addFiles([...e.dataTransfer.files]);}};
  $('#standardTech').onclick=()=>{el.value=standardTechnical;el.onchange();};
  $('#saveTech').onclick=async e=>{
    const button=e.currentTarget,value=technicalBody(el.value);
    button.disabled=true;
    try{
      const saved=await api('fixture-technical',{text:value});
      session.fixtureTechnical=saved.text;
      if(initial.type==='fixture'){
        initial.technical=saved.text;initial.technicalMode='preset';delete initial.technicalSource;
        reading().queued=[];showReads();
      }
      toast('已设为本账号的夹具默认条目');
    }catch(err){toast(err.message);}
    finally{if(el.isConnected){techState();validate();}}
  };
}
const getBatch=()=>isFixture(initial)?batch.filter(p=>!excluded.has(files[p.part])):batch;
function roughPair(list){
  let part=-1,drawing=-1;
  for(const [index,f] of list.entries()){
    const error=fileProblem(f);
    if(error)return {error:f.name+' · '+error+'。请选择 .SLDPRT 和 .SLDDRW 原件。'};
    if(/\.sldprt$/i.test(f.name)){
      if(part!==-1)return {error:'三维模型重复。每次只收一个 .SLDPRT 和一个 .SLDDRW。'};
      part=index;
    }else{
      if(drawing!==-1)return {error:'成品工程图重复。每次只收一个 .SLDDRW 和一个 .SLDPRT。'};
      drawing=index;
    }
  }
  return {part,drawing,complete:part>=0&&drawing>=0};
}
function match(){
  const explicit=[...linked].map(([a,b])=>({part:files.indexOf(a),drawing:files.indexOf(b)}));
  return matchFiles(files,explicit,isFixture(initial));
}
function addFiles(list){
  if(!list?.length)return;
  if(!isFixture(initial)){
    $('#files').value='';
    const next=[...files,...list],{error}=roughPair(next);
    if(error){
      $('#fileIssue').textContent=error+(files.length?'本次选择未加入，已选文件已保留。换件请先移除原文件。':'本次选择未加入，请重新选择。');
      return;
    }
    files=next;
    selection();
    return;
  }
  const docs=isFixture(initial)?list.filter(isDrawing):[];
  files.push(...(docs.length?list.filter(f=>!isDrawing(f)):list));
  $('#files').value='';selection();
  if(docs.length)importNotes(docs);
  if(match().waiting.length)resolvePairs();
}
function form(){
  const fixture=isFixture(initial);
  $('#panel').innerHTML='<form id="spec" novalidate><section class="section requirementsbox"><div class="rowhead"><h3><label for="brief">本件工艺要求</label></h3><div class="templates"><button type="button" data-template="turn">粗车</button><button type="button" data-template="plate">板材下料</button><button type="button" data-template="fixture">夹具</button><button class="flat" type="button" id="restore">恢复默认</button></div></div>'+
    '<div id="editing"></div><textarea id="brief" rows="'+(fixture?2:4)+'" maxlength="1200" spellcheck="false" placeholder="'+(fixture?'请写明本件加工要求及特殊要求':'请写明本序加工面、余量或到位要求')+'" ></textarea><div class="error" id="briefErr" role="alert"></div><small>'+(fixture?'选择模型后按零件预填，可逐件修改。':'已按《粗加说明》预填，可直接改写。')+'</small>'+(fixture?technicalField():blankField('blankInfo'))+'</section>'+
    section(fixture?'夹具三维模型':'成品工程图与三维模型','<label class="drop'+(fixture?'':' singlepair')+'" tabindex="0">'+icon('upload',27)+'<b>拖入文件，或点击选择</b><span>'+(fixture?'每批最多 3 件 .SLDPRT，可一起放入 .SLDDRW 自动读取技术要求':'一次一对，1 个 .SLDDRW 和 1 个 .SLDPRT。可分次选择，无需同名。')+'</span><input type="file" multiple accept=".sldprt,.slddrw" id="files" hidden></label>'+(fixture?'':'<div class="error" role="alert" id="fileIssue"></div>')+'<div id="selection"></div>')+
    '<div class="bottom"><div class="note" id="inlineNote"></div><button class="primary" id="send" type="submit">预检加工面 '+icon('right')+'</button></div></form>';
  if(fixture)bindTechnical();
  $('#brief').oninput=e=>{
    const r=activeSpec();r.text=e.target.value;r.type=detectProcess(r.text,r.type);
    if(!fixture)syncBlank('blankInfo',r,r.type,validate);
    validate();summary();
  };
  function use(type){
    if(fixture!==(type==='fixture')){
      if(!fixture&&!files.length)clearBlank(initial);
      const next=otherMode||{initial:newBrief(type),files:[],linked:new Map(),pairNotes:new Map(),excluded:new Set(),working:null};
      otherMode={initial,files,linked,pairNotes,excluded,working};
      ({initial,files,linked,pairNotes,excluded,working}=next);
      if(!working&&initial.type!==type&&initial.text===templateText(initial.type))initial=newBrief(type);
      create();
      if(working&&activeSpec().type!==type)toast('已恢复原工序的文件和要求，点对应按钮可切换模板');
      return;
    }
    const r=activeSpec();
    if(r.text!==templateText(r.type)&&r.text.trim())r['last'+r.type]=r.text;
    r.type=type;r.text=r['last'+type]||templateText(type);selection();
  }
  $$('[data-template]').forEach(b=>b.onclick=()=>{if(b.dataset.template!==activeSpec().type)use(b.dataset.template);});
  $('#restore').onclick=()=>{const r=activeSpec();r.text=templateText(r.type,working?.name);if(isFixture(r)){r.technical=defaultTechnical();r.technicalMode='preset';delete r.technicalSource;if(!working)reading().queued=[];}delete r['last'+r.type];selection();};
  $('#spec').onsubmit=e=>{e.preventDefault();if(validate())startUpload();};
  $('#files').onchange=e=>addFiles([...e.target.files]);
  $('.drop').ondragover=e=>{e.preventDefault();e.currentTarget.classList.add('over');};
  $('.drop').ondragleave=e=>e.currentTarget.classList.remove('over');
  $('.drop').ondrop=e=>{e.preventDefault();e.currentTarget.classList.remove('over');addFiles([...e.dataTransfer.files]);};
  $('.drop').onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();$('#files').click();}};
  selection();
}
function removeFiles(indices){
  const gone=new Set(indices.map(i=>files[i]));
  for(const f of gone){excluded.delete(f);pairNotes.delete(f);}
  for(const [a,b]of linked)if(gone.has(a)||gone.has(b))linked.delete(a);
  files=files.filter(f=>!gone.has(f));selection();
}
function resolvePairs(){
  const fixture=isFixture(initial);
  const d=document.createElement('dialog');d.className='matchdialog';d.id='pairDialog';
  const render=()=>{
    const {waiting,pairs}=match();
    if(!waiting.length){d.close();return;}
    d.innerHTML='<div class="dialogtop"><b>有 '+waiting.length+' 个文件待处理</b><button class="flat" id="matchClose" aria-label="关闭">'+icon('x')+'</button></div>'+
      '<div class="matchbody"><p>'+(fixture?'每件夹具用一个三维零件，已选取的模型可以先预检。':'每件只用一张成品工程图和一个三维模型。'+(pairs.length?'已配对的 '+pairs.length+' 件可以先预检。':'可选中对应文件，或补传缺少的文件。'))+'</p>'+
      waiting.map(({index,reason,model,candidates})=>'<div class="unmatched"><div><b>'+esc(files[index].name)+'</b><small>'+esc(reason)+'</small></div><button data-remove="'+index+'" class="flat">移除</button>'+
        (candidates?.length?'<select class="basic" aria-label="选择配套文件" data-match="'+index+'"><option value="">选择对应'+(model?'工程图':'模型')+'</option>'+candidates.map(j=>'<option value="'+j+'">'+esc(files[j].name)+'</option>').join('')+'</select>':'')+'</div>').join('')+'</div>'+
      '<div class="matchbuttons"><button id="retry">'+(fixture?'重新选择需处理的文件':'重新选择未配对文件')+'</button><button id="supply">补充文件</button><button id="keep" class="primary">'+(pairs.length?(fixture?'保留已选模型':'保留已配对项'):'稍后处理')+'</button></div>';
    $('#matchClose',d).onclick=$('#keep',d).onclick=()=>d.close();
    $('#supply',d).onclick=()=>{d.close();$('#files').click();};
    $('#retry',d).onclick=()=>{
      const chooser=document.createElement('input');chooser.type='file';chooser.multiple=true;chooser.accept=fixture?'.sldprt':'.sldprt,.slddrw';
      chooser.onchange=()=>{if(!chooser.files.length)return;removeFiles(waiting.map(w=>w.index));files.push(...chooser.files);selection();render();};chooser.click();
    };
    $$('[data-remove]',d).forEach(b=>b.onclick=()=>{removeFiles([+b.dataset.remove]);render();});
    $$('[data-match]',d).forEach(s=>s.onchange=()=>{
      if(!s.value)return;
      const i=+s.dataset.match,j=+s.value;
      const [a,b]=/\.sldprt$/i.test(files[i].name)?[i,j]:[j,i];
      linked.set(files[a],files[b]);selection();render();
    });
  };
  d.onclose=()=>d.remove();document.body.append(d);render();d.showModal();
}
function singleSelection(){
  const {part,drawing,complete,error}=roughPair(files);
  batch=[];working=null;
  if(complete){
    working=files[part];
    pairNotes.set(working,initial);
    batch=[{part,drawing}];
  }
  $('#brief').value=initial.text;
  syncBlank('blankInfo',initial,initial.type,validate);
  $('#fileIssue').textContent=error||'';
  $('.singlepair b').textContent=complete?'已选一对文件':files.length?
    (part<0?'补充三维模型 .SLDPRT':'补充成品工程图 .SLDDRW'):'拖入文件，或点击选择';
  $('.singlepair').classList.toggle('ready',!!complete);
  $('.singlepair span').textContent=complete?'请核对两份文件对应同一零件。更换时先移除原文件。':
    '一次一对，1 个 .SLDDRW 和 1 个 .SLDPRT。可分次选择，无需同名。';
  $('#selection').innerHTML=[drawing,part].filter(i=>i>=0).map(i=>
    '<div class="singlefile"><span>'+icon(i===part?'cube':'doc',16)+(i===part?'三维模型':'成品图')+'</span><b>'+esc(files[i].name)+'</b>'+
    '<button class="flat" type="button" aria-label="移除'+(i===part?'三维模型':'成品工程图')+'" data-remove-one="'+i+'">移除</button></div>').join('');
  $$('[data-remove-one]').forEach(b=>b.onclick=()=>{
    const i=+b.dataset.removeOne;
    if(i===part||files.length===1){
      if(initial.blankMode==='custom')toast('已清除原件的自填毛坯，换件后使用默认毛坯。');
      clearBlank(initial);
    }
    removeFiles([i]);
  });
  validate();summary();
}
function selection(){
  if(!isFixture(initial))return singleSelection();
  const fixture=isFixture(initial),m=match();batch=m.pairs;
  for(const pair of batch){
    const f=files[pair.part];
    if(!pairNotes.has(f)){
      const isFirst=!pairNotes.size;
      pairNotes.set(f,isFirst&&initial.text!==templateText('fixture')?{...initial}:newBrief('fixture',f.name));
      if(fixture){
        const draft=pairNotes.get(f),manual=initial.technicalMode==='manual';
        draft.technical=manual?technicalBody(techOf(initial)):defaultTechnical();
        draft.technicalMode=manual?'manual':'preset';delete draft.technicalSource;
      }
      if(pairNotes.size>3)excluded.add(f);
    }
  }
  if(!batch.some(p=>files[p.part]===working))working=batch.length?files[batch[0].part]:null;
  $('#editing').textContent=working?'正在编辑 · '+stem(working.name):'';
  $('#brief').value=activeSpec().text;
  if(fixture){
    const state=reading();
    const before=state.parts;
    state.parts=batch.map(p=>({name:files[p.part].name,spec:specOf(files[p.part])}));
    if(state.queued.length&&state.parts.some(p=>!before.some(old=>old.spec===p.spec)))
      placeNotes(initial,state,state.queued);
    $('#technical').value=techOf(activeSpec());techState();showReads();
  }
  $('#selection').innerHTML=(batch.length?'<div class="paircount">'+(fixture?'已选取 ':'已配对 ')+''+batch.length+' 件 · 本次预检 '+getBatch().length+' 件</div>':'')+
    batch.map((p,i)=>{
      const f=files[p.part],r=specOf(f);
      return '<div class="filepair '+(f===working?'editing':'')+'"><button class="pairpick" type="button" data-pick="'+i+'"><span>'+icon('cube',16)+esc(f.name)+'</span>'+(fixture?'':'<span>'+icon('doc',16)+esc(files[p.drawing].name)+'</span>')+'</button><button data-edit="'+i+'" class="flat" type="button">'+(f===working?'编辑中':'改要求')+'</button><button type="button" class="flat" data-keep="'+i+'">'+(excluded.has(f)?'加入本次':'暂不提交')+'</button><button type="button" data-rm="'+i+'" class="flat" title="移除本组" aria-label="移除本组">'+icon('x')+'</button><small data-line="'+i+'">'+esc(types[r.type])+'</small></div>';
    }).join('')+(m.waiting.length?'<button id="pendingFiles" type="button">'+icon('info',16)+'还有 '+m.waiting.length+' 个文件'+(fixture?'未选取':'未配对')+'，点击处理</button>':'');
  if($('#pendingFiles'))$('#pendingFiles').onclick=resolvePairs;
  $$('[data-pick],[data-edit]').forEach(b=>b.onclick=()=>{working=files[batch[+(b.dataset.pick??b.dataset.edit)].part];selection();$('#brief').focus();});
  $$('[data-rm]').forEach(b=>b.onclick=()=>{const p=batch[+b.dataset.rm];removeFiles(fixture?[p.part]:[p.part,p.drawing]);});
  $$('[data-keep]').forEach(b=>b.onclick=()=>{
    const f=files[batch[+b.dataset.keep].part];if(excluded.has(f))excluded.delete(f);else excluded.add(f);selection();
  });
  validate();summary();
}
function validate(){
  const r=activeSpec(),q=available(isFixture(r)),chosen=getBatch(),count=chosen.length;
  if(!isFixture(r)){
    const pair=roughPair(files),missing=blankProblem(r),errors=requestErrors(r);
    const issue=Object.values(errors)[0]||'';
    $('#briefErr').textContent=errors.text||'';
    $('.blankerror').textContent=!count&&!r.blankMode?'':missing;
    $$('[data-template]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.template===r.type)));
    const problem=pair.error||!pair.complete&&'请选择一张成品工程图和一个三维模型'||missing||issue||
      (!state.ready?'服务准备中':!q.open?'当前仅可准备资料，开放时段内可上传':!q.left?'本时段额度已用完':!q.free?'繁忙中，暂无空闲工位':'');
    $('#inlineNote').textContent=problem||'仅预检本件，不扣出图额度';
    const allowed=!busy&&count===1&&files.length===2&&!problem;
    $('#send').disabled=!allowed;
    return allowed;
  }
  const issue=batch.map((p,i)=>{
    const f=files[p.part],a=specOf(f),error=Object.values(requestErrors(a))[0];
    const line=$('[data-line="'+i+'"]');
    if(line){
      const label=isFixture(a)?(fixtures[fixtureRole(f.name)]||'夹具')+' · '+
        (a.technicalMode==='drawing'?'已读入技术要求':a.text===templateText(a.type,f.name)&&technicalBody(techOf(a))===defaultTechnical()?'已预填':'已修改'):types[a.type]+' · '+describe(parseBrief(a));
      line.textContent=excluded.has(f)?'本次跳过':error||label;line.classList.toggle('error',!!error);
    }
    return !excluded.has(f)&&error?stem(f.name)+' 的工艺要求待补充':'';
  }).find(Boolean);
  const errors=requestErrors(r);
  $('#briefErr').textContent=errors.text||errors.blankInfo||'';
  if($('#techError'))$('#techError').textContent=requestErrors(r).technical||'';
  $$('[data-template]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.template===r.type)));
  const bytes=chosen.reduce((n,v)=>n+files[v.part].size+(files[v.drawing]?.size||0),0);
  const problem=reading().busy?'正在读取工程图技术要求':!state.ready?'服务准备中':!q.open?'当前仅可准备资料，开放时段内可上传':count>3?'夹具每批最多 3 件，请分批预检':
    count>q.left?'本时段剩余 '+q.left+' 张，请减少本批件数':count>q.free||!q.free?'繁忙中，当前空闲工位 '+q.free+' 个':bytes>maxBytes?'本批超过 512 MB，请分批预检':issue;
  $('#inlineNote').textContent=problem||(count?'仅预检已'+(isFixture(r)?'选取':'配对')+'的 '+count+' 件，不扣出图额度':isFixture(r)?'图号、材料和加工配置自动读取':'图号、材料和热处理自动读取');
  const allowed=!busy&&count>0&&!problem;
  $('#send').disabled=!allowed;
  return allowed;
}
function summary(){
  if(!$('#summary'))return;
  const r=activeSpec(),plate=isPlate(r),info=parseBrief(r);
  $('#summary').innerHTML='<div class="card overview"><div class="blueprint"><span>工艺示意</span>'+part(isFixture(r)?'fixture':plate?'plate':'disc',true)+'</div><div class="overviewtext"><h3>'+types[r.type]+'<small>当前要求</small></h3><p class="briefsummary">'+esc(info.errors.length?'工艺要求待补充':describe(info))+'</p></div></div>';
}
function loading(message){
  if(tab!=='new'||step!==1)return;
  if(!$('#panel .loading'))$('#panel').innerHTML='<div class="loading empty"><div class="spinner"></div><h3>正在核对原生资料</h3><p id="progress"></p><small>不占用出图次数，可切到任务页查看进度</small></div>';
  $('#progress').textContent=message||pending?.progress||'正在读取文件';
}
function openReview(v) {
  if(!isFixture(v.spec)&&(v.parts?.length!==1||v.count>1||v.pairs?.length>1)){
    active=null;step=1;tab='new';busy=false;viewer=null;draw();
    toast('旧资料含多个零件，请每次选择一对成品工程图和模型重新预检。');
    return;
  }
  active=v;step=2;tab='new';busy=false;
  const returnFirst=()=>{step=1;draw();};
  viewer=new Review(v,{
    quota:()=>available(isFixture(v.spec)),back:returnFirst,change:(q,i)=>{
      active=q;
      if(q.id!==sentId||!Number.isInteger(i))return;
      const draft=pairNotes.get(sentPairs[2*i]),part=q.parts[i],req=part?.request;
      if(!draft||!req||isFixture(req)||isFixture(draft)||part.invalid)return;
      draft.type=req.type;draft.text=req.text||part.brief;
      clearBlank(draft);Object.assign(draft,blankData(req));
    },
    done:async d=>{toast('成功提交 '+d.jobs.length+' 张图纸'+(d.remaining?'，其余零件已保留在待处理资料':''));active=null;viewer=null;pending=null;files=files.filter(f=>!sentPairs.includes(f));for(const f of sentPairs){pairNotes.delete(f);excluded.delete(f);linked.delete(f);}working=null;batch=[];sentPairs=[];initial=newBrief(isFixture(initial)?'fixture':'turn');tab='jobs';step=1;await refresh();draw();},
  });
  draw();window.scrollTo(0,0);
}
async function resume(id,open=true){
  const entry=await api('intakes/'+id);
  if(entry.state==='ready')openReview(entry);
  else if(entry.state==='reading'){pending=entry;busy=true;tab='new';step=1;draw();watchRead(id);}
  else toast(entry.reason||'该资料已提交，请到任务页查看');
}
async function watchRead(id){
  while(pending?.id===id){
    try{
      const v=await api('intakes/'+id);
      if(v.state==='reading'){pending=v;loading(v.progress);}
      else{
        pending=null;busy=false;
        if(v.state==='ready'){
          if(tab==='new')openReview(v);else {await refresh();toast('预检完成，可继续核对加工面');}
        }else{if(tab==='new')create();toast(v.reason||'预检未通过，请检查文件');}
        return;
      }
    }catch(e){if(e.status===401||e.status===404){busy=false;return;}}
    await new Promise(resolve=>setTimeout(resolve,2400));
  }
}
async function startUpload(){
  if(!validate(true))return;
  busy=true;
  const selected=getBatch(),chosen=selected.flatMap(p=>p.drawing===null?[files[p.part]]:[files[p.part],files[p.drawing]]),meta=chosen.map(f=>({name:f.name,size:f.size}));
  const sets=selected.map((p,i)=>{
    const spec=specOf(files[p.part]),{type,text}=spec;
    return p.drawing===null?{part:i,drawing:null,spec:{type,text,technical:technicalBody(techOf(spec)),technicalMode:spec.technicalMode}}:
      {part:2*i,drawing:2*i+1,spec:{type,text,...blankData(spec)}};
  });
  let id;
  try{
    loading('准备接收 '+chosen.length+' 个文件');
    const info=await api('intakes',{sets,files:meta});sentPairs=chosen;sentId=info.id;
    id=info.id;
    for(const [i,f]of chosen.entries()){
      loading('上传 '+(i+1)+' / '+chosen.length+' · '+f.name);
      const r=await fetch('/api/intakes/'+id+'/files/'+i,{method:'PUT',headers:{'Content-Type':'application/octet-stream','X-RP-Token':session.csrf},body:f});
      if(!r.ok)throw Error((await r.json()).error);
    }
    pending=await api('intakes/'+id+'/inspect',{});
    await watchRead(id);
  }catch(e){
    if(id)await api('intakes/'+id+'/discard',{}).catch(()=>{});
    if(id===sentId){sentId=null;sentPairs=[];}
    busy=false;pending=null;if(tab==='new')create();toast(e.message);
  }
}
async function refresh(){
  if(!session)return;
  const data=await api('status');
  const change=!state.ready&&data.ready;
  state={...state,...data};
  offset=state.quota.serverTime-Date.now();
  if(change)toast('已连上出图工作站');
  inbox?.counts(data.inbox);
  if(tab==='jobs')watch.rows();
  if(tab==='admin')watch.stations();
  if(tab==='new'&&step===1&&!busy&&$('#brief')){
    const el=$('aside .quota');if(el)el.outerHTML=quota();
    validate();
  }
  if(tab==='new'&&step===2&&$('#submitbar'))viewer?.bar();
}
export async function start(){
  clearInterval(poll);clearInterval(clock);
  tab='new';step=1;resetFiles();files=[];busy=false;pending=null;viewer=null;active=null;
  state=session;offset=state.quota.serverTime-Date.now();
  watch=new Monitor({state:()=>state,quota,skew:()=>offset,resume,review:openReview,refresh,new:()=>{tab='new';draw();}});
  inbox=isAdmin()?new FeedbackInbox(watch):null;
  await refresh().catch(()=>{});
  draw();
  clearInterval(poll);clearInterval(clock);
  poll=setInterval(()=>refresh().catch(()=>{}),7000);
  clock=setInterval(()=>watch.clock(),1000);
}
