import {technicalItems} from '../public/fixture-technical.mjs';
import {fixtureScope} from './fixture-scope.mjs';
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
// A side label may precede the quantity, follow it, or qualify the spotface.
// It is part of the native dimension. Keep the separate hole-table syntax intact.
const rearWord=/反面|背面/;
const detailBody=s=>s.replace(rearWord,'');
const countOf=s=>+(detailBody(s).match(/^(\d+)[×X-]/)?.[1]||1);
const isThread=s=>/^M\d/.test(callout(detailBody(s)));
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
  }else{
    s=callout(detailBody(s));
    if(rearWord.test(s))return false;
  }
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
      const txt=(d.display||[]).join(''),limit=countOf(sizeBody(txt));
      const count=used.get(d)||0;
      if(count>=limit||!sameSpec(txt,h,false))return false;
      used.set(d,count+1);return true;
    });
    check(found,label+' '+h.thread+' 螺纹孔须按实际数量、牙深与底孔在对应视图原生标注'+
      (Number.isInteger(h.entry)?'（入口面 '+(h.entry+1)+'）':''));
  }
  for(const [d,count] of used){
    const permitted=countOf(sizeBody(d.display.join('')));
    check(count===permitted,label+'螺纹孔合标数量超过本序实际孔数，请核对入口和加工范围');
  }
}
// Match the entire visible fit, including the signs. SOLIDWORKS may print
// the stacked limits inside the hole callout while dimension tolerance is 0.
const signed=value=>value===0?'0':(value>0?'+':'')+String(value);
function correctFit(text,fit){
  if(!fit)return true;
  const raw=text.normalize('NFKC').replace(/\s|<FONT\b[^>]*>/gi,'').replace(/−/g,'-');
  const bore=raw.split(/<MOD-DIAM>|[ΦφØ⌀]/i)[1]?.split(depth)[0];
  if(!bore)return false;
  const tail=bore.replace(/^\d+(?:\.\d+)?/,'');
  const expected=fit.code+signed(fit.high)+signed(fit.low);
  if(!tail.startsWith('<STACK'))return tail===expected;
  const rows=['',''];
  const rest=tail.replace(/<STACK[^>]*>([^<]*)<OVER>([^<]*)<\/STACK>/gi,(_,top,bottom)=>{
    rows[0]+=top;rows[1]+=bottom;return '';
  });
  return !rest&&rows[0]===fit.code+signed(fit.high)&&rows[1]===signed(fit.low);
}
const point=p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite);
const samePoint=(a,b)=>point(a)&&point(b)&&a.every((v,k)=>close(v,b[k]));
const parallel=(a,b)=>point(a)&&point(b)&&Math.abs(dot(a,b))>.99999;
const facing=(a,b)=>parallel(a,b)&&dot(a,b)>0;
const reverse=v=>v.map(x=>-x);
const reference=(d,body)=>d.parenthesized||/^(?:\([^()]+\))+$/.test(body);
function attached(dim,h,part,rear){
  if(!point(h.depth_axis)||!point(h.xyz)||!Array.isArray(dim.circles))return false;
  const axis=h.depth_axis;
  const back=facing(dim.viewNormal,axis);
  if(back){
    if(!rear&&(!h.through||h.cb))return false;
  }else if(rear||!facing(dim.viewNormal,reverse(axis)))return false;
  const exit=back&&h.through;
  const normal=exit?axis:reverse(axis);
  const entry=part.rows[exit?h.exit:h.entry];
  if(entry?.normal&&!facing(normal,entry.normal))return false;
  const center=h.xyz.slice();
  if(exit){
    const i=axis.findIndex(x=>Math.abs(x)>.99999);
    if(i<0||!entry?.box||!close(entry.box[i],entry.box[i+3]))return false;
    center[i]=entry.box[i];
  }else if(back){
    // A hidden-line callout from the opposite view can attach to the circle
    // where the pilot meets the drill point. Its depth is not the thread depth.
    if(!Number.isFinite(h.pilot)||h.pilot<=0)return false;
    for(let i=0;i<3;i++)center[i]+=axis[i]*h.pilot;
  }
  const mouth=back?h.d:h.cb||h.d;
  return dim.circles.some(c=>samePoint(c.center,center)&&parallel(axis,c.axis)&&close(c.radius*2,mouth)&&
    (c.normal==null||facing(c.normal,normal))&&c.sweep>0&&c.sweep<=2*Math.PI+.002);
}
const plainThrough=(h,fit)=>h.through&&!h.thread&&!h.cb&&!fit;

// A slot can split a common drilling plane into several CAD faces. A single
// ordinary through-diameter dimension may cover the holes on all those pads.
function planeKey(h,planes){
  if(!point(h.depth_axis)||!point(h.xyz))return h.entry;
  const index=planes.findIndex(k=>facing(h.depth_axis,k.depth_axis)&&
    close(dot(h.xyz,h.depth_axis),dot(k.xyz,h.depth_axis)));
  return ['plane',index<0?planes.push(h)-1:index];
}

