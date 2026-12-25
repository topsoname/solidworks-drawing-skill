import {fixturePlan,fixtureErrors} from './fixture.mjs';
import {isPlate,round,numeric,own,axes,methods} from './spec.mjs';
export const families = {
  outer:'外圆',inner:'内孔',end:'端面与台阶',side:'外侧平面',taper:'锥面',fillet:'圆角',bevel:'倒角与斜面',
  hole:'孔系',detail:'其他局部面',skin:'板材表面',outline:'外轮廓',opening:'开口与圆弧'
};
export const sideModes={original:'保持现有外形',offset:'四周留量',round:'先车圆坯'};
export const plateOrigin={'--':'左下角','-+':'左上角','+-':'右下角','++':'右上角'};
export const usesStock = m=>['rough','mill','straight'].includes(m);
export function choices(row,spec) {
  if(isPlate(spec)) {
    if(row.kind==='bevel'&&spec.corners!=='select')return [spec.corners==='drawn'?'laser':'later'];
    if(row.kind==='hole'&&spec.holes!=='select')return [spec.holes==='through'?'laser':'later'];
    if(row.kind==='opening'&&spec.holes==='through')return ['laser'];
    if(row.kind==='outline')return ['laser'];
  }else{
    if(row.kind==='taper'&&spec.taper==='straight')return ['straight','later','cast'];
    if(['hole','detail'].includes(row.kind)&&spec.small==='later')return ['later','cast'];
  }
  return row.allowed;
}
export function amount(row,spec) {
  if(row.kind==='taper')return row.inside?spec.inner:spec.outer;
  if(['outer','inner','end'].includes(row.kind))return spec[row.kind];
  return spec.outer;
}
export function proposed(row,spec,plan) {
  const opts=choices(row,spec);
  let mode=opts[0];
  if(row.kind==='side')mode=plan.outline==='offset'?'mill':plan.outline==='round'?'later':'cast';
  if(row.kind==='outer'&&row.partial&&plan.outline==='original')mode='cast';
  if(row.kind==='fillet')mode=row.radius>=3?'radius':'later';
  if(row.kind==='bevel'&&!isPlate(spec))mode='later';
  if(!opts.includes(mode))mode=opts[0];
  return {mode,allow:usesStock(mode)?String(amount(row,spec)):''};
}
export function target(row,pick) {
  if(!pick?.mode)return null;
  if(pick.mode==='later')return null;
  const a=usesStock(pick.mode)?Number(pick.allow):0;
  if(!Number.isFinite(a))return null;
  if(['outer','inner','taper'].includes(row.kind))return round(row.diameter+2*a*((row.kind==='inner'||row.inside)?-1:1));
  if(['end','side'].includes(row.kind))return round(row.station+row.sign*a);
  if(row.kind==='fillet'&&pick.mode==='radius')return row.radius;
  return null;
}
export function humanTarget(row,pick,part) {
  if(!pick?.mode)return '待指定';
  const v=target(row,pick);
  if(v==null)return methods[pick.mode]||'待指定';
  if(row.kind==='fillet')return 'R'+v;
  if(['end','side'].includes(row.kind))return (row.normal||part.axis)+' = '+v;
  return 'Φ'+v;
}
// Original model IDs stay unchanged. The job and the final review always use
// the same retained surface and the same two deferred faces for each shoulder.
export function stepPlan(part,plan) {
  if(!part.shoulders?.length||isPlate(part.spec)||part.spec.type==='fixture')return [];
  const rows=new Map(part.rows.map(r=>[r.id,r])),picks=plan.picks;
  const eligible=part.shoulders.filter(s=>[s.keep,s.drop,s.join].every(id=>
    ['rough','later'].includes(picks[id]?.mode)));
  const result=[],deferred=new Set(),redirect=new Map();
  for(const s of eligible){
    // A very short neck can itself be the wall of a radial change. Do not
    // remove the land that is carrying an earlier merge.
    if(deferred.has(s.join)||deferred.has(s.drop)||result.some(q=>q.keep===s.join))continue;
    if(deferred.has(s.keep)&&!redirect.has(s.keep))continue;
    deferred.add(s.drop);deferred.add(s.join);redirect.set(s.drop,s.keep);
    result.push(s);
  }
  return result.flatMap(s=>{
    let id=s.keep;
    const seen=new Set();
    while(redirect.has(id)&&!seen.has(id)){seen.add(id);id=redirect.get(id);}
    if(picks[id]?.mode!=='rough'||deferred.has(id))return [];
    const keep=rows.get(id),drop=rows.get(s.drop),to=humanTarget(keep,picks[id],part);
    const description=s.kind==='radial'?(keep.kind==='inner'?'内孔':'外圆')+'单边':'端面轴向';
    const adjacent=rows.get(s.keep);
    const finished=s.kind==='radial'?'Φ'+drop.diameter+' 和 Φ'+adjacent.diameter:
      part.axis+' = '+drop.station+' 和 '+part.axis+' = '+adjacent.station;
    const label=description+'高差 '+s.height+' mm，成品 '+finished+'，粗车统一到 '+to+'，台阶留后序';
    return [{...s,keep:id,to,label}];
  });
}
export function applySteps(part,plan){
  for(const s of stepPlan(part,plan)){
    for(const id of [s.drop,s.join])plan.picks[id]={mode:'later',allow:''};
    if([s.drop,s.join].includes(+plan.datum)&&plan.datum!==''){
      const r=part.rows.find(r=>r.id===s.keep);
      if(r.kind==='end')plan.datum=String(s.keep);
      else plan.datum=String(part.rows.filter(x=>x.kind==='end'&&x.boundary&&plan.picks[x.id]?.mode!=='later')
        .sort((a,b)=>a.station-b.station||b.area-a.area)[0]?.id??'');
    }
  }
  return plan;
}
export function newPlan(part,spec) {
  if(spec.type==='fixture')return fixturePlan(part);
  const picks={};
  for(const row of part.rows){
    const opts=choices(row,spec);
    picks[row.id]=opts.length===1?proposed(row,spec,{}):{mode:'',allow:''};
  }
  return {picks,datum:'',outline:'',origin:'',radius:'',reviewed:false,confirmed:false};
}
export function planErrors(plan,part,spec) {
  if(spec.type==='fixture')return fixtureErrors(plan,part);
  const e={},plate=isPlate(spec);
  if(part.block.length)e.source=part.block.join('。');
  if(!plan||typeof plan!=='object'||!plan.picks||Array.isArray(plan.picks))return {...e,picks:'请选择每个面的加工方式'};
  if(Object.keys(plan).some(k=>!['picks','datum','outline','origin','radius','confirmed','reviewed'].includes(k))||
    ['datum','outline','origin','radius'].some(k=>typeof plan[k]!=='string'||plan[k].length>12))e.fields='选项无效，请重新核对加工面';
  if(plate) {
    if(!numeric(spec.stock,.01,1000)||+spec.stock<round(+spec.thickness + +spec.adjustment))e.stock='板厚须覆盖含调整量的成品厚度';
    if(!own(plateOrigin,plan.origin))e.origin='请选择板件统一定位基准';
    if(plan.datum||plan.outline||plan.radius)e.fields='板件不能使用粗车基准';
  }else{
    const datum=part.rows.find(r=>r.kind==='end'&&String(r.id)===plan.datum);
    if(!datum||!['rough','cast','exact'].includes(plan.picks[datum.id]?.mode))e.datum='请选择本序实际保留的统一轴向基准面';
    if(part.brokenOuter&&!own(sideModes,plan.outline))e.outline='请指定断续外圆与侧平面的加工方式';
    if(!part.brokenOuter&&plan.outline||plan.origin)e.fields='基准选项与模型不匹配';
    if(!['R3','keep','sharp'].includes(plan.radius))e.radius='请明确台阶根部的处理';
  }
  if(Object.keys(plan.picks).length!==part.rows.length)e.picks='面号与当前模型不一致，请重新核对';
  let done=0;
  const ends=[],walls=[],limits=new Map();
  for(const row of part.rows) {
    const k='face'+row.id,pick=plan.picks[row.id];
    if(!pick||typeof pick!=='object'||Object.keys(pick).some(k=>!['mode','allow'].includes(k))||!choices(row,spec).includes(pick.mode)){
      e[k]='请指定加工方式';continue;
    }
    if(usesStock(pick.mode)){
      if(!numeric(pick.allow,.0001,1000)){e[k]='单边余量必须大于 0';continue;}
    }else if(pick.allow!=='')e[k]='该加工方式不填写余量';
    const v=target(row,pick);
    if(['outer','inner','taper'].includes(row.kind)&&v!=null&&v<=0)e[k]='留量过大，粗加工孔径应大于 0';
    if(row.kind==='end'&&v!=null)ends.push({at:row.station,to:v,k});
    if(['outer','inner'].includes(row.kind)&&v!=null)walls.push({row,v,k});
    if(part.brokenOuter&&row.kind==='side'&&({round:'later',offset:'mill',original:'cast'})[plan.outline]!==pick.mode)
      e[k]='请与上方的外形处理方式保持一致';
    if(part.brokenOuter&&row.kind==='outer'&&row.partial&&row.diameter===part.maxDia){
      const main=limits.get('outside');
      if(main&&main.v!==v)e[k]='同一断续外圆必须使用一致的直径';
      if(plan.outline==='original'&&pick.mode!=='cast'||['round','offset'].includes(plan.outline)&&pick.mode!=='rough')e[k]='请与上方外形处理方式保持一致';
      limits.set('outside',{v});
    }
    if(['rough','mill','exact','straight','laser'].includes(pick.mode))done++;
  }
  for(const s of stepPlan(part,plan)){
    if([s.drop,s.join].some(id=>plan.picks[id]?.mode!=='later'))
      e['face'+s.drop]=s.label+'，请刷新后重新核对';
  }
  if(!done)e.picks='至少要指定一个本序实际加工面';
  for(const x of ends)for(const y of ends)if(x.at<y.at&&x.to>y.to)
    e[x.k]='留量使台阶次序反转，请核对相邻端面或将小台阶留到后序';
  for(const x of walls)for(const y of walls){
    if(x.row.kind!=='inner'||y.row.kind!=='outer'||!x.row.span||!y.row.span)continue;
    if(Math.min(x.row.span[1],y.row.span[1])-Math.max(x.row.span[0],y.row.span[0])>.001&&x.v>=y.v)
      e[x.k]='内孔与外圆相交，请核对加工面';
  }
  if(part.hints.length&&plan.reviewed!==true)e.reviewed='请逐项核对资料提示';
  if(typeof plan.reviewed!=='boolean'||plan.confirmed!==true)e.confirmed='请确认本件的基准、加工范围和余量';
  return e;
}
export function flankSize(part,plan){
  if(!part.brokenOuter||!['original','offset'].includes(plan.outline))return [];
  return [...axes].filter(k=>k!==part.axis).map(k=>{
    const list=part.rows.filter(r=>r.kind==='side'&&r.normal===k).map(r=>target(r,plan.picks[r.id])).filter(Number.isFinite);
    return list.length>=2?round(Math.max(...list)-Math.min(...list)):null;
  }).filter(Number.isFinite);
}
export function outlineSize(part,spec,plan) {
  if(isPlate(spec))return part.extent.filter((_,i)=>axes[i]!==part.axis).concat([spec.stock?+spec.stock:'板厚待定']).join(' × ');
  const read=kind=>part.rows.filter(r=>r.kind===kind).map(r=>target(r,plan.picks[r.id])).filter(Number.isFinite);
  const ends=read('end');
  const out=read('outer').concat(part.rows.filter(r=>r.kind==='taper'&&!r.inside).map(r=>target(r,plan.picks[r.id])).filter(Number.isFinite));
  const sides=flankSize(part,plan);
  return [(ends.length>=2?(spec.type==='disc'||spec.type==='turn'&&part.extent[axes.indexOf(part.axis)]<=part.maxDia?'总厚 ':'总长 ')+round(Math.max(...ends)-Math.min(...ends)):''),
    sides.length===2?'平面外形 '+sides.join(' × '):out.length?'最大外圆 Φ'+Math.max(...out):''].filter(Boolean).join(' · ');
}

