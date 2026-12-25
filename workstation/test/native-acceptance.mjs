// Explicit local integration run only. No production queue, no delivery.
import {Agent} from '../lib/codex.mjs';
import {readFile,writeFile,mkdir,copyFile} from 'node:fs/promises';
import {join,basename,extname,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

if(!/^accept-[a-z0-9-]+$/.test(process.argv[2]||'')||!process.argv[3]||!/^([1-5])$/.test(process.argv[4]||''))throw Error('需要指定本机验收目录名、原生零件路径和现有工位号');
const home=resolve(fileURLToPath(new URL('../../workstation-data',import.meta.url)));
const cfg=JSON.parse(await readFile(join(home,'settings.json'),'utf8'));
const dir=join(home,'checks',process.argv[2]);
await mkdir(dir);
const part=resolve(process.argv[3]),drawing=part.slice(0,-extname(part).length)+'.SLDDRW';
const a=join(dir,basename(part)),b=join(dir,basename(drawing));
await copyFile(part,a);await copyFile(drawing,b);
await writeFile(join(dir,'request.json'),JSON.stringify([{op:'inspect',part:a,drawing:b,out:join(dir,'evidence')}]));
const bridge=fileURLToPath(new URL('../cad/bridge.py',import.meta.url));
const child=new Agent(cfg,dir,(what,info)=>console.log(what,info));
const probe=setTimeout(()=>child.interrupt(),280000);
try{
  const unit=JSON.parse(await readFile(join(home,'stations.json'),'utf8'))[+process.argv[4]-1];
  const id=await child.resume(unit.id,unit.name+' · 本机只读验收');
  await writeFile(join(dir,'thread.txt'),id);
  const message='本机验收任务，仅做本件成品图与三维的只读核对。不要制图，不修改任何资料。请使用 cmd.exe 且 login false 在当前目录只执行以下核对命令，等待执行结束，再读 evidence/scan.json 核实零件图号、材料、面数和成品图视图数。禁止执行其他工作。命令是\n"'+cfg.nativePython+'" -B -Xutf8 "'+bridge+'" "'+join(dir,'request.json')+'"\n若原生核对完成，status 填 ready，nativeChecked 填 true，summary 填核对结果。visualChecked 填 false，无需目检。';
  const result=await child.run(message);console.log(result);
  const r=await child.rpc('thread/read',{threadId:id,includeTurns:false});
  console.log('persisted',r.thread.name,r.thread.forkedFromId,r.thread.ephemeral);
  const report=JSON.parse(await readFile(join(dir,'evidence/scan.json'),'utf8'));
  if(result.status!=='ready'||!result.nativeChecked||!report.ok)throw Error('只读核对未通过');
} finally{clearTimeout(probe);await child.close();}
