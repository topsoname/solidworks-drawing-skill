import {axes} from '../public/spec.mjs';
import {stepPlan,target} from '../public/plan.mjs';
import {check} from './access.mjs';

const close=(a,b)=>Math.abs(a-b)<.002;
const crosses=(w,z)=>w.span[0]<z-.0001&&z<w.span[1]-.0001;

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
        if(s.kind==='radial'){
          // Require a continuous land across the former shoulder. A diameter
          // elsewhere on the same axis is insufficient.
          const station=map(join.station+join.sign*Number(part.spec.end||0));
          const inside=map((drop.span[0]+drop.span[1])/2);
          return group.walls.some(w=>w.side===keep.kind&&close(w.diameter,measure(keep))&&
            crosses(w,station)&&crosses(w,inside));
        }
        const z=map(measure(keep)),normal=keep.sign*dir;
        const expected=join.diameter+(join.kind==='outer'?2:-2)*Number(part.spec[join.kind]||0);
        const lip=scan.model.planes.filter(p=>p.axis===group.axis&&p.sign===normal&&close(p.station,z));
        if(!lip.length)return false;
        const shortWall=group.walls.some(w=>w.side===join.kind&&close(w.diameter,expected)&&
          close(w.span[normal>0?1:0],z));
        if(shortWall)return false;
        if(join.kind==='inner')return group.walls.some(w=>w.side==='inner'&&w.diameter<expected&&
          close(w.span[normal>0?1:0],z))||!group.walls.some(w=>w.side==='inner'&&close(w.span[normal>0?1:0],z));
        return lip.some(p=>{
          const box=faces.get(p.face)?.code?.[2];
          return box&&across.every((i,j)=>Math.max(group.center[j]-box[i],box[i+3]-group.center[j])>expected/2+.0001);
        });
      });
    });
  });
  check(ok,'粗车模型仍有小台阶或留料面未连续，请核对'+steps.map(s=>s.label).join('、'));
}
