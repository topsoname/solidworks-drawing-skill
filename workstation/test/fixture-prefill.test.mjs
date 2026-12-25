import test from 'node:test';
import assert from 'node:assert/strict';
import {fixtureNumber} from '../lib/fixture.mjs';
import {newBrief,parseBrief} from '../public/instructions.mjs';
import {briefForPart,fixtureRole} from '../public/fixture-profile.mjs';
import {fixturePlan,resumeFixture,fixtureErrors,fixtureSurfaces,fixtureHoles} from '../public/fixture.mjs';
import {suggest} from '../public/plan.mjs';
import {fixtureTask,fixtureGuidance} from '../lib/fixture-task.mjs';
import {order,inputText} from '../lib/files.mjs';

const face=(id,y,sign,area=7000)=>({id,mountable:true,normal:[0,sign,0],box:[0,y,0,100,y,80],area,
  title:'面 '+(id+1),label:'Y = '+y,feature:'凸台'});
const holes=(kind,entry,exit,n=4)=>Array.from({length:n},(_,i)=>({
  kind,entry,exit,d:10,through:exit!=null,cb:kind==='cb'?16:null,
  id:kind+i,depth_axis:[0,entry===0?1:-1,0],xyz:[15+i*15,entry===0?0:24,10]
}));
function part(name,operations){
  const request=newBrief('fixture',name);
  return {configChosen:true,config:'默认',configIndex:0,role:fixtureRole(name),name,request,brief:request.text,
    spec:{type:'fixture',material:'45'},material:'45',id:'0001',geometryKey:'fixture',rows:[face(0,0,-1),face(1,24,1)],
    bounds:[0,0,0,100,24,80],extent:[100,24,80],block:[],autoMount:null,autoContacts:[],operations,
    sources:[{name:name+'.SLDPRT'}]};
}
const errors=(p,plan=fixturePlan(p))=>fixtureErrors({...plan,confirmed:true,reviewed:true},p);
test('工艺框仅预填本件可变值，模板独立，保留前导零',()=>{
  const a=newBrief('fixture','零件-支撑块.SLDPRT'),b=newBrief('fixture','滑块-夹具底板.SLDPRT');
  assert.doesNotMatch(a.text+b.text,/孔表|尺寸链|背面|底板|块件|焊接/);
  assert.doesNotMatch(a.text,/接触|1\.6/);
  assert.equal(parseBrief(b).roughness['安装面'],1.6);
  assert.equal(parseBrief(a).roughness['安装面'],3.2);
  assert.equal(fixtureNumber('压板００１２３４-22×35'),'001234');
  assert.equal(fixtureNumber('侧边顶紧块3.00123450-3M8xM16'),'00123450');
  assert.match(newBrief('turn').text,/单边留/);assert.match(newBrief('plate').text,/激光下料/);
});
test('按支承外界、实际孔口确定墩子，排除内板，保留明示值',()=>{
  const p=part('测试墩子',[...holes('diameter',0,2),...holes('tap',1,null),...holes('diameter',3,4)]);
  p.rows.push(face(2,3,1),face(3,8,-1,7900),face(4,10,1,7900));
  assert.equal(suggest(p).mount,0);assert.deepEqual(suggest(p).contacts,[1]);
  assert.deepEqual(errors(p),{});
  p.autoMount=3;p.autoContacts=[2];assert.equal(suggest(p).mount,3);assert.deepEqual(suggest(p).contacts,[2]);
  assert.ok(errors(p,{...suggest(p),contacts:[3]}).contacts);
});
test('同面的沉孔按进刀端区分，圆板只有确认贯通中心孔才预选孔心',()=>{
  const p=part('测试夹具底板',[...holes('cb',0,1),...holes('tap',1,null)]);
  assert.deepEqual(suggest(p).contacts,[1]);assert.equal(suggest(p).mount,0);
  assert.equal(suggest(p).tableOrigin,'corner');
  assert.match(fixtureHoles(p,suggest(p)),/背面/);
  p.roundBase=true;p.centerHole={d:60};p.tableOrigin='';
  assert.equal(suggest(p).tableOrigin,'center');
  assert.deepEqual(errors(p),{});
  p.operations=holes('tap',1,null);
  assert.doesNotMatch(fixtureHoles(p,suggest(p)),/背面|侧孔/);
  p.centerHole=null;
  assert.notEqual(suggest(p).tableOrigin,'center');
});
test('续办补齐缺项，识别沉孔环底，不改已选的有效面与原草稿',()=>{
  const p=part('测试底板',[...holes('cb',0,1),...holes('tap',1,null)]);
  p.operations[0].cb_depth=8;
  p.rows.push({...face(2,8,-1,Math.PI/4*(16**2-10**2)),box:[7,8,2,23,8,18]});
  const saved={...suggest(p),mount:2,contacts:[]},next=resumeFixture(p,saved);
  assert.equal(next.mount,0);assert.deepEqual(next.contacts,[1]);
  assert.equal(saved.mount,2);assert.deepEqual(saved.contacts,[]);
  assert.match(errors(p,saved).mount,/沉孔底面/);
  const manual={...saved,mount:1,contacts:[0]};
  assert.deepEqual(resumeFixture(p,manual),manual);
});
test('块件沉孔出口和定位孔优先，同等依据不猜，配置变更不承接面号',()=>{
  const p=part('测试定位块',holes('cb',0,1));
  assert.equal(suggest(p).mount,1);
  p.operations=holes('diameter',0,1);
  assert.equal(suggest(p).mount,null);assert.ok(errors(p).mount);
  p.operations.push(...holes('blind',1,null,2));
  assert.equal(suggest(p).mount,1);
  p.configChosen=false;assert.equal(suggest(p).mount,null);assert.ok(errors(p).config);
});
test('旧工单保留原文，只把本件实际面和例外送往工位',()=>{
  const p=part('试制支撑块',holes('cb',0,1));
  const old='按模型实际加工配置出图，参照同类夹具图确定视向及统一尺寸基准。底板采用原生孔表，背面沉孔在表内注明，其余零件采用连续尺寸链。\n'+
    '块件安装面 Ra 3.2，底板及墩子安装面 Ra 1.6，主要接触面 Ra 3.2，其余加工面 Ra 6.3。配合及公差按模型要求。';
  p.request.text=p.brief=old;
  const job={spec:p.spec,part:p,plan:suggest(p),created:Date.now(),originalText:old};
  const worker=()=>JSON.stringify([fixtureTask(order(job),job),fixtureGuidance(job)]);
  assert.equal(briefForPart(old,p.name),newBrief('fixture',p.name).text.replace('按模型。','按模型要求。'));
  assert.doesNotMatch(worker(),/背面|底板|孔表|墩子|originalText|主要接触面/);
  assert.match(inputText(job),/仅存档/);
  p.brief=p.request.text='安装面 Ra 0.8，其余加工面 Ra 3.2。保留原倒角。';
  assert.equal(fixtureSurfaces(p,job.plan).mount,.8);
  assert.match(worker(),/原倒角/);assert.doesNotMatch(worker(),/1\.6|6\.3/);
  assert.equal(fixtureTask(order(job),job).confirmed.mount.Ra,.8);
  p.request.text=p.brief='安装面 Ra 1.6，面2 Ra 0.8。';assert.ok(errors(p).text);
});

