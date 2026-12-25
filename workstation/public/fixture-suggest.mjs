// Pure planning on a single active scan. Face ids never cross configurations.
import {requireContact} from './fixture-profile.mjs';
const axes=[0,1,2];
const same=(x,y)=>Math.abs(x-y)<.002;
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const only=a=>a.length===1?a[0]:null;
const countBy=(items,what)=>items.filter(what).length;

// Index the ends of each bore once. Count distinct hole mouths, never its
// cylindrical faces or the two projections of a single through hole.
export function isRecessFloor(p,id){
  const r=p.rows[id];
  if(!r?.normal||!r.box)return false;
  // Verify the real annulus and its axial station, not just "small face".
  return (p.operations||[]).some(h=>{
    if(!h.cb_depth||!(h.cb>h.d)||!h.xyz||!h.depth_axis||h.entry===id||h.exit===id)return false;
    if(dot(r.normal,h.depth_axis)>-.99999||!same(r.area,Math.PI/4*(h.cb*h.cb-h.d*h.d)))return false;
    return axes.every(i=>same((r.box[i]+r.box[i+3])/2,h.xyz[i]+h.cb_depth*h.depth_axis[i]));
  });
}

function planesOf(p){
  const b=p.bounds,planes=new Map();
  if(!b?.length)return [];
  for(const r of p.rows){
    if(!r.normal||!r.mountable||!r.box||!(r.area>0))continue;
    const axis=r.normal.findIndex(v=>Math.abs(v)>.999999);
    const side=axis+(r.normal[axis]>0?3:0);
    const outside=axis>=0&&same(r.box[side],b[side]);
    const full=outside&&axes.every(i=>i===axis||same(b[i],r.box[i])&&same(b[i+3],r.box[i+3]));
    planes.set(r.id,{...r,axis,outside,full,holes:[],seen:new Set()});
  }
  for(const h of p.operations||[]){
    for(const id of h.through?[h.entry,h.exit]:[h.entry]){
      const a=planes.get(id);
      if(!a||h.entry===h.exit)continue;
      const enter=id===h.entry;
      if(h.depth_axis&&dot(a.normal,h.depth_axis)*(enter?-1:1)<.999)continue;
      const key=h.xyz?.join(',')??h.id;
      if(key!=null&&a.seen.has(key))continue;
      if(key!=null)a.seen.add(key);
      a.holes.push({h,enter});
    }
  }
  for(const a of planes.values()){
    const n=fn=>countBy(a.holes,({h,enter})=>fn(h,enter));
    a.tap=n((h,e)=>e&&(h.kind==='tap'||h.thread&&!h.through));
    a.pins=n((h,e)=>e&&!h.through&&h.kind==='blind'&&!h.thread);
    a.clear=n(h=>h.through&&!h.thread&&!h.cb&&h.kind==='diameter');
    a.seat=n((h,e)=>!e&&h.through&&h.kind==='cb'&&h.cb>h.d);
    a.recess=n((h,e)=>e&&h.through&&h.kind==='cb'&&h.cb>h.d);
  }
  return [...planes.values()];
}

function base(planes){
  // First identify the two stock faces. A tapped side edge cannot define
  // the working side and counterbores can exist on BOTH sides.
  const largest=planes.reduce((max,r)=>Math.max(r.area,max),0);
  const broad=planes.filter(r=>r.full&&r.area>=largest*.5);
  const pairs=[];
  for(const a of broad)for(const b of broad){
    if(a.id<b.id&&dot(a.normal,b.normal)<-.999)pairs.push([a,b]);
  }
  const pair=only(pairs);
  if(!pair)return {};
  const work=only(pair.filter(a=>a.tap>=2))||(!pair.some(a=>a.tap)&&only(pair.filter(a=>a.pins>=2)));
  const m=work?pair.find(a=>a!==work):only(pair.filter(a=>a.recess>=2&&!a.tap&&!a.pins));
  if(!m)return {pair};
  const c=pair.find(a=>a!==m);
  return {pair,m,c,mReason:work?'工作面的对面':m.recess+' 个沉孔入口',
    cReason:c.tap?c.tap+' 个螺纹盲孔':c.pins?c.pins+' 个盲孔':'安装面的对面'};
}
function pier(planes){
  // The opposite face of a foot plate and lightening holes in internal webs
  // are not support faces. Infer the two functions independently.
  const m=only(planes.filter(a=>a.full&&a.clear+a.seat>=2&&!a.tap&&!a.recess));
  const c=only(planes.filter(a=>a!==m&&a.tap>=2&&(a.outside||a.axis<0)&&(!m||dot(a.normal,m.normal)<-.01)));
  return {m,c,mReason:m&&(m.clear+m.seat)+' 个通孔，外侧支承平面',cReason:c&&c.tap+' 个螺纹盲孔'};
}
function block(planes){
  const ends=planes.filter(a=>a.outside);
  const mounts=ends.filter(a=>a.seat>=2||a.tap>=2||a.clear>=2);
  const pinned=mounts.filter(a=>a.pins>=2);
  const m=only(pinned)||only(mounts);
  if(!m)return {};
  return {m,mReason:(m.seat?m.seat+' 个沉孔出口':m.tap?m.tap+' 个螺纹盲孔':m.clear+' 个通孔')+
    (m.pins?'，另有 '+m.pins+' 个盲孔':'')};
}
function other(planes,p){
  // A common seating face at the small ends of repeated counterbores
  // survives numeric-only filenames, recessed flanges and part rotation.
  const seat=only(planes.filter(a=>a.seat>=2&&!a.recess));
  if(seat)return {m:seat,mReason:seat.seat+' 个沉孔出口'};
  if(/压板/.test(p.name)){
    // A relieved broad side has a recessed parallel land and a flat back.
    const thin=axes.filter(i=>p.extent.every((v,j)=>j===i||v>p.extent[i]));
    const ends=planes.filter(a=>a.axis===only(thin)&&a.outside);
    if(ends.length!==2)return {};
    const m=only(ends.filter(a=>planes.some(r=>r.axis===a.axis&&!r.outside&&
      dot(a.normal,r.normal)>.999&&r.area>=a.area*.25)));
    if(m&&ends.some(a=>a!==m&&a.area>m.area))return {m,mReason:'带让位台阶一侧的支承平面'};
  }
  const pinned=only(planes.filter(a=>a.outside&&a.pins>=2&&(a.tap>=2||a.clear>=2)));
  if(pinned)return {m:pinned,mReason:pinned.pins+' 个定位盲孔及成组安装孔'};
  return {};
}
const choose={base,pier,block,other};

export function suggestFaces(p,role=p.role){
  const explicit=p.autoMount??(p.noMountAllowed&&role==='other'?'none':null);
  const contacts=[...(p.autoContacts||[])];
  const out={mount:explicit,contacts,noContact:!!p.autoNoContact};
  if(!p.configChosen||!Object.hasOwn(choose,role)||explicit!=null&&(!requireContact(role)||contacts.length||out.noContact))return out;
  const {m,c,pair,mReason,cReason}=choose[role](planesOf(p),p);
  // A model feature or an explicit selection always wins. Never turn an
  // ambiguous guess into an assertion of "no contact".
  if(out.mount==null&&m&&!contacts.includes(m.id)){out.mount=m.id;out.mountReason=mReason;}
  if(!out.noContact&&!contacts.length&&c&&out.mount!==c.id&&
      (!pair||pair.some(a=>a.id===out.mount))){contacts.push(c.id);out.contactReason=cReason;}
  return out;
}
