// Explicit one-time setup, kept separate from dispatch. Never called by the web server.
import { Agent,restriction } from '../lib/codex.mjs';
import {check} from '../lib/access.mjs';
import { join,resolve } from 'node:path';
import { mkdir,readFile,writeFile,rename } from 'node:fs/promises';
class Provisioner extends Agent{
  async fork(title){
    await this.init();
    const r=await this.rpc('thread/fork',{
      threadId:this.settings.parent,lastTurnId:this.settings.through,excludeTurns:true,ephemeral:false,
      cwd:this.cwd,approvalPolicy:'never',sandbox:'danger-full-access',developerInstructions:restriction,
      config:{model_reasoning_effort:'high'}
    },85000);
    const th=r.thread;
    check(th?.forkedFromId===this.settings.parent && th.id!==this.settings.parent && th.ephemeral===false &&
      r.sandbox?.type==='dangerFullAccess' && r.approvalPolicy==='never' &&
      resolve(r.cwd).toLowerCase()===this.cwd.toLowerCase(),'分支的继承来源、工作范围或运行权限不符合要求',503);
    this.thread=th.id;
    const membership=await this.rpc('thread/metadata/update',{threadId:th.id,projectId:this.settings.projectId});
    check(membership?.thread?.projectId===this.settings.projectId,'分支未能归入工艺出图工作站',503);
    await this.rpc('thread/name/set',{threadId:th.id,name:title});
    this.notify('thread',th.id);
    return th.id;
  }
}
const home=resolve('..','workstation-data');
const cfg=JSON.parse(await readFile(join(home,'settings.json'),'utf8'));
if(process.argv[2]!=='--provision-five'||!cfg.projectId)throw Error('需要明确执行本机工位初始化');
const path=join(home,'stations.json');
let pool;
try{pool=JSON.parse(await readFile(path,'utf8'));}catch(e){if(e.code!=='ENOENT')throw e;pool=[];}
const reader=new Agent(cfg,cfg.station);
try{
  await reader.check();
  const existing=(await reader.rpc('thread/list',{projectId:cfg.projectId,limit:50})).data;
  const threads=await Promise.all(existing.map(async item=>(await reader.rpc('thread/read',{threadId:item.id,includeTurns:false})).thread));
  if(threads.filter(t=>t.forkedFromId===cfg.parent&&/^粗加图 · 0\d 号工位/.test(t.name)).length>5)throw Error('多于 5 个工位，需要先核对');
  for(let i=1;i<=5;i++){
    const name='粗加图 · 0'+i+' 号工位';
    const prev=pool.find(k=>k.no===i);
    if(prev){console.log('已登记',i,prev.id);continue;}
    const found=threads.find(t=>t.name?.startsWith(name));
    if(found&&found.forkedFromId!==cfg.parent)throw Error('同名分支来源不匹配');
    const dir=join(cfg.station,'工位','0'+i);
    await mkdir(dir,{recursive:true});
    const ag=new Provisioner(cfg,dir);
    try{
      const id=found?await ag.resume(found.id,name):await ag.fork(name);
      if(pool.some(k=>k.id===id))throw Error('工位重复');
      const info=(await ag.rpc('thread/read',{threadId:id,includeTurns:false})).thread;
      if(info.name!==name||info.projectId!==cfg.projectId||info.ephemeral||info.forkedFromId!==cfg.parent)throw Error('工位校核不符 '+name);
      pool.push({no:i,name,id});
      await writeFile(path+'.tmp',JSON.stringify(pool,null,2));
      await rename(path+'.tmp',path);
      console.log('已就绪',i,id,info.name,info.cwd);
    }finally{await ag.close();}
  }
}finally{await reader.close();}
