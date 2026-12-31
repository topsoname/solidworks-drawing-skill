import {isPlate,blanks} from '../public/spec.mjs';
import {blankFacts,stockIssue} from '../public/blank-info.mjs';
import {suggest,target} from '../public/plan.mjs';
import {verifiedIncoming} from './history-pack.mjs';

const steel=m=>/^(?:Q(?:195|215|235|275|345|355)|[1-8]\d(?:#|钢|Cr|Mn|Ni|Si|Mo|$)|GCr|T(?:8|10)|Cr|[0-9]*[A-Z]*不锈钢)/i.test(m);
const cast=m=>/^(?:HT|QT|ZG)/i.test(m);
function cardShape(text){
  // No later step, heading size, arbitrary card prose or finished OD here.
  const body=String(text).normalize('NFKC').replace(/\s/g,'')
    .replace(/^(外协下料|下料|毛坯型号|毛坯尺寸|来料)[:：]?/,'').split(/[;。,]/u)[0];
  if(!body||/加工至|粗加|留量|余量|到位|已加工|切到|成品|见光|改用|毛坯孔/.test(body))return {};
  const f=blankFacts(body.replace(/^(圆钢|棒料|钢管|管料|连铸料)[:]/,'$1'));
  if(f.conflict)return {};
  if(!f.kind&&f.outerMm)f.kind=f.throughMm?'tube':'round';
  return f;
}
function candidate(part,history){
  const material=part.spec.material||'';
  const initial=history.map(h=>({level:h.level,f:cardShape(h.operation)}))
    .filter(({f})=>f.kind&&blanks[f.kind]&&!(cast(material)&&['tube','bar','forging'].includes(f.kind))&&
      !(steel(material)&&f.kind==='casting'));
  for(const level of [0,1,2]){
    const choices=initial.filter(x=>x.level===level);
    if(!choices.length)continue;
    const set=new Set(choices.map(x=>x.f.kind));
    if(set.size!==1)break;
    const f=choices[0].f;
    const basis=['同号同版下料工步','同号历版来料形式','同系列同材质来料形式'][level];
    // Only the matching revision can supply actual numeric stock sizes.
    const fixed=level===0&&f.outerMm&&f.lengthMm&&
      choices.every(c=>['outerMm','throughMm','lengthMm'].every(k=>c.f[k]===f[k]));
    if(f.kind==='tube'&&!f.throughMm)continue;
    if(f.throughMm&&(!fixed||!part.rows.some(r=>r.kind==='inner'&&!r.partial)))continue;
    if(fixed){
      const test={...part,blankFacts:f};
      if(stockIssue(test,suggest(test),target))continue;
      return {facts:f,basis};
    }
    return {facts:{kind:f.kind},basis};
  }
  // A proposed form for the submitter to confirm. Never fabricate purchased
  // dimensions, a retained surface, a cast pilot, or an available inventory.
  const kind=cast(material)?'casting':steel(material)?'bar':'round';
  return {facts:{kind},basis:'按材质和回转外形建议'};
}
export function setBlankSummary(part,history=[],plateBasis=''){
  const mode=part?.request?.blankMode;
  if(!mode||part.invalid||part.spec.type==='fixture')return part;
  const s=part.spec,m=s.material||'材质待核';
  if(isPlate(s)){
    const adopted=s.stock?m+' 板材，厚 '+s.stock+' mm':m+' 板材，板厚待核';
    const reason=mode==='custom'?'自行指定':plateBasis||part.stockBasis||(+part.request.stock>0?'按本件工艺要求':'按含调整量成品厚度选档');
    part.blankSummary=adopted+'（'+reason+'）';
    return part;
  }
  if(mode==='custom'){
    part.blankSummary=m+' · '+part.request.blankInfo;
    return part;
  }
  const {facts,basis}=candidate(part,history);
  s.blank=facts.kind;
  part.blankFacts=facts;
  const size=facts.outerMm?' Φ'+facts.outerMm+(facts.throughMm?' × Φ'+facts.throughMm:'')+' × '+facts.lengthMm+' mm':'';
  const note=facts.throughMm?'管料内孔已贯通，料长不作单件长度':'未指定已有孔或已到位面';
  part.blankSummary=m+' '+blanks[s.blank]+size+'（'+basis+'）。'+note+'。';
  return part;
}
export async function resolveStock(cfg,part){
  if(part?.request?.blankMode!=='default'||part.invalid||isPlate(part.spec)||part.spec.type==='fixture')return part;
  let records=[];
  try{records=await verifiedIncoming(cfg,part);}catch{/* evidence lookup is not a form requirement */}
  return records.length?setBlankSummary(part,records):part;
}
