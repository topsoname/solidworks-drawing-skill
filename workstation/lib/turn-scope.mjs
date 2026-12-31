import {matchingTurnOps} from './history-pack.mjs';
import {round} from '../public/spec.mjs';

const near=(a,b,t=.002)=>Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<t;
const only=a=>a.length===1?a[0]:null;
const diameters=t=>[...t.normalize('NFKC').matchAll(/[φΦØ⌀]\s*(\d+(?:\.\d+)?)/gu)].map(m=>+m[1]);

// Closed OD grooves have two opposing cheeks and equal lands on both sides.
// A short neck alone does not prove a groove, nor that it is a later operation.
export function closedGrooves(part){
  const axis='XYZ'.indexOf(part.axis),across=[0,1,2].filter(i=>i!==axis);
  if(axis<0||part.center?.length!==2)return [];
  const lands=part.rows.filter(r=>r.kind==='outer'&&!r.partial&&r.span?.length===2);
  const ends=part.rows.filter(r=>r.kind==='end'&&!r.boundary&&r.radialBand);
  const arcs=part.rows.filter(r=>{
    const q=r.roundSource,v=q?.props,b=q?.box;
    return r.kind==='fillet'&&v?.length===8&&b?.length===6&&near(Math.abs(v[axis+3]),1000)&&
      across.every((k,j)=>near(v[k],part.center[j])&&near(v[k+3],0))&&
      r.radius>0&&near(r.radius,v[7])&&near(b[axis+3]-b[axis],r.radius);
  });
  function side(w,dir){
    const z=w.span[dir<0?0:1],r=w.diameter/2;
    const roots=arcs.filter(t=>t.roundSource.rev===true&&near(t.roundSource.props[axis],z)&&
      near(t.roundSource.props[6],r+t.radius)&&near(t.roundSource.box[axis+(dir>0?3:0)],z+dir*t.radius));
    if(roots.length>1)return;
    const root=roots[0],delta=root?.radius||0,station=round(z+dir*delta);
    const cheek=only(ends.filter(p=>p.sign===-dir&&near(p.station,station)&&
      p.radialBand[0]<=r+delta+.003&&near(p.area,Math.PI*(p.radialBand[1]**2-(r+delta)**2),
        Math.max(.04,Math.PI*2*p.radialBand[1]*.002))));
    if(!cheek)return;
    const lips=arcs.filter(t=>t.roundSource.rev===false&&near(t.roundSource.props[axis],station+dir*t.radius)&&
      near(t.roundSource.props[6],cheek.radialBand[1],.003)&&
      near(t.roundSource.box[axis+(dir<0?3:0)],station));
    if(lips.length>1)return;
    const lip=lips[0],edge=lip?.radius||0;
    const land=only(lands.filter(x=>x!==w&&x.diameter>w.diameter&&
      near(x.span[dir<0?1:0],station+dir*edge)&&near(x.diameter/2,cheek.radialBand[1]+edge,.003)));
    if(!land)return;
    return {land,cheek,station,rounds:[root,lip].filter(Boolean)};
  }
  const result=[];
  for(const w of lands){
    const a=side(w,-1),b=side(w,1);
    if(!a||!b||a.land===b.land||!near(a.land.diameter,b.land.diameter))continue;
    const ends=[a.cheek.id,b.cheek.id],arcs=[...a.rounds,...b.rounds];
    result.push({wall:w.id,diameter:w.diameter,outer:a.land.diameter,lands:[a.land.id,b.land.id],
      ends,ids:[...ends,w.id,...arcs.map(t=>t.id)],width:round(b.station-a.station),
      span:[a.station,b.station]});
  }
  return result;
}

// A same-revision card can tell us WHICH land is turned later. Its numerical
// allowance is used solely to identify the corresponding historical diameters.
export function laterOperation(part,groove,ops){
  const rough=ops.filter(o=>/^(?:粗加|粗车|粗加工)$/.test(o.step));
  if(rough.length!==1)return;
  const first=rough[0],s=String(first.text||'').normalize('NFKC');
  const m=s.match(/单边(?:留)?\s*(\d+(?:\.\d+)?)\s*(?:mm|毫米)/i);
  if(!m||!(+m[1]>0)||/槽|例外|不含|不车/.test(s))return;
  const twice=2*Number(m[1]),ds=diameters(s);
  const has=d=>ds.some(x=>near(x,d));
  if(!has(groove.outer+twice)||has(groove.diameter)||has(groove.diameter+twice))return;
  // Cross-check the entire outside profile. Inside turning dimensions have
  // different stock directions and are never inferred from this evidence.
  const otherODs=[...new Set(part.rows.filter(r=>r.kind==='outer'&&r.id!==groove.wall).map(r=>r.diameter))];
  if(otherODs.length<2||!otherODs.every(d=>has(d+twice)))return;
  if(part.rows.filter(r=>['inner','outer'].includes(r.kind)&&near(r.diameter,groove.diameter)).length!==1)return;
  const later=ops.filter(o=>Number(o.row)>Number(first.row)&&/^(?:立车|精车|车铣|数车|车削)\d*$/.test(o.step)&&
    String(o.text||'').split(/[，,。;；]/).some(clause=>/加工|车至/.test(clause)&&/到量|到位|至图/.test(clause)&&
      !/不加工|取消|除外/.test(clause)&&diameters(clause).some(d=>near(d,groove.diameter))));
  return only(later)?.step;
}

export async function deriveTurnScope(cfg,part,lookup=matchingTurnOps){
  if(!['turn','disc','shaft'].includes(part.spec?.type)||part.invalid)return part;
  const groups=closedGrooves(part);
  const text=(part.request?.text||'').normalize('NFKC');
  const clauses=text.replace(/\s/g,'').split(/[。;，,]+/u);
  const rings=clauses.filter(s=>/环(?:形)?槽/.test(s));
  const deferRings=rings.length>0&&rings.every(s=>/^(?:等径外圆之间的|外圆|全部|所有)?环(?:形)?槽(?:均|全部)?(?:留(?:到|至)?后序|不加工|不粗车)$/.test(s));
  const sides=clauses.filter(s=>/侧平面|车整圆|车圆坯|保留原形/.test(s));
  const roundFirst=part.brokenOuter&&sides.some(s=>/^(?:有侧平面时)?(?:先|本序先|本序)?车(?:整圆|圆坯)$/.test(s))&&
    !sides.some(s=>/铣|保留原形|不车|到位|留量|不先车/.test(s));
  const explicit=text.replace(/退刀槽(?:留到后序|留后序|不加工)/g,'');
  const route=groups.length&&!/槽/.test(explicit)?await lookup(cfg,part).catch(()=>[]):[];
  for(const g of groups){
    if(g.ids.some(id=>part.faceRules?.[id]!=null||part.blankFacts?.finishedIds?.includes(id)))continue;
    if(deferRings){
      g.basis='本件要求，槽两侧均为 Φ'+g.outer;
      g.later=true;
      continue;
    }
    const op=laterOperation(part,g,route);
    if(op){
      g.basis='同号同版工艺卡的'+op+'工序加工 Φ'+g.diameter;
      g.later=true;
    }
  }
  part.turnScope={version:1,grooves:groups,...(roundFirst?{roundFirst}:{})};
  return part;
}
