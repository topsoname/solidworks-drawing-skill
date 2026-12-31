// The browser and server both resolve the same order before it may enter CAD.
import {parseBrief} from './instructions.mjs';
import {grade} from './spec.mjs';
import {requireContact,briefForPart,surfaceDefaults} from './fixture-profile.mjs';
import {suggestFaces,isRecessFloor} from './fixture-suggest.mjs';
import {fixtureScope} from './fixture-hole-scope.mjs';
export {requireContact, suggestFaces, isRecessFloor};
export const fixtureText=(p,role=p.role)=>briefForPart(p.brief,p.name,role);
export const fixtures={base:'底板',pier:'墩子',block:'块件',other:'通用夹具'};
export const fixtureDatum=(role,origin='corner')=>role!=='base'?'按同类夹具图统一各方向起算面':
  origin==='center'?'以贯通中心孔孔心为原点，标有符号坐标':origin==='corner'?'主工作面左下起算，下边 A、左边 B':'请确定圆底板孔表的实际原点';
export const isFace=(p,x)=>Number.isInteger(x)&&x>=0&&p.rows[x]?.id===x;
export function fixturePlan(p,role=p.role||'other'){
  const {mount,contacts,noContact}=suggestFaces(p,role);
  const tableOrigin=p.tableOrigin||(role==='base'&&p.roundBase&&p.centerHole?'center':p.tableOrigin??'corner');
  return {configuration:p.configIndex,role,mount,contacts,noContact,tableOrigin,
    datumFaces:[],picks:{},confirmed:false,reviewed:false};
}
export function resumeFixture(p,saved){
  const next=fixturePlan(p,p.role||saved?.role||'other');
  if(!saved||saved.configuration!==p.configIndex)return next;
  const out={...saved,role:saved.role||next.role,confirmed:false,reviewed:false};
  if(!p.configChosen)return out;
  const accidental=out.role==='base'&&p.autoMount==null&&isRecessFloor(p,out.mount);
  if(out.mount==null||accidental)out.mount=next.mount;
  if(!out.noContact&&!out.contacts.length&&out.mount===next.mount)out.contacts=next.contacts;
  if(!out.tableOrigin&&out.role==='base')out.tableOrigin=next.tableOrigin;
  return out;
}
const planKeys=new Set(['configuration','role','mount','contacts','noContact','tableOrigin','datumFaces','picks','confirmed','reviewed']);
export function sanitizeFixture(p,o){
  const valid=x=>isFace(p,x);
  if(!o||typeof o!=='object'||Array.isArray(o)||o.configuration!==p.configIndex||
    Object.keys(o).some(k=>!planKeys.has(k))||typeof o.role!=='string'||
    !Object.hasOwn(fixtures,o.role)&&o.role!==''||
    (o.mount!==null&&o.mount!=='none'&&!valid(o.mount))||
    (o.mount==='none'&&!p.noMountAllowed)||typeof o.noContact!=='boolean'||
    !['','corner','center'].includes(o.tableOrigin)||
    ![o.contacts,o.datumFaces].every(v=>Array.isArray(v)&&v.every(valid)&&new Set(v).size===v.length)||
    o.datumFaces.length>2||!o.picks||typeof o.picks!=='object'||Array.isArray(o.picks)||Object.keys(o.picks).length)return null;
  return {configuration:p.configIndex,role:o.role,mount:o.mount,contacts:[...o.contacts],noContact:o.noContact,
    tableOrigin:o.tableOrigin,datumFaces:[...o.datumFaces],picks:{},confirmed:false,reviewed:false};
}
function surfaceValues(info,o){
  const values=new Map();
  for(const {scope,value} of info.Ra){
    let area=scope;
    if(/^(?:底板及墩子|底板和墩子|底板、墩子|底板|墩子|焊接墩子|块件|夹具块|块)安装面$/.test(area)){
      if(!(o.role==='base'&&area.includes('底板')||o.role==='pier'&&area.includes('墩子')||o.role==='block'&&area.includes('块')))continue;
      area='安装面';
    }
    if(area==='接触面')area='主要接触面';
    const id=area.match(/^面(\d+)$/);
    if(id&&+id[1]===o.mount+1)area='安装面';
    if(id&&o.contacts.includes(+id[1]-1))area='主要接触面';
    if(values.has(area)&&values.get(area)!==value)return {values,error:area+'的 Ra 要求冲突，请保留一个实际值'};
    values.set(area,value);
  }
  return {values};
}
export function fixtureSurfaces(p,o){
  const {values}=surfaceValues(parseBrief({...p.request,text:fixtureText(p,o.role)}),o);
  const defaults=surfaceDefaults(o.role,p.name);
  const all=values.get('全部加工面')??values.get('所有加工面')??values.get('全图');
  return {mount:values.get('安装面')??all??defaults.mount,
    contact:values.get('主要接触面')??all??defaults.contact,rest:values.get('其余加工面')??all??defaults.rest};
}
function weldError(raw,part){
  const negative=/(?:无需|不需|不用|不标|不画|不涉及|免标|不加|无)(?:标注|标明|绘制|标|加)?焊(?:接|缝)|(?:焊缝|焊接)(?:无需|不需|不标|不画|不涉及)/;
  const clauses=raw.split(/[。;\n,！!]+/);
  const omitted=clauses.some(s=>negative.test(s));
  const positive=clauses.filter(s=>!negative.test(s)&&
    /(?:标注|标明|要标|加注|要求|绘制)(?:焊接|焊缝)|(?:焊缝|焊接)(?:需|应|按|要求)|角焊缝?|对接焊|坡口焊|焊脚|焊段|断续焊|满焊|点焊|全熔透/.test(s));
  if(omitted&&positive.length&&!/(?:其他|其余|除外|仅|只|外侧|内侧|正面|背面|面\d+)/.test(raw))return '本件同时要求标焊和不标焊，请核对适用部位';
  if((!part.weld||omitted)&&!positive.length)return '';
  const form=/角焊|对接焊|坡口焊|塞焊|槽焊|点焊|缝焊|堆焊|焊脚|焊缝形式(?:为|:|=)?(?:V|U|X|K|I|Y)型?/i.test(raw);
  // Ra is a surface finish. Only a standalone a or z specifies a weld size.
  // A drawing can explicitly delegate that size to the welding procedure.
  const byProcedure=/(?:焊脚(?:尺寸)?|焊缝尺寸|焊接尺寸)(?:(?:及|和|、)(?:施焊|焊接|焊缝)范围)?(?:均)?(?:按|依照|执行)(?:已批准的)?(?:焊接工艺(?:卡|规程)?|WPS)/i.test(raw);
  const size=byProcedure||/(?:焊脚|焊缝高度|焊深|熔深|坡口|焊缝尺寸|焊接尺寸|角焊缝|焊缝|焊点|焊脚高度|(?:^|[^A-Za-z0-9])[az])(?:为|=|:|尺寸)?(?:[1-9]\d*(?:\.\d+)?|0\.\d*[1-9]\d*)|全熔透|焊缝(?:按|取)模型|焊缝尺寸按模型|(?:不标|省略)(?:焊脚|焊缝尺寸)/i.test(raw);
  const place=/接头|接缝|拼接|交接|周边|周围|四周|双侧|两侧|单侧|全周|所有|全部|每处|各处|面\d+|连接处|焊接部位|焊缝按模型/.test(raw);
  if(!form||!size||!place)return '请在工艺要求中写明焊接部位、形式和尺寸，若不标焊缝请写明';
  if(/断续焊|间断焊/.test(raw)&&(!/(?:段长|焊长|每段|长度|长)(?:为|:|=)?\d+/.test(raw)||!/(?:间距|节距|段距|间隔)(?:为|:|=)?\d+/.test(raw)))
    return '断续焊请写明每段长度和间距';
  return '';
}
export function fixtureErrors(o,p) {
  const e={};
  if(p.invalid||p.block.length)return {source:p.block.join('。')||'夹具模型未能读取'};
  if(!p.configChosen)return {config:'请选择本件实际加工配置'};
  if(!p.id)e.number='请补充正式图号，保留前导零';
  if(!p.material)e.material='请补充模型中未注明的材料';
  if(!sanitizeFixture(p,o))return {...e,choices:'配置或面选择已变化，请重新核对模型'};
  if(!o.role||p.role&&p.role!==o.role)e.role='请选择适用的夹具制图方式';
  if(o.mount!=='none'&&(!isFace(p,o.mount)||!p.rows[o.mount].mountable))e.mount='请在模型上指出实际安装面';
  if(o.role==='base'&&!p.rows[o.mount]?.normal)e.mount='底板请指定实际安装平面';
  if(o.role==='base'&&isRecessFloor(p,o.mount))e.mount='选中的是沉孔底面，请选整板安装面';
  if(o.mount==='none'&&(requireContact(o.role)||o.role==='block'))e.mount='本件需指定安装面';
  if(o.contacts.includes(o.mount)||o.contacts.length&&o.noContact)e.contacts='安装面与主要接触面需分开指定';
  if(requireContact(o.role)&&!o.noContact&&!o.contacts.length)e.contacts='请指定主要接触面，确实没有可选无';
  if(o.datumFaces.length){
    const [a,b]=o.datumFaces.map(id=>p.rows[id]);
    if(o.role==='base'||!a?.normal||!b?.normal||Math.abs(a.normal.reduce((sum,x,i)=>sum+x*b.normal[i],0))>.001)
      e.datum='自定基准请选两个互相垂直的起算面';
  }
  const text=fixtureText(p,o.role);
  const info=parseBrief({...p.request,text});
  if(info.errors.length)return {...e,text:info.errors[0]};
  const raw=text.normalize('NFKC').replace(/[ \t]/g,'');
  if(info.number&&p.id!==info.number)e.number='要求中的图号与本件不一致，请统一图号';
  if(info.version&&p.rev!==info.version)e.version='要求中的版本与本件不一致，请统一版本';
  if(info.material&&grade(p.material)!==info.material)e.material='要求中的材料牌号与当前配置不一致，请核对本件材料';
  if(info.config&&p.config.replace(/\s/g,'').normalize('NFKC')!==info.config)e.config='要求中指定的配置与所选配置不一致';
  if(info.mount!==undefined&&o.mount!==info.mount)e.mount='要求中的安装面号与所选面不一致，请核对所选配置和面号';
  if((p.autoNoContact&&!o.noContact)||info.contacts.some(id=>!o.contacts.includes(id)))e.contacts='要求中的主要接触面与所选面不一致，请统一';
  if(p.noMountAllowed&&o.mount!=='none')e.mount='要求中写明无安装面，请核对本件用途和安装面';
  if(o.role==='base'){
    if(!o.tableOrigin)e.tableOrigin='请确定圆底板孔表采用孔心还是左下起算';
    if(o.tableOrigin==='center'&&(!p.roundBase||!p.centerHole))e.tableOrigin='未核实同面、同轴的贯通中心孔，请核对孔表原点';
    if((p.tableOrigin&&p.tableOrigin!==o.tableOrigin)||(info.origin&&info.origin!==o.tableOrigin))
      e.tableOrigin='请选择与模型及本件要求一致的孔表原点';
    if(/(?:底板|本件)?(?:不要|不用|不采用|不使用|取消)(?:原生)?孔位?表/.test(raw))e.text='底板按厂规使用原生孔表，请核对本件要求';
  }
  if(o.role!=='base'&&/(?:本件|本次|本零件|块件|本夹具)(?:请|须|需|要)?(?:用|使用|采用)(?:原生)?孔位?表/.test(raw))
    e.text='本件按连续尺寸链标注，请核对孔表要求';
  const {error:roughness}=surfaceValues(info,o),weld=weldError(raw+'\n'+(p.request?.technical||'').normalize('NFKC').replace(/[ \t]/g,''),p);
  if(roughness)e.text=roughness;
  if(weld)e.weld=weld;
  if(!e.mount&&!e.text&&!e.role){
    const scope=fixtureScope(p,o);
    if(scope.error)e.text=scope.error;
  }
  if(o.confirmed!==true||o.reviewed!==true)e.confirm='请在提交前核对本件要求';
  return e;
}
// Choose a single method for this job. Reverse and lateral operations are
// independent and appear only when the current model contains them.
export function fixtureHoles(p,o){
  if(o.role!=='base')return '连续尺寸链';
  const normal=p.rows[o.mount]?.normal,ops=p.operations||[];
  const alignment=h=>normal&&h.depth_axis?normal.reduce((n,x,i)=>n+x*h.depth_axis[i],0):null;
  const rules=['原生孔表（标签、X、Y、大小）'];
  if(o.tableOrigin==='center')rules.push('定心孔单标直径');
  if(ops.some(h=>h.cb>0&&(h.entry===o.mount||alignment(h)<-.999)))
    rules.push('背面沉孔在大小栏的沉孔符号前加“背面”，保留原生变量，重建核对合并格');
  if(ops.some(h=>alignment(h)!=null&&Math.abs(alignment(h))<.999))rules.push('侧孔在对应视图单标');
  return rules.join('，');
}
export function fixtureDecisions(p,o){
  const describe=i=>{
    const r=p.rows[i];
    return {id:i,face:i+1,title:r.title,location:r.label,feature:r.feature,box:r.box,normal:r.normal};
  };
  const tableOrigin=o.role==='base'?o.tableOrigin:null;
  return {config:p.config,configIndex:p.configIndex,geometryKey:p.geometryKey,role:o.role,category:fixtures[o.role],
    mount:o.mount==='none'?null:describe(o.mount),contacts:o.contacts.map(describe),noContact:o.noContact,
    datum:o.datumFaces.length?'按指定实体起算面':fixtureDatum(o.role,tableOrigin),datumFaces:o.datumFaces.map(describe),
    tableOrigin,centerHole:tableOrigin==='center'?p.centerHole:null,
    machining:'按所选配置的有效实体和未压制加工特征，逐面核对本件特殊要求',
    holes:fixtureHoles(p,o)};
}
