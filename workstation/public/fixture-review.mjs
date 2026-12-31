import {api,esc,$,$$,toast} from './app.mjs';
import {fixturePlan,fixtureErrors,fixtures,fixtureDecisions,fixtureDatum,requireContact,fixtureSurfaces,suggestFaces,fixtureText,isRecessFloor} from './fixture.mjs';
import {technicalBody,technicalError,maxTechnical} from './fixture-technical.mjs';
import {parseBrief} from './instructions.mjs';
import {fixtureScope} from './fixture-hole-scope.mjs';

const option=(k,label,v,disabled=false)=>'<option value="'+esc(k)+'" '+(String(k)===String(v)?'selected ':'')+(disabled?'disabled':'')+'>'+esc(label)+'</option>';
const field=(name,html)=>'<label class="selector"><span>'+name+'</span>'+html+'</label>';
const faceNames=(p,ids)=>ids.map(i=>p.rows[i].title).join('，');
const dataLine=(label,s)=>'<div><dt>'+label+'</dt><dd>'+esc(s)+'</dd></div>';
const actual=o=>o.mount!=null&&o.mount!=='none'?[o.mount]:[];
const allIds=o=>[...actual(o),...o.contacts,...o.datumFaces];
const unresolved=(p,o)=>fixtureErrors({...o,reviewed:true,confirmed:true},p);
const input=(key,name,value,max)=>'<input id="'+key+'" class="basic" aria-label="'+name+'" placeholder="'+name+'" maxlength="'+max+'" value="'+esc(value)+'">';
export function fixtureSummary(p,o,item,i){
  const v=fixtureDecisions(p,o),tech=technicalBody(p.request.technical);
  return '<article class="finalitem"><div class="rowhead"><h3>'+esc(p.name)+'</h3>'+
    '<button class="flat" data-return="'+item.index+'">修改本件</button></div>'+
    '<div class="checkfiles">'+item.files.map(n=>'<span>'+esc(n)+'</span>').join('')+'</div>'+
    '<div class="checktext"><b>本件工艺要求</b><p>'+esc(fixtureText(p,o.role))+'</p></div>'+
    (tech?'<div class="checktext"><b>技术要求</b><p class="fxtechbody">'+esc(tech)+'</p></div>':'')+
    '<h4>实际提交内容</h4><dl class="checklist">'+
    dataLine('图号与版本',p.id+' · '+p.rev)+dataLine('加工配置',p.config+' · '+v.category)+
    dataLine('材料与外形',p.material+' · '+p.extent.join(' × ')+' mm')+dataLine('安装面',v.mount?.title||'无')+
    (o.contacts.length||o.noContact?dataLine('主要接触面',faceNames(p,o.contacts)||'无'):'')+
    dataLine('定位基准',o.datumFaces.length?faceNames(p,o.datumFaces):v.datum)+dataLine('孔标注',v.holes)+
    (item.holeScope?dataLine('本序孔范围',item.holeScope):'')+'</dl>'+
    '<label class="ackline"><input type="checkbox" class="ack" data-pos="'+i+'" autocomplete="off">我已核对本件模型，确认加工配置、定位基准、加工面和特殊要求完整无误。</label></article>';
}
export function fixtureFocus(view){
  const o=view.plan;
  const roles=new Map([...o.datumFaces.map(i=>[i,'datum']),...o.contacts.map(i=>[i,'contact']),...actual(o).map(i=>[i,'picked'])]);
  view.mesh?.focus(allIds(o),roles);
  const target=$('#selectedFace');
  const legend=$('.modelbottom>div');
  if(legend)legend.innerHTML=(actual(o).length?'<span class="swatch picked"></span>安装面':'')+
    (o.contacts.length?'<span class="swatch contact"></span>主要接触面':'')+
    (o.datumFaces.length?'<span class="swatch datum"></span>自定基准':'');
  if(target)target.classList.add('fxselected');
  if(target)target.textContent=!view.part.configChosen?'':view.picking==='preview'?
    '':({mount:'点选安装面',contact:'点选主要接触面，可多选',datum:'点选两个互相垂直的起算面'})[view.picking]||'';
}
export function chooseFixture(view,id,kind=view.picking||'mount'){
  const p=view.part,o=view.plan,r=p.rows[id];
  if(!r||view.busy)return;
  if(!p.configChosen){toast('请先选定本件加工配置');$('#fxConfig')?.focus();return;}
  if(kind==='preview'){view.mesh?.faceView(r.normal);return;}
  if(kind==='mount'){
    if(!r.mountable||o.role==='base'&&!r.normal){toast('请点选实际安装面');return;}
    if(o.role==='base'&&isRecessFloor(p,id)){
      toast('这是沉孔底面，请选整板安装面');renderFixture(view);return;
    }
    o.mount=id;
    o.contacts=o.contacts.filter(x=>x!==id);
    if(requireContact(o.role)&&!o.contacts.length&&!o.noContact)view.picking='contact';
  }else if(kind==='contact'){
    if(id===o.mount){toast('安装面已选，请点主要接触面');return;}
    o.noContact=false;
    o.contacts=o.contacts.includes(id)?o.contacts.filter(n=>n!==id):[...o.contacts,id];
  }else if(kind==='datum'){
    if(!r.normal){toast('请点选基准平面');return;}
    if(o.datumFaces.includes(id))o.datumFaces=o.datumFaces.filter(n=>n!==id);
    else o.datumFaces=o.datumFaces.length===2?[id]:[...o.datumFaces,id];
  }
  update(view);
}
function update(view){
  view.remember(180);renderFixture(view);view.bar();fixtureFocus(view);
}
function surfacePanel(p,o,editing){
  const ra=fixtureSurfaces(p,o),auto=suggestFaces(p,o.role);
  const line=(kind,title,ids,value,reason,empty)=>{
    const faces=ids.map(i=>{
      const r=p.rows[i];
      return r.normal?'<button class="fxlook" aria-label="查看'+esc(r.title)+'" data-look="'+i+'" type="button" title="转到此面">'+esc(r.title)+'</button>':esc(r.title);
    }).join('，');
    return '<div class="fxsurface"><div><span class="swatch '+kind+'"></span>'+title+'</div>'+
      '<div>'+(faces||empty)+(reason?'<small>'+esc(reason)+'</small>':'')+'</div>'+
      '<b>'+(faces&&value!=null?'Ra '+esc(value):'')+'</b></div>';
  };
  const sameContacts=o.contacts.length===auto.contacts.length&&o.contacts.every(id=>auto.contacts.includes(id));
  return '<section class="fxproposal"><div class="rowhead"><h4>加工面与粗糙度</h4>'+
    (editing?'':'<button type="button" class="flat" id="fxEdit">修改选面</button>')+'</div>'+
    line('picked','安装面',actual(o),ra.mount,o.mount===auto.mount&&auto.mountReason,o.mount==='none'?'无':'待选')+
    (requireContact(o.role)||o.contacts.length||o.noContact?
      line('contact','主要接触面',o.contacts,ra.contact,sameContacts&&auto.contactReason,o.noContact?'无':'待选'):'')+
    '<div class="fxsurface fxrest"><div>其余加工面</div><div></div><b>Ra '+esc(ra.rest)+'</b></div>'+
    (o.role==='base'||o.datumFaces.length?'<p class="fxdatum">'+esc(o.datumFaces.length?faceNames(p,o.datumFaces):fixtureDatum(o.role,o.tableOrigin))+'</p>':'')+
    '</section>';
}
export function renderFixture(view){
  const p=view.part,o=view.plan,index=view.i;
  const original={text:fixtureText(p,o.role),technical:technicalBody(p.request.technical),number:p.id||'',material:p.material||''};
  const edit=view.edits.get(index)||{...original};
  const errors=unresolved(p,o),faces=p.rows.filter(r=>r.mountable&&(!(o.role==='base')||r.normal)).sort((a,b)=>b.area-a.area);
  const role=o.role,contactNeeded=requireContact(role);
  const previous=view.intake.saved?.[index];
  const hints=[...p.hints];
  const scope=fixtureScope(p,o);
  if(scope.summary&&!view.edits.has(index))hints.push(scope.summary);
  if(role==='base'&&p.autoMount==null&&previous&&previous.mount!==o.mount&&isRecessFloor(p,previous.mount))
    hints.push('上次选中的面 '+(previous.mount+1)+' 是沉孔底面，请核对整板安装面。');
  const roundOrigin=role==='base'&&p.roundBase&&p.centerHole&&!p.tableOrigin;
  const incomplete=errors.mount||errors.contacts||errors.datum||errors.tableOrigin;
  if(p.configChosen&&incomplete&&view.picking==='preview')view.picking=errors.mount?'mount':errors.contacts?'contact':'datum';
  const picking=view.picking,editing=picking!=='preview';
  const config=p.configOptions.length===1?'<b class="fxvalue">'+esc(p.config)+'</b>':
    '<select id="fxConfig" aria-label="加工配置" class="basic">'+(!p.configChosen?option('','请选择加工配置',''):'')+
    p.configOptions.map(c=>option(c.index,c.name+(c.error?' · 不可用':
      c.index===p.configIndex&&p.holeSides?.complete?' · '+p.holeSides.holes.length+' 个孔口':
      Number.isInteger(c.holes)?' · 已识别 '+c.holes+' 个孔':' · '+c.extent.join(' × ')),p.configChosen?p.configIndex:'',!!c.error)).join('')+'</select>';
  const nameChoice=p.numberOptions.length>1?'<select id="fxNumber" class="basic" aria-label="正式图号">'+option('','请选择图号',edit.number)+p.numberOptions.map(s=>option(s,s,edit.number)).join('')+'</select>':
    input('fxNumber','正式图号',edit.number,32);
  const info=!p.knownNumber||!p.knownMaterial;
  const textOpen=edit.text!==original.text||edit.technical!==original.technical||view.expanded.has('requirements')||errors.weld||errors.text;
  const which=(key,label)=>'<button type="button" class="fxmode" data-kind="'+key+'" aria-pressed="'+(key===picking)+'">'+label+'</button>';
  const tags=(ids,kind)=>ids.map(id=>'<button type="button" data-drop="'+kind+'" data-id="'+id+'" class="fxtag" title="移除该面">'+esc(p.rows[id].title)+' ×</button>').join('');
  const showDatum=role!=='base'&&(picking==='datum'||o.datumFaces.length);
  const useContact=contactNeeded||o.contacts.length||picking==='contact'||o.noContact;
  const selectFace='<select id="fxMount" class="basic" aria-label="实际安装面">'+option('','点选模型或从列表选择',o.mount??'')+
    (p.noMountAllowed&&role==='other'?option('none','无安装面',o.mount):'')+
    faces.map(r=>option(r.id,r.title+' · '+Math.round(r.area)+' mm²',o.mount)).join('')+'</select>';
  $('#facepanel').innerHTML='<div class="reviewintro fxreview"><div class="rowhead"><h3>核对加工面</h3><small>'+esc(fixtures[role]||'夹具')+'</small></div>'+
    field('加工配置',config)+(hints.length?'<div class="alerts">'+hints.map(h=>'<div>'+esc(h)+'</div>').join('')+'</div>':'')+
    '<form id="editBrief">'+(info?(!p.knownNumber?field('图号',nameChoice):'')+(!p.knownMaterial?field('材料',input('material','材料牌号',edit.material,26)):''):'')+
    '<details class="requirements" '+(textOpen?'open':'')+'><summary>本件工艺要求 <b>查看或修改</b></summary>'+
    '<textarea id="reviseBrief" aria-label="本件工艺要求" rows="3" maxlength="1200">'+esc(edit.text)+'</textarea>'+
    '<label for="reviseTechnical">技术要求</label><textarea id="reviseTechnical" maxlength="'+maxTechnical+'" rows="3" placeholder="每行一条，无需填写标题">'+esc(edit.technical)+'</textarea></details>'+
    '<div class="revisebar" id="fxApply" '+(view.edits.has(index)?'':'hidden')+'><small>只更新本件</small><button type="button" class="flat" id="resetBrief">撤销修改</button><button type="submit" id="applyBrief">应用要求</button></div></form>'+
    '<div class="error" id="editIssue" role="status"></div></div>'+
    '<fieldset class="fxcontrols" '+(!p.configChosen?'disabled':'')+'>'+
    (!p.role&&editing?field('适用规则','<select class="basic" id="fxRole">'+Object.entries(fixtures).map(([v,t])=>option(v,t,role)).join('')+'</select>'):'')+
    (p.configChosen&&role?surfacePanel(p,o,editing):'')+
    (p.configChosen&&role&&editing?'<div class="fxedit"><div class="fxmodes">'+which('mount','安装面')+which('contact','主要接触面')+(role==='base'?'':which('datum','自定基准'))+'</div>'+
    field('实际安装面',selectFace)+
    (roundOrigin?field('孔表原点','<select id="fxOrigin" aria-label="孔表原点" class="basic">'+option('','请选择实际起算基准',o.tableOrigin)+option('center','以 Φ'+p.centerHole.d+' 定心孔孔心起算',o.tableOrigin)+option('corner','以主工作面左下起算',o.tableOrigin)+'</select>'):'')+
    (useContact?'<div class="fxcontacts"><div class="rowhead"><span>主要接触面</span><label><input type="checkbox" id="fxNone" '+(o.noContact?'checked':'')+'> 无</label></div>'+
      (o.contacts.length?tags(o.contacts,'contact'):o.noContact?'':'<small>点上方“主要接触面”，再在模型上点选，可多选。</small>')+
      (picking==='contact'&&!o.noContact?'<select class="basic" id="fxContact" aria-label="选择接触面">'+option('','从列表添加接触面','')+
        p.rows.filter(r=>r.id!==o.mount&&!o.contacts.includes(r.id)).sort((a,b)=>b.area-a.area).map(r=>option(r.id,r.title+' · '+Math.round(r.area)+' mm²','')).join('')+'</select>':'')+'</div>':'')+
    (showDatum?'<div class="fxcontacts"><div class="rowhead"><span>在模型上选择两个垂直的起算面</span><button class="flat" id="fxAuto" type="button">按参考图</button></div>'+tags(o.datumFaces,'datum')+'</div>':'')+
    '<div class="fxeditbar"><button type="button" class="flat" id="fxReset">恢复推荐</button><button type="button" id="fxDone" '+(incomplete?'disabled':'')+'>完成选面</button></div></div>':'')+
    '<div class="error" id="fxErrors" role="status">'+esc(p.configChosen&&role?Object.values(errors)[0]||'':'')+'</div></fieldset>';
  const apply=$('#fxApply');
  const edited=()=>{
    edit.text=$('#reviseBrief').value;
    edit.technical=$('#reviseTechnical').value;
    if($('#fxNumber'))edit.number=$('#fxNumber').value.trim();
    if($('#material'))edit.material=$('#material').value.trim();
    const changed=Object.keys(original).some(k=>edit[k]!==original[k]);
    if(changed)view.edits.set(index,edit);else view.edits.delete(index);
    apply.hidden=!changed;view.bar();
  };
  for(const el of $$('#editBrief input,#editBrief textarea,#editBrief select'))el.oninput=edited;
  $('#reviseTechnical').onchange=e=>{e.target.value=technicalBody(e.target.value);edited();};
  $('#resetBrief').onclick=()=>{view.edits.delete(index);renderFixture(view);view.bar();};
  const details=$('.requirements');
  details.ontoggle=()=>{if(details.isConnected){if(details.open)view.expanded.add('requirements');else view.expanded.delete('requirements');}};
  const revise=async configIndex=>{
    if(view.busy)return;
    const patch={index},shell=view.panel;
    const issue=t=>{$('#editIssue').textContent=t;};
    if(edit.text!==original.text||edit.technical!==original.technical){
      const invalid=technicalError(edit.technical);
      if(invalid)return issue(invalid);
      patch.request={type:'fixture',text:edit.text,technical:technicalBody(edit.technical)};
      const [error]=parseBrief(patch.request).errors;
      if(error)return issue(error);
    }
    if(configIndex!==undefined)patch.configIndex=configIndex;
    if(!p.knownNumber&&edit.number!==original.number)patch.number=edit.number;
    if(!p.knownMaterial&&edit.material!==original.material)patch.material=edit.material;
    try{
      view.busy=true;shell.inert=true;view.bar();await view.flush();
      const next=await api(view.base+'/revise',{revision:view.intake.revision,...patch});
      const now=next.parts[index],changed=now.configIndex!==p.configIndex||!p.configChosen;
      view.intake=next;view.change(next);
      const fresh=fixturePlan(now,now.role||o.role||'other'),parsed=parseBrief(now.request);
      view.plans[index]=changed?fresh:{...o,tableOrigin:now.tableOrigin||o.tableOrigin,
        ...(parsed.mount!==undefined||now.noMountAllowed||p.noMountAllowed?{mount:fresh.mount}:{}),
        ...(parsed.contacts.length||fresh.noContact||p.autoNoContact?{noContact:fresh.noContact,contacts:fresh.contacts}:{}),
        confirmed:false,reviewed:false};
      view.edits.delete(index);view.expanded.clear();view.busy=false;
      if(shell===view.panel&&shell.isConnected){view.mount();view.remember();}
      toast(changed?'已读取所选配置，请核对本件加工面':'已更新本件要求');
    }catch(e){if(shell.isConnected){issue(e.message);if($('#fxConfig'))$('#fxConfig').value=p.configChosen?p.configIndex:'';}}
    finally{shell.inert=false;view.busy=false;if(shell===view.panel)view.bar();}
  };
  if($('#fxConfig'))$('#fxConfig').onchange=e=>{if(e.target.value!=='')revise(+e.target.value);};
  $('#editBrief').onsubmit=e=>{e.preventDefault();revise();};
  if($('#fxOrigin'))$('#fxOrigin').onchange=e=>{o.tableOrigin=e.target.value;update(view);};
  const reset=role=>{Object.assign(o,fixturePlan(p,role));view.picking='preview';update(view);};
  if($('#fxRole'))$('#fxRole').onchange=e=>reset(e.target.value);
  if($('#fxReset'))$('#fxReset').onclick=()=>reset(role);
  if($('#fxEdit'))$('#fxEdit').onclick=()=>{view.picking='mount';renderFixture(view);fixtureFocus(view);};
  if($('#fxDone'))$('#fxDone').onclick=()=>{view.picking='preview';renderFixture(view);fixtureFocus(view);};
  $$('[data-look]',$('#facepanel')).forEach(b=>b.onclick=()=>view.mesh?.faceView(p.rows[Number(b.dataset.look)].normal));
  if($('#fxMount'))$('#fxMount').onchange=e=>{const v=e.target.value;if(v===''||v==='none'){o.mount=v||null;update(view);}else chooseFixture(view,+v,'mount');};
  if($('#fxContact'))$('#fxContact').onchange=e=>{if(e.target.value!=='')chooseFixture(view,+e.target.value,'contact');};
  if($('#fxNone'))$('#fxNone').onchange=e=>{o.noContact=e.target.checked;if(o.noContact)o.contacts=[];update(view);};
  if($('#fxAuto'))$('#fxAuto').onclick=()=>{o.datumFaces=[];view.picking='mount';update(view);};
  $$('[data-kind]',$('#facepanel')).forEach(b=>b.onclick=()=>{view.picking=b.dataset.kind;renderFixture(view);fixtureFocus(view);});
  $$('[data-drop]',$('#facepanel')).forEach(b=>b.onclick=()=>chooseFixture(view,+b.dataset.id,b.dataset.drop));
}
