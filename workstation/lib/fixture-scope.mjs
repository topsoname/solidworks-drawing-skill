// Physical entrances and operations are different sets. A second cut can remove
// the mouth of a tapped hole; the two remaining walls still form just ONE port.
const near=(x,y)=>Number.isFinite(x)&&Number.isFinite(y)&&Math.abs(x-y)<.002;
const vector=(p,n=3)=>Array.isArray(p)&&p.length===n&&p.every(Number.isFinite);
const same=(a,b)=>vector(a)&&vector(b)&&a.every((x,i)=>near(x,b[i]));
const neg=v=>v.map(x=>x===0?0:-x);
const axisOf=u=>vector(u)?u.findIndex((x,i)=>Math.abs(x)>0&&u.every((v,j)=>i===j||Math.abs(v/x)<1e-6)):-1;
const transverse=a=>[0,1,2].filter(i=>i!==a);
const onPlane=(plane,a)=>plane?.code?.[0]===4001&&axisOf(plane.props)===a&&
  near(Math.abs(plane.props[a]),1)&&near(plane.code[2][a],plane.code[2][a+3]);
const centerAt=(w,z)=>w.xyz.map((x,i)=>i===w.axis?z:x);
const roundSection=(box,xyz,r,a)=>transverse(a).every(i=>near(box[i],xyz[i]-r)&&near(box[i+3],xyz[i]+r));
const aligned=(u,v)=>u.axis===v.axis&&transverse(u.axis).every(i=>near(u.xyz[i],v.xyz[i]));

function cylinder(f,scan){
  const [kind,area,box]=f.code,q=f.props;
  if(kind!==4002||!f.rev||!vector(q,7)||!vector(box,6))return;
  const axis=axisOf(q.slice(3,6)),r=q[6],xyz=q.slice(0,3);
  if(axis<0||r<=0||!roundSection(box,xyz,r,axis))return;
  const lo=box[axis],hi=box[axis+3];
  if(hi<=lo||!near(area/(2*Math.PI*r),hi-lo))return;
  const rims=scan.bores?.[f.j];
  if(!Array.isArray(rims)||rims.length!==2||
     !rims.every(pair=>Array.isArray(pair)&&pair.length===2&&pair.includes(f.j)))return;
  const ends=rims.map(pair=>pair.find(i=>i!==f.j));
  if(ends[0]===ends[1]||ends.some(i=>!scan.faces[i]))return;
  return {id:f.j,axis,r,xyz,lo,hi,ends};
}

// Walk the walls from the real external mouth. A shoulder is shared topology,
// not merely a second circle at the same projected centre.
function trace(scan,entry,segments){
  if(!segments.length||segments.some(w=>!w))return;
  const plane=scan.faces[entry],a=segments[0].axis;
  if(!onPlane(plane,a))return;
  const normal=plane.props,depth_axis=neg(normal),sign=Math.sign(depth_axis[a]),base=plane.code[2][a];
  const start=w=>sign>0?w.lo:w.hi,end=w=>sign>0?w.hi:w.lo;
  const walls=segments.slice().sort((x,y)=>sign*(start(x)-start(y)));
  const mouth=walls[0],xyz=centerAt(mouth,base),layers=[];
  if(!near(start(mouth),base)||!transverse(a).every(i=>
    plane.code[2][i]<=xyz[i]-mouth.r+.002&&plane.code[2][i+3]>=xyz[i]+mouth.r-.002))return;
  let incoming=entry;
  for(const [i,w] of walls.entries()){
    if(!aligned(w,mouth)||!w.ends.includes(incoming))return;
    const outgoing=w.ends.find(x=>x!==incoming),next=walls[i+1];
    if(next){
      const ring=scan.faces[outgoing];
      if(!onPlane(ring,a)||!same(ring.props,normal)||!near(ring.code[2][a],end(w))||
         !near(end(w),start(next))||w.r<=next.r||!roundSection(ring.code[2],xyz,w.r,a)||
         !near(ring.code[1],Math.PI*(w.r*w.r-next.r*next.r)))return;
    }
    layers.push({face:w.id,entry:incoming,end:outgoing,d:2*w.r,from:start(w),to:end(w),
      length:+(w.hi-w.lo).toFixed(5),feature:scan.faces[w.id].ft});
    incoming=outgoing;
  }
  const last=walls.at(-1),tip=scan.faces[incoming],q=tip.props;
  const through=onPlane(tip,a)&&same(tip.props,depth_axis)&&near(tip.code[2][a],end(last));
  if(!through&&!(tip.code[0]===4003&&tip.rev&&q?.length>=7&&axisOf(q.slice(3,6))===a&&
      same(q.slice(0,3),centerAt(last,end(last)))&&near(q[6],last.r)&&tip.cone_edges===1))return;
  return {id:mouth.id,entry,normal,depth_axis,xyz,faces:layers.map(l=>l.face),layers,
    through,exit:through?incoming:null,operationIds:[]};
}

