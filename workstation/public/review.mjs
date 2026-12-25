import {resumeFixture} from './fixture.mjs';
import {renderFixture,fixtureFocus,chooseFixture,fixtureSummary} from './fixture-review.mjs';
import {api,esc,$,$$,toast} from './app.mjs';
import {icon} from './art.mjs';
import {types,methods,isFixture,isPlate,numeric,validMaterial} from './spec.mjs';
import {applySteps,stepPlan,suggest,choices,amount,planErrors,outlineSize,humanTarget,families,usesStock,plateOrigin,sideModes} from './plan.mjs';
import {detectProcess,parseBrief} from './instructions.mjs';
import {MeshView} from './mesh.mjs';

const opt=(v,t,active)=>'<option value="'+esc(v)+'" '+(String(v)===String(active)?'selected':'')+'>'+esc(t)+'</option>';
const list=(vals,active)=>Object.entries(vals).map(([v,t])=>opt(v,t,active)).join('');
const unique=xs=>[...new Set(xs)];
const amt=(k,allow)=>'<div class="unit"><input class="basic" aria-label="'+(k==='stock'?'板厚':'单边余量')+'" data-amount="'+k+'" inputmode="decimal" value="'+esc(allow)+'"><span>mm</span></div>';
const point=(part,row,p)=>humanTarget(row,p.picks[row.id],part);
const member=(rows,k)=>rows.filter(r=>r.kind===k);
const renderTitle=r=>'<b>'+esc(r.title)+'</b><small>'+esc(r.label)+'</small>';
const groupCounts=(rows,p)=>unique(rows.map(r=>p.picks[r.id].mode)).map(m=>[m,rows.filter(r=>p.picks[r.id].mode===m).length]);
const unconfirmed=plan=>({...plan,confirmed:false,reviewed:false});
const pendingErrors=(o,p)=>planErrors({...o,confirmed:true,reviewed:true},p,p.spec);
const radii={R3:'深台阶 R3，保留大圆角',keep:'保留已有大圆角',sharp:'本序不增加圆角'};
const original=p=>({text:p.brief||p.request?.text||'',stock:p.spec.stock||'',material:''});
const line=(title,value)=>'<div><dt>'+esc(title)+'</dt><dd>'+esc(value)+'</dd></div>';
function reviewItem(p,o,item,i){
  if(isFixture(p.spec))return fixtureSummary(p,o,item,i);
  const s=p.spec,plate=isPlate(s);
  const base=plate?plateOrigin[o.origin]:p.rows.find(r=>r.kind==='end'&&String(r.id)===o.datum);
  const preset=plate?base:[base.title,base.label,'面 '+(base.id+1)].filter(Boolean).join(' · ');
  const process=plate?['板厚 '+s.stock+' mm','含调整量的成品厚度 '+Number((+s.thickness + +s.adjustment).toFixed(4))+' mm']:
    [s.level?'调质 '+s.level:'本序无调质','Ra '+s.ra,radii[o.radius],sideModes[o.outline]];
  const groups=new Map();
  for(const r of p.rows){
    const q=o.picks[r.id],label=methods[q.mode]+(usesStock(q.mode)?'（单边 '+q.allow+' mm）':'');
    if(!groups.has(r.kind))groups.set(r.kind,new Map());
    const g=groups.get(r.kind);
    if(!g.has(label))g.set(label,[]);
    g.get(label).push(r);
  }
  const picked=[...groups].map(([kind,g])=>{
    const texts=[...g].map(([label,rows])=>{
      if(g.size===1)return label;
      const parts=rows.map(r=>r.title+'（面 '+(r.id+1)+'）').join('、');
      return parts+' '+label;
    });
    return line(families[kind],texts.join('，'));
  }).join('');
  const requirement=original(p).text;
  const files=item.files.map(name=>'<span>'+esc(name)+'</span>').join('');
  return '<article class="finalitem"><div class="rowhead"><h3>'+esc([p.name,p.outputId].filter(Boolean).join(' · '))+'</h3>'+
    '<button class="flat" data-return="'+item.index+'">修改本件</button></div>'+
    '<div class="checkfiles">'+files+'</div>'+
    (requirement?'<div class="checktext"><b>本件工艺要求</b><p>'+esc(requirement)+'</p></div>':'')+
    '<h4>实际提交内容</h4><dl class="checklist">'+line('工序',types[s.type]+' · '+s.material)+line('外形',outlineSize(p,s,o)+' mm')+
    line('定位基准',preset)+line(plate?'下料':'粗车',process.filter(Boolean).join(' · '))+stepPlan(p,o).map(t=>line('台阶合并',t.label)).join('')+picked+'</dl>'+
    (p.hints.length?'<div class="checknotes">'+p.hints.map(h=>'<p>'+esc(h)+'</p>').join('')+'</div>':'')+
    '<label class="ackline"><input type="checkbox" class="ack" data-pos="'+i+'" autocomplete="off">我已核对本件图纸与模型，确认基准、加工面、'+(plate?'下料板厚':'余量及到位面')+'和特殊要求完整无误。</label></article>';
}
export class Review{
  constructor(intake,{done,back,quota,change}){
    this.intake=intake;this.done=done;this.back=back;this.quota=quota;this.change=change;
    this.checked=intake.selected?.slice()||intake.parts.map(p=>!p.invalid&&!p.block.length);
    if(intake.parts.length===1)this.checked[0]=true;
    this.plans=intake.parts.map((p,i)=>p.invalid?null:isFixture(p.spec)&&intake.saved?.[i]?
      resumeFixture(p,intake.saved[i]):unconfirmed(applySteps(p,structuredClone(intake.saved?.[i]||suggest(p)))));
    this.edits=new Map();this.i=0;this.busy=false;this.show=false;this.expanded=new Set();
  }
  get part(){return this.intake.parts[this.i];}
  get plan(){return this.plans[this.i];}
  get spec(){return this.part.spec;}
  get base(){return 'intakes/'+this.intake.id;}
  close(){
    this.mesh?.dispose();this.mesh=null;
    this.panel=null;
    if(this.unsaved&&!this.busy)this.flush().catch(e=>toast(e.message));
  }
  remember(wait=120){
    this.unsaved=true;
    clearTimeout(this.saveTimer);
    this.saveTimer=setTimeout(()=>this.flush().catch(e=>toast(e.message)),wait);
  }
  async flush(){
    clearTimeout(this.saveTimer);
    if(this.saving)await this.saving;
    if(!this.unsaved)return;
    this.unsaved=false;
    const d=this.intake;
    this.saving=api(this.base+'/save',{revision:d.revision,plans:this.plans,selected:this.checked})
      .then(result=>{d.revision=result.revision;})
      .catch(e=>{this.unsaved=true;throw e;})
      .finally(()=>{this.saving=null;});
    await this.saving;
    if(this.unsaved)await this.flush();
  }
  mount(){
    this.close();
    const p=this.part,d=this.intake;
    const nav=d.parts.map((q,i)=>'<button data-item="'+i+'" class="'+(i===this.i?'selected':'')+'">'+esc(q.name||q.id||q.file)+'<small>'+esc(isFixture(q.spec)&&q.name?.startsWith(q.id)?'':q.id)+'</small><i class="'+(q.invalid||q.block.length?'alert':'')+'"></i></button>').join('');
    const shell=this.panel=$('#view .layout');
    this.picking=isFixture(p.spec)?'preview':'mount';
    shell.className='layout reviewlayout';
    shell.innerHTML='<div class="reviewnav"><div>'+nav+'</div><button id="reselect">'+icon('left',16)+'重新选件</button></div>'+
      (p.invalid?'<section class="card section"><h3>本件无法预检</h3><p class="error">'+esc(p.block.join('。'))+'</p></section>':
      '<section class="card modelside"><div class="modelhead"><div><h3>'+esc(p.name||p.outputId)+'</h3><p>'+esc(p.id)+' · '+esc(p.material||'材料待核对')+' · '+esc(p.extent.join(' × '))+' mm</p></div><button id="drawing">'+icon('doc',16)+'成品图</button></div><div class="modelbox"><canvas tabindex="0" aria-label="旋转三维模型并点击选面"></canvas><div id="modelmsg">装入三维模型…</div><div class="modeltools"><button id="resetView" title="还原视角">'+icon('refresh',16)+'</button><button id="cut" aria-pressed="false">半切</button><button id="zin" aria-label="放大">＋</button><button id="zout" aria-label="缩小">−</button></div></div><div class="modelbottom"><div><span class="swatch work"></span>本序加工<span class="swatch keep"></span>保留<span class="swatch later"></span>后序<span class="swatch picked"></span>选中</div><small>拖动旋转，滚轮缩放，点面定位</small></div><div id="selectedFace"></div></section>')+
      '<section class="card reviewside" id="facepanel"></section><section class="card submitrow" id="submitbar"></section>';
    $$('[data-item]').forEach(b=>b.onclick=()=>{this.i=+b.dataset.item;this.expanded.clear();this.show=false;this.mount();});
    $('#reselect').onclick=()=>{this.close();this.back();};
    if(!p.invalid){
      if(isFixture(p.spec)){
        $('#drawing').remove();
        $('.modelbottom>div').innerHTML='';
        $('.modelbottom small').textContent='拖动旋转，滚轮缩放';
        fixtureFocus(this);
      }else $('#drawing').onclick=()=>this.sheet();
      this.model(p);
      this.render();
    }else $('#facepanel').innerHTML='<div class="section"><p>请重新选择正确的原始资料。可以先提交其他已核对的零件。</p></div>';
    this.bar();
  }
  async model(p){
    const cv=$('.modelbox canvas');
    try{
      const req=await fetch('/api/'+this.base+'/mesh/'+this.i);
      if(!req.ok)throw Error('未能读出三维，请刷新重试');
      const buf=await req.arrayBuffer();
      if(!cv.isConnected)return;
      this.mesh=new MeshView(cv,buf,p,this.plan.picks,id=>isFixture(p.spec)?chooseFixture(this,id):this.locate(id));
      if(isFixture(p.spec)){
        fixtureFocus(this);
        this.mesh.fixtureView(p.rows[this.plan.mount]?.normal,p.rows[this.plan.contacts[0]]?.normal);
      }
      $('#modelmsg').hidden=true;
      $('#resetView').onclick=()=>this.mesh.reset();
      $('#cut').onclick=e=>{this.mesh.cut=!this.mesh.cut;e.currentTarget.setAttribute('aria-pressed',String(this.mesh.cut));this.mesh.paint();};
      $('#zin').onclick=()=>this.mesh.zoom(1.2);
      $('#zout').onclick=()=>this.mesh.zoom(1/1.2);
    }catch(e){if(cv.isConnected)$('#modelmsg').textContent=e.message;}
  }
  sheet(){
    const d=document.createElement('dialog');
    d.className='lightbox';
    d.innerHTML='<div class="dialogtop"><b>'+esc(this.part.file)+' · 成品图</b><button class="flat" aria-label="关闭">'+icon('x')+'</button></div><div class="sheets">'+this.part.pages.map((n,k)=>'<img alt="'+esc(n)+'" src="/api/'+this.base+'/preview/'+this.i+'/'+k+'">').join('')+'</div>';
    document.body.append(d);d.showModal();$('.flat',d).onclick=()=>d.close();
    $$('img',d).forEach(im=>im.onclick=()=>im.classList.toggle('full'));
    d.onclose=()=>d.remove();
  }
  locate(id,scroll=true){
    const row=this.part.rows.find(r=>r.id===id);
    if(!row)return;
    this.mesh?.focus([id]);
    const target=$('[data-row="'+id+'"]');
    $$('.face.highlight').forEach(r=>r.classList.remove('highlight'));
    if(target){
      const extra=target.closest('.extras');if(extra)extra.open=true;
      target.closest('details').open=true;target.classList.add('highlight');
      if(scroll)target.scrollIntoView({behavior:'smooth',block:'nearest'});
    }
    $('#selectedFace').innerHTML='<div class="selectedrow"><span>面 '+(id+1)+' · '+esc(row.title)+'</span><b>'+esc(point(this.part,row,this.plan))+'</b></div>';
  }
  family(kind,rows,e){
    const picks=this.plan.picks;
    const bad=rows.some(r=>e['face'+r.id]);
    const allModes=unique(rows.map(r=>picks[r.id].mode));
    const allVals=unique(rows.map(r=>picks[r.id].allow));
    const common=choices(rows[0],this.spec).filter(m=>rows.every(r=>choices(r,this.spec).includes(m)));
    const details=rows.map(r=>{
      const q=picks[r.id],opts=choices(r,this.spec);
      const pick=opts.length===1?'<span class="fixed">'+esc(methods[q.mode])+'</span>':
        '<select aria-label="面 '+(r.id+1)+' 加工方式" data-mode="'+r.id+'" class="basic">'+opts.map(v=>opt(v,methods[v],q.mode)).join('')+'</select>';
      return '<div class="face" data-row="'+r.id+'"><button type="button" class="facewhich" data-face="'+r.id+'">'+renderTitle(r)+'</button>'+pick+
        (usesStock(q.mode)?amt(r.id,q.allow):'<span></span>')+'<strong class="targetvalue" data-value="'+r.id+'">'+esc(point(this.part,r,this.plan))+'</strong>'+
        (e['face'+r.id]?'<div class="error">'+esc(e['face'+r.id])+'</div>':'')+'</div>';
    }).join('');
    const together=(common.length>1&&rows.length>1)?'<div class="bulk"><span>本组统一</span><select aria-label="本组加工方式" class="basic" data-mode="'+kind+'">'+opt('','选择处理方式','')+common.map(v=>opt(v,methods[v],allModes.length===1?allModes[0]:'')).join('')+'</select>'+
      (allModes.length===1&&usesStock(allModes[0])?amt(kind,allVals.length===1?allVals[0]:''):'')+'</div>':'';
    const summary=groupCounts(rows,this.plan).map(([m,c])=>methods[m]+(allModes.length>1?' '+c:usesStock(m)&&allVals.length===1?' '+allVals[0]+' mm':'')).join(' / ');
    return '<details class="family" data-family="'+kind+'" '+(bad||this.expanded.has(kind)?'open':'')+'><summary><b>'+families[kind]+'<small>'+rows.length+' 面</small></b><span>'+esc(summary)+'</span>'+icon('chev',15)+'</summary>'+together+details+'</details>';
  }
  render(){
    if(isFixture(this.spec))return renderFixture(this);
    const p=this.part,s=this.spec,o=this.plan,plate=isPlate(s);
    const e=this.show?pendingErrors(o,p):{};
    const source=original(p),edit=this.edits.get(this.i)||{...source};
    const unsent=edit.text!==source.text;
    const changeSize=edit.stock!==source.stock||edit.material!=='';
    const requirements='<details class="requirements" '+(unsent||this.expanded.has('requirements')?'open':'')+'><summary>本件工艺要求 <b>查看或修改</b></summary>'+
      '<form id="editBrief"><textarea id="reviseBrief" aria-label="本件工艺要求" rows="4" maxlength="1200" placeholder="填写加工面、留量及特殊要求">'+esc(edit.text)+'</textarea>'+
      '<div class="revisebar"><small>应用后重新计算本件加工面</small><button type="button" class="flat" id="resetBrief">撤销修改</button><button type="submit" id="applyBrief">应用要求</button></div></form></details>';
    const flags=unique([...p.block,...p.hints]);
    const datum=plate?list(plateOrigin,o.origin):opt('','请选择基准面','')+p.rows.filter(r=>r.kind==='end'&&o.picks[r.id]?.mode!=='later').map(r=>opt(r.id,r.title+' · 面 '+(r.id+1),o.datum)).join('');
    const controls='<label class="selector"><span>'+(plate?'平面基准':'轴向基准')+'</span><select class="basic" data-option="'+(plate?'origin':'datum')+'">'+datum+'</select></label>'+
      (plate?'':'<label class="selector"><span>台阶根部</span><select class="basic" data-option="radius">'+list(radii,o.radius)+'</select></label>');
    const base=plate?plateOrigin[o.origin]:p.rows.find(r=>r.kind==='end'&&String(r.id)===o.datum)?.title;
    const preset=[base||'选择基准',plate?(s.stock?'板厚 '+s.stock+' mm':'板厚待定'):({R3:'深台阶 R3',keep:'保留大圆角',sharp:'不另加圆角'}[o.radius])];
    const editStock=changeSize||plate&&p.block.length||!s.material;
    const info='<div class="reviewintro"><div class="rowhead"><h3>核对加工面</h3><small>'+types[s.type]+' · '+esc(s.level||p.finishNotes||'单位 mm')+'</small></div>'+
      '<p class="outline" id="outline">'+esc(outlineSize(p,s,o))+'</p>'+
      (flags.length?'<div class="alerts">'+flags.map(x=>'<div class="'+(p.block.includes(x)?'warn':'')+'">'+icon('info',15)+esc(x)+'</div>').join('')+'</div>':'')+
      requirements+(p.brokenOuter?'<label class="selector"><span>本序外形</span><select class="basic" data-option="outline">'+opt('','选择处理方式','')+list(sideModes,o.outline)+'</select></label>':'')+
      '<details class="preset" '+(this.expanded.has('preset')||editStock||e.datum||e.origin||!base?'open':'')+'><summary><span>'+esc(preset.join(' · '))+'</span><b>修改</b></summary>'+
      (plate||!s.material?'<form class="correct"><div class="rowline">'+(plate?'<label>板厚</label>'+amt('stock',edit.stock):'')+(!s.material?'<input class="basic" id="material" value="'+esc(edit.material)+'" aria-label="材料牌号" placeholder="填写材料牌号">':'')+'<button type="submit">重新核对</button></div></form>':'')+
      controls+'</details><p id="editIssue" class="error" role="status"></p></div>';
    const kinds=unique(p.rows.map(r=>r.kind));
    const groups=kinds.map(k=>[k,member(p.rows,k)]);
    const later=groups.filter(([k,rows])=>rows.every(r=>o.picks[r.id].mode==='later'));
    const main=groups.filter(a=>!later.includes(a)).map(([k,rows])=>this.family(k,rows,e)).join('');
    const extras=later.length?'<details class="extras" '+(this.expanded.has('extras')?'open':'')+'><summary>留到后序 <small>'+later.map(([k])=>families[k]).join('、')+'</small>'+icon('chev',15)+'</summary>'+later.map(([k,rows])=>this.family(k,rows,e)).join('')+'</details>':'';
    const stepLines=stepPlan(p,o);
    const stepInfo=stepLines.length?'<div class="checknotes"><b>小台阶合并留料</b>'+stepLines.map(t=>'<p>'+esc(t.label)+'</p>').join('')+'</div>':'';
    $('#facepanel').innerHTML=info+stepInfo+'<div class="families">'+main+extras+'</div>'+
      (this.show&&Object.keys(e).length?'<div class="confirmarea error">'+esc(Object.values(e)[0])+'</div>':'');
    for(const k of ['extras','preset','requirements']){
      const d=$('.'+k);
      if(d)d.ontoggle=()=>{if(d.isConnected){if(d.open)this.expanded.add(k);else this.expanded.delete(k);}};
    }
    const correct=$('.correct'),idx=this.i;
    const edited=()=>{
      const changed=edit.text!==source.text||edit.stock!==source.stock||edit.material!=='';
      if(changed)this.edits.set(idx,edit);else this.edits.delete(idx);
      $('#editIssue').textContent=changed?'请先应用修改，再提交这件图纸。':'';
      $('#applyBrief').disabled=edit.text===source.text;
      $('#resetBrief').hidden=!changed;
      this.bar();
    };
    $('#reviseBrief').oninput=ev=>{edit.text=ev.target.value;edited();};
    $('#resetBrief').onclick=()=>{this.edits.delete(idx);this.render();};
    if($('#material'))$('#material').oninput=ev=>{edit.material=ev.target.value;edited();};
    const revise=async ev=>{
      ev.preventDefault();
      if(this.busy)return;
      const patch={index:idx};
      const issue=t=>{$('#editIssue').textContent=t;};
      if(edit.text!==source.text){
        patch.request={type:detectProcess(edit.text,plate?'plate':'turn'),text:edit.text};
        const [error]=parseBrief(patch.request).errors;
        if(error)return issue(error);
      }
      if((patch.request?isPlate(patch.request):plate)&&edit.stock!==source.stock){
        const stock=edit.stock.trim();
        if(!numeric(stock,.01,1000))return issue('请填有效板厚');
        patch.stock=stock;
      }
      if(!s.material&&edit.material.trim()){
        if(!validMaterial(edit.material.trim()))return issue('请填写材料牌号');
        patch.material=edit.material.trim();
      }
      if(Object.keys(patch).length===1)return issue(plate&&!s.stock?'请补充实际可用板厚':!s.material?'请填写材料牌号':'没有需要应用的修改');
      const shell=this.panel;
      try{
        this.busy=true;shell.inert=true;this.bar();
        await this.flush();
        const data=await api(this.base+'/revise',{revision:this.intake.revision,...patch});
        this.intake=data;this.change(data);
        this.plans[idx]=data.parts[idx].invalid?null:unconfirmed(suggest(data.parts[idx]));
        this.checked[idx]=!data.parts[idx].invalid&&(!data.parts[idx].block.length||data.parts.length===1);
        this.edits.delete(idx);this.expanded.clear();
        this.busy=false;
        if(shell===this.panel&&shell.isConnected)this.mount();
        toast(data.parts[idx].block.length?'仍有需处理的项目':'已按修改后的要求重新核对');
      }catch(e){if(shell===this.panel&&shell.isConnected)issue(e.message);}
      finally{
        shell.inert=false;this.busy=false;
        if(shell===this.panel&&shell.isConnected)this.bar();
      }
    };
    $('#editBrief').onsubmit=revise;
    if(correct)correct.onsubmit=revise;
    edited();
    $$('.family').forEach(d=>d.ontoggle=()=>{
      if(!d.isConnected)return;
      const k=d.dataset.family;
      if(d.open){this.expanded.add(k);if(!$('.highlight',d))this.mesh?.focus(member(p.rows,k).map(r=>r.id));}
      else this.expanded.delete(k);
    });
    $$('[data-face]').forEach(b=>b.onclick=()=>this.locate(+b.dataset.face,false));
    $$('[data-option]').forEach(sel=>sel.onchange=()=>{
      const k=sel.dataset.option;o[k]=sel.value;
      if(k==='outline')for(const r of p.rows){
        if(r.kind==='side'||r.kind==='outer'&&r.partial&&r.diameter===p.maxDia){
          const mode=sel.value==='original'?'cast':r.kind==='outer'?'rough':sel.value==='round'?'later':'mill';
          o.picks[r.id]={mode,allow:usesStock(mode)?s.outer:''};
        }
      }
      this.dirty();this.render();
      if(k==='datum')this.mesh?.focus([+sel.value]);
    });
    const rows=k=>p.rows.filter(r=>String(r.id)===k||r.kind===k);
    $$('[data-mode]').forEach(sel=>sel.onchange=()=>{
      if(!sel.value)return;
      const k=sel.dataset.mode;
      for(const r of rows(k)){
        const q=o.picks[r.id];q.mode=sel.value;q.allow=usesStock(q.mode)?q.allow||String(amount(r,s)):'';
      }
      applySteps(p,o);this.dirty();this.render();this.mesh?.focus(rows(k).map(r=>r.id));
    });
    $$('[data-amount]').forEach(a=>{
      const k=a.dataset.amount;
      if(k==='stock'){a.oninput=()=>{edit.stock=a.value;edited();};return;}
      a.oninput=()=>{
        for(const r of rows(k)){
          if(!usesStock(o.picks[r.id].mode))continue;
          o.picks[r.id].allow=a.value;
          $('[data-value="'+r.id+'"]').textContent=point(p,r,o);
          const field=$('[data-amount="'+r.id+'"]');if(field&&field!==a)field.value=a.value;
        }
        this.dirty();
      };
      a.onchange=()=>{this.render();};
    });
  }
  dirty(){
    this.show=false;this.remember(350);
    this.mesh?.paint();
    $('#outline').textContent=outlineSize(this.part,this.spec,this.plan);
    this.bar();
  }
  bar(){
    if(!this.panel?.isConnected||!$('#submitbar'))return;
    const d=this.intake,q=this.quota(),count=this.checked.filter(Boolean).length;
    const problems=d.parts.map((p,i)=>this.edits.has(i)?'有修改待应用':p.invalid?'原件未通过预检':Object.values(pendingErrors(this.plans[i],p))[0]);
    const bad=this.checked.findIndex((yes,i)=>yes&&problems[i]);
    const msg=!count?'请至少选择一件':bad!==-1?'第 '+(bad+1)+' 件 · '+problems[bad]:!q.open?'当前不在提交时段':q.left<count?'本时段额度不足':q.free<count?'繁忙中，暂时没有足够空位':q.prepareOnly?'本机预检，确认后下载工单':'本时段还可交 '+q.left+' 张';
    const include=d.parts.length>1&&!this.part.invalid?'<button id="include" aria-pressed="'+this.checked[this.i]+'">'+(this.checked[this.i]?'本件暂不提交':'纳入本次提交')+'</button>':'';
    const bar=$('#submitbar'),html='<div>'+include+'<span class="'+(bad>=0?'hasissue':'')+'">'+esc(msg)+'</span></div><div class="rowline">'+
      (this.i+1<d.parts.length?'<button id="next">下一件 '+icon('right',15)+'</button>':'')+
      '<button class="primary" id="place" '+(!q.open||q.left<count||q.free<count||!count||bad!==-1||this.busy?'disabled':'')+'>'+(this.busy?'正在核对…':q.prepareOnly?'确认工单 · '+count+' 件':'提交出图 · '+count+' 张')+'</button></div>';
    // Keep focus and an in-flight click when a field blurs or the quota refreshes.
    if(this.lastBar!==html||!$('#place',bar)){bar.innerHTML=html;this.lastBar=html;}
    if($('#include'))$('#include').onclick=()=>{this.checked[this.i]=!this.checked[this.i];this.remember(0);this.bar();};
    if($('#next'))$('#next').onclick=()=>{this.i++;this.expanded.clear();this.show=false;this.mount();};
    $$('[data-item]').forEach(b=>{
      const i=+b.dataset.item;
      $('i',b).className=problems[i]?'alert':this.checked[i]?'ok':'';
      b.title=problems[i]||(!this.checked[i]?'本件暂不提交':'本次提交');
    });
    $('#place').onclick=async()=>{
      if(this.busy||bad!==-1||!count)return;
      const shell=this.panel;
      this.busy=true;shell.inert=true;this.bar();
      try{
        this.unsaved=true;
        await this.flush();
        if(shell!==this.panel||!shell.isConnected)return;
        const proof=await api(this.base+'/confirm',{revision:d.revision});
        if(shell!==this.panel||!shell.isConnected)return;
        if(proof.revision!==d.revision||proof.items.length!==count||
           new Set(proof.items.map(({index})=>index)).size!==count||
           proof.items.some(({index})=>!this.checked[index]))throw Error('本批资料已变化，请重新核对');
        this.finalCheck(proof);
      }catch(e){toast(e.message);}
      finally{shell.inert=false;this.busy=false;if(shell===this.panel)this.bar();}
    };
  }
  finalCheck(proof){
    const dialog=document.createElement('dialog'),n=proof.items.length;
    dialog.id='finalCheck';dialog.setAttribute('aria-labelledby','finalTitle');
    dialog.innerHTML='<div class="dialogtop"><h3 id="finalTitle">提交前确认 · '+n+' 件</h3><button class="flat" id="exitCheck" aria-label="关闭">'+icon('x')+'</button></div>'+
      '<div class="finalbody">'+proof.items.map((item,i)=>reviewItem(this.intake.parts[item.index],this.plans[item.index],item,i)).join('')+'</div>'+
      '<div class="finalbottom"><div id="finalError" class="error" role="alert"></div><div class="rowhead"><span id="tally" aria-live="polite"></span>'+
      '<div class="rowline"><button id="returnEdit" autofocus>返回修改</button><button id="finalPlace" class="primary" disabled>确认提交 · '+n+' 张</button></div></div></div>';
    const boxes=$$('input.ack',dialog),submit=$('#finalPlace',dialog);
    const action=proof.prepareOnly?'下载确认工单 · '+n+' 件':submit.textContent;
    submit.textContent=action;
    if(proof.prepareOnly)$('#finalTitle',dialog).textContent='本机预检 · 下载工单，不派单';
    let posting=false,returnTo=null;
    const check=()=>{
      const done=boxes.filter(b=>b.checked).length;
      $('#tally',dialog).textContent='已确认 '+done+' / '+n+' 件';
      submit.disabled=posting||done!==n;
    };
    for(const box of boxes){box.checked=false;box.onchange=check;}
    check();
    $('#returnEdit',dialog).onclick=$('#exitCheck',dialog).onclick=()=>{if(!posting)dialog.close();};
    $$('[data-return]',dialog).forEach(b=>b.onclick=()=>{
      if(posting)return;
      returnTo=Number(b.dataset.return);dialog.close();
    });
    dialog.oncancel=ev=>{if(posting)ev.preventDefault();};
    dialog.onclose=()=>{
      dialog.remove();
      if(returnTo!=null&&this.panel?.isConnected){
        this.i=returnTo;this.expanded.clear();this.mount();this.panel.scrollIntoView({block:'start'});
      }
    };
    submit.onclick=async()=>{
      if(posting||boxes.length!==n||!boxes.every(b=>b.checked))return;
      posting=true;
      $$('button,input',dialog).forEach(el=>el.disabled=true);
      submit.textContent='正在提交…';
      $('#finalError',dialog).textContent='';
      let res;
      try{
        res=await api(this.base+'/submit',{revision:proof.revision,ticket:proof.ticket,complete:true,acknowledged:proof.items.map(item=>item.code)});
      }catch(e){
        if(e.status===401){dialog.close();return;}
        posting=false;
        $$('button,input',dialog).forEach(el=>el.disabled=false);
        $('#finalError',dialog).textContent=e.message;
        submit.textContent=action;
        boxes.forEach(b=>b.checked=false);
        check();return;
      }
      if(res.orders){
        const file=new Blob([JSON.stringify(res.orders,null,2)],{type:'application/json'});
        const a=document.createElement('a');a.href=URL.createObjectURL(file);
        a.download='工艺确认单.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),60000);
        dialog.close();toast('已导出本机工单，尚未派单出图');return;
      }
      dialog.close();this.unsaved=false;this.close();
      try{await this.done(res);}catch{toast('已提交，请刷新任务管理查看进度');}
    };
    document.body.append(dialog);dialog.showModal();
  }
}
