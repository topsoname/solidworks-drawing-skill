import {promises as fs} from 'node:fs';
import {join} from 'node:path';
import {bevelShoulders} from './bevel-shoulders.mjs';

// RPM1 stores native face ids and model-space triangles (mm), not screen pixels.
// The minimum radius can be on an edge, or zero inside a triangle. Measuring
// only vertices would invent a hole in a solid end or miss an overlap.
function edgeDistance2(x,y,u,v){
  const dx=u-x,dy=v-y,d=dx*dx+dy*dy;
  const t=d?Math.min(1,Math.max(0,-(x*dx+y*dy)/d)):0;
  return (x+t*dx)**2+(y+t*dy)**2;
}

function faceBand(buf,start,end,row,axis,[i,j],[cx,cy]){
  let lo=Infinity,hi=0,area=0;
  if(!Number.isFinite(row.station))return;
  const eps=.001+Math.abs(row.station)*2**-23;
  for(let k=start;k<end;k+=36){
    for(let q=k;q<k+36;q+=12){
      const at=buf.readFloatLE(q+axis*4);
      if(!Number.isFinite(at)||Math.abs(at-row.station)>eps)return;
    }
    const ax=buf.readFloatLE(k+i*4)-cx,ay=buf.readFloatLE(k+j*4)-cy;
    const bx=buf.readFloatLE(k+12+i*4)-cx,by=buf.readFloatLE(k+12+j*4)-cy;
    const dx=buf.readFloatLE(k+24+i*4)-cx,dy=buf.readFloatLE(k+24+j*4)-cy;
    const ab=ax*by-ay*bx,bd=bx*dy-by*dx,da=dx*ay-dy*ax;
    area+=Math.abs(ab+bd+da)/2;
    hi=Math.max(hi,ax*ax+ay*ay,bx*bx+by*by,dx*dx+dy*dy);
    if((ab>=0&&bd>=0&&da>=0)||(ab<=0&&bd<=0&&da<=0))lo=0;
    else if(lo>0)lo=Math.min(lo,edgeDistance2(ax,ay,bx,by),edgeDistance2(bx,by,dx,dy),edgeDistance2(dx,dy,ax,ay));
  }
  if(!Number.isFinite(hi)||!(area>0)||!(lo<hi))return;
  // Reject partial/mismatched tessellations. Curved rims lose a small area
  // to chords, so this is an identity check, never a machining tolerance.
  if(row.area!=null&&(!(row.area>0)||!Number.isFinite(row.area)||Math.abs(area-row.area)>.02*row.area))return;
  return [Math.floor(Math.sqrt(lo)*1000)/1000,Math.ceil(Math.sqrt(hi)*1000)/1000];
}

export async function bindEndBands(part,dir){
  if(!['turn','disc','shaft'].includes(part?.spec?.type)||!Array.isArray(part.rows))return part;
  const ends=new Map();
  for(const row of part.rows)if(row.kind==='end'){
    delete row.radialBand;
    ends.set(row.id,row);
  }
  const axis=['X','Y','Z'].indexOf(part.axis),center=part.center;
  if(!ends.size||axis<0||!Array.isArray(center)||center.length!==2||!center.every(Number.isFinite))return part;
  const across=[0,1,2].filter(k=>k!==axis);
  let buf;
  try{buf=await fs.readFile(join(dir,'mesh.bin'));}catch{return part;}
  if(buf.length<12||buf.toString('latin1',0,4)!=='RPM1')return part;
  const seen=new Set(),bands=new Map(),range=new Map();
  for(let pos=4;pos<buf.length;){
    if(buf.length-pos<8)return part;
    const id=buf.readUInt32LE(pos),n=buf.readUInt32LE(pos+4);
    pos+=8;
    if(!n||n%9||n*4>buf.length-pos||seen.has(id))return part;
    seen.add(id);
    range.set(id,[pos,pos+n*4]);
    const row=ends.get(id);
    if(row){
      const band=faceBand(buf,pos,pos+n*4,row,axis,across,center);
      if(band)bands.set(row,band);
    }
    pos+=n*4;
  }
  // Publish only after every record has passed the RPM1 framing checks.
  for(const [row,band] of bands)row.radialBand=band;
  if(part.shoulders)part.shoulders=bevelShoulders(part,buf,range,axis);
  return part;
}
