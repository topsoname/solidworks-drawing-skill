// This module runs in both the browser and Node. It interprets manufacturing
// terms only. Original text is archived and is never an executable command.
export const smallStepLimit=2.3;
const turning=[
  '外圆、内孔和两端面正常单边留 1.5 mm，调质件单边留 2 mm。',
  '调质要求按成品图，粗糙度 Ra 6.3。锥面留直柱，孔系、螺纹及退刀槽留到后序。',
  '等径外圆之间的环槽留后序。有侧平面时先车整圆，侧平面后做。',
  '单边高差不超过 '+smallStepLimit+' mm 的小台阶留到后序，按保留面留量。合并处实际余量已含台阶高差，不重复加量。'
].join('\n');
const plate=[
  '按成品图激光下料，外形、普通通孔和开口槽切到位。',
  '板厚按说明向上选档，须覆盖成品厚度和调整量。两板面不加工，螺纹孔和侧孔留到后序。'
].join('\n');
import {fixtureBrief} from './fixture-profile.mjs';
export const templateText=(type,file='')=>type==='fixture'?fixtureBrief(file):type==='plate'?plate:turning;
export const newBrief=(type='turn',file='')=>({type,text:templateText(type,file)});
export const stockChart={'Q235A':[1.5,2.5,3,4,5,6,8,10,12],'45':[4,6]};
export function detectProcess(text,preferred='turn'){
  if(preferred==='fixture')return preferred;
  const plate=/板厚|激光下料|激光切割|板材下料|钢板下料/.test(text);
  const turn=/粗车|外圆|单边留|内孔.*余量/.test(text);
  if(plate&&!turn)return 'plate';
  if(turn&&!plate)return 'turn';
  return preferred;
}
const names={outer:'外圆',inner:'内孔',end:'端面'};
const valid=v=>Number.isFinite(+v)&&+v>0&&+v<=1000&&/^\d{1,4}(?:\.\d{1,4})?$/.test(v);
const groups=s=>Object.keys(names).filter(k=>({outer:/外圆|外径|外园|外圈/,inner:/内孔|内径|内圆|内园/,end:/端面|端头|两端|总厚度方向/})[k].test(s));
const unique=xs=>[...new Set(xs)];
const normalized=t=>t.normalize('NFKC').replace(/[ \t\u3000]/g,'').replace(/毫米/g,'mm').replace(/[Øøφ∅⌀]/g,'Φ').replace(/\r\n?/g,'\n');
const positive=(n,label,errors)=>{if(!valid(n))errors.push(label+'须为大于 0 的毫米数');return n;};
function amount(s,errors){
  if(/不加工|不粗车|留实|留到后序|保留毛坯|留至后序/.test(s))return 'skip';
  const exact=/到位|不留(?:余量|量)|留量为?零|按成品尺寸/.test(s);
  if(/双边|直径余量|总余量|合计留/.test(s))errors.push('请将余量写成单边值，避免直径与半径混用');
  if(/(?:留|余量|单边|留量)[有为取按各:=]*[-+±]/.test(s))errors.push('单边余量请写正数');
  const match=s.match(/(?:留(?:有|足|量|余量|出)?|余量|单边|留量)(?:均|各|为|是|按|取|约|:|=)*(\d+(?:\.\d+)?)(?![\d.])/i)||
    s.match(/(?:端面|两端|外圆|内孔|外径|内径)(?:各|均|为|:|=)*(\d+(?:\.\d+)?)mm(?:余量)?$/i)||
    s.match(/(\d+(?:\.\d+)?)mm(?:加工)?余量/i);
  if(exact&&match&&+match[1]!==0)errors.push('同一段同时写了到位和留量，请分开写明对应面');
  if(exact)return 'exact';
  return match?positive(match[1],'单边余量',errors):null;
}
export function parseBrief(req){
  const errors=[],name=req?.type,t=req?.text;
  if(!['turn','disc','shaft','plate','fixture'].includes(name))return {errors:['请选择工序']};
  if(typeof t!=='string'||!t.trim())return {errors:['请填写本件工艺要求，或恢复说明默认值']};
  if(t.length>1200||/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/.test(t))return {errors:['工艺要求最多 1200 字，请去掉无效字符']};
  const raw=normalized(t),parts=raw.split(/[。;\n,！!]+/).map(s=>s.trim()).filter(Boolean);
  if(/待(?:确定|确认|定|补充|补图)|未确定|另(?:行)?通知|二选一|后续再(?:定|问)|到时(?:再)?问|再问(?:我|设计)|(?:\d(?:\.\d+)?(?:mm)?)(?:或者|或|还是|任选)(?:Ra)?\d/i.test(raw))
    errors.push('请把待定项改成这件实际采用的要求，再预检');
  if(name==='fixture')return fixtureRequirements(raw,parts,errors);
  if((name==='plate')!==(detectProcess(t,name)==='plate'))errors.push('工序与文字不一致，请核对粗车或板材下料要求');
  const result={errors,values:{},conditional:{},overrides:[],thermal:'follow',ra:'6.3',special:t.trim()!==templateText(name)};
  const ras=unique([...raw.matchAll(/Ra[:=]?(\d+(?:\.\d+)?)/gi)].map(m=>m[1]));
  if(ras.length>1||ras.some(x=>!valid(x)))errors.push('请核对本序粗糙度数值');
  if(ras.length===1)result.ra=ras[0];
  if(name==='plate'){
    const matches=unique([...raw.matchAll(/(?:下料板厚|实际板厚|选板厚|板厚|选用|用板|厚度选|厚度为|下料厚度)(?:按|选用|使用|用|取|为|是|选|:|=)*(\d+(?:\.\d+)?)(?:mm)?/gi)].map(m=>m[1]));
    if(!matches.length){
      const m=raw.match(/(?:采用|选用|取|用)?(\d+(?:\.\d+)?)mm(?:厚)?(?:钢板|板材|板)/i);
      if(m)matches.push(m[1]);
    }
    if(matches.length>1)errors.push('同一件出现多个板厚，请保留实际下料板厚');
    if(matches.length)result.stock=positive(matches[0],'板厚',errors);
    else if(/(?:板厚|用料|厚度)[^。;\n,]{0,12}(?:按说明|向上选档|按库存|按现货|自动选)/.test(raw))result.stock='auto';
    else errors.push('请写明下料板厚，例如“板厚 8 mm”，或写“板厚按说明向上选档”');
    if(/(?:板厚|下料厚度)[:=为取]*[-+±]/.test(raw))errors.push('请填写有效板厚');
    result.holes=/通孔(?:本序)?(?:不切|不加工|留到后序)|只切外形/.test(raw)?'later':'laser';
    return result;
  }
  const codes=unique([...raw.matchAll(/(?:调质(?:处理|代号)?|热处理)?[:=]?[Tt]([1-9]\d{2})(?!\d)/g)].filter(m=>!/[HQ]$/i.test(raw.slice(0,m.index))).map(m=>'T'+m[1]));
  const negative=/不(?:做|需|进行)?调质|无需调质|无调质|不热处理|无热处理/.test(raw);
  if(codes.length>1||negative&&codes.length)errors.push('调质要求冲突，请保留本件适用的代号');
  result.thermal=negative?'none':codes[0]||(/(?:要求调质|需要调质|需调质|调质处理)(?!按|依|件|时)/.test(raw)?'required':'follow');
  let waiting=[],last=[],conditional=false;
  for(const chunk of parts){
    const keys=groups(chunk);
    const info=amount(chunk,errors);
    const conditionalPart=/(?:有调质要求|调质件|调质时|若调质|如需调质|如调质|需调质的|调质的零件)/.test(chunk)&&!/(?:不|无|非)调质/.test(chunk);
    if(conditionalPart)conditional=true;
    const marks=[...chunk.matchAll(/Φ(\d+(?:\.\d+)?)/g)].map(x=>+x[1]);
    if(marks.length&&info){
      for(const diameter of marks)result.overrides.push({diameter,kind:keys.length===1?keys[0]:null,value:info});
      waiting=[];continue;
    }
    if(!info){
      if(keys.length&&!/孔系|螺纹孔|沉孔|槽|不标注/.test(chunk))waiting=unique([...waiting,...keys]);
      continue;
    }
    let targets=unique([...waiting,...keys]);waiting=[];
    if(!targets.length&&conditional)targets=last.length?last:Object.keys(result.values);
    if(!targets.length&&/(?:各面|所有面|全件|统一|均留)/.test(chunk))targets=Object.keys(names);
    if(!targets.length&&info==='skip')continue;
    const bucket=conditional?result.conditional:result.values;
    for(const k of targets){
      if(bucket[k]&&bucket[k]!==info)errors.push(names[k]+'有两个不同要求，局部例外请写明对应 Φ 尺寸');
      bucket[k]=info;
    }
    if(targets.length)last=targets;
    conditional=false;
  }
  if(!Object.values(result.values).some(v=>v!=='skip')&&!result.overrides.some(v=>v.value!=='skip'))
    errors.push('请写明加工面和单边余量，例如“外圆、内孔到位，两端面各留 0.1 mm”');
  if(/(?:留|余量|单边)\d+(?:\.\d+)?(?:~|～|至|—|-)\d/.test(raw))errors.push('余量为区间，请给出本件使用的单边值');
  return result;
}
export function combinedValues(info,tempered){
  return {...info.values,...(tempered?info.conditional:{})};
}
export function describe(info,tempered){
  if(info.errors.length)return info.errors[0];
  if(info.fixture)return info.Ra.map(r=>r.scope+' Ra '+r.value).join(' · ')||'按本件加工要求出图';
  if(info.stock)return info.stock==='auto'?'按成品厚度及调整量选档':'板厚 '+info.stock+' mm';
  const describeValue=v=>v==='exact'?'到位':v==='skip'?'不加工':v+' mm';
  const normal=combinedValues(info,tempered===true);
  const values=Object.values(normal);
  const keyed=Object.entries(normal).map(([k,v])=>names[k]+describeValue(v)).join('、');
  const first=values.length&&new Set(values).size===1?Object.keys(normal).map(k=>names[k]).join('、')+' '+describeValue(values[0]):keyed;
  const next=Object.values(info.conditional);
  const more=info.overrides.length?' · '+info.overrides.length+' 处指定直径':'';
  return (first||'按指定直径加工')+(tempered==null&&next.length?' · 调质时 '+unique(next).map(describeValue).join('、'):'')+more;
}

