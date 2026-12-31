import {loadReferences,roughPlateHistory} from './history-pack.mjs';
import {resolveStock} from './blank-default.mjs';
import {checkRoughRadii} from './rough-radii.mjs';
import {checkRoughSteps} from './check-rough-steps.mjs';
import {resolveFixture} from './fixture.mjs';
import {verifyFixture} from './fixture-verify.mjs';
import {bindEndBands} from './end-bands.mjs';
import {deriveTurnScope} from './turn-scope.mjs';
import {checkTurnProfile} from './turn-verify.mjs';
import {verifyPlate,verifyFinish} from './process-verify.mjs';
import {spawn} from 'node:child_process';
import {join,resolve,basename,dirname} from 'node:path';
import {readFile,writeFile,mkdir,readdir,lstat,access} from 'node:fs/promises';
import {uid} from './store.mjs';
import {check,Problem} from './access.mjs';
import {hash,exactCopy,previewDir,sourceDir,inputs,jobDir,resultStem,inspectDir,regular,verifiedInputs} from './files.mjs';
import {resolveIntake} from './evidence.mjs';
import {isFixture,isPlate,grade,round} from '../public/spec.mjs';
import {environment} from './codex.mjs';
import {target,flankSize,scopeIssue} from '../public/plan.mjs';