function knownPort(scan,walls,h){
  if(!Array.isArray(h.faces)||!h.faces.includes(h.id))return;
  const port=trace(scan,h.entry,h.faces.map(i=>walls.get(i)));
  if(!port||!same(port.xyz,h.xyz)||!same(port.depth_axis,h.depth_axis)||port.through!==h.through||
     (port.through&&port.exit!==h.exit)||!near(port.layers.at(-1).d,h.d))return;
  if(!h.through&&!near(port.layers.reduce((s,l)=>s+l.length,0),h.pilot))return;
  if(h.cb&&(!near(port.layers[0].d,h.cb)||!near(port.layers[0].length,h.cb_depth)))return;
  return {...port,operationIds:[h.id],thread:h.thread||null,feature:h.feature};
}

// Resolve a stepped mouth that the annotation engine put in review. This
// evidence only counts ports. It does not invent a machinable callout.
function steppedPort(scan,outer,inner,ring){
  const entry=outer.ends.find(i=>i!==ring),port=trace(scan,entry,[outer,inner]);
  if(!port||port.through||port.id!==outer.id)return;
  const drill=port.layers[1],face=scan.faces[inner.id];
  const owners=(scan.wizards||[]).filter(w=>w.feature===face.ft&&w.codes?.includes(inner.id)&&w.codes.includes(drill.end));
  if(owners.length!==1)return;
  const [w]=owners,designation=String(w.FastenerSize||'').match(/^M(\d+(?:\.\d+)?)(?:[xX×]\d+(?:\.\d+)?)?$/);
  if(!designation||!near(+designation[1],w.ThreadDiameter)||!(w.ThreadDiameter>drill.d)||
     !near(w.TapDrillDiameter,drill.d)||w.EndCondition!==0||w.ThreadEndCondition!==0||
     !(w.ThreadDepth>0&&w.ThreadDepth<=w.TapDrillDepth))return;
  const a=inner.axis,origin=inner.xyz[a];
  if((!near(origin,port.xyz[a])&&!near(origin,drill.from))||
      !near((drill.to-origin)*port.depth_axis[a],w.TapDrillDepth))return;
  drill.wizard={thread:w.FastenerSize,origin,threadDepth:w.ThreadDepth,pilotDepth:w.TapDrillDepth};
  return {...port,thread:w.FastenerSize,feature:w.feature};
}

// Only a dimension owned by the actual hole feature may supply its fit.
// Identical diameters on unrelated faces must not inherit one another's H7.
function nativeFits(scan,ops){
  const fits={};
  for(const h of ops){
    if(h.thread||!h.feature)continue;
    const matches=new Map();
    for(const [feature,,diameter,type,low,high,code='',shaft] of scan.native_fits||[]){
      if(feature!==h.feature||Math.abs(diameter-h.d)>=.0001||![2,7,8,9].includes(type)||
         !Number.isFinite(low)||!Number.isFinite(high)||high<low||
         (type!==2&&(!code||shaft))||(!code&&!low&&!high))continue;
      const fit={code,low,high};
      matches.set(JSON.stringify(fit),fit);
    }
    if(matches.size===1)fits[h.id]=matches.values().next().value;
  }
  return fits;
}

export function buildHoleSides(scan,part){
  const holes=[],result={version:2,config:scan?.config,geometryKey:scan?.geometryKey,holes,complete:false};
  if(scan?.geometryKey&&part?.geometryKey===scan.geometryKey&&part.config===scan.config&&Array.isArray(part.operations))
    result.fits=nativeFits(scan,part.operations);
  if(!scan?.geometryKey||part?.geometryKey!==scan.geometryKey||part.config!==scan.config||
     scan.bodies!==1||!Array.isArray(scan.faces)||!Array.isArray(part.operations)||
     !scan.faces.every((f,i)=>f?.j===i&&vector(f.code?.[2],6)))return result;
  const walls=new Map(),used=new Set(),adjacent=new Map();
  for(const f of scan.faces){
    if(f.code[0]!==4002||!f.rev)continue;
    const w=cylinder(f,scan);
    if(!w)return result;
    walls.set(w.id,w);
    for(const face of w.ends){
      if(!adjacent.has(face))adjacent.set(face,[]);
      adjacent.get(face).push(w);
    }
  }
  function add(port){
    if(!port||port.faces.some(i=>used.has(i)))return false;
    for(const i of port.faces)used.add(i);
    holes.push(port);
    return true;
  }
  for(const h of part.operations)if(!add(knownPort(scan,walls,h)))return result;
  for(const [ring,pair] of adjacent){
    if(pair.length!==2||pair.some(w=>used.has(w.id)))continue;
    const [outer,inner]=pair.sort((x,y)=>y.r-x.r);
    if(aligned(outer,inner)&&outer.r>inner.r)add(steppedPort(scan,outer,inner,ring));
  }
  // An unclassified wall could be another mouth. Never infer a count from
  // only the subset of holes already recognised as machining operations.
  const resolved=new Set(holes.filter(h=>!h.operationIds.length).flatMap(h=>h.faces));
  result.complete=used.size===walls.size&&Object.keys(scan.bores||{}).every(id=>used.has(+id))&&
    (scan.holes?.issues||[]).every(issue=>issue.code==='layer'&&issue.faces?.length&&issue.faces.every(i=>resolved.has(i)));
  return result;
}

export {fixtureScope} from '../public/fixture-hole-scope.mjs';