test('仅有数字编号的夹具照常预填，参考沉孔出口，方向冲突不猜',()=>{
  const p=part('00010000',holes('cb',0,1));
  assert.equal(suggest(p).role,'other');
  assert.equal(suggest(p).mount,1);
  assert.match(p.brief,/安装面 Ra 3\.2/);assert.match(p.brief,/其余加工面 Ra 6\.3/);
  assert.deepEqual(errors(p),{});
  p.operations.push(...holes('cb',1,0));assert.equal(suggest(p).mount,null);
});
test('技术条目只传一次，原文只存档，复开核对原生注释',async()=>{
  const {technicalBody}=await import('../public/fixture-technical.mjs');
  const {verifyTechnical}=await import('../lib/fixture-verify.mjs');
  const p=part('支撑块',holes('cb',0,1));
  const items=['1. 清除毛刺。','2. 其余技术要求按图。'];
  const raw='技术要求：\r\n技 术 要 求\r\n'+items.join('\r\n');
  assert.equal(technicalBody(raw),items.join('\n'));
  p.request.technical=technicalBody(raw);
  const job={spec:p.spec,part:p,plan:suggest(p),created:Date.now(),originalTechnical:'1. 最初条目。'};
  const packet=fixtureTask(order(job),job);
  assert.deepEqual(packet.technicalItems,items);
  assert.doesNotMatch(JSON.stringify(packet),/最初条目/);
  assert.match(inputText(job),/技术要求\r\n1\. 清除毛刺/);
  assert.match(inputText(job),/最初条目/);
  const mark={kind:6,note:'技术要求\r\n'+items.join('\r\n')};
  assert.doesNotThrow(()=>verifyTechnical(p.request,[mark]));
  for(const notes of [[],[mark,mark],[{kind:6,note:raw}],[{...mark,note:mark.note.replace('2.','3.')}],[{kind:4,note:mark.note}]]){
    assert.throws(()=>verifyTechnical(p.request,notes),/技术要求/);
  }
  assert.doesNotThrow(()=>verifyTechnical({},[]));
});
