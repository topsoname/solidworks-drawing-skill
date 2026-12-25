import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,readFile,realpath,readdir,rm} from 'node:fs/promises';
import {join,dirname} from 'node:path';
import {tmpdir} from 'node:os';
import {Readable} from 'node:stream';
import {drawingTechnical,readTechnicalUpload} from '../lib/fixture-technical-reader.mjs';
import {matchNotes,setDrawingNotes} from '../public/fixture-import.mjs';
import {verifyTechnical} from '../lib/fixture-verify.mjs';

const note=(text,y=100,x=20)=>({text,y,x});
const row=(...groups)=>({groups,page:1});
const scan=(...pages)=>({ok:true,technical:true,models:['123定位块.SLDPRT'],pages});
const a='1. 锐角倒钝、去毛刺。',b='2. 未注倒角 C1。',both=[a,b].join('\n');
test('原生整段、各行独立和重复图页只生成一处标题和一组条目',()=>{
  const s=scan(row([note('技术要求：\r\n'+a+'\r\n'+b)]),
    row([note('技 术 要 求'),note(b,87),note('1. 沉孔',95,100),note(a,94)],[note('3. 无关内容',80)]));
  const {options}=drawingTechnical(s);
  assert.deepEqual(options,[{body:both,page:1}]);
  verifyTechnical({technical:options[0].body},[{kind:6,note:'技术要求\n'+both}]);
  assert.throws(()=>verifyTechnical({technical:options[0].body},[{kind:6,note:'技术要求\n'+a}]));
  assert.equal(drawingTechnical(scan(row([note('技术条件\n① 去毛刺'),note('② 防锈',91)]))).options[0].body,'① 去毛刺\n② 防锈');
});
test('只接受明确条目，分开属性、标题栏、无标题条款及多套不同要求',()=>{
  assert.deepEqual(drawingTechnical(scan(row([note('技术要求按工艺卡执行'),note('1. 名称\n2. 编号')]))).options,[]);
  assert.equal(drawingTechnical(scan(row([note(both)]))).options[0].body,both);
  assert.equal(drawingTechnical({...scan(),properties:['技术要求',a,b]}).options[0].body,both);
  assert.equal(drawingTechnical(scan(row([note('技术要求\n'+a)]),row([note('技术要求\n'+both)]))).options.length,2);
  assert.equal(drawingTechnical(scan(row([note('技术要求\n'+'值'.repeat(2401))]))).options.length,0);
  assert.equal(drawingTechnical({ok:false}).options.length,0);
});
test('依原生引用跨顺序配对，共用数字前缀、装配体、同件多版及手填内容不误配',()=>{
  const block={name:'123定位块.sldprt'},plate={name:'123底板.SLDPRT'};
  const s={name:'123底板.SLDDRW',...drawingTechnical(scan(row([note('技术要求\n'+both)])))};
  const other={...s,name:'另一个图名.slddrw',models:[plate.name],options:[{body:a}]};
  const {assignments}=matchNotes([s,other],[plate,block]);
  assert.deepEqual(assignments.map(x=>[x.part,x.body]),[[block,both],[plate,a]]);
  assert.equal(matchNotes([s],[plate]).assignments.length,0);
  assert.equal(matchNotes([{...s,models:[]}],[plate]).assignments.length,1);
  assert.equal(matchNotes([{...s,assembly:true}],[block]).assignments.length,0);
  assert.equal(matchNotes([{...s,models:[block.name,plate.name]}],[block]).assignments.length,0);
  assert.equal(matchNotes([s,{...s,options:[{body:b}]}],[block]).assignments.length,0);
  const spec={technical:a,technicalMode:'manual'};
  assert.equal(setDrawingNotes(spec,s,both),false);assert.equal(spec.technical,a);
  assert.equal(setDrawingNotes(spec,s,both,true),true);assert.equal(spec.technical,both);
});
function upload(list,chunks){
  const req=Readable.from(chunks,{objectMode:false});
  req.headers={'content-type':'application/octet-stream','content-length':String(list.reduce((v,f)=>v+(f?.size||0),0)),
    'x-fixture-drawings':encodeURIComponent(JSON.stringify(list))};
  return req;
}
test('一批只读一次，网络分块可跨文件，损坏、失败或中断时也清理临时文件',async()=>{
  const parent=await realpath(process.env.DRAWING_TEST_ROOT||tmpdir());
  const dir=await mkdtemp(join(parent,'fixture-notes-test-'));
  try{
    const list=['甲.SLDDRW','乙.slddrw'].map(name=>({name,size:4}));
    const chunks=['12','34AB','CD'].map(s=>Buffer.from(s));
    let calls=0;
    const native={async batch(jobs){
      calls++;
      assert.deepEqual(jobs.map(j=>j.op),['technical','technical']);
      assert.deepEqual(await Promise.all(jobs.map(j=>readFile(j.drawing,'utf8'))),['1234','ABCD']);
      return jobs.map((j,i)=>({...scan(row([note('技术要求\n'+both)])),digest:i?'changed':j.digest}));
    }};
    const out=await readTechnicalUpload(upload(list,chunks),dir,native);
    assert.equal(calls,1);assert.equal(out.drawings[0].options[0].body,both);assert.equal(out.drawings[1].options.length,0);
    await assert.rejects(readTechnicalUpload(upload(list,[Buffer.from('1234')]),dir,native));
    await assert.rejects(readTechnicalUpload(upload(list,chunks),dir,{batch(){throw Error('fail');}}));
    for(const bad of [null,{name:'..\\x.SLDDRW',size:4},{name:'bad.SLDPRT',size:4},{name:'a.SLDDRW',size:0}]){
      await assert.rejects(readTechnicalUpload(upload([bad],[]),dir,native));
    }
    assert.equal(calls,1);assert.deepEqual(await readdir(dir),[]);
  }finally{
    const here=await realpath(dir);
    if(dirname(here)===parent&&here===dir)await rm(here,{recursive:true,force:true});
  }
});
