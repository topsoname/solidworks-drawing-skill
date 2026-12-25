import {technicalItems} from '../public/fixture-technical.mjs';
import {check} from './access.mjs';
import {grade,stem} from '../public/spec.mjs';
const close=(x,y)=>Number.isFinite(x)&&Number.isFinite(y)&&Math.abs(x-y)<.002;
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const flat=s=>String(s??'').normalize('NFKC').replace(/\s/g,'').toUpperCase();
const sameName=(a,b)=>String(a).toUpperCase()===String(b).toUpperCase();
const thru=/完全贯穿|贯穿|通孔|THRU|贯通/;
const depth=/<HOLE-DEPTH>|↧|深/;
const spot=/<HOLE-SPOT>|⌴/;
const diameter=/<MOD-DIAM>|[ΦØ⌀]/;
const sizeBody=s=>flat(String(s).replace(/<STACK\b[^>]*>[\s\S]*?<\/STACK>|<FONT\b[^>]*>/gi,''));
const tokens=s=>s.split(depth);
const scalar=(s,n)=>close(+(s?.match(/^\d+(?:\.\d+)?/)?.[0]??NaN),n);
const callout=s=>s.replace(/^(\d+)[×X-]/,'');
function layer(s,value){
  const parts=tokens(s);
  return value>0?parts.length===2&&scalar(parts[1],value)&&!thru.test(s):parts.length===1;
}
// Read the thread, drill and counterbore as independent operations. Dimensions with
// the right numbers in the wrong layers must fail, even when e.g. d and cb_depth coincide.
function sameSpec(text,h,back,{table=false,hidden=false}={}){
  let s=sizeBody(text);
  const rear=(s.match(/背面/g)||[]).length;
  if(table){
    if(s.includes('反面')||rear>1||rear&&!/背面(?:<HOLE-SPOT>|⌴)(?:<MOD-DIAM>|[ΦØ⌀])/.test(s))return false;
    if(rear&&!back||back&&!rear&&!hidden)return false;
    s=s.replace('背面','');
  }else s=callout(s.replace('反面',''));
  const [body,cb,...other]=s.split(spot);
  if(other.length||!!h.cb!==(cb!==undefined))return false;
  if(h.cb){
    const [lead,d,...more]=cb.split(diameter);
    if(lead||more.length||!scalar(d,h.cb)||!layer(d,h.cb_depth)||thru.test(d))return false;
  }
  const [thread,drill,...extra]=body.split(diameter);
  if(extra.length)return false;
  if(h.thread){
    const target=flat(h.thread);
    if(!thread.startsWith(target)||/^[\d.×X]/.test(thread.slice(target.length))||!layer(thread,h.thread_depth))return false;
    // A fully tapped through hole may have no separate pilot line.
    if(h.kind==='mt'&&drill===undefined)return thru.test(thread);
  }else if(thread)return false;
  return scalar(drill,h.d)&&layer(drill,h.pilot)&&thru.test(drill)===!!h.through;
}
function sizeCells(table){
  const rows=table.content.slice(1),labels=new Set(),masters=[];
  let prior='';
  for(const [i,[tag,x,y,size]] of rows.entries()){
    check(flat(tag)&&!labels.has(flat(tag))&&[x,y].every(v=>/^[+-]?\d+(?:\.\d+)?$/.test(String(v).trim()))&&flat(size),
      '原生孔表含重复孔号、空白规格或无效坐标');
    labels.add(flat(tag));
    // New reports read the actual native merge anchor (header row = 0). Earlier
    // snapshots expose only the contiguous letter group and the hidden row text.
    const prefix=flat(tag).replace(/\d+$/,'');
    const master=table.anchors!=null?table.anchors[i+1]-1:prefix&&prefix===prior?masters[i-1]:i;
    check(Number.isInteger(master)&&master>=0&&(master===i||master===masters[i-1]),'原生孔表大小合并范围有误');
    masters.push(master);prior=prefix;
  }
  return rows.map(([,x,y,size],i)=>({x:Number(x),y:Number(y),size,header:rows[masters[i]][3],hidden:i!==masters[i]}));
}
function visibleCell(item,h,normal){
  const back=!!h.cb&&dot(h.depth_axis,normal)<0;
  return sameSpec(item.header,h,back,{table:true})&&
    (!item.hidden||sameSpec(item.size,h,back,{table:true,hidden:true}));
}
function covers(items,ops,normal,position){
  const taken=new Set();
  for(const h of ops){
    const k=items.findIndex((row,n)=>!taken.has(n)&&position(row,h)&&visibleCell(row,h,normal));
    if(k<0)return false;
    taken.add(k);
  }
  return true;
}
function nativeTable(job,scan,dims,included){
  const p=job.part,ops=p.operations;
  const normal=p.rows[job.plan.mount]?.normal;
  check(normal,'底板需使用实际安装平面核对孔表');
  const center=job.plan.tableOrigin==='center'?p.centerHole:null;
  if(job.plan.tableOrigin==='center'){
    check(p.roundBase&&center&&ops.some(h=>h.id===center.id&&Math.abs(dot(h.depth_axis,normal))>.99999),
      '中心起算需有本件已核实的同轴定心孔');
    check(included(center.d,true),'请单独标注中心孔的原生直径');
  }
  const main=ops.filter(h=>h.id!==center?.id&&Math.abs(dot(h.depth_axis,normal))>.99999);
  const side=ops.filter(h=>Math.abs(dot(h.depth_axis,normal))<=.99999);
  if(main.length||scan.tables?.length){
    const [table]=scan.tables||[];
    check(scan.tables?.length===1&&table?.columns===4&&table.combined===true&&table.rows===table.content?.length&&
      table.content[0]?.map(flat).join('|')==='标签|X位置|Y位置|大小'&&
      (!table.types||table.types.join(',')==='103,101,102,105'),'底板请用一张同规格合并的原生四列孔表');
    const items=sizeCells(table);
    check(items.length>=main.length&&(p.nativeReview||items.length===main.length),'孔表行数与主工作面孔位不符，侧孔和定心基准孔应单独标注');
    if(center)check(!items.some(r=>close(r.x,0)&&close(r.y,0)),'定心基准孔应单独标直径，不能重复列入孔表');
    const axis=normal.findIndex(x=>Math.abs(x)>.99999);
    const [a,b]=[0,1,2].filter(i=>i!==axis);
    const position=(h,i,flip)=>center?(flip?-1:1)*(h.xyz[i]-center.xyz[i]):
      flip?p.bounds[i+3]-h.xyz[i]:h.xyz[i]-p.bounds[i];
    // One common orientation for the entire hole table. Use signed coordinates
    // for a verified centering bore. Never infer new origins for individual rows.
    const feasible=axis<0?covers(items,main,normal,()=>true):
      [[a,b],[b,a]].some(([i,j])=>[false,true].some(u=>[false,true].some(v=>
        covers(items,main,normal,(r,h)=>close(position(h,i,u),r.x)&&close(position(h,j,v),r.y)))));
    check(feasible,'请按同一'+(center?'中心孔':'左下')+'原点核对孔表坐标、孔径、螺纹、孔深和背面沉孔方向');
  }
  verifyThreaded(side,dims,'侧面');
}
function verifyThreaded(ops,dims,label){
  const used=new Map();
  for(const h of ops.filter(h=>h.thread)){
    const found=dims.some(d=>{
      if(d.hole_callout===false||d.dangling||d.override||d.parenthesized)return false;
      const txt=(d.display||[]).join(''),limit=+(sizeBody(txt).match(/^(\d+)[×X-]/)?.[1]||1);
      const count=used.get(d)||0;
      if(count>=limit||!sameSpec(txt,h,false))return false;
      used.set(d,count+1);return true;
    });
    check(found,label+' '+h.thread+' 螺纹孔须按实际数量、牙深与底孔在对应视图原生标注');
  }
}
// The normal native re-open already captured sheet notes. Compare the
// effective body here without another CAD session or a second drawing scan.
export function verifyTechnical(request,marks){
  const expected=technicalItems(request?.technical);
  if(!expected.length)return;
  const lines=s=>s.replace(/\r\n?/g,'\n').split('\n').map(l=>l.trim()).filter(Boolean);
  const notes=marks.filter(m=>m.kind===6&&typeof m.note==='string')
    .map(m=>lines(m.note)).filter(items=>/^技\s*术\s*要\s*求/.test(items[0]||''));
  check(notes.length===1&&/^技\s*术\s*要\s*求\s*[:：]?$/.test(notes[0][0]),'请在一个原生注释中只写一次技术要求标题，条目另起一行');
  const actual=notes[0].slice(1);
  check(actual.length===expected.length&&actual.every((s,i)=>s===expected[i]),'技术要求条目、顺序或编号与提交确认不一致，请按原文核对');
}
export function verifyFixture(job,scan,docs,ext,included,dims){
  const p=job.part;
  check(scan.fixture===true&&scan.model.config===p.config&&p.configChosen&&job.plan.configuration===p.configIndex,'工程图视图未采用工单已确认的加工配置');
  check(p.sources.length===1&&p.sources[0].digest===docs[0].digest,'交付夹具模型不是本件原模型副本');
  const original=p.sources[0].name,pair=scan.sourcePair,drw=stem(original)+'.SLDDRW';
  check((!docs[0].name||sameName(docs[0].name,original))&&(!docs[1].name||sameName(docs[1].name,drw))&&
    (!pair||sameName(pair.model,original)&&sameName(pair.savedReference,original)&&sameName(pair.drawing,drw)),
    '夹具须交付原始模型及同名、关联该模型的工程图');
  check(p.id&&p.id===p.outputId&&p.material,'请核对夹具图号与材料');
  for(const s of scan.sheets){
    for(const [key,want] of Object.entries({图号:p.id,名称:p.name,版本:p.rev,图类:'工装图',材质:p.material})){
      const values=(s.links||[]).filter(([k])=>k.includes('"'+key+'"')).map(([,v])=>String(v??'').trim());
      check(values.length===1&&values[0]&&(key==='材质'?grade(values[0])===grade(want):values[0]===want),
        '夹具图签'+key+'与确认的配置或工单不符');
    }
  }
  check(p.extent.every((v,i)=>close(v,ext[i])),'工装图模型最大外形与预检不一致');
  for(const v of new Set(p.extent))
    check(included(v)||p.extent.filter(x=>close(x,v)).length>=2&&included(v,true),'请直接标出最大外形尺寸 '+v);
  verifyTechnical(p.request,scan.finished?.marks||[]);
  if(job.plan.role==='base')nativeTable(job,scan,dims,included);
  else{
    check(!scan.tables?.length,'非底板夹具请使用统一基准的连续尺寸链');
    verifyThreaded(p.operations,dims,'夹具');
  }
  return true;
}
