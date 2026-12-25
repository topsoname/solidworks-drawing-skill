import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {check,Problem} from './access.mjs';
import {imageLimit,perImage,totalBytes,acceptedTypes,maxPixels,imageHint} from '../public/feedback-limits.mjs';

const validator=fileURLToPath(new URL('./check_feedback_image.py',import.meta.url));
const badImage='图片无法读取，请选择静态 PNG、JPG 或 WebP（不超过 3200 万像素）。';
const maxRequest=totalBytes+128*1024;
let uploads=0;
function identify(python,bytes){
  return new Promise((resolve,reject)=>{
    const child=spawn(python,['-I','-B',validator,String(maxPixels)],{
      windowsHide:true,stdio:['pipe','pipe','ignore'],timeout:15000
    });
    let result='';
    child.stdout.setEncoding('ascii');
    child.stdout.on('data',chunk=>{result+=chunk;});
    child.stdin.on('error',()=>{}); // The process exit code reports a failed decoder.
    child.once('error',()=>reject(new Problem(503,'图片检查暂时不可用，请稍后重试')));
    child.once('close',code=>{
      if(code===0&&acceptedTypes.includes(result.trim())) resolve(result.trim());
      else if(code===2)reject(new Problem(422,badImage));
      else reject(new Problem(503,'图片检查未完成，请稍后重试'));
    });
    child.stdin.end(bytes);
  });
}
export async function readFeedback(req,python){
  const type=req.headers['content-type']||'';
  const size=Number(req.headers['content-length']);
  check(/^multipart\/form-data\s*;/i.test(type),'请选择评价图片',415);
  check(Number.isSafeInteger(size)&&size>0&&size<=maxRequest,imageHint,413);
  check(uploads<3,'图片上传繁忙，请稍后再试',429);
  uploads++;
  try{
    const bytes=Buffer.allocUnsafe(size);
    let at=0;
    for await(const chunk of req){
      check(at+chunk.length<=size,'图片数据过大',413);
      chunk.copy(bytes,at);at+=chunk.length;
    }
    check(at===size,'图片未传完，请重试',400);
    let form,keep;
    try{
      form=await new Response(bytes,{headers:{'Content-Type':type}}).formData();
      keep=JSON.parse(form.get('keep'));
    }catch{throw new Problem(400,'评价附件格式无效，请重新选择');}
    check([...form.keys()].every(k=>['text','version','keep','image'].includes(k))&&
      ['text','version','keep'].every(k=>form.getAll(k).length===1&&typeof form.get(k)==='string')&&
      /^(0|[1-9]\d{0,8})$/.test(form.get('version'))&&Array.isArray(keep),'评价参数无效');
    const body={text:form.get('text'),version:Number(form.get('version')),keep};
    const files=form.getAll('image');
    check(files.length+keep.length<=imageLimit&&files.every(f=>typeof f!=='string'&&f.size>0&&f.size<=perImage)&&
      files.reduce((s,f)=>s+f.size,0)<=totalBytes,imageHint,413);
    const images=[];
    for(const file of files){
      const data=Buffer.from(await file.arrayBuffer());
      const mime=await identify(python,data);
      check(!file.type||file.type===mime||file.type==='application/octet-stream','图片内容与格式不一致');
      images.push({data,mime});
    }
    return {body,images};
  }finally{uploads--;}
}
