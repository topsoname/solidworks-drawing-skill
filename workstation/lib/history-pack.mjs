// Optional, site-owned reference records. Only the administrator's local
// file is read. Uploaded text cannot choose a folder, file or executable.
import {openSync,closeSync,readFileSync,fstatSync,lstatSync} from 'node:fs';
import {join} from 'node:path';
import {grade} from '../public/spec.mjs';

const key=v=>String(v??'').normalize('NFKC').toUpperCase().replace(/\s/g,'');
const samePart=(a,b)=>key(a.number)===key(b.id);
const compatible=(a,b)=>!!key(b.name)&&!!key(b.spec?.material)&&
  key(a.name)===key(b.name)&&grade(a.material)===grade(b.spec.material);
const current=(a,p)=>samePart(a,p)&&key(p.rev)!==''&&key(a.version)===key(p.rev);

export function loadReferences(home){
  let fd;
  try{
    const path=join(home,'process-cards.json');
    if(!lstatSync(path).isFile())return [];
    fd=openSync(path,'r');
    const meta=fstatSync(fd);
    if(!meta.isFile()||meta.size>8*1024*1024)return [];
    const cards=JSON.parse(readFileSync(fd,'utf8').replace(/^\uFEFF/,''));
    if(!Array.isArray(cards))return [];
    return cards.filter(c=>c?.approved===true&&c.active!==false&&['turn','plate'].includes(c.type)&&
      ['name','number','material','version'].every(f=>typeof c[f]==='string'&&key(c[f])));
  }catch{return [];}
  finally{if(fd!==undefined)closeSync(fd);}
}

export function roughPlateHistory(records,q){
  return (records||[]).filter(c=>c.type==='plate'&&key(c.name)===key(q.name)&&grade(c.material)===q.material&&
    Number.isFinite(c.finished)&&Number.isFinite(c.stock)&&c.stock>=q.required)
    .map(({name,number,material,version,finished,stock,length,width})=>({name,number,material,version,finished,stock,length,width}));
}
export async function matchingTurnOps(cfg,part){
  const cards=(cfg?.cards||[]).filter(c=>c.type==='turn'&&compatible(c,part)&&current(c,part));
  if(cards.length!==1||!Array.isArray(cards[0].ops))return [];
  const ops=cards[0].ops;
  if(ops.some(op=>!Number.isInteger(op?.row)||typeof op.step!=='string'||typeof op.text!=='string'))return [];
  return ops;
}
export async function verifiedIncoming(cfg,part){
  return (cfg?.cards||[]).filter(c=>c.type==='turn'&&compatible(c,part)&&samePart(c,part)&&
    typeof c.incoming==='string'&&c.incoming.trim()).map(c=>({level:current(c,part)?0:1,operation:c.incoming}));
}