const read=async file=>JSON.parse((await readFile(file,'utf8')).replace(/^\uFEFF/,''));
const save=async (file,value)=>writeFile(file,JSON.stringify(value,null,2),{encoding:'utf8',flag:'wx'});
export const exists=async path=>{try{await access(path);return true;}catch{return false;}};
export function processRun(command,args,{cwd,home,timeout=900000,onText}={}){
  return new Promise((resolve,reject)=>{
    const env={...environment(),PYTHONUTF8:'1',PYTHONDONTWRITEBYTECODE:'1',DRAWING_PORTAL_HOME:home};
    const sub=spawn(command,args,{cwd,windowsHide:true,stdio:['ignore','pipe','pipe'],env});
    let log='',expired=false;
    const append=chunk=>{const s=chunk.toString();log=(log+s).slice(-4000);onText?.(s);};
    sub.stdout.on('data',append);
    sub.stderr.on('data',append);
    const timer=setTimeout(()=>{expired=true;sub.kill();},timeout);
    sub.once('error',err=>{clearTimeout(timer);reject(err);});
    sub.once('close',code=>{
      clearTimeout(timer);
      if(code===0&&!expired)resolve(log);else reject(new Error(expired?'原生读取超时':log.slice(-1600)||'原生程序未运行完成'));
    });
  });
}
export class Native {
  constructor(cfg,home) {
    this.cfg=cfg;this.home=home;this.references={cards:loadReferences(home)};
    this.tail=Promise.resolve();
    this.running=false;
  }
  async batch(items,progress,guard=()=>{}){
    const execute=async()=>{
      guard();
      this.running=true;
      try{
        const notesOnly=items.length>0&&items.every(item=>item.op==='technical');
        const place=notesOnly?dirname(items[0].drawing):join(this.home,'requests');
        await mkdir(place,{recursive:true});
        const file=join(place,uid()+'.json');
        await save(file,items);
        let remain='';
        let cancelling=false;
        const cancel=setInterval(()=>{
          if(cancelling)return;
          try{guard();}catch{
            cancelling=true;
            writeFile(file.replace(/\.json$/,'.stop'),'cancelled',{flag:'wx'}).catch(()=>{});
          }
        },500);
        cancel.unref();
        try{await processRun(this.cfg.nativePython,['-B','-Xutf8',join(this.cfg.station,'cad','bridge.py'),file],{
          cwd:this.cfg.station,home:this.home,timeout:1120000+items.length*150000,onText:chunk=>{
            remain+=chunk;
            const lines=remain.split('\n');remain=lines.pop();
            for(const l of lines){const m=l.match(/^SCAN (\d+)/);if(m)progress?.(+m[1]);}
          }
        });}finally{clearInterval(cancel);}
        guard();
        if(!notesOnly)await processRun(this.cfg.python,['-B','-Xutf8',join(this.cfg.station,'cad','preview.py'),...items.map(i=>i.out)],{cwd:this.cfg.station,home:this.home,timeout:90000});
        guard();
        return await Promise.all(items.map(i=>read(join(i.out,'scan.json'))));
      }finally{this.running=false;}
    };
    const promise=this.tail.then(execute,execute);
    this.tail=promise.catch(()=>{});
    return promise;
  }
  async preflight(input,progress) {
    const raw=await Promise.all(input.pairs.map((pair,i)=>verifiedInputs(this.home,input,i)));
    const items=raw.map(([a,b],i)=>({op:'inspect',part:a.path,...(isFixture(input.pairs[i].spec||input.spec)?{fixture:true}:{drawing:b.path}),out:previewDir(this.home,input,i)}));
    const scans=await this.batch(items,progress);
    return Promise.all(scans.map((scan,i)=>{
      const req=input.pairs[i].spec||input.spec;
      return isFixture(req)?resolveFixture(scan,raw[i],req,items[i].out):
        this.resolveTurning(scan,raw[i],req,{},items[i].out);
    }));
  }
  resolve(scan,files,spec,correction={}){
    if(!scan.ok) {
      const s=scan.detail||'';
      const reason=/配置/.test(s)?'零件配置不一致，请换用成品图实际引用的零件':
        /引用|模型.*不符|本件三维/.test(s)?'成品图引用了其他三维，请更换配套文件':
        /单实体/.test(s)?'请选择单实体零件并配套提交成品图':
        'SOLIDWORKS 无法以原生可量取方式打开，请检查文件版本、配置或内部引用';
      return {file:files[0].name,id:'',block:[reason],hints:[],rows:[],pages:[],invalid:true};
    }
    check(scan.model.model_digest===files[0].digest&&scan.finished.drawing_digest===files[1].digest,'原生读取与文件摘要不一致');
    try{
      const part=resolveIntake(scan,files[0].name,spec,correction,q=>roughPlateHistory(this.references?.cards,q));
      return {...part,sources:files.map(({name,size,digest})=>({name,size,digest}))};
    }
    catch(e){return {file:files[0].name,id:'',block:[String(e.message).slice(0,120)],hints:[],rows:[],pages:[],invalid:true};}
  }
  async resolveTurning(scan,files,request,correction,dir){
    const part=this.resolve(scan,files,request,correction);
    if(!part.invalid&&!isPlate(part.spec)){
      await bindEndBands(part,dir);
      await deriveTurnScope(this.references,part);
    }
    return resolveStock(this.references,part);
  }
  async recheck(input,i,request,correction){
    const files=await verifiedInputs(this.home,input,i);
    const dir=previewDir(this.home,input,i),scan=await read(join(dir,'scan.json'));
    if(isFixture(request))return resolveFixture(scan,files,request,dir,correction);
    return this.resolveTurning(scan,files,request,correction,dir);
  }
  async closeStation(id) {
    const dir=jobDir(this.cfg,id);
    if(!await exists(join(dir,'session','owned.json'))&&!await exists(join(dir,'session','worker','.sw-broker','lease.json'))&&!await exists(join(dir,'session','progress.json')))return;
    await processRun(this.cfg.nativePython,['-B','-Xutf8',join(this.cfg.station,'cad','job.py'),dir,'close'],
      {cwd:dir,home:this.home,timeout:1100000});
  }
  async verify(job,attempt,guard) {
    const dir=jobDir(this.cfg,job.id);
    const output=join(dir,'output');
    const folder=await lstat(output);
    check(folder.isDirectory()&&!folder.isSymbolicLink(),'本件交付目录无效');
    const files=(await readdir(output)).filter(n=>/\.sld(prt|drw)$/i.test(n)&&!n.startsWith('~$'));
    const stem=resultStem(job.part),fixture=isFixture(job.spec);
    const expected=[stem+'.SLDPRT',stem+'.SLDDRW'];
    const names=fixture?expected.map(want=>files.find(f=>f.toUpperCase()===want.toUpperCase())):expected;
    check(files.length===2&&names.every(n=>files.includes(n)),fixture?'请交付原模型的逐字节副本及同名夹具工程图':'缺少同名的原生粗加模型或工程图，请核对工艺图号');
    const copy=inspectDir(this.home,job.id,attempt);
    await mkdir(copy,{recursive:true});
    const docs=[];
    for(const [i,n]of names.entries()){
      const path=join(copy,n);
      const file=await exactCopy(join(output,n),path);
      docs.push({...file,path,role:i?'drawing':'model'});
    }
    if(fixture)check(docs[0].digest===job.part.sources[0].digest,'夹具原模型已被修改，请使用原件副本');
    const [scan]=await this.batch([{op:'verify',part:docs[0].path,drawing:docs[1].path,out:copy,
      ...(fixture?{fixture:true,config:job.part.config}:isPlate(job.spec)?{plate:true}:{})}],null,guard);
    const detail={};
    verifyResult(job,scan,docs,this.cfg,detail);
    if(!fixture)await save(join(copy,'process-review.json'),detail);
    for(const [i,page]of scan.sheets.entries()){
      const path=join(copy,'page-'+i+'.png');
      const st=await regular(path);
      docs.push({path,name:stem+(i?'_'+(i+1):'')+'.png',size:st.size,digest:await hash(path),role:'preview'});
    }
    guard();
    const metrics={views:scan.finished.views.length,dimensions:scan.finished.marks.filter(m=>m.kind===4).length,format:scan.sheets[0].format};
    if(detail.plate?.holeAnchors)metrics.plateHoleScope=detail.plate.holeAnchors.scope;
    return {docs,metrics};
  }
}
const close=(x,y)=>Math.abs(x-y)<.002;
export function verifyResult(job,scan,docs,cfg={},detail={}){
  const p=job.part,s=job.spec,plate=isPlate(s),fixture=isFixture(s);
  if(!fixture){
    const issue=scopeIssue(p,job.plan);
    check(!issue,issue);
  }
  check(scan.ok&&scan.revision?.startsWith('29.'),'独立目录复开失败，须核实本件模型引用和配置');
  check(scan.model?.model_digest===docs[0].digest&&scan.finished?.drawing_digest===docs[1].digest,'复开前后文件有变更');
  if(!fixture)for(const props of [scan.partProps,scan.drawingProps]){
    check(props['图号']===p.outputId&&String(props['版本'])==='00','图号或版本与工单不一致');
    check(props['图类']===(plate?'下料图':'粗加图'),'标题栏图类有误');
    if(p.name)check(String(props['名称']).includes(p.name),'标题栏名称与原件不符');
  }
  if(!fixture||p.knownMaterial&&scan.model.material)check(grade(scan.model.material)===grade(s.material),'工序模型材质与原件不符');
  const permitted=new Set((cfg.formats||[0,1,2,3,4].map(n=>'A'+n+'ME.slddrt')).map(f=>f.toLowerCase()));
  check(scan.sheets?.length&&scan.sheets.every(sh=>permitted.has(String(sh.format).toLowerCase())),'未加载本机配置的工艺图纸格式');
  const people=Object.fromEntries(['设计人员','工艺人员','标准化人员','批准人员'].map(k=>[k,cfg.people?.[k]||'']));
  for(const sheet of scan.sheets){
    const dates=new Set();
    for(const key of ['图号','版本','名称','图类','比例',...Object.keys(people),'设计日期','工艺日期','标准化日期','批准日期']){
      const values=sheet.links?.filter(([k])=>k.includes('"'+key+'"')).map(([,v])=>v)||[];
      check(values.length===1&&values[0]&&(fixture&&['图号','名称','版本','图类'].includes(key)||scan.drawingProps[key]===undefined||key==='比例'&&scan.drawingProps[key].startsWith('$PRP:')&&/^\d+(?:\.\d+)?:\d+(?:\.\d+)?$/.test(values[0])||values[0]===scan.drawingProps[key]),'标题栏 '+key+' 属性链接无效');
      if(people[key])check(values[0]===people[key],'模板 '+key+' 未按当前工艺模板预置');
      if(key.endsWith('日期')){
        check(/^\d{4}\/\d{1,2}\/\d{1,2}$/.test(values[0]),'模板日期须使用短日期');
        dates.add(values[0]);
      }
    }
    check(dates.size===1,'模板四项新建日期不一致');
  }
  const dims=scan.finished.marks.filter(m=>m.kind===4);
  check(scan.finished.views.length>=1&&dims.length>=2,'缺少原生视图或尺寸');
  check(!scan.flags.some(f=>['dangling','override','unmeasured','empty_display'].includes(f.reason)),'存在悬空、覆盖或无效的尺寸标注');
  const diameter=d=>d.dim_type===6||/<MOD-DIAM>|[ΦφØ⌀]/iu.test((d.display||[]).join(''));
  const included=(n,diam=false)=>dims.some(d=>Number.isFinite(d.model_mm)&&close(d.model_mm,n)&&
    diameter(d)===diam&&(diam||[2,11,12].includes(d.dim_type)));
  const views=scan.finished.views;
  check(views.length>=2,'缺少本序模型的辅助识别视图');
  const ext=[0,1,2].map(i=>round(scan.bounds[i+3]-scan.bounds[i]));
  if(fixture)return verifyFixture(job,scan,docs,ext,included,dims);
  detail.finish=verifyFinish(job,scan);
  detail.ink=scan.sheets.flatMap(sh=>(sh.roughInk||[]).map(row=>({sheet:sh.name,...row})));
  const conflicts=detail.ink.flatMap(r=>(r.crossings||[]).map(c=>
    r.sheet+' / '+r.view+' 的 '+c.arrow+' 箭翼与 '+c.line+' 线段相交'));
  check(!conflicts.length,[...new Set(conflicts)].slice(0,3).join('。')+
    '。请核对邻径界线，调整箭头内外或尺寸层位，数字可移至同线空档，复开检查。');
  if(plate){
    const expected=p.extent.filter((_,i)=>'XYZ'[i]!==p.axis).concat([+s.stock]).sort((a,b)=>a-b);
    check(expected.every((v,i)=>close(v,ext.slice().sort((a,b)=>a-b)[i])&&included(v)),'下料图的长、宽、厚与板材确认值不一致或未直接标注');
    detail.plate=verifyPlate(job,scan,dims,included);
  }else{
    const diameters=[],ends=[],required=[];
    for(const r of p.rows){
      const pick=job.plan.picks[r.id],v=target(r,pick);
      if(v==null)continue;
      if(r.kind==='end'&&r.boundary)ends.push(v);
      if(r.kind==='outer'||r.kind==='taper'&&!r.inside)diameters.push(v);
      if((r.kind==='taper'&&pick.mode==='straight')||(['inner','outer'].includes(r.kind)&&['rough','exact'].includes(pick.mode)&&!r.partial))
      {
        check(included(v,true),'缺少本序直径 Φ'+v+' 的关联尺寸');
        required.push({side:r.kind==='inner'||r.inside?'inner':'outer',diameter:v});
      }
    }
    if(required.length)check(scan.model.cylindrical_axes.some(group=>required.every(d=>group.walls.some(w=>
      w.side===d.side&&close(w.diameter,d.diameter)))),'模型与已确认的同轴圆柱尺寸不一致，请复核直柱留量及内外圆');
    checkRoughSteps(p,job.plan,scan,required);
    detail.turning=checkTurnProfile(job,scan,dims,included);
    detail.radii=checkRoughRadii(job,scan,dims);
    if(ends.length>=2){
      const length=round(Math.max(...ends)-Math.min(...ends));
      check(included(length)&&ext.some(v=>close(length,v)),'总长或总厚与工单不符或未直接标注');
    }
    const sides=flankSize(p,job.plan);
    if(sides.length===2){
      for(const width of sides)check(ext.some(v=>close(v,width))&&included(width),'断续外形的最大平面尺寸未核实或未直接标注');
    }else if(diameters.length){
      const outer=Math.max(...diameters);
      check(included(outer,true),'缺少最大外圆 Φ'+outer+' 的关联尺寸');
      if(!p.brokenOuter||job.plan.outline==='round')check(ext.some(v=>close(v,outer)),'模型最大外径与工单不符');
    }
  }
  return true;
}
