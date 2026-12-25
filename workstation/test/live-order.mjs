// Explicit offline acceptance using an already approved original pair. Never calls a production submission route.
import {Store} from '../lib/store.mjs';
import {resolveIntake} from '../lib/evidence.mjs';
import {planErrors,suggest} from '../public/plan.mjs';
import {exactCopy,sourceDir,previewDir} from '../lib/files.mjs';
import {Native} from '../lib/native.mjs';
import {Scheduler} from '../lib/scheduler.mjs';
import {join,resolve} from 'node:path';
import {readFile,writeFile,mkdir} from 'node:fs/promises';

const data=resolve('..','workstation-data'),root=join(data,'checks');
const name=process.argv[2];
if(!/^live-[a-z0-9-]+$/.test(name))throw Error('缺少验收编号');
const read=async p=>JSON.parse(await readFile(p,'utf8'));
const cfg=await read(join(data,'settings.json'));
const pool=await read(join(data,'stations.json'));
const shaft=process.argv[4]==='shaft';
const home=join(root,name),src=join(root,'native-b',shaft?'0':'1');
await mkdir(home);
cfg.outputRoot=join(home,'test-archive');
await mkdir(cfg.outputRoot);
await writeFile(join(home,'settings.json'),JSON.stringify(cfg));
const db=new Store(home,5);
const raw=await read(join(src,'result','scan.json'));
const file=shaft?'012345000001':'012345000002';
const spec=shaft?{type:'shaft',surfaces:['outer','end'],allowance:'2',stock:''}:{type:'plate',surfaces:[],allowance:'',stock:'8'};
const id='integration-test';
const test=db.newIntake(id,{spec,submitter:'本机验收',pairs:[{part:0,drawing:1,title:file}]});
const source=sourceDir(home,test,0),preview=previewDir(home,test,0);
await mkdir(source,{recursive:true});await mkdir(preview,{recursive:true});
const files=[];
for(const suffix of ['SLDPRT','SLDDRW']){
  const name=file+'.'+suffix;
  files.push(await exactCopy(join(src,name),join(source,name)));
}
for(const k of ['scan.json','page-0.png','mesh.bin'])await exactCopy(join(src,'result',k),join(preview,k));
const part=resolveIntake(raw,files[0].name,spec);
const plan=suggest(part);
plan.confirmed=plan.reviewed=true;
const errors=planErrors(plan,part,part.spec);
if(Object.keys(errors).length)throw Error(JSON.stringify(errors));
const intake=db.saveIntake(test.id,{files,state:'ready',parts:[part]});
const native=new Native(cfg,home);
const scheduler=new Scheduler(db,cfg,home,native,pool);
const which=+process.argv[3]||5;
scheduler.free=()=>scheduler.slots().filter(s=>s.no===which&&!s.busy&&!s.hold);
if(shaft){
 const marks=part.rows.filter(r=>['inner','outer','taper'].includes(r.kind)&&['rough','straight'].includes(plan.picks[r.id].mode));
 const ends=part.rows.filter(r=>r.kind==='end'&&plan.picks[r.id].mode==='rough');
 if(marks.length!==6||ends.length!==7||part.spec.level!=='T235')throw Error('输入轴加工范围与既有确认不符');
}
const [job]=scheduler.dispatch(intake,id,[plan]);
await writeFile(join(home,'run.json'),JSON.stringify({job:job.id,station:job.slot}));
let prev='';
const timer=setInterval(()=>{
  const j=db.job(job.id);
  const line=[j.slot,j.state,scheduler.progress(job.id),j.reason].join(' ');
  if(line!==prev){console.log(new Date().toISOString(),line);prev=line;}
},4000);
try{
  await scheduler.tasks.get(job.id).promise;
  const result=db.job(job.id);
  console.log('result',result.state,result.reason,result.metrics,result.summary,result.fields);
  if(result.state!=='complete')process.exitCode=1;
} finally{
  clearInterval(timer);db.close();
}
