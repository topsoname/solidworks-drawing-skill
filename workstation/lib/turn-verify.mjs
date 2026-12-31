import {turningCuts} from '../public/plan.mjs';
import {check} from './access.mjs';

const near=(a,b)=>Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<.002;
const linear=d=>!d.override&&!d.dangling&&!d.parenthesized&&[2,11,12].includes(d.dim_type)&&
  !/<MOD-DIAM>|[ΦφØ⌀]/iu.test((d.display||[]).join(''));
const normalText=m=>(m.note||m.display?.join('')||'').normalize('NFKC').replace(/\s/g,'');

// Do not prescribe a layout. A direct baseline, opposing depth, or equivalent
// dimension chain must still connect the measured end stations.
function linkedStations(cuts,dimensions){
  const stations=[...new Set(cuts.map(e=>e.mm))].sort((a,b)=>a-b);
  const lengths=dimensions.filter(linear).map(d=>d.model_mm),linked=new Set([stations[0]]);
  for(let n=0;n<stations.length;n++){
    const size=linked.size;
    for(const b of stations){
      if(linked.has(b))continue;
      for(const a of linked){
        const i=lengths.findIndex(x=>near(x,Math.abs(a-b)));
        if(i<0)continue;
        // A single dimension cannot independently locate two equal spans.
        lengths.splice(i,1);linked.add(b);break;
      }
    }
    if(size===linked.size)break;
  }
  return cuts.filter(e=>!linked.has(e.mm));
}

function matchesGeometry(profile,scan){
  const ends=profile.cuts.filter(c=>c.kind==='end'),lands=profile.lands;
  const lo=Math.min(...ends.map(e=>e.mm)),hi=Math.max(...ends.map(e=>e.mm));
  for(const g of scan.model.cylindrical_axes){
    const k='XYZ'.indexOf(g.axis),sides=[0,1,2].filter(i=>i!==k);
    if(k<0||!near(scan.bounds[k+3]-scan.bounds[k],hi-lo))continue;
    const planes=scan.model.planes.filter(p=>p.axis===g.axis);
    const walls=g.walls.filter(w=>w.complete!==false);
    if(lands.length!==walls.length||g.walls.length!==walls.length)continue;
    for(const dir of [1,-1]){
      const map=t=>scan.bounds[k]+(dir===1?t-lo:hi-t);
      if(!ends.every(e=>planes.some(p=>p.sign===e.sign*dir&&near(p.station,map(e.mm)))))continue;
      const used=new Set(),rounds=new Set();
      const all=lands.every(l=>{
        const span=l.span.map(map).sort((a,b)=>a-b);
        // A straight portion can stop short only at a tangent root radius
        // measured on this same axis, wall and shoulder.
        const found=walls.filter(w=>!used.has(w)&&w.side===l.kind&&near(w.diameter,l.diameter)&&
          w.span[0]>=span[0]-.002&&w.span[1]<=span[1]+.002);
        if(found.length!==1)return false;
        const w=found[0];used.add(w);
        return span.every((z,i)=>{
          const stop=w.span[i],radius=Math.abs(stop-z);
          if(near(stop,z))return true;
          const major=w.diameter/2+(l.kind==='inner'?-1:1)*radius;
          const arc=scan.faces.find(f=>{
            if(f.code[0]!==4005||!f.rev||f.props?.length!==8||rounds.has(f))return false;
            const v=f.props,b=f.code[2];
            return near(v[k],stop)&&near(v[6],major)&&near(v[7],radius)&&
              near(Math.abs(v[k+3]),1000)&&sides.every((j,u)=>near(v[j],g.center[u]))&&
              near(b[k],Math.min(z,stop))&&near(b[k+3],Math.max(z,stop));
          });
          if(arc)rounds.add(arc);
          return !!arc;
        });
      });
      if(all)return {axis:g.axis,direction:dir,rounds:[...rounds].map(f=>f.props[7])};
    }
  }
}

function verifyRounds(radii,scan,dimensions,review){
  for(const r of new Set(radii)){
    const count=radii.filter(v=>near(v,r)).length;
    const general=scan.finished.marks.some(m=>m.kind===6&&
      new RegExp('(?:未注|其余|全部|均为)[^。；;]{0,12}R'+String(r).replace('.','\\.')+'(?![.0-9])','i').test(normalText(m)));
    if(general)continue;
    const same=dimensions.filter(d=>d.dim_type===5&&near(d.model_mm,r)&&!d.parenthesized&&!d.dangling&&!d.override);
    const quantities=same.map(m=>normalText(m).match(/(?:(\d+)[×xX*−–—-])?R(\d+(?:\.\d+)?)/i))
      .filter(a=>a&&near(Number(a[2]),r)).map(a=>Number(a[1]||1));
    if(!quantities.length&&(same.length||scan.finished.marks.some(m=>m.kind===6&&/圆角|圆弧|倒圆/.test(normalText(m))))){
      review.push('核对 R'+r+' 的统一说明与代表弧');continue;
    }
    check(quantities.length>0,'本序实测有圆角 R'+r+'，请核对代表弧与原生半径尺寸');
    const stated=quantities.reduce((n,q)=>n+q,0);
    if(stated!==count)review.push('实测 R'+r+' 有 '+count+' 处，复核合标范围及通用说明');
  }
}

export function checkTurnProfile(job,scan,dimensions,included){
  const profile=turningCuts(job.part,job.plan);
  if(!profile?.lands)return;
  const review=[];
  const fit=matchesGeometry(profile,scan);
  const axes=scan.model.cylindrical_axes;
  // Do not fail on a representation outside the supported profile (e.g.
  // extra flats, a chamfer, a partial cylinder or a secondary axis).
  if(!fit&&(axes.length!==1||axes[0].walls.some(w=>w.complete===false)||
    scan.faces.some(f=>![4001,4002,4005].includes(f.code?.[0]))))
    return {review:['非单一完整回转轮廓，按工位复核的轴截面、孔深和图面判断']};
  check(fit,'本序实测台肩位置、孔深或圆柱段与确认轮廓不一致，请对照内外台阶、合并面和后序槽');
  for(const d of new Set(profile.lands.map(w=>w.diameter)))
    check(included(d,true),'本序实测 Φ'+d+' 缺少关联直径尺寸');
  const ends=profile.cuts.filter(c=>c.kind==='end');
  const missing=linkedStations(ends,dimensions);
  if(missing.length){
    const why='请核对轴向尺寸链，面 '+missing.map(c=>c.face+'（距基准 '+c.fromDatum+' mm）').join('、');
    const marks=dimensions.filter(linear);
    if(marks.length>=ends.length-1||dimensions.some(d=>d.parenthesized||![2,5,6,11,12].includes(d.dim_type))||
      marks.some(d=>/[×Xx=]/.test(normalText(d))))review.push(why);
    else check(false,why);
  }
  verifyRounds(fit.rounds,scan,dimensions,review);
  return {...fit,landCount:profile.lands.length,stationCount:ends.length,review};
}
