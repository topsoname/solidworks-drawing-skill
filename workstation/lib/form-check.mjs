// The public installer and the web service must resolve exactly the same templates.
// This check reads only the installed profile, never a file provided in an upload.
import {execFile} from 'node:child_process';
import {promisify,isDeepStrictEqual} from 'node:util';
import {join} from 'node:path';
import {Problem} from './access.mjs';

const exec=promisify(execFile);
const pending=new WeakMap();

async function validate(cfg,home){
  try{
    const {stdout}=await exec(cfg.python,['-B','-I','-Xutf8',join(cfg.station,'setup.py'),'--check-installed'],{
      cwd:cfg.station,windowsHide:true,timeout:15000,maxBuffer:64*1024,
      env:{...process.env,DRAWING_PORTAL_HOME:home}
    });
    const current=JSON.parse(stdout);
    if(!isDeepStrictEqual(current.formats,cfg.formats)||!isDeepStrictEqual(current.people,cfg.people)){
      throw Error('Configuration changed after startup');
    }
  }catch(e){
    // Local logs help the administrator. Never expose directory names or personnel to a submitter.
    console.error('正式工位资源检查未通过',String(e.stderr||e.message).slice(0,1600));
    throw new Problem(503,'正式工位配置暂不可用，未派单、未扣额度。请管理员执行 setup.py --check-forms，核对图框和人员后重跑配置并重启服务。');
  }
}

export function checkForms(cfg,home){
  if(cfg.workerMode!=='local')return;
  if(!pending.has(cfg)){
    const running=validate(cfg,home).finally(()=>pending.delete(cfg));
    pending.set(cfg,running);
  }
  return pending.get(cfg);
}
