// Radius checks for explicitly retained, coaxial, right-angle fillets only.
// The scan has no dimension-to-edge ids. Never certify a leader from its text.
import {check} from './access.mjs';
import {target} from '../public/plan.mjs';
const near=(a,b)=>Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<.002;
const area=(a,b)=>Number.isFinite(a)&&Math.abs(a-b)<Math.max(.03,1e-6*b);
const axisOf=a=>'XYZ'.indexOf(a);
const transverse=k=>[0,1,2].filter(i=>i!==k);
const mm=n=>Math.round(n*10000)/10000;
const torusArea=(major,r,side)=>2*Math.PI*r*(major*Math.PI/2+(side==='inner'?r:-r));
const annulus=(a,b)=>Math.PI*Math.abs(a*a-b*b);
const signSide=side=>side==='outer'?1:-1;
function onAxis(props,k,center){
  return props?.length===8&&center?.length===2&&near(Math.abs(props[k+3]),1000)&&
    transverse(k).every((i,j)=>near(props[i],center[j])&&near(props[i+3],0));
}
// An intact concave quarter-torus must end on a straight wall and a real
// annular seat. Calculate the full step height BEFORE subtracting the radius.
function expected(row,part,picks){
  const r=row.radius,src=row.roundSource,k=axisOf(part.axis);
  if(!(r>0)||k<0)return;
  if(src&&(!src.rev||!onAxis(src.props,k,part.center)||!near(src.props[7],r)||
     !near(src.box?.[k+3]-src.box?.[k],r)))return;
  const known=part.rows.filter(q=>['rough','exact'].includes(picks[q.id]?.mode));
  const lands=known.filter(q=>['inner','outer'].includes(q.kind)&&q.partial===false&&q.span?.length===2);
  const matches=[];
  for(const w of lands){
    const sign=signSide(w.kind),major=w.diameter/2+sign*r;
    if(!area(row.area,torusArea(major,r,w.kind))||src&&!near(major,src.props[6]))continue;
    for(const end of known){
      if(end.kind!=='end'||end.boundary||Math.abs(end.sign)!==1)continue;
      const edge=end.sign<0?1:0,z=end.station+end.sign*r;
      if(!near(w.span[edge],z)||src&&!near(src.props[k],z))continue;
      for(const far of lands){
        if(far.kind!==w.kind||!near(far.span[1-edge],end.station)||
            sign*(far.diameter/2-major)<=0||!area(end.area,annulus(major,far.diameter/2)))continue;
        const z0=target(end,picks[end.id]),d=target(w,picks[w.id]),other=target(far,picks[far.id]);
        const height=sign*(other-d)/2;
        if(d>0&&other>0&&Number.isFinite(z0)&&height>r+.002&&d/2+sign*r>0)
          matches.push({sourceFace:row.id+1,radius:r,side:w.kind,normal:end.sign,station:z0,
            diameter:d,other,height:mm(height),width:mm(height-r),strong:!!src});
      }
    }
  }
  if(matches.length===1)return matches[0];
}
function fit(x,scan,group,map,dir){
  const k=axisOf(group.axis),normal=x.normal*dir,edge=normal<0?1:0;
  const station=map(x.station),r=x.radius,major=x.diameter/2+signSide(x.side)*r;
  const tangent=station+normal*r;
  const wall=(d,e,z)=>group.walls.some(w=>w.complete&&w.side===x.side&&near(w.diameter,d)&&near(w.span?.[e],z));
  if(!wall(x.diameter,edge,tangent)||!wall(x.other,1-edge,station))return;
  const seatArea=annulus(major,x.other/2),outside=Math.max(major,x.other/2);
  const seat=scan.model.planes.find(p=>p.axis===group.axis&&p.sign===normal&&near(p.station,station)&&
      area(p.area_mm2,seatArea)&&scan.faces.some(f=>f.j===p.face&&f.code?.[0]===4001&&area(f.code[1],seatArea)&&
      transverse(k).every((i,j)=>near(f.code[2]?.[i],group.center[j]-outside)&&near(f.code[2]?.[i+3],group.center[j]+outside))));
  if(!seat)return;
  const f=scan.faces.find(f=>f.code?.[0]===4005&&f.rev&&onAxis(f.props,k,group.center)&&
      near(f.props[7],r)&&near(f.props[6],major)&&near(f.props[k],tangent)&&
      near(f.code[2]?.[k],Math.min(station,tangent))&&near(f.code[2]?.[k+3],Math.max(station,tangent))&&
      area(f.code[1],torusArea(major,r,x.side)));
  if(f)return {...x,outputFace:f.j+1,seatFace:seat.face+1,outputStation:mm(station),axis:group.axis};
}
function registrations(part,picks,scan){
  const bounds=scan.bounds;
  if(bounds?.length!==6||!Array.isArray(scan.model?.planes))return [];
  const ends=part.rows.filter(r=>r.kind==='end'&&r.boundary&&['rough','exact'].includes(picks[r.id]?.mode));
  const edge=sign=>[...new Set(ends.filter(e=>e.sign===sign).map(e=>target(e,picks[e.id])))];
  const left=edge(-1),right=edge(1),lo=left[0],hi=right[0];
  if(left.length!==1||right.length!==1||!Number.isFinite(lo)||!Number.isFinite(hi)||lo>=hi)return [];
  return (scan.model.cylindrical_axes||[]).flatMap(g=>{
    const k=axisOf(g.axis);
    if(k<0||!near(bounds[k+3]-bounds[k],hi-lo)||!g.walls?.length)return [];
    return [1,-1].map(dir=>({g,dir,map:z=>bounds[k]+(dir===1?z-lo:hi-z)}));
  });
}
function marksFor(r,dimensions,scan,out){
  const marks=scan.finished?.marks;
  const same=dimensions.filter(d=>d.dim_type===5&&near(d.model_mm,r)&&!d.dangling&&!d.override);
  if(same.some(d=>/R\s*\d/i.test((d.display||[]).join(''))&&!d.parenthesized))return;
  if(!Array.isArray(marks)||!marks.length||!dimensions.length||same.length||
      marks.filter(m=>m.kind===4).length!==dimensions.length||
      marks.some(m=>m.kind===6&&/圆角|倒圆|圆弧|[RＲ]\s*[\d０-９]/iu.test(m.note||''))){
    out.review.push('核对 R'+r+' 的合标范围、统一说明和箭头实际落点。');
  }else check(false,'保留圆角 R'+r+' 缺少原生半径标注，请核对代表弧及合标范围');
}
export function checkRoughRadii(job,scan,dimensions=[]){
  const out={checked:0,review:[],lands:[]};
  const part=job?.part,picks=job?.plan?.picks;
  if(!part?.rows||!picks||['plate','fixture'].includes(job.spec?.type))return out;
  const rows=part.rows.filter(r=>r.kind==='fillet'&&r.radius>0&&picks[r.id]?.mode==='radius');
  if(!rows.length)return out;
  const cases=rows.map(row=>expected(row,part,picks));
  const source=cases.filter(Boolean).sort((a,b)=>Number(b.strong)-Number(a.strong));
  rows.forEach((r,i)=>{
    if(!cases[i])out.review.push('核对源面 '+(r.id+1)+' 的 R'+r.radius+'、相邻实壁和止靠面。');
  });
  if(!source.length)return out;
  const faces=scan?.faces||[],model=scan?.model;
  const aligned=registrations(part,picks,scan||{});
  if(!aligned.length||!faces.length){
    out.review.push('缺少统一轴向配准依据，请核实保留圆角两侧的实壁和端面。');
    return out;
  }
  const complete=model.face_count===faces.length&&new Set(faces.map(f=>f.j)).size===faces.length&&
    faces.every(f=>[4001,4002,4005].includes(f.code?.[0])&&Number.isFinite(f.code[1])&&
      f.code[2]?.length===6&&f.code[2].every(Number.isFinite)&&
      (f.code[0]!==4005||f.props?.length===8&&f.props.every(Number.isFinite)&&typeof f.rev==='boolean'))&&
    model.planes.every(p=>Number.isFinite(p.area_mm2)&&Number.isFinite(p.station)&&Math.abs(p.sign)===1)&&
    model.planes.length===faces.filter(f=>f.code[0]===4001).length&&
    model.cylindrical_axes.length===1&&model.cylindrical_axes[0].center?.length===2&&
    model.cylindrical_axes[0].walls.every(w=>w.complete===true&&Number.isFinite(w.diameter)&&
      w.span?.length===2&&w.span.every(Number.isFinite))&&
    model.cylindrical_axes[0].walls.length===faces.filter(f=>f.code[0]===4002).length;
  const choices=aligned.map(({g,dir,map})=>source.map(x=>fit(x,scan,g,map,dir)));
  const score=hits=>hits.reduce((n,h)=>n+(h?.strong?source.length+1:h?1:0),0);
  const best=choices.sort((a,b)=>score(b)-score(a))[0];
  const seen=new Set(),radii=new Set();
  for(const [i,x] of source.entries()){
    const hit=best[i];
    if(!hit||seen.has(hit.outputFace)){
      const why='R'+x.radius+' 对应 Φ'+x.diameter+' 与 Φ'+x.other+'，请核对圆角、相切直壁及 '+x.width+' mm 实平面';
      check(!(complete&&x.strong),why);
      out.review.push(why);
      continue;
    }
    seen.add(hit.outputFace);
    out.lands.push(hit);
    if(hit.strong&&complete)radii.add(x.radius);
    else out.review.push('R'+x.radius+' 局部几何吻合，请核实源面和图面标注。');
  }
  for(const r of radii)marksFor(r,dimensions,scan,out);
  out.checked=out.lands.filter(h=>h.strong&&complete).length;
  return out;
}
