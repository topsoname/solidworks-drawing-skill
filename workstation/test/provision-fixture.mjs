// Operator-only initialization. The website never forks a new station.
import {Agent,fixtureRestriction} from '../lib/codex.mjs';
import {check} from '../lib/access.mjs';
import {join,resolve} from 'node:path';
import {readFile,writeFile,mkdir,rename,open,unlink} from 'node:fs/promises';

const [action,origin,through,folder]=process.argv.slice(2);
if(!['--check','--provision-three'].includes(action)||![origin,through].every(s=>/^[0-9a-f-]{36}$/.test(s)))throw Error('请指定已核对的夹具母会话和已完成的轮次');
const home=resolve(folder||'../workstation-data');
const read=async f=>JSON.parse((await readFile(f,'utf8')).replace(/^\uFEFF/,''));
const cfg=await read(join(home,'settings.json'));
check(origin!==cfg.parent&&cfg.projectId&&resolve(cfg.station)===resolve(join(home,'..','workstation')),'请使用独立的夹具母会话和工作站目录');
const path=join(home,'fixture-stations.json');
const settings={...cfg,parent:origin,through,group:'fixture'};
const reader=new Agent(settings,cfg.station);
const record={parent:origin,through,projectId:cfg.projectId,workers:[]};
const lock=path+'.lock';
const handle=await open(lock,'wx');
try{
  await reader.check();
  const list=await reader.rpc('thread/turns/list',{threadId:origin,limit:20,sortDirection:'desc'});
  check(list.data.some(t=>t.id===through&&t.status==='completed'),'继承的轮次未完成或不属于指定夹具会话');
  try{
    const old=await read(path);
    check(old.projectId===cfg.projectId&&old.parent===origin&&old.through===through,'已登记夹具工位的来源与本次选择不符');
    record.workers=old.workers;
  }catch(e){if(e.code!=='ENOENT')throw e;}
  const existing=(await reader.rpc('thread/list',{projectId:cfg.projectId,limit:100})).data;
  const members=[];
  for(const t of existing){
    const v=(await reader.rpc('thread/read',{threadId:t.id,includeTurns:false})).thread;
    if(v.forkedFromId===origin||v.name?.startsWith('夹具图 · 0'))members.push(v);
  }
  console.log('已核对夹具母会话、继承轮次和工作站。已有关联分支',members.length);
  if(action==='--provision-three'){
    check(members.length<=3,'已有多余夹具分支，请先核对');
    for(let n=1;n<=3;n++){
      const name='夹具图 · 0'+n+' 号工位',no=5+n;
      const prev=record.workers.find(w=>w.no===no);
      const same=members.filter(w=>w.name?.startsWith(name));
      check(same.length<=1&&(!prev||!same.length||prev.id===same[0].id),'夹具工位名称重复');
      const dir=join(cfg.station,'工位','夹具0'+n);
      await mkdir(dir,{recursive:true});
      let id=prev?.id||same[0]?.id;
      if(!id){
        check(members.every(t=>/^夹具图 · 0[1-3] 号工位/.test(t.name||'')),'存在未命名的夹具分支，暂不重复建立');
        const agent=new Agent(settings,dir);
        try{
          await agent.init();
          const r=await agent.rpc('thread/fork',{threadId:origin,lastTurnId:through,excludeTurns:true,ephemeral:false,
            cwd:dir,approvalPolicy:'never',sandbox:'danger-full-access',developerInstructions:fixtureRestriction,
            config:{model_reasoning_effort:'high'}},110000);
          id=r.thread.id;
          check(r.thread.forkedFromId===origin&&id!==origin&&!r.thread.ephemeral&&r.approvalPolicy==='never'&&r.sandbox?.type==='dangerFullAccess'&&resolve(r.cwd)===dir,'工位来源、权限或位置有误');
          agent.thread=id;
          await agent.rpc('thread/metadata/update',{threadId:id,projectId:cfg.projectId});
          await agent.rpc('thread/name/set',{threadId:id,name});
        }finally{await agent.close();}
      }
      const meta=(await reader.rpc('thread/read',{threadId:id,includeTurns:false})).thread;
      check(meta?.name?.startsWith(name)&&meta.projectId===cfg.projectId&&!meta.ephemeral&&meta.forkedFromId===origin&&
        !record.workers.some(w=>w.id===id&&w.no!==no),'夹具工位的分支、来源或归属校验失败');
      if(!prev)record.workers.push({no,name,id,group:'fixture'});
      await writeFile(path+'.tmp',JSON.stringify(record,null,2));
      await rename(path+'.tmp',path);
      console.log('已核对',name,id,meta.cwd);
    }
  }
}finally{await reader.close();await handle.close();await unlink(lock);}