// Independent native readbacks have the view direction and the actual edge.
// Historical captures can still prove the text, value, type and sheet, but
// never infer a new target from a view number or a worker-authored report.
function verifyPorts(p,scope,scan,dims){
  const native=scan.fixtureHoleEvidence===1;
  const views=scan.finished.views||[];
  const groups=new Map(),fits=p.holeSides?.fits||{},planes=[];
  for(const h of scope.operations){
    const fit=fits[h.id],entry=plainThrough(h,fit)?planeKey(h,planes):h.entry;
    const key=JSON.stringify([entry,h.kind,h.thread,h.thread_depth,h.d,h.pilot,h.cb,h.cb_depth,h.through,fit]);
    if(!groups.has(key))groups.set(key,{holes:[],used:0,anchors:new Set(),fit});
    groups.get(key).holes.push(h);
  }
  const messages=g=>{
    const h=g.holes[0];
    return (h.thread?'螺纹孔 '+h.thread:'孔 Φ'+h.d+(g.fit?.code||''))+'（入口面 '+(h.entry+1)+'）';
  };
  const marked=new Set(),excludedViews=new Set((scan.finished.marks||[]).filter(m=>
    m.kind===6&&m.view&&/^\(?[一二三四五六七八九十两\d]+(?:个|处)?孔本序不加工\)?$/.test(flat(m.note))).map(m=>m.sheet+'\0'+m.view));
  for(const dim of dims){
    const text=(dim.display||[]).join(''),body=sizeBody(text);
    if(reference(dim,body))continue;
    const threaded=isThread(body);
    const smart=dim.hole_callout===false&&diameter.test(body)&&thru.test(body)&&
      !threaded&&!rearWord.test(body)&&!depth.test(body)&&!spot.test(body);
    if(!dim.hole_callout&&!smart){
      check(!threaded&&!(diameter.test(body)&&(depth.test(body)||thru.test(body))),
        '螺纹孔或孔深须用关联孔口的原生孔标注');
      continue;
    }
    const label=threaded?'螺纹孔':'孔';
    check((dim.hole_callout===true||smart)&&!dim.dangling&&!dim.override&&!dim.unmeasured&&dim.dim_type===6,
      label+'标注必须是原生关联直径，不能悬空或覆盖');
    const view=views.find(v=>v.sheet===dim.sheet&&v.name===dim.view);
    const field=dim.sheet+'\0'+dim.view;
    check(view&&dim.name&&!marked.has(field+'\0'+dim.name)&&!excludedViews.has(field),
      label+'标注视图不明、重复或属于不加工面');
    marked.add(field+'\0'+dim.name);
    if(native&&view.viewNormal&&!smart)check(facing(dim.viewNormal,view.viewNormal),label+'标注视向与视图不一致');
    const n=countOf(body),rear=rearWord.test(body);
    let group,anchor,duplicate=false;
    for(const g of groups.values()){
      const h=g.holes[0];
      if(!sameSpec(text,h,false)||!correctFit(text,g.fit))continue;
      if(!close(dim.primary_si*1000,h.d)&&!(h.cb&&close(dim.primary_si*1000,h.cb)))continue;
      if(n<1||g.used+n>g.holes.length){duplicate=true;continue;}
      if(smart){
        // Ordinary native diameter dimensions expose the measured model value
        // and owning view, not the Hole Wizard callout's edge collection.
        if(!plainThrough(h,g.fit)||!close(dim.model_mm,h.d)||native&&!parallel(view.viewNormal,h.depth_axis))continue;
      }else if(native){
        anchor=g.holes.find(k=>!g.anchors.has(k.id)&&attached(dim,k,p,rear));
        if(!anchor)continue;
      }
      group=g;break;
    }
    check(group,duplicate?'多余的'+label+'标注或数量超过本序实际孔数':
      label+'标注 '+dim.name+' 与本序孔口、方向、规格、深度或配合不符，请核对 '+dim.view);
    group.used+=n;
    if(anchor)group.anchors.add(anchor.id);
  }
  for(const g of groups.values()){
    const h=g.holes[0];
    // Ordinary full through diameters may already be controlled by an
    // intelligent diameter dimension. They are not mandatory pilot callouts.
    if(!g.used&&plainThrough(h,g.fit))continue;
    check(g.used===g.holes.length,messages(g)+' 应标 '+g.holes.length+' 个，实际标 '+g.used+' 个，请核对本序孔标注');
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
      // A title cell must show the resolved material, not its raw library ID.
      check(values.length===1&&values[0]&&(key==='材质'?!values[0].includes('|')&&grade(values[0])===grade(want):values[0]===want),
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
    const scope=fixtureScope(p,job.plan);
    check(!scope.error,scope.error);
    if(scope.omitted.length||scan.fixtureHoleEvidence===1&&p.holeSides?.complete&&!p.nativeReview)
      verifyPorts(p,scope,scan,dims);
    else{
      // An interrupted cylinder elsewhere in the part can make the full port
      // inventory incomplete without obscuring any known threaded features.
      const threads=scope.operations.filter(h=>h.thread);
      if(scan.fixtureHoleEvidence===1&&!p.nativeReview&&threads.length&&
          threads.every(h=>point(h.depth_axis)&&point(h.xyz)&&p.rows?.[h.entry]))
        verifyPorts(p,{operations:threads},scan,dims.filter(d=>isThread(sizeBody((d.display||[]).join('')))));
      else verifyThreaded(scope.operations,dims,'夹具');
    }
  }
  return true;
}
