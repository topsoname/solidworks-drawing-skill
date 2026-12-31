import {check} from './access.mjs';
import {plateCuts,roughnessLabel} from '../public/plan.mjs';

const close=(a,b)=>Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<.002;
const transverse=axis=>[0,1,2].filter(i=>'XYZ'[i]!==axis);
const key=(p,d)=>[...p,d].map(x=>+x.toFixed(4));
const show=n=>Number(n.toFixed(4));

// Work in plate coordinates, not the model's world coordinates. A fresh
// blank can have a different origin, thickness axis and viewing direction.
function patternFits(wanted,measured,src,target,across){
  const ab=transverse(src.axis),srcLo=ab.map(i=>src.bounds[i]);
  const size=ab.map(i=>src.extent[i]);
  for(const flip of [false,true]){
    const dest=flip?[...across].reverse():across;
    if(!dest.every((d,i)=>close(target.bounds[d+3]-target.bounds[d],size[i])))continue;
    for(const sx of [-1,1])for(const sy of [-1,1]){
      const rest=measured.map(h=>key(dest.map(j=>h.center[across.indexOf(j)]-target.bounds[j]),h.diameter));
      const ok=wanted.every(h=>{
        const v=key(h.center.map((x,j)=>[sx,sy][j]===1?x-srcLo[j]:size[j]-(x-srcLo[j])),h.diameter);
        const pos=rest.findIndex(p=>v.every((n,k)=>close(n,p[k])));
        if(pos<0)return false;
        rest.splice(pos,1);return true;
      });
      if(ok&&!rest.length)return true;
    }
  }
  return false;
}
function readHoles(scan,i){
  // A slot end is a partial cylinder even if R is half the hole diameter.
  // Do not count it or an off-axis tapped pilot as a through hole.
  const measured=[];
  for(const group of scan.model.cylindrical_axes||[]){
    if(group.axis!=='XYZ'[i])continue;
    for(const wall of group.walls){
      if(wall.side!=='inner'||!wall.complete||!close(wall.span?.[0],scan.bounds[i])||
          !close(wall.span?.[1],scan.bounds[i+3]))continue;
      measured.push({center:group.center,diameter:wall.diameter});
    }
  }
  return measured;
}
const az=hs=>hs.map(h=>h.diameter).sort((a,b)=>a-b);
function compareCounts(want,found){
  const [a,b]=[az(want),az(found)];
  return a.length===b.length&&a.every((d,j)=>close(d,b[j]));
}

// A plate cut is an ordinary through hole. A reference, a bare diameter or a
// note cannot cover it. The native reader reports Hole Callout values in metres.
const through=/通孔|贯穿|贯通|THRU|THROUGH/;
const holeLabel=/^(?:(\d+)[×X*−–—-])?(?:<MOD-DIAM>|[ΦØ⌀])(\d+(?:\.\d+)?)(?:通孔|完全贯穿|贯穿|贯通|THRU(?:ALL)?|THROUGH(?:ALL)?)$/;

// Use the reopened model frame. Both end rims belong to the same through wall.
// A grouped dimension proves its own attachment, not all members of the group.
function attachedHole(d,diameter,fit,bounds){
  const rim=d.plateRim;
  if(!fit||!d.sheet||!d.view||!d.name||!rim)return;
  const {center,axis,radius,sweep}=rim,i=fit.i;
  if(![center,axis].every(v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite))||
     !Number.isFinite(sweep)||Math.abs(sweep-2*Math.PI)>1e-6||
     !Number.isFinite(radius)||!close(radius*2,diameter)||
     !axis.every((n,j)=>Math.abs(Math.abs(n)-Number(i===j))<1e-6)||
     !(close(center[i],bounds[i])||close(center[i],bounds[i+3])))return;
  const across=transverse('XYZ'[i]);
  const candidates=fit.holes.filter(h=>close(h.diameter,radius*2)&&h.center?.length===2&&
    across.every((j,k)=>close(h.center[k],center[j])));
  if(candidates.length===1)return candidates[0];
}