export function suggest(part) {
  if(part.spec.type==='fixture')return fixturePlan(part);
  const s=part.spec,req=part.request,plate=isPlate(s),p=newPlan(part,s);
  if(plate)p.origin='--';
  if(!plate){
    p.radius=s.heat==='temper'?'R3':'keep';
    const ends=part.rows.filter(r=>r.kind==='end'&&r.boundary).sort((a,b)=>a.station-b.station||b.area-a.area);
    if(ends.length)p.datum=String(ends[0].id);
  }
  for(const row of part.rows){
    let {mode,allow}=proposed(row,s,p);
    if(!plate){
      const kind=row.kind==='taper'?(row.inside?'inner':'outer'):row.kind;
      if(['inner','outer','end'].includes(kind)&&!req.surfaces.includes(kind)) {
        mode=kind==='inner'&&s.blank!=='casting'?'later':'cast';allow='';
      }
      if(row.kind==='fillet'&&row.radius<3){mode='later';allow='';}
      const override=part.faceRules?.[row.id]??req.bySurface?.[kind];
      if(['outer','inner','end'].includes(kind)){
        if(override==='exact'){mode='exact';allow='';}
        else if(override==='skip'){mode=row.kind==='end'&&row.boundary?'cast':'later';allow='';}
        else if(override||req.surfaces.includes(kind)){
          mode=row.kind==='taper'?'straight':'rough';
          allow=String(override||s[kind]);
        }
      }
      if(row.kind==='inner'&&mode==='rough'&&row.diameter<=2*Number(allow)) {mode='later';allow='';}
    }else{
      mode=row.kind==='skin'?'stock':row.kind==='detail'||row.kind==='hole'&&part.holes==='later'?'later':'laser';
      allow='';
    }
    p.picks[row.id]={mode,allow};
  }
  p.reviewed=!part.hints.length;
  return applySteps(part,p);
}
