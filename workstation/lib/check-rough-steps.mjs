import {axes} from '../public/spec.mjs';
import {stepPlan,target,deferredIds} from '../public/plan.mjs';
import {check} from './access.mjs';

const close=(a,b)=>Math.abs(a-b)<.002;
const crosses=(w,z)=>w.span[0]<z-.0001&&z<w.span[1]-.0001;

// Recompute from the measured land, in the original datum system. No nominal allowance
// is applied to a deleted transition. It has no cut and therefore no rough size.
function stockMatches(s,keep,drop,measured){
  const radial=s.kind==='radial';
  const side=radial?(keep.kind==='inner'?-.5:.5):keep.sign;
  const retained=radial?keep.diameter:keep.station,deferred=radial?drop.diameter:drop.station;
  if(keep.kind!==drop.kind||(!radial&&drop.sign!==keep.sign))return false;
  const normal=(measured-retained)*side,remaining=(measured-deferred)*side;
  return close(measured,s.stock.roughMm)&&close(normal,s.stock.normalPerSideMm)&&
    close(remaining,s.stock.remainingPerSideMm)&&close(remaining-normal,s.stock.extraFromStepMm)&&
    s.stock.extraFromStepMm>0;
}

// A root radius can end the flat exactly at the former short wall. Only
// extend the verified seat through a real concave quarter torus tangent
// to both this plane and the retained, correctly sized cylindrical wall.
function roundedSeat(part,plan,scan,group,keep,join,z,normal,inner,outer){
  if(plan.radius!=='R3'||keep.boundary)return false;
  const side=join.kind==='inner'?-1:1,major=side<0?outer:inner;
  const radius=3,wall=major-side*radius,r=join.diameter/2;
  if(!(wall>0&&(r-major)*side<.002&&(r-wall)*side>.002))return false;
  const edge=normal>0?0:1,tangent=z+normal*radius;
  if(!part.rows.some(w=>w.kind===join.kind&&!w.partial&&close(w.span?.[keep.sign>0?0:1],keep.station)&&
       close(target(w,plan.picks[w.id]),2*wall)))return false;
  if(!group.walls.some(w=>w.side===join.kind&&w.complete&&close(w.diameter,2*wall)&&
       close(w.span?.[edge],tangent)&&normal*(w.span[1-edge]-tangent)>.002))return false;
  const k=axes.indexOf(group.axis),across=[0,1,2].filter(i=>i!==k);
  const area=2*Math.PI*radius*(major*Math.PI/2-side*radius),reach=Math.max(major,wall);
  return scan.faces.some(f=>{
    const p=f.props,b=f.code?.[2];
    return f.code?.[0]===4005&&f.rev&&p?.length===8&&b&&close(p[7],radius)&&close(p[6],major)&&
      close(p[k],tangent)&&close(Math.abs(p[k+3]),1000)&&
      close(b[k],Math.min(z,tangent))&&close(b[k+3],Math.max(z,tangent))&&
      Math.abs(f.code[1]-area)<Math.max(.03,area*1e-6)&&across.every((i,j)=>
        close(p[i],group.center[j])&&close(p[i+3],0)&&
        close(b[i],group.center[j]-reach)&&close(b[i+3],group.center[j]+reach));
  });
}

// The worker may revolve around a different axis or reverse/move the origin.
// All the retained lands and end faces must agree under ONE registration.
export function checkRoughSteps(part,plan,scan,required) {
  const steps=stepPlan(part,plan);
  if(!steps.length)return;
  const rows=new Map(part.rows.map(r=>[r.id,r]));
  const measure=r=>target(r,plan.picks[r.id]);
  const ends=part.rows.filter(r=>r.kind==='end'&&r.boundary).map(measure).filter(Number.isFinite);
  check(ends.length>=2,'小台阶合并后需用两端面核实总长');
  const lo=Math.min(...ends),hi=Math.max(...ends);
  const faces=new Map((scan.faces||[]).map(f=>[f.j,f]));
  const ok=scan.model.cylindrical_axes.some(group=>{
    const k=axes.indexOf(group.axis);
    if(k<0||!close(scan.bounds[k+3]-scan.bounds[k],hi-lo))return false;
    if(!required.every(r=>group.walls.some(w=>w.side===r.side&&close(w.diameter,r.diameter))))return false;
    const across=[0,1,2].filter(i=>i!==k);
    return [1,-1].some(dir=>{
      const map=z=>scan.bounds[k]+(dir===1?z-lo:hi-z);
      return steps.every(s=>{
        const keep=rows.get(s.keep),drop=rows.get(s.drop),join=rows.get(s.join);
        if(deferredIds(s).some(id=>plan.picks[id]?.mode!=='later'))return false;
        if(s.kind==='radial'){
          // Require a continuous land across the former shoulder. A diameter
          // elsewhere on the same axis is insufficient.
          const station=map(s.sloped?(join.span[0]+join.span[1])/2:join.station);
          const inside=map((drop.span[0]+drop.span[1])/2);
          const retained=map((keep.span[0]+keep.span[1])/2);
          return group.walls.some(w=>w.side===keep.kind&&w.complete!==false&&
            stockMatches(s,keep,drop,w.diameter)&&crosses(w,station)&&crosses(w,inside)&&crosses(w,retained));
        }
        const z=map(measure(keep)),normal=keep.sign*dir;
        const lip=scan.model.planes.filter(p=>p.axis===group.axis&&p.sign===normal&&close(p.station,z));
        return lip.some(p=>{
          const station=(dir===1?lo:hi)+dir*(p.station-scan.bounds[k]);
          if(!stockMatches(s,keep,drop,station))return false;
          const code=faces.get(p.face)?.code,box=code?.[2];
          if(!box)return false;
          const reach=across.flatMap((i,j)=>[group.center[j]-box[i],box[i+3]-group.center[j]]);
          const outer=Math.min(...reach);
          if(!close(outer,Math.max(...reach)))return false;
          const area=p.area_mm2??code[1];
          const inner=area>0?Math.sqrt(Math.max(0,outer*outer-area/Math.PI)):0;
          if(s.sloped){
            const radii=join.rimDiameters.map(d=>d/2);
            return inner+.0001<Math.min(...radii)&&Math.max(...radii)<outer-.0001;
          }
          const r=join.diameter/2;
          // The same physical ring must cover both sides of the deleted step.
          if(!(inner+.0001<r&&r<outer-.0001)&&!(area>0&&roundedSeat(part,plan,scan,group,keep,join,z,normal,inner,outer)))return false;
          // An incorrectly retained shallow step can be offset by the allowance
          // and appear just inside the old radius. Its wall is still not one
          // of the diameters retained in the plan.
          if(s.joins?.length&&group.walls.some(w=>w.side===join.kind&&
            close(w.span[normal>0?1:0],z)&&close(w.diameter/2,join.kind==='inner'?inner:outer)&&
            !part.rows.some(x=>x.kind===join.kind&&close(measure(x),w.diameter))))return false;
          return !group.walls.some(w=>w.side===join.kind&&close(w.span[normal>0?1:0],z)&&
            w.diameter/2>inner+.002&&w.diameter/2<outer-.002);
        });
      });
    });
  });
  check(ok,'粗车模型仍有小台阶或留料面未连续，请核对'+steps.map(s=>s.label).join('、'));
}
