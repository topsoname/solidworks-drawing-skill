// Both the browser and the HTTP service enforce these choices. Millimetres throughout.
import {technicalError} from './fixture-technical.mjs';
import {parseBrief} from './instructions.mjs';
export const types = { turn:'粗车', disc:'盘类粗车', shaft:'轴类粗车', plate:'板类下料', fixture:'夹具' };
export const heat = { none:'本序无热处理', temper:'调质', anneal:'退火', normalize:'正火', age:'时效', quench:'淬火' };
export const blanks = { casting:'铸件', forging:'锻件', bar:'圆钢', tube:'管料', sheet:'板材', round:'圆料', ring:'环坯', continuous:'连铸料' };
export const work = { outer:'外圆',inner:'内孔',end:'端面' };
export const methods = { rough:'粗车留量', exact:'本序到位', cast:'保留毛坯', later:'留到后序', straight:'直柱留量', laser:'按轮廓切割', stock:'保留板面', radius:'保留圆角', corner:'本序 R3', mill:'侧面留量' };
export const grades = {'45':'45','45#':'45','45钢':'45'};
export const maxFilesize = 128*1024*1024;
export const maxBatch = 5;
export const maxBytes = 512*1024*1024;
export const own = (o,k)=>typeof k==='string'&&Object.hasOwn(o,k);
export const round = n=>Math.round(n*10000)/10000;
export const numeric = (v,lo,hi)=>['string','number'].includes(typeof v)&&/^(0|[1-9]\d{0,4})(\.\d{1,4})?$/.test(String(v))&&+v>=lo&&+v<=hi;
export const validMaterial = s=> typeof s==='string'&&/^(?=.{1,26}$)(?=.*\d)[A-Za-z0-9#\-钢.]+$/.test(s);
// SOLIDWORKS MaterialIdName may append a numeric identifier after the
// material name. A two-field value can itself name a numeric steel grade.
export function materialName(value){
  const fields=String(value??'').split('|').map(s=>s.trim());
  if(fields.length===3&&/^\d+$/.test(fields[2]))return fields[1];
  return fields.at(-1);
}
export const grade = x=>{
  const key=materialName(x).replaceAll(' ','').toUpperCase();
  return own(grades,key) ? grades[key] : key;
};
export const axes = 'XYZ';
export const stem = name=>name.replace(/\.sld(?:prt|drw)$/i,'');
export const drawingId = n=>n.startsWith('0')?'W'+n.slice(1):'';
export const isFixture = spec=>spec?.type==='fixture';
export const isPlate = spec=>spec.type==='plate';
export const defaults = type=>({
  type,material:'',blank:isPlate({type})?'sheet':'',heat:'none',
  ...(type==='plate'?{}:{ra:'6.3'})
});
// Only unambiguous candidates are proposed. Never strip a revision digit.
// The native check validates saved dependencies, loaded document and configuration.
const fileKey=n=>stem(n).normalize('NFKC').trim().toUpperCase();
const numberKey=n=>fileKey(n).match(/^([A-Z]*\d{6,}(?:[-_.]\d+)*)(?!\d)/)?.[1];
const textKey=n=>fileKey(n).replace(/(?:【[^】]+】|\[[^\]]+\]|\((?:成品图|粗加图|下料图|零件图)\))$/,'').trim();
export function fileProblem(f){
  const n=f?.name;
  if(typeof n!=='string'||n.length>125||!/^[\p{L}\p{N}][\p{L}\p{N}\p{M} _().#（）\-【】\[\]·×+、，,～—]*\.(sldprt|slddrw)$/iu.test(n)||
     n.includes('..')||/[. ]$/.test(stem(n))||/^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:[ .]|$)/i.test(n))
    return '仅接收 SOLIDWORKS 零件和工程图原件，请核对文件格式或名称';
  else if(!Number.isSafeInteger(f.size)||f.size<1||f.size>maxFilesize)return '文件为空或大于 128 MB';
  return '';
}
export function matchFiles(files,manual=[],fixture=false) {
  const parts=[],drawings=[],waiting=[],pairs=[],valid=new Set(),used=new Set(),seen=new Map();
  for(const [i,f] of files.entries()){
    const n=f?.name;
    const reason=fileProblem(f);
    if(reason){waiting.push({index:i,reason});continue;}
    const k=n.normalize('NFC').toUpperCase();
    seen.set(k,(seen.get(k)||0)+1);
    valid.add(i);
    (/\.sldprt$/i.test(n)?parts:drawings).push(i);
  }
  const duplicate=i=>seen.get(files[i].name.normalize('NFC').toUpperCase())>1;
  if(fixture){
    for(const i of valid){
      const reason=!parts.includes(i)?'夹具只需 .SLDPRT，请移除工程图':duplicate(i)?'模型重名，请只保留需要的版本':'';
      if(reason)waiting.push({index:i,reason});
      else pairs.push({title:stem(files[i].name),part:i,drawing:null,source:'夹具模型'});
    }
    return {pairs,waiting};
  }
  const pair=(part,drawing,source)=>{
    if(!parts.includes(part)||!drawings.includes(drawing)||used.has(part)||used.has(drawing))return;
    used.add(part);used.add(drawing);
    pairs.push({title:stem(files[part].name),part,drawing,source});
  };
  for(const v of manual)if(v)pair(v.part,v.drawing,'手动配对');
  for(const [key,source]of [[fileKey,'文件名'],[numberKey,'图号'],[textKey,'名称']]){
    const bins=new Map();
    for(const i of valid){
      if(used.has(i))continue;
      const id=key(files[i].name);if(!id)continue;
      if(!bins.has(id))bins.set(id,{p:[],d:[]});
      bins.get(id)[parts.includes(i)?'p':'d'].push(i);
    }
    for(const {p,d}of bins.values())if(p.length===1&&d.length===1&&!duplicate(p[0])&&!duplicate(d[0]))pair(p[0],d[0],source);
  }
  for(const i of valid)if(!used.has(i)){
    const model=parts.includes(i),side=model?drawings:parts;
    const same=side.filter(j=>!used.has(j)&&[fileKey,numberKey,textKey].some(fn=>fn(files[i].name)&&fn(files[i].name)===fn(files[j].name)));
    const candidates=side.filter(j=>!used.has(j)).sort((a,b)=>Number(same.includes(b))-Number(same.includes(a)));
    const reason=duplicate(i)?'文件重名，需指定版本':same.length?'有多份候选，请指定配对':candidates.length?'未能唯一匹配':'缺少'+(model?'成品工程图':'三维模型');
    waiting.push({index:i,reason,model,candidates});
  }
  return {pairs:pairs.sort((a,b)=>a.part-b.part),waiting};
}
export function pairFiles(files,bindings,request) {
  const sets=Array.isArray(bindings)?bindings:[];
  const fixture=sets.some(b=>isFixture(b?.spec))||isFixture(request);
  if(fixture){
    if(!Array.isArray(files)||!files.length)return {pairs:[],errors:['请选择夹具三维模型']};
    if(files.length>3)return {pairs:[],errors:['每批最多 3 件夹具']};
    if(sets.some(b=>!isFixture(b?.spec)||b.drawing!==null))return {pairs:[],errors:['每件夹具只需一个模型，请分开提交粗加和夹具']};
  }
  if(!Array.isArray(files)||!files.length)return {pairs:[],errors:['请选择一份三维模型和对应的成品工程图']};
  if(files.length>maxBatch*2)return {pairs:[],errors:['每批最多 5 套原件']};
  const {pairs,waiting}=matchFiles(files,sets,fixture);
  const errors=waiting.map(w=>String(files[w.index]?.name||'文件')+' · '+w.reason);
  if(files.reduce((s,f)=>s+(Number.isSafeInteger(f?.size)?f.size:0),0)>maxBytes)errors.push('每批文件合计不能超过 512 MB');
  return {pairs,errors};
}
// Only the choices which cannot be obtained from the native pair are asked before upload.
export function requestFor(type='disc'){return {type,allowance:'',surfaces:[],stock:''};}
export function blankStock(r){
  if(r?.type!=='plate'||r.blankMode!=='custom'||typeof r.blankInfo!=='string')return '';
  const value=/^板厚\s*(\d+(?:\.\d+)?)\s*mm$/iu.exec(r.blankInfo.trim())?.[1];
  return numeric(value,.01,1000)?String(+value):'';
}
// Archived scans may predate the choice. Only a fresh, explicit choice can go to a worker.
export function blankInfoError(r,required=false){
  if(isFixture(r))return r.blankMode!==undefined||r.blankInfo!==undefined?'夹具不填写毛坯信息':'';
  const mode=r?.blankMode;
  if((required||mode!==undefined)&&!['default','custom'].includes(mode))return '请选择使用默认毛坯或自行填写毛坯情况';
  if(r?.blankInfo!==undefined&&typeof r.blankInfo!=='string')return '毛坯情况须为单行文字';
  const text=r?.blankInfo?.trim()||'';
  if(text.length>200||/[\u0000-\u001f\u007f-\u009f\u2028\u2029]/u.test(r?.blankInfo||''))
    return '毛坯情况最多 200 字，请用单行文字填写';
  if(mode==='default'&&text)return '使用默认毛坯时请清空自填毛坯情况';
  if(mode==='custom'&&!text)return '请填写毛坯情况，或改选使用默认毛坯';
  if(!text&&mode===undefined)return '';
  if(!['turn','disc','shaft','plate'].includes(r.type))return '请核对毛坯适用工序';
  if(isPlate(r)){
    const stock=blankStock(r);
    if((mode==='custom'||text)&&!stock)return '请填写有效板厚，例如板厚 10 mm';
    const stated=typeof r.text==='string'?parseBrief(r).stock:r.stock;
    if(stated&&stated!=='auto'&&mode==='custom'&&+stated!==+stock)return '自填板厚与工艺要求中的板厚不一致';
  }
  return '';
}
export function requestErrors(r) {
  const e={};
  const blankIssue=blankInfoError(r);
  if(blankIssue)e.blankInfo=blankIssue;
  if(r&&Object.hasOwn(r,'text')){
    const err=parseBrief(r).errors;
    if(err.length)e.text=err[0];
    if(isFixture(r)&&technicalError(r.technical))e.technical=technicalError(r.technical);
    return e;
  }
  if(isFixture(r))return {text:'请填写本件夹具要求'};
  if(!r||!own(types,r.type)||Object.keys(r).some(k=>!['type','allowance','surfaces','stock','bySurface','blankInfo','blankMode'].includes(k)))return {type:'请选择工序'};
  if(!Array.isArray(r.surfaces)||new Set(r.surfaces).size!==r.surfaces.length||r.surfaces.some(k=>!own(work,k)))return {surfaces:'加工面选项无效'};
  if(isPlate(r)){
    if(!numeric(r.stock,.01,1000))e.stock='请指定所用板厚';
    if(r.surfaces.length||r.allowance!==''||r.bySurface!==undefined)e.type='请核对板件工序';
  }else{
    if(r.bySurface!==undefined){
      const by=r.bySurface;
      if(!by||typeof by!=='object'||Array.isArray(by)||r.allowance!==''||
         Object.keys(by).some(k=>!r.surfaces.includes(k)))e.allowance='各面余量与加工范围不符';
      else for(const k of r.surfaces)if(by[k]!=='exact'&&!numeric(by[k],.0001,1000)){
        e.allowance='请填'+work[k]+'单边余量，或选择本序到位';break;
      }
    }else if(r.allowance!=='auto'&&!numeric(r.allowance,.0001,1000))e.allowance='请填单边加工余量或选按说明';
    if(!r.surfaces.length)e.surfaces='至少选择一类本序加工面';
    if(r.stock!=='')e.type='请核对粗车工序';
  }
  return e;
}

export function requestSummary(r){
  if(isFixture(r))return r.text;
  if(isPlate(r))return '下料板厚 '+(r.stock||'—')+' mm';
  if(r.bySurface)return Object.entries(r.bySurface).map(([k,v])=>work[k]+
    (v==='exact'?'到位':v==='skip'?'不加工':v==='cast'?'保留毛坯':v+' mm')).join('、')||'按指定直径加工';
  return [r.surfaces.map(k=>work[k]).join('、'),r.allowance==='auto'?'按说明取单边余量':'单边 '+(r.allowance||'—')+' mm'].filter(Boolean).join(' · ');
}
