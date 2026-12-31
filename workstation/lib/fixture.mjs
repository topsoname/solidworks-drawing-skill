// A fixture order refers to a native model configuration, never a roughing drawing.
import {join} from 'node:path';
import {readFile} from 'node:fs/promises';
import {check} from './access.mjs';
import {grade,round,stem,validMaterial} from '../public/spec.mjs';
import {fixtureRole,briefForPart,fixtureBrief} from '../public/fixture-profile.mjs';
import {technicalBody,technicalError} from '../public/fixture-technical.mjs';
import {parseBrief} from '../public/instructions.mjs';
import {buildHoleSides} from './fixture-scope.mjs';

const compact=s=>String(s).normalize('NFKC').replace(/\s/g,'');
export function fixtureNumber(name){
  const s=compact(name);
  return s.match(/^([0-9]+)(?=[^0-9.]|$)/)?.[1]||
    s.match(/^(?:侧边顶紧块|定位块|压板)(?:[0-9]+\.)?([0-9]{5,})(?:[-－].*)?$/)?.[1]||'';
}
function face(f){
  const [kind,area,box]=f.code,normal=kind===4001&&f.props?.length===3&&f.props.every(Number.isFinite)&&Math.abs(Math.hypot(...f.props)-1)<.001?f.props:null;
  const axis=normal?normal.findIndex(x=>Math.abs(x)>.999999):-1;
  const feature=f.ft||'';
  const plane=axis<0?'斜平面':'XYZ'[axis]+' = '+round((box[axis]+box[axis+3])/2)+' mm';
  const shape=normal?plane:kind===4002?'圆柱面':kind===4003?'圆锥面':'曲面';
  return {id:f.j,kind:'fixture',surface:kind,area,box,normal,feature,mountable:!!normal||kind===4002||kind===4003,
    title:'面 '+(f.j+1)+' · '+shape,label:(feature==='?'?'':feature+' · ')+round(area)+' mm²'};
}
const near=(a,b)=>Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<.002;
function plateOrigin(row,rows,operations,info){
  // Check a full outside cylinder against both end faces and the exact model
  // extrema. Equal side lengths or four corners on a circle are insufficient.
  const b=row.bounds;
  const cylinders=[];
  for(const f of row.faces){
    if(f.code[0]!==4002||f.rev||f.props?.length!==7)continue;
    const q=f.props,dir=q.slice(3,6),n=Math.hypot(...dir);
    const axis=dir.findIndex(x=>Math.abs(x/n)>.999999);
    if(axis<0)continue;
    const transverse=[0,1,2].filter(i=>i!==axis);
    if(!transverse.every(i=>near(b[i],q[i]-q[6])&&near(b[i+3],q[i]+q[6])))continue;
    const box=f.code[2];
    if(!box.every((v,i)=>near(v,b[i]))||!near(f.code[1]/(2*Math.PI*q[6]),b[axis+3]-b[axis]))continue;
    cylinders.push({q,axis,transverse});
  }
  const roundBase=cylinders.length===1;
  if(!roundBase)return {roundBase,centerHole:null,tableOrigin:'corner'};
  const {axis,transverse,q}=cylinders[0];
  const candidates=operations.filter(h=>{
    if(!h.through||!['diameter','sleeve'].includes(h.kind)||h.cb||h.thread||h.entry===h.exit||!h.xyz||!h.depth_axis)return false;
    if(!(h.d>0&&h.d<q[6]*2)||!near(Math.abs(h.depth_axis[axis]),1)||!transverse.every(i=>near(h.xyz[i],q[i])))return false;
    const a=rows[h.entry],z=rows[h.exit];
    if(!a?.normal||!z?.normal||!near(Math.abs(a.normal[axis]),1)||!near(a.normal[axis],-z.normal[axis]))return false;
    return [a,z].every(f=>transverse.every(i=>near(f.box[i],b[i])&&near(f.box[i+3],b[i+3])))&&
      near(Math.abs(a.box[axis]-z.box[axis]),b[axis+3]-b[axis]);
  });
  const centerHole=candidates.length===1?candidates[0]:null;
  const named=centerHole&&/定心孔|孔表原点|孔心基准/.test(centerHole.feature||'');
  return {roundBase,centerHole,tableOrigin:centerHole?(info.origin||(named?'center':'')):'corner'};
}
const usable=v=>!!v&&!/SW-(?:MATERIAL|材质)|未指定|未设置|不可用|未定义|未应用|NOTSPECIFIED|UNDEFINED|NONE|\$/.test(v);
const noContact=s=>/(?:无|无需|没有|不设)(?:其他|另设)?主要接触面|主要接触面(?:为|:|=)?无(?:[。;,]|$)/.test(s);
export async function resolveFixture(scan,files,request,dir,correction={}){
  check(files.length===1&&files[0]?.name&&request?.type==='fixture','夹具只接收一件原始零件及其加工要求');
  const [{name:file,digest,size}]=files,name=stem(file);
  if(!scan.ok||!scan.fixture||!scan.configurations?.some(c=>c.key))return {
    file,name,id:'',spec:{type:'fixture'},request,invalid:true,block:['无法读取有效的夹具加工配置，请检查模型重建和外部引用'],rows:[],pages:[],hints:[]};
  check(digest&&scan.model?.model_digest===digest,'模型与预检原件不一致');
  const options=scan.configurations,valid=options.filter(c=>c.key&&!c.error);
  check(options.every(c=>Number.isSafeInteger(c.index)&&c.index>=0&&typeof c.name==='string'&&c.name.trim())&&
    new Set(options.map(c=>c.index)).size===options.length,'配置清单不完整，请重新预检');
  request={...request,text:briefForPart(request.text,name)};
  const info=parseBrief(request);
  check(!info.errors.length,info.errors[0]||'夹具要求不完整',422);
  const named=info.config?valid.filter(c=>compact(c.name)===info.config):[];
  // A sole manufacturing configuration paired only with assembly/default
  // states is unambiguous. Distinct real operations still need a choice.
  const process=valid.filter(c=>/^(?:[\d.]+)?加工(?:图)?$/.test(compact(c.name)));
  const uniqueProcess=!info.config&&process.length===1&&options.length===valid.length&&
    valid.every(c=>c===process[0]||/^(?:[\d.]+)?(?:总|总图|总装|装配|默认|default)$/i.test(compact(c.name)));
  const chosen=correction.configIndex!==undefined?valid.find(c=>c.index===correction.configIndex):
    named.length===1?named[0]:uniqueProcess?process[0]:valid.find(c=>c.name===scan.original)||valid[0];
  check(chosen,'请选择可用的加工配置');
  const configChosen=correction.configIndex!==undefined||named.length===1||uniqueProcess||
    options.length===valid.length&&new Set(valid.map(c=>c.key)).size===1;
  const row=JSON.parse(await readFile(join(dir,'cfg-'+chosen.index,'scan.json'),'utf8'));
  check(row.config===chosen.name&&row.geometryKey===chosen.key&&row.faces?.length===chosen.count&&
      row.bounds?.length===6&&row.bounds.every(Number.isFinite),'配置和实体证据不一致，请重新预检');
  const rows=row.faces.map(face);
  check(rows.every((r,i)=>r.id===i),'模型面号无效，请重新预检');
  const hints=[],block=[],text=compact(request.text);
  if(configChosen&&request.technicalMode==='preset'&&row.technicalProperties?.length){
    const notes=technicalBody(row.technicalProperties.join('\n'));
    if(technicalError(notes))hints.push('模型技术要求过长或含有特殊字符，已保留预设，请核对。');
    else if(notes){
      request={...request,technical:notes,technicalMode:'model',technicalFallback:request.technical};
      hints.push('已从当前加工配置的模型属性读入技术要求。');
    }
  }
  const prop=row.partProps||{},fromName=fixtureNumber(name),fromFile=/^\d+$/.test(prop['图号'])?String(prop['图号']):'';
  const modelName=String(prop['名称']??'').trim();
  const description=usable(modelName)&&!/[\\/\r\n<>"]/.test(modelName)&&!/^[-\d.]+$/.test(modelName)?modelName:'';
  const role=fixtureRole(name)||fixtureRole(description);
  // An unresolved numeric filename has only a provisional brief. Upgrade
  // just that untouched preset when the selected configuration names the part.
  if(!fixtureRole(name)&&role&&request.text===fixtureBrief(name))request={...request,text:fixtureBrief(name,role)};
  const version=String(prop['版本']??'').trim();
  const versioned=fromFile&&/^\d{1,2}$/.test(version)&&[version,version.padStart(2,'0')].some(v=>name===fromFile+v);
  const alternatives=versioned?[fromFile]:[...new Set([fromFile,fromName].filter(Boolean))];
  const knownNumber=alternatives.length===1?alternatives[0]:'';
  if(correction.number!==undefined)check(typeof correction.number==='string'&&/^\d{1,32}$/.test(correction.number),'请填写正式图号并保留前导零');
  if(correction.number&&knownNumber)check(correction.number===knownNumber,'图号已由模型唯一确定');
  if(alternatives.length>1&&correction.number)check(alternatives.includes(correction.number),'图号需采用本件模型或名称中已核实的一个');
  const id=knownNumber||correction.number||(alternatives.length<2||alternatives.includes(info.number)?info.number:'')||'';
  const knownMaterial=[grade(row.material),grade(prop['材质'])].find(usable)||'';
  if(correction.material&&knownMaterial)check(grade(correction.material)===knownMaterial,'请沿用所选模型配置的材料');
  if(correction.material&&!knownMaterial)check(validMaterial(correction.material),'请核对材料牌号');
  const material=knownMaterial||grade(correction.material)||info.material||'';
  const rev=/^\d{1,2}$/.test(prop['版本'])?String(prop['版本']).padStart(2,'0'):info.version||'00';
  const extent=[0,1,2].map(i=>round(row.bounds[i+3]-row.bounds[i]));
  const title=/^\d+$/.test(name)&&description&&id?(description.startsWith(id)?description:id+' '+description):name;
  const mounts=rows.filter(r=>r.mountable&&/^(?:实际)?安装(?:底)?面(?:\d+)?$/.test(r.feature));
  const contacts=rows.filter(r=>/^(?:主要)?接触面(?:\d+)?$/.test(r.feature));
  const operations=(row.holes?.operations||[]).map(({id,wizard,feature,source,faces,d,kind,entry,exit,thread,thread_depth,through,cb,cb_depth,pilot,depth_axis,xyz})=>
    ({id,wizard,feature,source,faces,d,kind,entry,exit,thread,thread_depth,through,cb,cb_depth,pilot,depth_axis,xyz}));
  const origin=plateOrigin(row,rows,operations,info);
  // Multiple solids alone do not prove a welded assembly. Use an explicit
  // joint/feature or an instruction before requiring weld details.
  const weld=/焊接|焊缝|焊件/.test(name)||rows.some(r=>/焊缝|焊件/.test(r.feature))||
    row.features?.some(f=>/焊缝|焊件|WeldBead|Weldment/i.test(f.join(' ')))===true;
  if(!configChosen)hints.push('预览暂按“'+chosen.name+'”显示，选择实际加工配置后再核对加工面。');
  if(!knownNumber&&alternatives.length>1)hints.push('文件名与图号属性不同，请选择实际使用的图号。');
  const noMountAllowed=/无安装面|不设安装面|无需安装面|没有安装面/.test(text);
  if(!noMountAllowed&&!rows.some(r=>r.mountable))block.push('模型未能识别安装面，请核对有效实体');
  const autoMount=rows[info.mount]?.mountable?info.mount:mounts.length===1?mounts[0].id:null;
  // A feature may own many unrelated faces. Never treat all such faces as
  // contact surfaces just because a single extrusion has been renamed.
  const autoNoContact=noContact(text);
  const autoContacts=autoNoContact?[]:info.contacts.length?info.contacts.filter(id=>rows[id]):
    contacts.filter(r=>contacts.filter(s=>r.feature===s.feature).length===1).map(r=>r.id);
  const part={file,name:title,id,outputId:id,rev,config:chosen.name,configIndex:chosen.index,configChosen,
    configOptions:options.map(({index,name,error,bounds,count,holes})=>({index,name,error,count,holes,extent:bounds&&[0,1,2].map(j=>round(bounds[j+3]-bounds[j]))})),
    geometryKey:chosen.key,role,autoMount,autoContacts,autoNoContact,...origin,noMountAllowed,weld,operations,
    nativeReview:row.holes?.issues?.length||0,material,knownMaterial:!!knownMaterial,manualMaterial:knownMaterial?undefined:correction.material,
    numberOptions:alternatives,manualNumber:knownNumber?undefined:correction.number,knownNumber:!!knownNumber,
    bounds:row.bounds,extent,axis:'X',rows,request,brief:request.text,spec:{type:'fixture',material},pages:[],block,hints,
    sources:[{name:file,size,digest}]};
  part.holeSides=buildHoleSides(row,part);
  return part;
}