function verifyHoleCounts(wanted,dims,included,fit,bounds){
  const groups=[];
  for(const diameter of az(wanted)){
    let group=groups.at(-1);
    if(!group||!close(group.diameter,diameter)){
      group={diameter,expected:0,stated:0};
      groups.push(group);
    }
    group.expected++;
  }
  const seen=new Set(),anchors=[],byHole=new Map();
  for(const d of dims){
    const label=(d.display||[]).join('').normalize('NFKC').replace(/\s/g,'').toUpperCase();
    if(d.parenthesized||/^\([^()]+\)$/.test(label))continue;
    if(!d.hole_callout&&!through.test(label))continue;
    const match=label.match(holeLabel);
    check(match,'下料图须明确标注本序通孔的数量、直径和贯穿条件，请核对 '+label);
    const count=Number(match[1]??1),diameter=Number(match[2]);
    const primary=Number.isFinite(d.primary_si)?d.primary_si*1000:NaN;
    const linked=d.model_mm??(d.hole_callout?primary:NaN);
    check(!d.dangling&&!d.override&&!d.unmeasured&&(d.dim_type===undefined||d.dim_type===6)&&
      close(linked,diameter)&&(d.hole_callout||included(linked,true))&&
      (d.primary_si===undefined||close(primary,diameter)&&close(primary,linked)),
      '通孔标注 '+label+' 与关联直径不一致或未有效关联');
    // Identical text on two separate dimensions can describe two different groups.
    const id=d.name?JSON.stringify([d.sheet,d.view,d.name]):d;
    check(!seen.has(id),'同一通孔标注重复计入，请核对 '+label);
    seen.add(id);
    const matches=groups.filter(g=>close(g.diameter,diameter)&&close(g.diameter,linked));
    check(matches.length===1,'通孔标注 '+label+' 无法对应唯一本序孔径，留后序的孔不进入本次下料图');
    check(Number.isSafeInteger(count)&&count>0,'通孔数量不符，请核对 '+label);
    matches[0].stated+=count;
    const hole=attachedHole(d,diameter,fit,bounds);
    const {sheet,view,name}=d;
    if(hole){
      // Both projections resolve to the same wall object in this one reopened
      // model. Sheet/view identify the annotation, not another physical hole.
      const prior=byHole.get(hole);
      if(prior){
        const where=prior.sheet===sheet&&prior.view===view?'':sheet+' / '+view+' / ';
        check(false,prior.sheet+' / '+prior.view+' 的通孔标注 '+prior.name+' 与 '+where+name+
          ' 重复挂接同一孔，Φ'+show(hole.diameter)+' 模型孔心 ('+hole.center.join(', ')+')，请核对引线落点');
      }
      byHole.set(hole,{sheet,view,name});
    }
    anchors.push({sheet,view,name,count,center:hole?.center??null});
  }
  for(const {diameter,expected,stated} of groups){
    check(stated===expected,'图上通孔标注与本序切割数量不符，Φ'+show(diameter)+
      ' 应标 '+expected+' 个，实际标注 '+stated+' 个');
  }
  const checked=anchors.filter(a=>a.center).length;
  const scope=anchors.length?'通孔引线落点已核实 '+checked+'/'+anchors.length+' 条。'+
    (checked<anchors.length?'其余标注仅核对直径和数量，请人工核对引线落点及跨视图重复标注。':'')+
    (anchors.some(a=>a.count>1)?'请人工确认合注中未被引线直接指到的孔属于哪一组。':''):
    '本序没有需要核对的通孔引线。';
  return {holeCoverage:groups,holeAnchors:{checked,total:anchors.length,scope,anchors}};
}

export function verifyPlate(job,scan,dims,included){
  const p=job.part,plan=plateCuts(p,job.plan);
  const wanted=plan.holes.filter(h=>h.mode==='laser');
  const axes=[0,1,2].filter(i=>close(scan.bounds[i+3]-scan.bounds[i],plan.thickness));
  const fits=axes.map(i=>({i,holes:readHoles(scan,i)})).filter(a=>compareCounts(wanted,a.holes));
  check(fits.length>0,plan.summary+'。复开实测的通孔孔径或数量与逐面工单不一致，请按本序加工面修正，后序孔留实');
  const valid=h=>h.center?.length===2&&h.center.every(Number.isFinite);
  const matching=fits.filter(({i,holes})=>!wanted.length||!p.bounds||!wanted.every(valid)||!holes.every(valid)||
    patternFits(wanted,holes,p,scan,transverse('XYZ'[i])));
  const [fit]=matching;
  check(fit,'下料通孔的孔心位置与本件确认范围不一致，请从同一定位基准核对');
  const coverage=verifyHoleCounts(wanted,dims,included,matching.length===1?fit:null,scan.bounds);
  return {axis:'XYZ'[fit.i],measured:fit.holes,summary:plan.summary,...coverage};
}

function grades(records){
  const result=new Set();
  for(const r of records){
    if(r.symbol===2)continue;
    for(const text of r.display||[]){
      const match=String(text).normalize('NFKC').replace(/\s/g,'').match(/^(?:Ra)?(?:max|≤|<=)?(\d+(?:\.\d+)?)(?:[μu]m)?$/i);
      if(match&&+match[1]>0)result.add(+match[1]);
    }
  }
  return [...result];
}
export function verifyFinish(job,scan){
  const s=job.spec;
  if(!s.ra)return;
  const general=grades(scan.sheets.flatMap(page=>[...page.sheetFinish||[],...page.formatFinish||[]]));
  const local=grades(scan.finished.marks.filter(m=>m.kind===7&&!m.dangling));
  const expected=roughnessLabel(s);
  const out={expected,general,local};
  // Some formats carry conventional geometry instead of an API-readable
  // finish symbol. A missing API value alone is not proof of a wrong grade.
  if(!general.length&&!local.length)return {...out,review:'工位复开目检图框和加工面符号，确认 '+expected};
  const bySurface=Object.values(s.raBySurface||{}).map(Number);
  const values=[...general,...local];
  if(general.length)check(general.includes(+s.ra),'复开图框粗糙度与确认要求不符，应为 '+expected);
  if(!general.length&&!bySurface.length)
    check(values.includes(+s.ra),'复开粗糙度与确认要求不符，应为 '+expected);
  if(bySurface.length)check(bySurface.every(n=>values.includes(n)),'复开未见指定加工面的粗糙度值，请核对 '+expected);
  return out;
}
