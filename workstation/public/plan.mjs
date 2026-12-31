import {stockIssue} from './blank-info.mjs';
import {fixturePlan,fixtureErrors} from './fixture.mjs';
import {smallStepLimit} from './instructions.mjs';
import {surfaceNames} from './process-intent.mjs';
import {plateAllowance} from './operation-scope.mjs';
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
// A diameter difference includes both sides. Signed end stations do not.
const perSide=x=>Math.round(x*100000)/100000;
function stepStock(keep,drop,pick){
  const radial=keep.kind!=='end';
  const factor=radial?(keep.kind==='inner'?-2:2):keep.sign;
  const retainedFinishMm=radial?keep.diameter:keep.station;
  const deferredFinishMm=radial?drop.diameter:drop.station;
  const roughMm=target(keep,pick);
  return {
    direction:radial?(factor<0?'id':'od'):(factor<0?'left':'right'),
    retainedFinishMm,deferredFinishMm,roughMm,normalPerSideMm:Number(pick.allow),
    extraFromStepMm:perSide((retainedFinishMm-deferredFinishMm)/factor),
    remainingPerSideMm:perSide((roughMm-deferredFinishMm)/factor)
  };
}
// Original model IDs stay unchanged. The job and the final review always use
// the same retained surface and all the fragments of a deferred transition.
export const transitionIds=s=>s.joins?.length?s.joins:[s.join];
export const deferredIds=s=>[s.drop,...transitionIds(s)];
export function stepPlan(part,plan) {
  if(!part.shoulders?.length||isPlate(part.spec)||part.spec.type==='fixture')return [];
  const rows=new Map(part.rows.map(r=>[r.id,r])),picks=plan.picks;
  // Do not silently turn a specified diameter or a manually changed cut into a deferred face.
  const mayDefer=id=>{
    const pick=picks[id],rule=part.faceRules?.[id];
    if(pick?.decided)return false;
    if(rule!=null&&rule!=='skip')return false;
    if(pick?.mode==='later')return true;
    return pick?.mode==='rough'&&Number(pick.allow)===Number(amount(rows.get(id),part.spec));
  };
  const eligible=part.shoulders.filter(s=>s.height>0&&s.height<=smallStepLimit&&
    ['rough','later'].includes(picks[s.keep]?.mode)&&deferredIds(s).every(mayDefer));
  const result=[],deferred=new Set(),redirect=new Map();
  for(const s of eligible){
    // A very short neck can itself be the wall of a radial change. Do not
    // remove the land that is carrying an earlier merge.
    if(deferredIds(s).some(id=>deferred.has(id))||result.some(q=>transitionIds(s).includes(q.keep)))continue;
    if(deferred.has(s.keep)&&!redirect.has(s.keep))continue;
    for(const id of deferredIds(s))deferred.add(id);
    redirect.set(s.drop,s.keep);
    result.push(s);
  }
  const planned=result.flatMap(s=>{
    let id=s.keep;
    const seen=new Set();
    while(redirect.has(id)&&!seen.has(id)){seen.add(id);id=redirect.get(id);}
    if(picks[id]?.mode!=='rough'||deferred.has(id))return [];
    const keep=rows.get(id),drop=rows.get(s.drop),to=humanTarget(keep,picks[id],part);
    const description=s.kind==='radial'?(keep.kind==='inner'?'内孔':'外圆')+'单边':'端面轴向';
    const adjacent=rows.get(s.keep);
    const finished=s.kind==='radial'?'Φ'+drop.diameter+' 和 Φ'+adjacent.diameter:
      part.axis+' = '+drop.station+' 和 '+part.axis+' = '+adjacent.station;
    const stock=stepStock(keep,drop,picks[id]);
    const label=description+'高差 '+s.height+' mm，成品 '+finished+'，粗车统一到 '+to+
      '。保留面正常单边留 '+stock.normalPerSideMm+' mm，被合并面额外留 '+stock.extraFromStepMm+
      ' mm，实际单边共 '+stock.remainingPerSideMm+' mm';
    return [{...s,keep:id,to,label,stock}];
  });
  const review=new Set(planned.filter(s=>s.stock.extraFromStepMm>smallStepLimit).map(s=>s.keep));
  for(const s of planned){
    s.stock.chainedReview=review.has(s.keep);
    if(s.stock.chainedReview)s.label+='，累计高差超过 '+smallStepLimit+' mm，出图时复核整段包容';
  }
  return planned;
}
export function applySteps(part,plan){
  for(const s of stepPlan(part,plan)){
    for(const id of deferredIds(s))plan.picks[id]={mode:'later',allow:''};
    if(deferredIds(s).includes(+plan.datum)&&plan.datum!==''){
      const r=part.rows.find(r=>r.id===s.keep);
      if(r.kind==='end')plan.datum=String(s.keep);
      else plan.datum=String(part.rows.filter(x=>x.kind==='end'&&x.boundary&&plan.picks[x.id]?.mode!=='later')
        .sort((a,b)=>a.station-b.station||b.area-a.area)[0]?.id??'');
    }
  }
  return plan;
}
// Use on initial suggestions and once on eligible, unsubmitted old defaults.
// Manual face choices after preview must not be reset at validation time.
export function applyRouteDefaults(part,plan){
  const rows=new Map(part.rows.map(r=>[r.id,r]));
  for(const g of part.turnScope?.grooves||[]){
    if(!g.later||!g.ids.every(id=>{
      const q=plan.picks[id],r=rows.get(id);
      return r&&!q?.decided&&part.faceRules?.[id]==null&&(q?.mode==='later'||
        (q?.mode==='rough'&&+q.allow===+amount(r,part.spec)));
    })||g.ids.includes(+plan.datum)&&plan.datum!=='')continue;
    for(const id of g.ids)plan.picks[id]={mode:'later',allow:''};
  }
  return plan;
}

