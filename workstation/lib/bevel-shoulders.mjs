import {smallStepLimit} from '../public/instructions.mjs';
import {round} from '../public/spec.mjs';

const near=(x,y)=>Math.abs(x-y)<.002;
const single=set=>set.size===1?[...set][0]:null;

// A shallow height can be taken up entirely by a chamfer. Prove that the
// two turned lands share its two circular rims, even if drilling has split
// the cone. Never join two faces just because their boxes or heights agree.
export function bevelShoulders(part,buf,ranges,k){
  const result=part.shoulders.filter(s=>!s.sloped);
  const candidates=part.rows.filter(r=>{
    if(r.kind!=='bevel'||r.rimDiameters?.length!==2||r.span?.length!==2)return false;
    const [a,b]=r.span,[d,e]=r.rimDiameters;
    return a<b&&b-a<=smallStepLimit+1e-8&&Math.min(d,e)>0&&
      Math.abs(d-e)/2<=smallStepLimit+1e-8&&near(b-a,Math.abs(d-e)/2);
  });
  if(!candidates.length)return result;
  const edges=new Map();
  function walk(row,fn){
    const range=ranges.get(row.id);
    if(!range)return;
    for(let t=range[0];t<range[1];t+=36){
      for(let j=0;j<3;j++){
        const a=t+12*j,b=t+12*((j+1)%3);
        const z=buf.readFloatLE(a+4*k);
        if(!near(z,buf.readFloatLE(b+4*k)))continue;
        const u=buf.toString('hex',a,a+12),v=buf.toString('hex',b,b+12);
        if(u!==v)fn(z,u<v?u+v:v+u);
      }
    }
  }
  const matches=new Map();
  for(const r of candidates){
    const sides=[new Set(),new Set()];
    matches.set(r,sides);
    walk(r,(z,key)=>{
      const i=r.span.findIndex(x=>near(x,z));
      if(i!==-1)edges.set(key,sides[i]);
    });
  }
  for(const r of part.rows){
    if(!['inner','outer','end'].includes(r.kind))continue;
    walk(r,(_,key)=>edges.get(key)?.add(r));
  }
  const groups=new Map();
  for(const r of candidates){
    const [left,right]=matches.get(r).map(single);
    if(!left||!right||left===right||left.kind!==right.kind)continue;
    const [a,b]=r.span,[d,e]=r.rimDiameters;
    const sense=Math.sign(d-e)*(r.inside?-1:1);
    const axial=left.kind==='end';
    if(axial){
      if(!near(left.station,a)||!near(right.station,b)||left.sign!==sense||right.sign!==sense)continue;
    }else if(left.kind!==(r.inside?'inner':'outer')||!near(left.span?.[1],a)||
             !near(right.span?.[0],b)||!near(left.diameter,d)||!near(right.diameter,e))continue;
    const [keep,drop]=((sense===1)===axial)?[right,left]:[left,right];
    if(drop.boundary||result.some(s=>s.drop===drop.id||s.keep===drop.id||s.drop===keep.id))continue;
    const key=[keep.id,drop.id,a,b,d,e].join('/');
    if(!groups.has(key))groups.set(key,{kind:axial?'axial':'radial',sloped:true,
      height:round(axial?b-a:Math.abs(d-e)/2),keep:keep.id,drop:drop.id,join:r.id,joins:[]});
    groups.get(key).joins.push(r.id);
  }
  // Do not choose a neighbour on behalf of ambiguous, branching geometry.
  const out=[...groups.values()];
  return result.concat(out.filter(x=>!out.some(y=>x!==y&&(x.drop===y.drop||x.keep===y.drop||x.drop===y.keep))));
}
