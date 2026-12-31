// Only main-axis walls and end faces classified by the part reader are eligible.
// A short cylinder alone is not a shallow step (e.g. a thin flange or a groove).
import {smallStepLimit} from '../public/instructions.mjs';
import {axes,round} from '../public/spec.mjs';

const near=(a,b)=>Math.abs(a-b)<.001;
const small=h=>h>0 && h<=smallStepLimit+1e-8;
const unique=items=>items.length===1?items[0]:null;
const fullTurn=2*Math.PI;
const sameArea=(a,b)=>b>0&&Math.abs(a-b)<Math.max(.03,b*1e-6);
const arcCos=x=>Math.acos(Math.max(-1,Math.min(1,x)));

// Area of a circular opening inside the concentric disk of radius R.
function cutArea(R,{d,r}){
  if(d>=R+r)return 0;
  if(d<=Math.abs(R-r))return Math.PI*Math.min(R,r)**2;
  const angle=arcCos((R*R+d*d-r*r)/(2*R*d));
  return R*R*angle+r*r*arcCos((r*r+d*d-R*R)/(2*r*d))-d*R*Math.sin(angle);
}

// For a chamfered or interrupted transition, check that the *inner* rim
// of the wider plane is the proposed circle. A box only gives the outer rim.
function annulusFits(plane,inner,outer,holes){
  let area=Math.PI*(outer**2-inner**2);
  for(const h of holes){
    const z=plane.station-plane.sign*.0001;
    if(h.a<z&&z<h.b)area-=cutArea(outer,h)-cutArea(inner,h);
  }
  return sameArea(plane.area,area);
}

// Parallel holes split a turned wall into disconnected cylindrical faces.
// Subtract their angular windows and match EACH remaining arc to a distinct
// native patch by span, area and extrema. Never infer a ring by diameter alone.
function fitsPieces(pieces,holes,raw,k,across,center){
  const {diameter,span:[a,b],kind}=pieces[0],radius=diameter/2;
  if(pieces.length<2||!pieces.every(w=>w.partial))return false;
  const cuts=[];
  for(const {x,y,r,d,a:start,b:end} of holes){
    if(start>a+.001||end<b-.001||Math.abs(radius-d)>=r||d+radius<=r)continue;
    const mid=Math.atan2(y,x),angle=arcCos((radius**2+d**2-r**2)/(2*radius*d));
    cuts.push({mid,angle});
  }
  if(cuts.length!==pieces.length)return false;
  cuts.sort((x,y)=>x.mid-y.mid);
  const left=new Set(pieces);
  for(const [i,cut] of cuts.entries()){
    const next=cuts[(i+1)%cuts.length];
    const lo=cut.mid+cut.angle,hi=next.mid-next.angle+(i===cuts.length-1?fullTurn:0);
    if(!(hi>lo))return false;
    const angles=[lo,hi];
    for(let j=Math.ceil(lo/(Math.PI/2));j*Math.PI/2<hi;j++)angles.push(j*Math.PI/2);
    const limits=across.map((_,j)=>{
      const coords=angles.map(t=>center[j]+radius*(j?Math.sin(t):Math.cos(t)));
      return [Math.min(...coords),Math.max(...coords)];
    });
    const patch=unique([...left].filter(w=>{
      const f=raw.get(w.id),box=f?.code[2],p=f?.props;
      return f?.code[0]===4002&&f.rev===(kind==='inner')&&near(Math.abs(p?.[k+3]),1000)&&
        near(p[6],radius)&&near(box[k],a)&&near(box[k+3],b)&&sameArea(f.code[1],radius*(hi-lo)*(b-a))&&
        across.every((q,j)=>near(p[q],center[j])&&near(box[q],limits[j][0])&&near(box[q+3],limits[j][1]));
    }));
    if(!patch)return false;
    left.delete(patch);
  }
  return true;
}

export function roughShoulders(rows,faces,axis,center) {
  const k=axes.indexOf(axis),across=[0,1,2].filter(i=>i!==k);
  const raw=new Map(faces.map(f=>[f.j,f]));
  const holes=[],bevels=[];
  for(const row of rows){
    if(row.kind!=='hole'&&row.kind!=='bevel')continue;
    const f=raw.get(row.id),p=f?.props,box=f?.code[2];
    if(!box||!near(Math.abs(p?.[k+3]),1000)||!across.every(i=>near(p[i+3],0)))continue;
    const [x,y]=across.map((i,j)=>p[i]-center[j]),d=Math.hypot(x,y),r=p[6];
    const a=box[k],b=box[k+3];
    if(row.kind==='hole'&&f.code[0]===4002&&f.rev&&d>.001&&r>0)
      holes.push({x,y,d,r,a,b});
    if(row.kind!=='bevel'||d>.001||f.code[0]!==4003||p.length!==8||!(b>a))continue;
    const at=z=>r-(z-p[k])*Math.sign(p[k+3])*Math.tan(p[7]/1000);
    const ra=at(a),rb=at(b),outer=Math.max(ra,rb);
    if(Math.min(ra,rb)<=0||!near(Math.abs(ra-rb),b-a)||
      !across.every((i,j)=>near(center[j]-box[i],outer)&&near(box[i+3]-center[j],outer))||
      !sameArea(f.code[1],Math.PI*(ra+rb)*Math.hypot(b-a,ra-rb)))continue;
    bevels.push({id:row.id,inside:f.rev,a,b,ra,rb});
  }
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
  const groups=new Map();
  for(const w of rows){
    if(!['inner','outer'].includes(w.kind)||w.span?.length!==2||!small(w.span[1]-w.span[0]))continue;
    const key=[w.kind,w.diameter,...w.span].join('/');
    if(!groups.has(key))groups.set(key,[]);
    groups.get(key).push(w);
  }
  for(const pieces of groups.values()){
    pieces.sort((x,y)=>x.id-y.id);
    const wall=pieces[0];
    const r=wall.diameter/2,[a,b]=wall.span;
    if((pieces.length>1||wall.partial)&&!fitsPieces(pieces,holes,raw,k,across,center))continue;
    for(const sign of [-1,1]){
      const rim=(dir,equal)=>{
        const positive=dir>0,z=positive?b:a,edges=[{z,r}];
        for(const c of bevels){
          if(c.inside!==(wall.kind==='inner')||!near(positive?c.a:c.b,z)||!near(positive?c.ra:c.rb,r))continue;
          const radius=positive?c.rb:c.ra;
          if(equal?radius<r:radius>r)edges.push({z:positive?c.b:c.a,r:radius,id:c.id});
        }
        return unique(edges.flatMap(edge=>ends.filter(p=>p.sign===sign&&near(p.station,edge.z)&&
          (equal?near(limits.get(p.id),edge.r):limits.get(p.id)>edge.r+.0001)).map(p=>({p,edge}))));
      };
      const keep=rim(sign,wall.kind==='outer'),drop=rim(-sign,wall.kind==='inner');
      if(!keep||!drop||drop.p.boundary)continue;
      const height=sign*(keep.p.station-drop.p.station);
      if(!small(height))continue;
      const joins=pieces.map(q=>q.id);
      for(const x of [keep,drop])if(x.edge.id!=null)joins.push(x.edge.id);
      const wide=wall.kind==='inner'?keep:drop;
      if(joins.length>1&&!annulusFits(wide.p,wide.edge.r,limits.get(wide.p.id),holes))continue;
      steps.push({kind:'axial',height:round(height),keep:keep.p.id,drop:drop.p.id,join:wall.id,
        ...(joins.length>1?{joins}:{})});
    }
  }
  return steps;
}