// Reconstruct only a plain coaxial section whose turned walls form unique
// continuous chains. Blind cups, tapers, flats and special cuts keep their
// individual feature checks. A cut with no ordered neighbour is not a chain.
function orderedLands(part,plan,cuts){
  if(part.brokenOuter||part.rows.some(r=>{
    const q=plan.picks[r.id];
    return q?.mode!=='later'&&(!['rough','exact'].includes(q?.mode)||!['inner','outer','end'].includes(r.kind));
  }))return;
  const rows=new Map(part.rows.map(r=>[r.id+1,r])),source=c=>rows.get(c.face);
  const ends=cuts.filter(c=>c.kind==='end');
  if(ends.some(e=>!source(e).radialBand))return;
  const boundary=ends.filter(c=>source(c).boundary).sort((a,b)=>a.mm-b.mm);
  if(boundary.length!==2||boundary[0].sign!==-1||boundary[1].sign!==1||!boundary.some(c=>c.face===+plan.datum+1))return;
  const linked=new Set(boundary),lands=[];
  for(const kind of ['outer','inner']){
    const seq=cuts.filter(c=>c.kind===kind);
    if(!seq.length||seq.some(c=>source(c).span?.length!==2))return;
    seq.sort((a,b)=>source(a).span[0]-source(b).span[0]);
    let start=boundary[0].mm;
    for(const [i,x] of seq.entries()){
      const y=seq[i+1];
      if(y&&x.mm===y.mm)continue;
      let finish=boundary[1].mm;
      if(y){
        const a=source(x),b=source(y);
        const sign=Math.sign(x.mm-y.mm)*(kind==='outer'?1:-1);
        const common=ends.filter(c=>!source(c).boundary&&c.sign===sign&&
          source(c).station>=a.span[1]-.002&&source(c).station<=b.span[0]+.002&&
          source(c).radialBand[0]<Math.max(a.diameter,b.diameter)/2&&
          source(c).radialBand[1]>Math.min(a.diameter,b.diameter)/2);
        if(common.length!==1||linked.has(common[0]))return;
        linked.add(common[0]);finish=common[0].mm;
      }
      if(!(finish>start))return;
      lands.push({kind,diameter:x.mm,span:[start,finish]});
      start=finish;
    }
  }
  if(linked.size!==ends.length||lands.length!==ends.length)return;
  for(const a of lands.filter(x=>x.kind==='inner'))for(const b of lands.filter(x=>x.kind==='outer')){
    if(Math.min(a.span[1],b.span[1])>Math.max(a.span[0],b.span[0])&&a.diameter>=b.diameter)return;
  }
  return lands;
}
// One plan description for submission, the station packet and acceptance.
export function turningCuts(part,plan){
  if(!part.turnScope)return;
  const pick=r=>plan.picks[r.id];
  const datum=part.rows.find(r=>String(r.id)===plan.datum&&r.kind==='end');
  const origin=datum&&target(datum,pick(datum));
  const cuts=part.rows.flatMap(r=>{
    if(!['outer','inner','end','taper'].includes(r.kind)||!['rough','straight','exact'].includes(pick(r)?.mode))return [];
    const mm=target(r,pick(r));
    if(!Number.isFinite(mm))return [];
    return [{face:r.id+1,kind:r.kind==='taper'?r.inside?'inner':'outer':r.kind,mm,
      ...(r.kind==='end'?{sign:r.sign,...(Number.isFinite(origin)?{fromDatum:round(Math.abs(mm-origin))}:{})}:{})}];
  });
  const grooves=(part.turnScope.grooves||[]).map(g=>{
    const later=g.ids.every(id=>plan.picks[id]?.mode==='later');
    return {faces:g.ids.map(v=>v+1),diameter:g.diameter,width:g.width,later,
      ...(later&&g.basis?{basis:g.basis}:{}),label:'Φ'+g.diameter+' 环槽'+(later?'留后序':'按逐面要求')+
        (later&&g.basis?'（'+g.basis+'）':'')};
  });
  const list=k=>[...new Set(cuts.filter(c=>c.kind===k).map(c=>c.mm))].sort((a,b)=>a-b);
  const outer=list('outer'),inner=list('inner');
  const lands=orderedLands(part,plan,cuts);
  return {version:1,datumFace:datum?datum.id+1:null,origin,cuts,outer,inner,grooves,...(lands?{lands}:{})};
}

