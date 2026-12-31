import {renderFeedback} from './feedback.mjs';
import {api,app,esc,$,$$,toast,session} from './app.mjs';
import {icon} from './art.mjs';
import {types} from './spec.mjs';

const date=(t,day=false)=>t?new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',month:day?'2-digit':undefined,day:day?'2-digit':undefined,hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).format(new Date(t)):'—';
const busy=s=>['drawing','starting','checking','stopping','publishing'].includes(s);
const tones={timeout:'red',failed:'red',interrupted:'red',storage:'yellow',stopped:'gray',complete:'green'};
const label=j=>'<span class="pill '+(tones[j.state]||'blue')+'">'+esc(j.label)+'</span>';
const left=t=>'<span class="countdown" data-deadline="'+t+'"></span>';
const action=(txt,id,role='')=>'<button data-action="'+id+'" class="'+role+'">'+txt+'</button>';
const row=(title,value)=>'<div><span>'+esc(title)+'</span><b>'+esc(value||'—')+'</b></div>';
const eye=(id,idx)=>'/api/jobs/'+id+'/files/'+idx;
const safelyLink=(url,desc)=>'<a href="'+url+'" download>'+icon('download',16)+esc(desc)+'</a>';
const feedbackStyle=document.createElement('link');
feedbackStyle.rel='stylesheet';
feedbackStyle.href='/feedback.css';
document.head.append(feedbackStyle);
const feedbackLabel=j=>j.feedback?'已评价':j.canFeedback?'待评价':'';
// Chromium on the HTTP LAN address does not expose the async clipboard API.
// Keep the temporary selection inside the modal, because the rest of the page is inert.
async function copyFolderPath(value,dialog){
  if(!value)return false;
  try{
    if(navigator.clipboard?.writeText){
      await navigator.clipboard.writeText(value);
      return true;
    }
  }catch{}
  const field=document.createElement('textarea');
  field.value=value;field.readOnly=true;field.tabIndex=-1;
  field.style.cssText='position:fixed;left:0;top:0;width:1px;height:1px;opacity:0;pointer-events:none';
  dialog.append(field);
  try{
    field.focus({preventScroll:true});
    field.select();
    field.setSelectionRange(0,value.length);
    if(document.execCommand('copy'))return true;
  }catch{}finally{field.remove();}
  // If device policy blocks both writes, don't claim a successful copy.
  const range=document.createRange(),selection=window.getSelection();
  range.selectNodeContents($('.sharefolder>span',dialog));
  selection.removeAllRanges();selection.addRange(range);
  return false;
}
export class Monitor{
  constructor(view){
    this.view=view;
    this.filter='all';
    this.q='';
    this.current=null;
    this.dialog=null;
  }
  get state(){return this.view.state();}
  clock(){
    $$('.countdown').forEach(n=>{
      const z=Math.max(0,Math.ceil((+n.dataset.deadline-Date.now()-(this.view.skew()||0))/1000));
      n.textContent=z?'剩余 '+String(Math.floor(z/60)).padStart(2,'0')+':'+String(z%60).padStart(2,'0'):'正在核实停止状态';
    });
  }
  jobs(){
    const filters={all:'全部',active:'进行中',complete:'已完成',failed:'未完成',feedback:'已评价'};
    $('#view').innerHTML='<div class="title"><h1>任务管理</h1><button class="primary" id="new">'+icon('plus')+'新建任务</button></div><div id="drafts"></div><div class="card board"><div class="filters"><div>'+Object.entries(filters).map(([k,t])=>'<button class="flat '+(k===this.filter?'chosenfilter':'')+'" data-filter="'+k+'">'+t+'</button>').join('')+'</div><input class="basic" placeholder="搜索图号、名称或提交人" id="search" value="'+esc(this.q)+'"></div><div id="list"></div></div>';
    $('#new').onclick=()=>this.view.new();
    $('#search').oninput=e=>{this.q=e.target.value;this.rows();};
    $$('[data-filter]').forEach(b=>b.onclick=()=>{this.filter=b.dataset.filter;this.jobs();});
    this.rows();
  }
  rows(){
    if(!$('#list'))return;
    const list=(this.state.jobs||[]).filter(j=>
      (this.filter==='all'||this.filter==='active'&&busy(j.state)||this.filter==='complete'&&j.state==='complete'||this.filter==='failed'&&!busy(j.state)&&j.state!=='complete'||this.filter==='feedback'&&j.feedback)&&
      (j.outputId+' '+j.name+' '+j.number+' '+j.submitter).toLowerCase().includes(this.q.trim().toLowerCase()));
    const drafts=this.state.drafts||[];
    $('#drafts').innerHTML=drafts.length?'<div class="card drafts"><h3>待处理资料</h3>'+drafts.map(d=>
      '<div class="draft"><b>'+esc(d.pairs.join('、'))+'</b><span>'+esc(d.state==='ready'?'待核对加工面':d.reason||d.progress||'正在预检')+'</span>'+
      (['ready','reading'].includes(d.state)?'<button data-resume="'+d.id+'">'+(d.state==='ready'?'继续核对':'查看预检')+'</button>':'')+
      (d.state!=='reading'?'<button title="从待处理列表移除" class="flat" data-dismiss="'+d.id+'">'+icon('x')+'</button>':'')+'</div>').join('')+'</div>':'';
    $$('[data-resume]').forEach(b=>b.onclick=()=>this.view.resume(b.dataset.resume));
    $$('[data-dismiss]').forEach(b=>b.onclick=async()=>{try{await api('intakes/'+b.dataset.dismiss+'/discard',{});await this.view.refresh();}catch(e){toast(e.message);}});
    if(this.filter==='feedback')list.sort((a,b)=>b.feedback.at-a.feedback.at);
    $('#list').innerHTML=list.length?list.map(j=>'<button class="jobline" data-job="'+j.id+'"><div class="jobmain"><div class="jobtype">'+icon('cube',23)+'</div><div><b>'+esc(j.name||j.outputId)+'</b><small>'+esc(j.number)+' · '+types[j.process]+'</small></div></div><div class="jobstate">'+label(j)+'<small>'+esc(j.state==='timeout'?'已停止，不再继续画图':j.state==='complete'?feedbackLabel(j)+(j.feedback?' · '+date(j.feedback.at,true):''):j.progress||j.reason||'')+'</small></div><div><b>'+esc(j.submitter)+'</b><small>'+date(j.created,true)+'</small></div><div>'+(busy(j.state)&&j.deadline&&j.state!=='publishing'?left(j.deadline):j.state==='complete'?(j.feedback||j.canFeedback?'图纸与评价':'查看图纸'):'查看详情')+icon('right',15)+'</div></button>').join(''):
      '<section class="empty">'+icon('folder',42)+'<h3>'+(this.q||this.filter!=='all'?'没有符合条件的任务':'暂无出图任务')+'</h3><p>已提交的图纸和进度会显示在这里。</p></section>';
    $$('[data-job]').forEach(b=>b.onclick=()=>this.open(b.dataset.job));
    this.clock();
    const now=this.state.jobs?.find(j=>j.id===this.current?.id);
    if(now&&this.dialog?.open&&(now.state!==this.current.state||now.progress!==this.current.progress||
       ((now.feedback?.version||0)>(this.current.feedback?.version||0)&&!$('#feedbackText',this.dialog))))this.open(now.id);
  }
  async open(id,fromInbox=false){
    try{
      const j=await api('jobs/'+id);
      this.current=j;
      if(!this.dialog){
        const d=this.dialog=document.createElement('dialog');
        d.className='details';document.body.append(d);
        d.onclose=()=>{this.releaseFeedback?.();clearTimeout(this.copyTimer);d.remove();this.dialog=null;this.current=null;};
      }
      const d=this.dialog;
      const preview=j.files.findIndex(f=>f.role==='preview');
      const active=busy(j.state)&&j.deadline&&j.state!=='publishing';
      const previewHtml=preview<0?'':'<a class="preview" href="'+eye(id,preview)+'" target="_blank" rel="noopener"><img alt="打开原生图纸预览" src="'+eye(id,preview)+'"></a>';
      const downloadSet=roles=>roles.flatMap(role=>j.files.map((f,i)=>f.role===role?safelyLink(eye(id,i),f.name):'')).join('');
      const links=j.files.length?'<div class="resultfiles primaryfiles">'+downloadSet(['drawing','model'])+'</div>'+
        '<details class="fileextra"><summary>原始文件、工艺输入与预览</summary><div class="resultfiles">'+downloadSet(['source','order','preview'])+'</div></details>':
        '<div class="resultfiles">'+safelyLink('/api/jobs/'+id+'/original/0','原始三维模型')+(j.process==='fixture'?'':safelyLink('/api/jobs/'+id+'/original/1','成品工程图'))+'<a href="/api/jobs/'+id+'/input" target="_blank" rel="noopener">'+icon('doc',16)+'查看工艺输入单</a></div>';
      const summary='<div class="pairlist">'+row('提交人',j.submitter)+row('提交时间',date(j.created,true))+row('开画时间',date(j.started,true))+row(j.state==='complete'?'完成时间':'停止时间',date(j.stopped,true))+row('图号',j.number)+(j.process==='fixture'?row('加工配置',j.order?.configuration||''):row('工艺图号',j.outputId))+row('工序',types[j.process])+row('出图工位',(j.slot>5?'夹具 0'+(j.slot-5):'粗加 0'+j.slot)+' 号')+'</div>';
      const reason=j.state==='timeout'?'开始出图后已满 60 分钟，本件已自动停止，未发布图纸。':j.reason;
      d.innerHTML='<div class="dialogtop"><b>'+esc(j.name||j.number)+' · 任务详情</b>'+action(icon('x'),'close','flat')+'</div><div class="detailsbody"><div class="rowhead">'+label(j)+(active?left(j.deadline):'')+'</div>'+
        (reason||j.progress?'<div class="message '+(tones[j.state]||'blue')+'">'+esc(reason||j.progress)+(j.fields?.length?'<ul>'+j.fields.map(s=>'<li>'+esc(s)+'</li>').join('')+'</ul>':'')+'</div>':'')+
        (j.state==='complete'&&j.process==='plate'&&j.metrics?.plateHoleScope?
          '<div class="message blue">'+esc(j.metrics.plateHoleScope)+'</div>':'')+
        previewHtml+(j.state==='complete'?links+'<section class="feedback" aria-label="出图评价"></section>':'')+
        (j.state==='complete'?'<details class="fileextra"><summary>任务与验收记录</summary>'+summary+(j.summary?'<p>'+esc(j.summary)+'</p>':'')+(j.basis?'<p class="basis">'+esc(j.basis)+'</p>':'')+'</details>':summary+(j.basis?'<p class="basis">'+esc(j.basis)+'</p>':''))+
        (j.path?'<div class="sharefolder"><span>'+esc(j.path)+'</span>'+action(icon('copy',16)+'复制路径','copy')+'</div>':'')+(j.state==='complete'?'':links)+
        '<div class="actions">'+(j.thread?'<a href="codex://threads/'+encodeURIComponent(j.thread)+'">'+icon('eye',16)+'查看工位</a>':'')+
        (j.canCancel?action('停止本件','stop','danger'):'')+(j.canEdit?action(j.state==='complete'?'复用资料':'修改资料','edit'):'')+
        (j.state==='storage'?action('重新存放','publish','primary'):'')+'</div><p class="error" id="actionerror"></p></div>';
      if(j.state==='complete'){
        if(fromInbox){
          const section=$('.feedback',d);
          $('.detailsbody>.rowhead',d).after(section);
          section.classList.add('firstFeedback');
          $('.dialogtop b',d).textContent=(j.name||j.number)+' · '+(j.outputId||j.number);
        }
        renderFeedback(this,j);
      }
      if(!d.open)d.showModal();
      this.clock();
      $$('[data-action]',d).forEach(b=>b.onclick=async()=>{
        const a=b.dataset.action;b.disabled=true;
        try{
          if(a==='close')d.close();
          if(a==='copy'){
            const ok=await copyFolderPath(j.path,d);
            b.setAttribute('aria-live','polite');
            clearTimeout(this.copyTimer);
            if(ok){
              b.innerHTML=icon('tick',16)+'已复制';
              this.copyTimer=setTimeout(()=>{if(b.isConnected)b.innerHTML=icon('copy',16)+'复制路径';},2200);
              if($('#actionerror',d).textContent.startsWith('浏览器未允许复制'))$('#actionerror',d).textContent='';
            }else{
              b.innerHTML=icon('copy',16)+'复制路径';
              $('#actionerror',d).textContent='浏览器未允许复制，已选中路径，可右键复制。';
            }
          }
          if(a==='stop'){
            if(!b.dataset.confirm){b.dataset.confirm='1';b.textContent='确认停止这张图';return;}
            await api('jobs/'+j.id+'/cancel',{});await this.view.refresh();await this.open(j.id);
          }
          if(a==='edit'){const v=await api('jobs/'+j.id+'/duplicate',{});d.close();this.view.review(v);}
          if(a==='publish'){await api('jobs/'+j.id+'/publish',{});await this.view.refresh();await this.open(j.id);}
        }catch(e){if($('#actionerror'))$('#actionerror').textContent=e.message;}
        finally{b.disabled=false;}
      });
      return j;
    }catch(e){toast(e.message);}
  }
  admin(){
    const q=this.state.quota;
    $('#view').innerHTML='<div class="title"><h1>工位管理</h1></div><section class="card section"><div class="rowhead"><h3>固定出图工位</h3><div class="limits">粗加并发上限 <select id="limit" class="basic">'+[1,2,3,4,5].map(i=>'<option '+(i===q.parallel?'selected':'')+'>'+i+'</option>').join('')+'</select></div></div><p id="slotInfo">粗加 5 个工位，夹具 3 个工位。每个工位一次画一张，开画 60 分钟自动停止。预检、出图和验收统一调度 SOLIDWORKS，最多保留 2 个实例，同时读写 2 件。</p><div class="stations"></div></section><div class="adminbottom">'+this.view.quota()+'<div class="card section"><h3>任务与文件</h3><p>使用本机分配的账号登录。按每个账号、每张图计数，预检不消耗出图次数。非提交时段也能查看图纸和填写评价。</p><p>每件资料单独保存，包含原始零件、粗加用成品图、工艺输入单、任务状态与验收通过的结果。</p><p>工位只执行本件出图和复核，不改程序与模板。</p></div></div>';
    if(q.prepareOnly){
      $('.limits').style.display='none';
      $('#slotInfo').textContent='本机预检仅下载确认工单。开启正式工位后，才会使用下面的工位出图。';
    }
    $('#limit').disabled=!this.state.ready||q.prepareOnly;
    $('#limit').onchange=async e=>{
      const el=e.target;el.disabled=true;
      try{await api('admin/limit',{limit:+el.value});await this.view.refresh();toast('并发上限已保存');}
      catch(err){el.value=q.parallel;toast(err.message);}finally{el.disabled=false;}
    };
    this.stations();
  }
  stations(){
    if(!$('.stations'))return;
    const states={external:'会话占用',starting:'准备中',drawing:'正在出图',checking:'复核中',publishing:'存放中',idle:'空闲',disabled:'未启用',closing:'释放中',stopping:'正在停止'};
    $('.stations').innerHTML=(this.state.stations||[1,2,3,4,5].map(no=>({no}))).map(w=>'<div><b>'+(w.group==='fixture'?'夹具 0'+(w.no-5):'粗加 0'+w.no)+' 号工位</b><p class="stationstate '+(w.state==='idle'?'free':'')+'">'+esc(this.state.quota.prepareOnly?'仅预检':states[w.state]||'等待接入')+'</p><small>'+esc([w.drawing||w.user,w.progress].filter(Boolean).join(' · '))+'</small>'+(w.deadline?left(w.deadline):'')+(w.id?'<a href="codex://threads/'+encodeURIComponent(w.id)+'">查看分支 '+icon('right',14)+'</a>':'')+'</div>').join('');
    this.clock();
  }
}