// Keep the template editable. Only explicit values are interpreted. A label in
// Chinese prose ("按模型实际加工配置出图") is not a particular configuration.
function fixtureRequirements(raw,parts,errors){
  const roughness={},ids=new Set(),versions=new Set(),configNames=new Set(),materials=new Set(),origins=new Set();
  const mounts=new Set(),contacts=new Set(), Ra=[];
  if(!/夹具|模型|加工|基准|定位|安装|孔表|支承|支撑|接触|工装|公差|焊|粗糙|[Rr]a\d|图号|制图|标准|按图|尺寸|配置|材料|材质/.test(raw))
    errors.push('请填写本件加工要求，或恢复夹具默认要求');
  if(/按成品图激光下料|调质件单边留|锥面留直柱/.test(raw))
    errors.push('这里是夹具出图，请核对工序和加工要求');
  if(/待提供|未决定|待选|再沟通|另议|再确认|需(?:要)?询问|尚不明确|还没确定|择一|暂定|待商议|待安排|请(?:再)?问|[?？]$/.test(raw))
    errors.push('请先写清本件最终要求，去掉待定项');
  for(const clause of parts){
    const config=clause.match(/^(?:本件|本次)?(?:选用|使用|采用|选择)?(?:出图|加工)?配置(?:名称|名)?(?:为|选用|使用|采用|用|选|=|:)(.+)$/)||
      clause.match(/^(?:本件|本次)?(?:按|采用|使用|选用|选择)(?:加工|出图)?配置([“「"\dA-Za-z].*)$/)||
      clause.match(/^(?:本件|本次)?(?:按|采用|使用|选用|选择)([“「"\dA-Za-z].*?)(?:加工|出图)?配置(?:出图)?$/);
    if(config){
      const name=config[1].replace(/^[「“"]|[」”"]$/g,'');
      if(!name||/或|任选|待填|二选|还是/.test(name))errors.push('请只指定一个实际加工配置');
      else if(!/^(?:按|以)?(?:模型|实际|本件|原文件)(?:为准|确定|配置|加工配置)?$/.test(name))configNames.add(name);
    }
    if(/^(?:加工|出图)?配置[:=]$/.test(clause))errors.push('请填实际加工配置，或在预检时选择');
    const number=clause.match(/^(?:本件|本次|当前|实际)?(?:工装|夹具)?图号(?:为|=|:|用|取)?(.*)$/);
    if(number&&!/^(?:按|取自|沿用|从|使用)?(?:原件|模型|文件名|三维|名称|现有|原图号)/.test(number[1])){
      if(!/^\d{1,32}$/.test(number[1]))errors.push('请填写本件纯数字图号，保留前导零');
      else ids.add(number[1]);
    }
    const version=clause.match(/^(?:本件|本次|当前|实际)?(?:图纸|模型)?(?:版本号?|版次)(?:为|=|:|用|取)?(.*)$/);
    if(version&&!/^(?:按|取自|沿用|从|使用)?(?:原件|模型|文件名|三维|名称|现有|原版本)/.test(version[1])){
      if(!/^\d{1,2}$/.test(version[1]))errors.push('请只填写一个实际版本号，例如 00');
      else versions.add(version[1].padStart(2,'0'));
    }
    const material=clause.match(/^(?:本件|本次|实际)?(?:材质|材料)(?:牌号)?(?:为|=|:|用|取|选用|采用)?(.*)$/);
    if(material&&!/^(?:按|取自|沿用|从|使用)?(?:原件|模型|文件|三维|名称|现有|原材)/.test(material[1])){
      const grade=material[1].toUpperCase().replace(/^45(?:#|钢|#钢)$/,'45');
      if(/或|任选|还是|[、/]/.test(grade))errors.push('请明确本件选用的材料牌号');
      else if(/^(?=.{1,26}$)(?=.*\d)[A-Z0-9#\-钢.]+$/.test(grade))materials.add(grade);
      else if(!grade)errors.push('请填写材料牌号，或在预检时核对模型材料');
    }
    if(/(?:孔表|孔位表|孔坐标|坐标|原点|基准|定心|起算|定位|孔心起|中心起)/.test(clause)){
      if(/(?:中心孔|定心孔|中心孔心|中心孔的?中心|中心孔的?轴线|孔心|圆板中心|圆心)(?:为|作|作为|取|做|定|按|的)?(?:起算|原点|零点|定心|定位基准)|(?:孔位?表|坐标|原点)(?:原点|选|取|按|用|为|采用|位于|:|=|以|在)*(?:中心孔|定心孔|孔心|圆心)/.test(clause))origins.add('center');
      if(/左下(?:角|边)?(?:为|作|作为|取|做|定|按|的)?(?:起算|原点|零点|定位基准)|(?:孔位?表|坐标|原点)(?:原点|选|取|按|用|为|采用|位于|:|=|以|在)*左下/.test(clause))origins.add('corner');
    }
    for(const m of clause.matchAll(/(安装(?:底)?面|(?:主要)?接触面)(?:为|=|:|选|取|用)?第?面(\d+)|第?(\d+)号?面(?:为|是|作|作为)(安装(?:底)?面|(?:主要)?接触面)|面(\d+)(?:为|是|作|作为)(安装(?:底)?面|(?:主要)?接触面)/g)){
      const n=Number(m[2]||m[3]||m[5]);
      if(!Number.isSafeInteger(n)||!n)errors.push('面号请从 1 开始，按预检模型上的编号填写');
      else ((m[1]||m[4]||m[6]).startsWith('安装')?mounts:contacts).add(n-1);
    }
    const matches=[...clause.matchAll(/Ra(?:为|取|=|:|≤|<=|不大于)?([-+]?\d+(?:\.\d+)?)/gi)];
    if(/Ra(?![A-Za-z])/i.test(clause)&&!matches.length&&!config)errors.push('请写明粗糙度 Ra 数值');
    let offset=0;
    for(const match of matches){
      const prefix=clause.slice(offset,match.index).replace(/^(?:和|及|与|、|及其|本件|本零件|本次)+/g,'').replace(/(?:的|粗糙度|要求|为|是|取|均|:|=)+$/g,'');
      const key=prefix.replace(/安装底面$/,'安装面').replace(/^(?:其余面|其余加工面|其他加工面|其余)$/,'其余加工面')||'未指定面';
      const value=match[1];
      if(!valid(value)||/^\.\d/.test(clause.slice(match.index+match[0].length)))errors.push('请核对夹具粗糙度 Ra 数值');
      if(Object.hasOwn(roughness,key)&&roughness[key]!==+value)errors.push(key+'有多个 Ra 值，请只保留实际要求');
      Object.defineProperty(roughness,key,{value:+value,enumerable:true,configurable:true});
      Ra.push({scope:key,value:+value});
      offset=match.index+match[0].length;
    }
    if(matches.length&&/Ra(?:为|取|=|:)?\d+(?:\.\d+)?(?:μm)?(?:或|还是|、|\/|~|至|到|[-—])(?:Ra)?\d/i.test(clause))
      errors.push('每个加工面请只写一个 Ra 值');
  }
  if(configNames.size>1)errors.push('请只指定一个实际加工配置');
  if(ids.size>1||versions.size>1)errors.push('本件只用一个图号和一个两位版本号');
  if(materials.size>1)errors.push('本件有多个材料牌号，请统一后再提交');
  if(origins.size>1)errors.push('孔表有两个坐标原点，请只保留本件采用的一个');
  if(mounts.size>1)errors.push('请确认本件主要安装面，其他要求按实际部位分别说明');
  if(Ra.length>1&&Ra.some(r=>r.scope==='未指定面')&&new Set(Ra.map(r=>r.value)).size>1)
    errors.push('不同 Ra 值请分别写明对应的加工面');
  return {fixture:true,errors:unique(errors),special:raw!==normalized(fixtureBrief()),roughness,Ra,
    number:[...ids][0],version:[...versions][0],config:[...configNames][0],material:[...materials][0],
    origin:[...origins][0],mount:[...mounts][0],contacts:[...contacts]};
}
