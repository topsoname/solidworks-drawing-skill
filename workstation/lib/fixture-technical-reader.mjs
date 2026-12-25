// Optional note sources have their own short-lived upload. They never become
// model inputs, references, previews or downloads of a drawing job.
import {mkdtemp,realpath,rm} from 'node:fs/promises';
import {dirname,join,resolve} from 'node:path';
import {Readable} from 'node:stream';
import {receive} from './files.mjs';
import {check,Problem} from './access.mjs';
import {technicalBody,technicalError} from '../public/fixture-technical.mjs';
import {fileProblem,maxBytes} from '../public/spec.mjs';

const label=/^\s*技\s*术\s*(?:要\s*求|条\s*件)\s*(?:[：:]|(?=$|\r?\n|[（(]?\d+[.．、)）]|[①-⑳]))\s*/u;
const numbered=s=>{
  const text=s.trimStart();
  if(/^[①-⑳]/u.test(text))return text.charCodeAt(0)-0x245f;
  return Number(text.match(/^(?:[（(](\d{1,3})[)）]|(\d{1,3})[.．、)）](?!\d))/u)?.slice(1).find(Boolean)||0);
};
function block(group,note){
  const text=note.text.trim();
  if(!label.test(text))return '';
  const lines=technicalBody(text.replace(label,'')).split('\n').filter(Boolean);
  // Some drawings store each numbered paragraph as a separate native note.
  // Only join consecutive lines below the same heading, within one view.
  let y=note.y,next=numbered(lines.at(-1)||'')+1;
  if(Number.isFinite(y)&&Number.isFinite(note.x)&&(!lines.length||next>1)){
    const rows=group.filter(n=>n!==note&&Math.abs(n.x-note.x)<=10&&n.y<y)
      .sort((a,b)=>b.y-a.y);
    for(const row of rows){
      if(y-row.y>18||label.test(row.text))break;
      const seq=numbered(row.text);
      if(!seq)continue;
      if(seq!==next)break;
      lines.push(row.text.trim());next++;y=row.y;
    }
  }
  return technicalBody(lines.join('\n'));
}

export function drawingTechnical(scan){
  if(!scan?.ok||!scan.technical)return {options:[],models:[],reason:'工程图未能只读打开，请检查文件和版本'};
  const candidates=new Map();
  function add(body,page){
    if(body&&!candidates.has(body))candidates.set(body,{body,page});
  }
  for(const {page,groups} of scan.pages||[]){
    for(const group of groups)for(const note of group)add(block(group,note),page);
  }
  if(!candidates.size&&scan.properties?.length)add(technicalBody(scan.properties.join('\n')),0);
  // A native note without its own heading can be reused only when it is
  // already an ordered block of recognisable manufacturing requirements.
  if(!candidates.size){
    for(const {page,groups} of scan.pages||[])for(const group of groups)for(const note of group){
      const lines=technicalBody(note.text).split('\n');
      if(lines.length>=2&&lines.every((line,i)=>numbered(line)===i+1)&&
        lines.filter(line=>/毛刺|锐(?:边|角)|未注(?:倒角|圆角|公差|尺寸)|焊缝|焊渣|去应力|表面处理|热处理|表面粗糙度/.test(line)).length>=2)
        add(lines.join('\n'),page);
    }
  }
  const options=[...candidates.values()];
  const models=[...new Set((scan.models||[]).filter(s=>typeof s==='string'&&/\.sldprt$/i.test(s)&&!/[\\/:]/.test(s)))];
  if(options.some(v=>technicalError(v.body)))return {models,options:[],reason:'条目过长或包含特殊控制符，已保留原内容'};
  return {models,options,...(scan.assembly?{assembly:true}:{}),reason:options.length?'':'未找到可读取的技术要求，已保留原内容'};
}

function filesFor(req){
  let files;
  try{files=JSON.parse(decodeURIComponent(req.headers['x-fixture-drawings']));}catch{}
  check(Array.isArray(files)&&files.length>0&&files.length<=3,'一次请选择 1 至 3 张夹具工程图');
  let total=0;
  return files.map((file,index)=>{
    const {name,size}=file||{};
    check(!fileProblem(file)&&/\.slddrw$/i.test(name),
      '请选择有效的 .SLDDRW 工程图，单张不超过 128 MB');
    total+=size;
    if(index===files.length-1)check(total<=maxBytes&&req.headers['content-type']==='application/octet-stream'&&
      Number(req.headers['content-length'])===total,'工程图长度不符，请重新选择');
    return {name,size};
  });
}

// The client concatenates files in manifest order. Split on byte counts, not
// HTTP chunk boundaries, and keep the same streaming size checks as upload.
async function unpack(req,files,root){
  const it=req[Symbol.asyncIterator]();
  let tail=Buffer.alloc(0);
  async function* bytes(remaining){
    while(remaining){
      if(!tail.length){
        const {value,done}=await it.next();
        check(!done,'工程图接收不完整');
        tail=value;
      }
      const n=Math.min(remaining,tail.length);
      yield tail.subarray(0,n);
      remaining-=n;tail=tail.subarray(n);
    }
  }
  const jobs=[];
  for(const [i,file] of files.entries()){
    const drawing=join(root,String(i),file.name);
    const stream=Readable.from(bytes(file.size),{objectMode:false});
    stream.headers={'content-type':'application/octet-stream','content-length':String(file.size)};
    const digest=await receive(stream,file,drawing);
    jobs.push({op:'technical',drawing,out:join(root,String(i),'read'),digest});
  }
  check(!tail.length&&(await it.next()).done,'工程图长度不符');
  return jobs;
}

export async function readTechnicalUpload(req,home,native){
  const files=filesFor(req);
  const base=await realpath(home),root=await mkdtemp(join(base,'drawing-notes-'));
  try{
    const jobs=await unpack(req,files,root);
    const scans=await native.batch(jobs);
    check(scans.length===jobs.length,'工程图未完整读取');
    return {drawings:scans.map((s,i)=>drawingTechnical(s?.ok&&s.digest!==jobs[i].digest?null:s))};
  }catch(err){
    if(err instanceof Problem)throw err;
    throw new Problem(422,'工程图读取未完成，原有条目已保留');
  }finally{
    const actual=await realpath(root);
    if(actual===resolve(root)&&dirname(actual)===base)await rm(actual,{recursive:true,force:true,maxRetries:3,retryDelay:150});
  }
}