export function roughnessLabel(spec){
  const label=(k,v)=>'Ra'+(spec.raLimits?.[k]?'≤':' ')+v;
  const items=Object.entries(spec.raBySurface||{}).map(([k,v])=>surfaceNames[k]+label(k,v));
  if(spec.ra)items.push((items.length?'其余加工面':'')+label('all',spec.ra));
  return items.join('、');
}

// One-based face numbers everywhere outside the editor. Keep the initial
// proposal separate: a submitter may have deliberately changed one cut.
export function plateCuts(part,plan){
  if(!isPlate(part.spec))return;
  const holes=[],cutFaces=[],deferFaces=[];
  for(const r of part.rows){
    const mode=plan.picks[r.id]?.mode,face=r.id+1;
    if(mode==='laser')cutFaces.push(face);
    if(mode==='later')deferFaces.push(face);
    if(r.kind==='hole')holes.push({face,diameter:r.diameter,center:r.center,mode});
  }
  const cut=holes.filter(h=>h.mode==='laser').length;
  const later=holes.filter(h=>h.mode==='later').length,pending=holes.length-cut-later;
  const summary=holes.length?'普通通孔 '+holes.length+' 个，本序切割 '+cut+' 个，留后序 '+later+' 个'+(pending?'，待选 '+pending+' 个':''):'无普通通孔';
  return {version:1,axis:part.axis,thickness:+part.spec.stock,cutFaces,deferFaces,holes,summary};
}
export function choiceIssue(part,plan,id){
  const need=part.intent?.pending?.[id],q=plan?.picks?.[id];
  if(need&&(!q?.mode||q.decided!==true||need.conflictingRules&&(!['laser','later'].includes(q.mode)||q.allow!=='')))
    return '面 '+(+id+1)+' · '+need.why+'，请在下方选择加工方式';
}
export function scopeIssue(part,plan){
  if(isPlate(part.spec)){
    const error=plateAllowance(part.request?.text||part.brief||'');
    if(error)return error;
  }
  for(const id of Object.keys(part.intent?.pending||{})){
    const issue=choiceIssue(part,plan,id);
    if(issue)return issue;
  }
}
// Every final cut carries one effective basis. Omitted surfaces and explicit
// choices also retain the rule(s) that did not apply to them.
export function decisionTrace(part,plan){
  if(!part.intent)return;
  const {sources,excluded,pending,rules}=part.intent;
  const initial=suggest(part),steps=new Set(stepPlan(part,plan).flatMap(deferredIds));
  const grooves=new Set((part.turnScope?.grooves||[]).filter(g=>g.later).flatMap(g=>g.ids));
  return {version:part.intentVersion,rules,decisions:part.rows.map(r=>{
    const id=r.id,q=plan.picks[id],auto=initial.picks[id],ref=sources[id],need=pending[id];
    const manual=need||q.mode!==auto.mode||Number(q.allow)!==Number(auto.allow);
    const reason=manual?'manual':steps.has(id)?'step':grooves.has(id)&&q.mode==='later'?'groove':
      part.blankFacts?.finishedIds?.includes(id)&&q.mode==='cast'?'incoming':ref?'explicit':'default';
    return {face:id+1,reason,...(ref?{rule:ref}:{}),
      ...(need?.conflictingRules?{conflictingRules:need.conflictingRules}:need?{clarified:need.id}:{}),
      ...(excluded[id]?.length?{excludedBy:excluded[id]}:{}),mode:q.mode,allowance:q.allow===''?null:+q.allow};
  })};
}
export function processOrder(part,plan){
  const issue=scopeIssue(part,plan);
  if(issue)throw Error(issue);
  const spec=part.spec,confirmed={...spec},plate=plateCuts(part,plan);
  const amounts={outer:new Set(),inner:new Set(),end:new Set()};
  const faces=part.rows.map(r=>{
    const q=plan.picks[r.id],group=r.kind==='taper'?r.inside?'inner':'outer':r.kind;
    if(!plate&&Object.hasOwn(amounts,group)&&q.mode!=='later')
      amounts[group].add(usesStock(q.mode)?String(+q.allow):q.mode);
    return {face:r.id+1,kind:r.kind,name:r.title,location:r.label,action:methods[q.mode],
      allowance:q.allow===''?null:+q.allow,target:humanTarget(r,q,part),mode:q.mode};
  });
  if(plate){
    const modes=new Set(plate.holes.map(h=>h.mode));
    confirmed.holes=modes.size===1?modes.has('laser')?'through':'later':'select';
  }else{
    // Never hand a default allowance to the worker for an exact, omitted
    // or mixed family. In those cases only the face entries can describe it.
    for(const [kind,vals] of Object.entries(amounts)){
      // Legacy structured records can be partial extracts. Preserve their
      // original family settings when they contain no rows for that family.
      if(!part.intentVersion&&!part.request?.text&&!part.rows.some(r=>r.kind===kind||r.kind==='taper'&&
          (r.inside?'inner':'outer')===kind))continue;
      const [v]=vals;
      if(vals.size===1&&Number.isFinite(+v))confirmed[kind]=v;
      else delete confirmed[kind];
    }
  }
  const interpretation=decisionTrace(part,plan);
  return {confirmed,faces,...(interpretation?{interpretation}:{}),...(plate?{plate}:{}),...(part.turnScope?{turning:turningCuts(part,plan)}:{})};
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
// Opposing inner and outer shoulders may pass each other in projection.
// Exempt only proven disjoint rings, including room for radial stock on
// both sides. Same-facing steps still have to preserve their axial order.
function separateShoulders(a,b,radialStock){
  if(a.sign!==1||b.sign!==-1||a.boundary||b.boundary)return false;
  const valid=r=>Array.isArray(r)&&r.length===2&&r.every(Number.isFinite)&&r[0]>=0&&r[1]>r[0];
  const x=a.radialBand,y=b.radialBand;
  return valid(x)&&valid(y)&&Math.max(x[0]-y[1],y[0]-x[1])>2*radialStock+.001;
}
export function planErrors(plan,part,spec) {
  if(spec.type==='fixture')return fixtureErrors(plan,part);
  const e={},plate=isPlate(spec);
  if(part.block.length)e.source=part.block.join('。');
  const scope=scopeIssue(part,plan);
  if(scope)e.scope=scope;
  if(!plan||typeof plan!=='object'||!plan.picks||Array.isArray(plan.picks))return {...e,picks:'请选择每个面的加工方式'};
  if(Object.keys(plan).some(k=>!['picks','datum','outline','origin','radius','confirmed','reviewed','blankConfirmed'].includes(k))||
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
  let done=0,radialStock=0;
  const ends=[],walls=[],limits=new Map();
  for(const row of part.rows) {
    const k='face'+row.id,pick=plan.picks[row.id];
    const issue=choiceIssue(part,plan,row.id);
    if(issue){e[k]=issue;continue;}
    if(!pick||typeof pick!=='object'||Object.keys(pick).some(k=>!['mode','allow'].includes(k)&&
        !(k==='decided'&&part.intent?.pending?.[row.id]&&pick.decided===true))||!choices(row,spec).includes(pick.mode)){
      e[k]='请指定加工方式';continue;
    }
    if(usesStock(pick.mode)){
      if(!numeric(pick.allow,.0001,1000)){e[k]='单边余量必须大于 0';continue;}
    }else if(pick.allow!=='')e[k]='该加工方式不填写余量';
    const v=target(row,pick);
    if(['outer','inner','taper'].includes(row.kind)&&v!=null&&v<=0)e[k]='留量过大，粗加工孔径应大于 0';
    if(row.kind==='end'&&v!=null)ends.push({row,at:row.station,to:v,k});
    if(['inner','outer','taper'].includes(row.kind)&&usesStock(pick.mode))
      radialStock=Math.max(radialStock,Number(pick.allow));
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
    if(s.kind==='radial')radialStock=Math.max(radialStock,s.stock.remainingPerSideMm);
    if(deferredIds(s).some(id=>plan.picks[id]?.mode!=='later'))
      e['face'+s.drop]=s.label+'，请刷新后重新核对';
  }
  if(!plate&&part.blankFacts){
    const shortage=stockIssue(part,plan,target);
    if(shortage)e.blankInfo=shortage;
  }
  if(part.request?.blankMode&&plan.blankConfirmed!==true)e.blankConfirmed='请单独勾选确认毛坯情况';
  if(!done)e.picks='至少要指定一个本序实际加工面';
  for(const x of ends)for(const y of ends)if(x.at<y.at&&x.to>y.to&&!separateShoulders(x.row,y.row,radialStock))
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
    if(part.brokenOuter&&part.turnScope?.roundFirst)p.outline='round';
    const ends=part.rows.filter(r=>r.kind==='end'&&r.boundary).sort((a,b)=>a.station-b.station||b.area-a.area);
    if(ends.length)p.datum=String(ends[0].id);
  }
  for(const row of part.rows){
    let {mode,allow}=proposed(row,s,p);
    if(!plate){
      const kind=row.kind==='taper'?(row.inside?'inner':'outer'):row.kind;
      if(['inner','outer','end'].includes(kind)&&!req.surfaces.includes(kind)) {
        mode=kind==='inner'?'later':'cast';allow='';
      }
      if(row.kind==='fillet'&&row.radius<3){mode='later';allow='';}
      const override=part.faceRules?.[row.id]??req.bySurface?.[kind];
      if(['outer','inner','end'].includes(kind)){
        if(override==='exact'){mode='exact';allow='';}
        else if(override==='cast'||override==='skip'){
          mode=override==='cast'||row.kind==='end'&&row.boundary?'cast':'later';allow='';
        }
        else if(override||req.surfaces.includes(kind)){
          mode=row.kind==='taper'?'straight':'rough';
          allow=String(override||s[kind]);
        }
      }
      if(row.kind==='inner'&&mode==='rough'&&row.diameter<=2*Number(allow)&&part.faceRules?.[row.id]==null){
        mode='later';allow='';
      }
      if(part.blankFacts?.finishedIds?.includes(row.id)&&part.faceRules?.[row.id]==null){
        mode='cast';allow='';
      }
    }else{
      mode=row.kind==='skin'?'stock':row.kind==='detail'?'later':
        part.faceRules?.[row.id]??part.plateRules?.[row.kind]??(row.kind==='hole'?part.holes||'laser':'laser');
      allow='';
    }
    p.picks[row.id]={mode,allow};
  }
  p.reviewed=!part.hints.length;
  for(const id of Object.keys(part.intent?.pending||{}))p.picks[id]={mode:'',allow:''};
  return applySteps(part,applyRouteDefaults(part,p));
}
