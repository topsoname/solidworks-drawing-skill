import {fileProblem,maxBytes,stem} from './spec.mjs';
import {technicalBody} from './fixture-technical.mjs';

const key=s=>stem(s).normalize('NFKC').trim().toUpperCase();
export const isDrawing=file=>/\.slddrw$/i.test(file?.name);
export async function readDrawings(files,token){
  if(!files.length||files.length>3||files.some(f=>!isDrawing(f)))throw Error('一次可读取 1 至 3 张 .SLDDRW 工程图');
  const problem=files.map(fileProblem).find(Boolean);
  if(problem)throw Error(problem);
  if(files.reduce((n,f)=>n+f.size,0)>maxBytes)throw Error('文件过大，请分批读取');
  const manifest=files.map(({name,size})=>({name,size}));
  const reply=await fetch('/api/fixture-technical/read',{method:'POST',
    headers:{'X-RP-Token':token,'X-Fixture-Drawings':encodeURIComponent(JSON.stringify(manifest))},
    body:new Blob(files,{type:'application/octet-stream'})});
  const data=await reply.json();
  if(!reply.ok||data.drawings?.length!==files.length)throw Error(data.error||'工程图未完整读取，请重试');
  return data.drawings.map((d,i)=>({...d,name:files[i].name}));
}

// Bind to native references before considering filenames. A common drawing
// number or a matching position in a batch is never sufficient.
export function matchNotes(sources,parts){
  const buckets=new Map(),pending=[];
  for(const d of sources){
    const refs=[...new Set(d.models.map(key))];
    const names=refs.length?refs:[key(d.name)];
    const matches=parts.filter(p=>names.includes(key(p.name)));
    if(!d.options.length){pending.push(d);continue;}
    if(d.assembly||names.length!==1||matches.length!==1){
      pending.push({...d,reason:parts.length?'未能唯一对应零件':'选择模型后自动匹配'});continue;
    }
    const p=matches[0];
    if(!buckets.has(p))buckets.set(p,[]);
    buckets.get(p).push(d);
  }
  const assignments=[];
  for(const [part,group] of buckets){
    const bodies=new Set(group.flatMap(d=>d.options.map(item=>item.body)));
    if(bodies.size!==1){
      for(const d of group)pending.push({...d,reason:'有不同的技术要求，请选择一组'});
    }else{
      assignments.push({part,source:group[0],body:group[0].options[0].body});
    }
  }
  return {assignments,pending};
}

export function setDrawingNotes(spec,source,body,confirmed=false){
  const changed=spec.technicalMode==='manual'||spec.technicalMode==='drawing';
  if(!confirmed&&changed)return technicalBody(spec.technical)===body;
  spec.technical=body;
  spec.technicalMode='drawing';
  spec.technicalSource=source.name;
  return true;
}
