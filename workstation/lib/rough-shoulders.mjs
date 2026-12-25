// Only main-axis walls and end faces classified by the part reader are eligible.
// A short cylinder alone is not a shallow step (e.g. a thin flange or a groove).
import {smallStepLimit} from '../public/instructions.mjs';
import {axes,round} from '../public/spec.mjs';

const near=(a,b)=>Math.abs(a-b)<.001;
const small=h=>h>0 && h<=smallStepLimit+1e-8;
const unique=items=>items.length===1?items[0]:null;

export function roughShoulders(rows,faces,axis,center) {
  const across=[0,1,2].filter(i=>i!==axes.indexOf(axis));
  const limits=new Map();
  for(const f of faces){
    const box=f.code[2];
    if(!box||f.code[0]!==4001)continue;
    const reach=across.flatMap((k,i)=>[center[i]-box[k],box[k+3]-center[i]]);
    if(near(Math.min(...reach),Math.max(...reach)))limits.set(f.j,Math.max(...reach));
  }
  const walls=rows.filter(r=>['inner','outer'].includes(r.kind)&&!r.partial&&r.span?.length===2);
  const ends=rows.filter(r=>r.kind==='end'&&limits.has(r.id));
  const steps=[];
  // Match the two coaxial lands through the actual annular shoulder.
  for(const left of walls){
    const y=left.span[1],outside=left.kind==='outer';
    const right=unique(walls.filter(w=>w!==left&&w.kind===left.kind&&near(w.span[0],y)));
    if(!right)continue;
    const dr=(left.diameter-right.diameter)/2;
    if(!small(Math.abs(dr)))continue;
    const sign=Math.sign(dr)*(outside?1:-1);
    const shoulder=unique(ends.filter(p=>!p.boundary&&p.sign===sign&&near(p.station,y)&&
      near(limits.get(p.id),Math.max(left.diameter,right.diameter)/2)));
    if(!shoulder)continue;
    const [keep,drop]=sign>0?[left,right]:[right,left];
    steps.push({kind:'radial',height:round(Math.abs(dr)),keep:keep.id,drop:drop.id,join:shoulder.id});
  }
  // An axial recess has two faces pointing in the SAME direction connected
  // by the short cylindrical wall. Keep the face furthest out in that direction.
  for(const wall of walls){
    const r=wall.diameter/2,[a,b]=wall.span;
    if(!small(b-a))continue;
    for(const sign of [-1,1]){
      const rim=(pos,equal)=>unique(ends.filter(p=>p.sign===sign&&near(p.station,pos)&&
        (equal?near(limits.get(p.id),r):limits.get(p.id)>r+.0001)));
      const keep=rim(sign>0?b:a,wall.kind==='outer');
      const drop=rim(sign>0?a:b,wall.kind==='inner');
      if(!keep||!drop||drop.boundary)continue;
      steps.push({kind:'axial',height:round(b-a),keep:keep.id,drop:drop.id,join:wall.id});
    }
  }
  return steps;
}
