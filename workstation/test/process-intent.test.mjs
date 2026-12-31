import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,writeFile,readFile,mkdir,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {resolveIntake} from '../lib/evidence.mjs';
import {deriveTurnScope} from '../lib/turn-scope.mjs';
import {verifyPlate,verifyFinish} from '../lib/process-verify.mjs';
import {Portal} from '../lib/portal.mjs';
import {Store} from '../lib/store.mjs';
import {prepare} from '../lib/assignment.mjs';
import {Scheduler} from '../lib/scheduler.mjs';
import {sourceDir,previewDir,hash,order,inputText} from '../lib/files.mjs';
import {parseBrief,newBrief,combinedValues} from '../public/instructions.mjs';
import {suggest,planErrors,target} from '../public/plan.mjs';
import {requestErrors} from '../public/spec.mjs';

const request=(text,type='turn')=>({type,text,blankMode:'default'});
const mix='外圆单边留2、内孔单边留1、两端面单边留0.5mm';
const by={outer:'2',inner:'1',end:'0.5'};

// Fictional face records, with a shoulder at either end of a hub.
// The two smaller lands have the same diameter and different spans.
function sample(plate=false){
  const length=plate?6:60,half=plate?60:50,width=plate?40:50;
  const bounds=[-half,-width,0,half,width,length],planes=[],faces=[],cylindrical_axes=[];
  const face=(code,area,b,ft='')=>faces.push({j:faces.length,code:[code,area,b],ft})-1;
  for(const [z,sign]of plate?[[0,-1],[length,1]]:[[0,-1],[12,-1],[40,1],[60,1]]){
    const id=face(4001,5000,[-half,-width,z,half,width,z]);
    planes.push({axis:'Z',station:z,face:id,sign});
  }
  const cylinder=(x,y,d,side,a,b,ft,complete=true)=>{
    const r=d/2,area=(b-a)*r*Math.PI*(complete?2:1);
    const id=face(4002,area,[x-r,y-r,a,x+r,y+r,b],ft);
    let group=cylindrical_axes.find(g=>g.center[0]===x&&g.center[1]===y);
    if(!group)cylindrical_axes.push(group={axis:'Z',center:[x,y],walls:[]});
    group.walls.push({diameter:d,complete,side,span:[a,b],area,face:id});
  };
  if(plate){
    face(4001,480,[60,-40,0,60,40,6],'基本外形');
    for(const x of [-25,30])for(const y of [-10,20])cylinder(x,y,y===20?16:10,'inner',0,6,'普通圆孔');
    cylinder(-42,0,8,'inner',0,6,'螺纹孔');
    cylinder(42,0,10,'inner',0,6,'开口槽',false);
  }else{
    cylinder(0,0,60,'outer',40,60,'后凸台');
    cylinder(0,0,100,'outer',12,40,'中段');
    cylinder(0,0,60,'outer',0,12,'前凸台');
    cylinder(0,0,32,'inner',0,60,'中心孔');
  }
  return {ok:true,model:{config:'示例',material:'45',planes,cylindrical_axes},
    bounds,faces,triangles:12,flags:[],sheets:[{name:'本序'}],
    finished:{views:[{}],marks:[{kind:4,model_mm:length,display:[String(length)]}]},
    partProps:{图号:'070123',版本:'00',名称:'试件'}};
}
const name='070123.SLDPRT';
async function preflight(text,plate=false,scan=sample(plate)){
  const r=request(text,plate?'plate':'turn');
  assert.deepEqual(requestErrors(r),{},text);
  const part=resolveIntake(scan,name,r);
  if(!plate)await deriveTurnScope({},part);
  const plan={...suggest(part),blankConfirmed:true,confirmed:true,reviewed:true};
  assert.deepEqual(planErrors(plan,part,part.spec),{},text);
  return {part,spec:part.spec,plan,id:'demo-process',item:0,created:Date.UTC(2026,0,1,1),slot:1};
}

test('单边留量按对象分配，符号和语序不改变实际加工尺寸',async()=>{
  for(const sep of [',','，','、','；','。','\n','和','及','']){
    const j=await preflight(mix.replaceAll('、',sep)+'，粗糙度 Ra ≤ 3.2');
    const o=order(j);
    assert.deepEqual(o.initial.bySurface,by);
    assert.equal(o.confirmed.ra,'3.2');
    assert.equal(o.confirmed.raLimits.all,true);
    assert.deepEqual(o.turning.outer,[64,104]);
    assert.deepEqual(o.turning.inner,[30]);
    assert.deepEqual(o.turning.cuts.filter(c=>c.kind==='end').map(c=>c.mm),[-.5,11.5,40.5,60.5]);
    assert.match(inputText(j),/Ra≤3.2/);
  }
  for(const s of ['内孔、两端面和外圆分别单边留1、0.5、2mm','端面留.5mm，外圆留2，内孔留1',
    '外圆单边余量2毫米，内孔留1，端面各留0.50','外圆留2，内孔、两端面分别留1和0.5']){
    const j=await preflight(s);
    assert.deepEqual(j.part.request.bySurface,by,s);
  }
});
test('调质条件、到位、局部保留和余量各自生效，Ra 不作为单边留量',async()=>{
  const r=parseBrief(request(mix+'，调质件单边留2mm。'));
  assert.deepEqual(combinedValues(r,false),by);
  assert.deepEqual(combinedValues(r,true),{outer:'2',inner:'2',end:'2'});
  const j=await preflight('外圆留2，内孔到位，两端面留1。外圆 Ra≤3.2，内孔 Ra1.6，其余 Ra6.3。');
  const o=order(j);
  assert.deepEqual(o.turning.inner,[32]);assert.equal(o.confirmed.inner,undefined);
  assert.deepEqual(o.confirmed.raBySurface,{outer:'3.2',inner:'1.6'});
  assert.match(inputText(j),/外圆Ra≤3.2、内孔Ra 1.6/);
});
test('同径不按行号或面号区分，按轴向范围、特征名和明确数量绑定',async()=>{
  for(const [where,want]of [['两处',[66,66]],['仅Z=0至12mm这段',[66,63]],['仅前凸台',[66,63]],
      ['仅后凸台',[63,66]],['Z=60～40',[63,66]]]){
    const job=await preflight('一般单边留1.5mm，'+where+'Φ60外圆单边留3mm。');
    const lands=job.part.rows.filter(x=>x.diameter===60).sort((a,b)=>a.span[0]-b.span[0]);
    assert.deepEqual(lands.map(r=>target(r,job.plan.picks[r.id])),want);
    if(want[0]!==want[1])assert.equal(order(job).confirmed.outer,undefined);
  }
  for(const bad of ['三处','仅其中一段','仅X=0至12mm这段','仅Z=16至18mm这段']){
    const p=resolveIntake(sample(),name,request(mix+'，'+bad+'Φ60外圆单边留3'));
    assert.ok(p.block.length,bad);
  }
});
test('普通孔、螺纹孔、开口槽分别处理，冲突不默认切割',async()=>{
  for(const phrase of ['通孔全部留到后序','所有孔均不切','普通通孔留到后序','通孔均留后序','孔全部不加工','全部贯穿孔后续再钻','不切通孔']){
    const j=await preflight('板厚8mm，外形、开口槽切到位，'+phrase+'。',true);
    const o=order(j);
    assert.equal(o.confirmed.holes,'later');
    assert.deepEqual(o.plate.holes.map(h=>h.mode),Array(4).fill('later'),phrase);
    assert.equal(o.faces.find(f=>f.kind==='opening').mode,'laser');
    assert.equal(o.faces.find(f=>f.kind==='detail').mode,'later');
  }
  for(const text of [newBrief('plate').text,'板厚8mm，普通通孔切到位。螺纹孔、侧孔留后序。']){
    const j=await preflight(text,true);
    assert.deepEqual(order(j).plate.holes.map(h=>h.mode),Array(4).fill('laser'));
  }
  const outline=await preflight('板厚 8 mm，只切外形',true);
  assert.equal(order(outline).faces.find(f=>f.kind==='opening').mode,'later');
  for(const phrase of ['通孔切到位，通孔全部不切','通孔部分留后序','通孔切割或不切','板厚10mm']){
    assert.ok(requestErrors(request('板厚8mm，'+phrase,'plate')).text,phrase);
  }
});
test('下料只切、排除、孔径例外与数量都绑定到实际切割面',async()=>{
  for(const phrase of ['只切外形和开口槽，其余留后序','仅切外形、开口槽','除通孔外其余切到位',
    '四个通孔后工序加工','通孔不在本序加工','通孔均后序加工','所有孔后续再做','孔先不切']){
    const o=order(await preflight('板厚8，'+phrase,true));
    assert.deepEqual(o.plate.holes.map(h=>h.mode),Array(4).fill('later'),phrase);
    assert.equal(o.faces.find(f=>f.kind==='opening').mode,'laser',phrase);
  }
  for(const phrase of ['除Φ16通孔外，其余通孔不切','除Φ10通孔外其余孔切到位',
    '通孔均不切，2-Φ16通孔本序切割','只切外形和Φ16通孔']){
    const o=order(await preflight('板厚8，'+phrase,true));
    assert.deepEqual(o.plate.holes.filter(h=>h.mode==='laser').map(h=>h.diameter),[16,16],phrase);
  }
  for(const phrase of ['4个通孔只切2个','靠左两个通孔留后序','4个Φ16孔切到位','2个通孔不加工']){
    const req=request('板厚8，'+phrase,'plate');
    assert.ok(requestErrors(req).text||resolveIntake(sample(true),name,req).block.length,phrase);
  }
});
test('调质条件在前、额外 R 值和手写粗糙度均不改变留量',async()=>{
  const info=parseBrief(request('调质件单边留2mm，普通件单边留1.5mm。'));
  assert.deepEqual(info.errors,[]);
  assert.deepEqual(combinedValues(info,false),{outer:'1.5',inner:'1.5',end:'1.5'});
  assert.deepEqual(combinedValues(info,true),{outer:'2',inner:'2',end:'2'});
  const o=order(await preflight(mix+' R3，表面粗糙度不超过3.2微米'));
  assert.deepEqual(o.initial.bySurface,by);
  assert.equal(o.confirmed.raLimits.all,true);
  assert.equal(o.confirmed.ra,'3.2');
  const p=resolveIntake(sample(),name,request(mix+'，仅Φ32内孔留16mm'));
  assert.ok(Object.values(planErrors({...suggest(p),confirmed:true,reviewed:true,blankConfirmed:true},p,p.spec))
    .some(s=>/孔径应大于/.test(s)));
});
test('原文、排除的面和有效余量逐一对应，工单记录实际选择及其依据',async()=>{
  const sheet='一般单边留 1.5 mm，除前凸台Φ60外其余外圆单边留 2 mm。';
  const j=await preflight(sheet);
  const o=order(j);
  const ids=j.part.rows.filter(r=>r.kind==='outer').sort((a,b)=>a.span[0]-b.span[0]).map(r=>r.id);
  const face=i=>o.faces.find(f=>f.face===ids[i]+1);
  const basis=i=>o.interpretation.decisions.find(d=>d.face===ids[i]+1);
  assert.deepEqual(ids.map((_,i)=>face(i).target),['Φ63','Φ104','Φ64']);
  assert.ok(o.interpretation.rules.every(q=>sheet.includes(q.quote)));
  assert.deepEqual(basis(0).excludedBy,[basis(2).rule]);
  assert.ok(o.interpretation.rules.find(r=>r.id===basis(0).rule).quote.includes('1.5'));
  assert.match(inputText(j),/排除 #/);
  j.plan.picks[ids[2]].allow='2.5';
  const changed=order(j);
  assert.equal(changed.interpretation.decisions.find(d=>d.face===ids[2]+1).reason,'manual');
  assert.equal(changed.faces.find(d=>d.face===ids[2]+1).target,'Φ65');
  assert.match(inputText(j),/按逐面选择/);
});
test('用几何判别长短段，位置不明只清空相关选择，明确后可直接通过',async()=>{
  for(const [word,expected]of [['短段',[66,63]],['长段',[63,66]]]){
    const j=await preflight('一般单边留1.5，Φ60外圆'+word+'单边留3');
    const rows=j.part.rows.filter(r=>r.diameter===60).sort((a,b)=>a.span[0]-b.span[0]);
    assert.deepEqual(rows.map(r=>target(r,j.plan.picks[r.id])),expected);
  }
  const p=resolveIntake(sample(),name,request('一般单边留1.5，Φ60外圆特殊位置留2'));
  const plan={...suggest(p),reviewed:true,blankConfirmed:true,confirmed:true};
  const uncertain=p.rows.filter(r=>r.diameter===60);
  assert.deepEqual(new Set(Object.keys(p.intent.pending).map(Number)),new Set(uncertain.map(r=>r.id)));
  assert.ok(planErrors(plan,p,p.spec).scope);
  assert.throws(()=>order({part:p,spec:p.spec,plan,created:1}),/特殊位置.*选择加工方式/);
  for(const {id} of uncertain)plan.picks[id]={mode:'rough',allow:'1.5'};
  assert.ok(planErrors(plan,p,p.spec).scope);
  for(const {id} of uncertain)plan.picks[id].decided=true;
  assert.deepEqual(planErrors(plan,p,p.spec),{});
});
test('时序先于工艺数值，精车后 Ra 不改变本次粗车',async()=>{
  for(const sentence of ['内孔精车后Ra1.6，本序Ra6.3','本序Ra6.3，磨后端面Ra0.8',
    '精加工后外圆Ra0.8，粗车Ra6.3','本序Ra6.3，内孔Ra1.6（精车后）']){
    const j=await preflight(mix+'。'+sentence);
    const o=order(j);
    assert.equal(o.confirmed.ra,'6.3');
    assert.equal(o.confirmed.raBySurface,undefined,sentence);
    assert.ok(o.interpretation.rules.some(r=>r.target==='ra'&&r.stage==='later'));
    assert.match(inputText(j),/后序资料，本序不用/);
  }
});
test('下料只执行本序计划，未知安排没有默认切孔结果，轮廓放量在录入即说明限制',async()=>{
  for(const text of ['四个通孔下道钻床加工','所有孔装配时配钻','通孔由钳工配钻','普通通孔留实',
    '通孔后续加工中心处理','通孔交下工步处理','所有孔另行加工']){
    const o=order(await preflight('板厚8，外形按图，'+text,true));
    assert.deepEqual(o.plate.holes.map(h=>h.mode),Array(4).fill('later'),text);
    for(const h of o.plate.holes){
      const d=o.interpretation.decisions.find(d=>d.face===h.face);
      assert.equal(d.reason,'explicit');
      assert.ok(o.interpretation.rules.some(r=>r.id===d.rule&&r.quote.includes(text)));
    }
  }
  const pp=resolveIntake(sample(true),name,request('板厚8，外轮廓切到位，Φ10通孔按蓝色标签处置','plate'));
  const plan={...suggest(pp),reviewed:true,confirmed:true,blankConfirmed:true};
  assert.ok(planErrors(plan,pp,pp.spec).scope);
  assert.equal(Object.keys(pp.intent.pending).length,2);
  for(const r of pp.rows.filter(r=>r.kind==='hole')){
    if(r.diameter===10){
      assert.equal(plan.picks[r.id].mode,'');
      plan.picks[r.id]={mode:'later',allow:'',decided:true};
    }else assert.equal(plan.picks[r.id].mode,'laser');
  }
  assert.deepEqual(planErrors(plan,pp,pp.spec),{});
  for(const target of ['外形留量1mm','外轮廓单边留2mm','周边偏置1mm','预留铣削余量','先开预孔','四周各放2mm','通孔本序先切底孔']){
    const r=request('板厚8，'+target+'，通孔切到位','plate');
    assert.match(requestErrors(r).text,/不支持/);
    assert.throws(()=>resolveIntake(sample(true),name,r),/轮廓放量/);
  }
});
test('下料先判断禁令约束的动作，禁止切的孔不会生成成品孔',async()=>{
  for(const term of ['四个通孔不得切割','孔严禁激光切割','图中普通孔不允许本序加工',
    '不准割孔','切勿激光切割所有通孔','通孔不随外轮廓一起切','通孔禁止切割以免热变形',
    '通孔按图，本次不要割','通孔暂不加工','所有孔留实不割','全部孔免切']){
    const job=await preflight('板厚8，外形照图，'+term+'。',true);
    const o=order(job),trace=o.interpretation;
    assert.deepEqual(o.plate.holes.map(h=>h.mode),Array(4).fill('later'),term);
    for(const row of o.plate.holes){
      const rel=trace.decisions.find(x=>x.face===row.face);
      const rule=trace.rules.find(x=>x.id===rel.rule);
      assert.ok(rule.quote.includes(term),term);
      assert.equal(rule.operation.negated,true);
      assert.equal(rule.operation.goal,'solid');
      assert.equal(rule.value,rel.mode);
    }
    assert.match(inputText(job),/切割 0 个，留后序 4 个/);
  }
  const p=order(await preflight('板厚8，普通圆孔均按图切，2-Φ10通孔禁止激光切割。',true));
  assert.deepEqual(p.plate.holes.filter(h=>h.mode==='laser').map(h=>h.diameter),[16,16]);
});

test('相反的强制要求只暂停实际重叠的孔，先后顺序不能替人裁定',()=>{
  const cut='2-Φ16通孔本序切割',ban='所有孔本序严禁激光切割';
  for(const pair of [[cut,ban],[ban,cut],[cut,'Φ16通孔禁止切割'],['所有孔本序切割','Φ16孔留后序'],
    ['只切外形',cut],[cut,'四个通孔留后序']]){
    const text='板厚8，'+pair.join('，')+'。',req=request(text,'plate');
    assert.deepEqual(requestErrors(req),{});
    const part=resolveIntake(sample(true),name,req);
    const plan={...suggest(part),reviewed:true,confirmed:true,blankConfirmed:true};
    const job={part,spec:part.spec,plan,created:1,slot:1,id:'example'};
    const ids=part.rows.filter(r=>r.kind==='hole'&&r.diameter===16).map(r=>r.id);
    assert.equal(ids.length,2);
    assert.deepEqual(Object.keys(part.intent.pending).map(Number),ids);
    for(const id of ids){
      assert.equal(plan.picks[id].mode,'');
      assert.equal(part.intent.sources[id],undefined);
      assert.equal(part.intent.excluded[id],undefined);
      assert.deepEqual(part.intent.pending[id].quotes,pair);
    }
    const others=part.rows.filter(r=>!ids.includes(r.id)).map(r=>[r.id,plan.picks[r.id].mode]);
    assert.ok(others.every(([,m])=>m));
    const [one,two]=ids;
    for(const choice of [{mode:'',allow:''},{mode:'laser',allow:''},
      {mode:'cast',allow:'',decided:true},{mode:'later',allow:'1',decided:true}]){
      plan.picks[one]=choice;
      assert.match(planErrors(plan,part,part.spec).scope,/要求冲突/);
      assert.throws(()=>order(job),/要求冲突/);
      assert.throws(()=>inputText(job),/要求冲突/);
    }
    plan.picks[one]={mode:'laser',allow:'',decided:true};
    assert.throws(()=>order(job),/要求冲突/);
    plan.picks[two]={mode:'later',allow:'',decided:true};
    assert.deepEqual(planErrors(plan,part,part.spec),{});
    const o=order(job),trace=o.interpretation;
    const manual=trace.decisions.filter(d=>d.conflictingRules);
    assert.deepEqual(manual.map(d=>d.mode),['laser','later']);
    for(const d of manual){
      assert.equal(d.reason,'manual');assert.ok(!d.rule&&!d.excludedBy);
      assert.deepEqual(d.conflictingRules.map(n=>trace.rules[n-1].quote),pair);
    }
    assert.deepEqual(others.map(([id])=>[id,o.faces.find(f=>f.face===id+1).mode]),others);
    assert.match(inputText(job),/已裁定冲突 #\d+、#\d+/);
    if(pair.includes(ban))assert.equal(o.plate.holes.filter(h=>h.mode==='later').length,3);
  }
});
test('明确排除、其余孔、普通默认分组和一致指令仍直接放行',async()=>{
  for(const s of ['除Φ16通孔外，所有孔本序严禁激光切割','所有孔本序严禁激光切割，Φ16孔除外',
    '所有孔本序严禁激光切割，除Φ16孔外','只切外形和Φ16孔',
    '2-Φ16通孔本序切割，其余孔本序严禁激光切割','通孔均不切，2-Φ16通孔本序切割',
    '所有孔本序严禁激光切割，唯独Φ16孔本序切割','所有孔禁止切割，2-Φ16孔禁止切割']){
    const job=await preflight('板厚8，'+s+'。',true),o=order(job);
    assert.deepEqual(o.plate.holes.filter(h=>h.mode==='laser').map(h=>h.diameter),
      s.endsWith('Φ16孔禁止切割')?[]:[16,16],s);
    assert.ok(o.interpretation.decisions.every(d=>!d.conflictingRules&&d.reason!=='manual'));
  }
});

test('去毛刺和检验不改变本序切割目标，其他实际制孔动作不能被吞掉',async()=>{
  for(const end of ['后由钳工去毛刺','后再检验','，钳工去毛刺','后检查孔径','后由检验员测量尺寸','并去除毛刺']){
    const job=await preflight('板厚8，外形按图，四孔本序激光切到位'+end,true);
    const o=order(job);
    assert.deepEqual(o.plate.holes.map(h=>h.mode),Array(4).fill('laser'),end);
    assert.match(inputText(job),/切割 4 个，留后序 0 个/);
  }
  for(const target of ['本序先割引孔，后序铰','仅开导孔','先割底孔再扩孔','只切预孔','先割引孔，后道铰至Φ16']){
    const req=request('板厚8，外形按图，通孔'+target,'plate');
    assert.match(requestErrors(req).text,/不支持.*引孔/,target);
    assert.throws(()=>resolveIntake(sample(true),name,req),/不支持/);
  }
  // Unknown target or qualifier returns only the affected pair to the form.
  for(const v of ['按黄色标记切割','只作激光划线','切割后再扩孔','按上一版要求处理']){
    const text='板厚8，普通通孔切到位，Φ10通孔'+v;
    const part=resolveIntake(sample(true),name,request(text,'plate'));
    const plan={...suggest(part),blankConfirmed:true,confirmed:true,reviewed:true};
    assert.ok(planErrors(plan,part,part.spec).scope,text);
    assert.throws(()=>order({part,plan,spec:part.spec}),/请选择|选择加工方式/);
    for(const row of part.rows.filter(x=>x.kind==='hole')){
      const q=plan.picks[row.id];
      if(row.diameter===10){
        assert.equal(q.mode,'');
        assert.ok(part.intent.pending[row.id].quote.includes(v));
        q.mode='later';q.decided=true;
      }else assert.equal(q.mode,'laser');
    }
    assert.deepEqual(planErrors(plan,part,part.spec),{});
  }
});

test('仅下轮廓和名义外形尺寸分开处理，不能用放量后的尺寸替代模型',async()=>{
  for(const term of ['仅切轮廓','只下外轮廓','仅激光切割外形','下料只切外廓']){
    const o=order(await preflight('板厚8，'+term,true));
    assert.ok(o.plate.holes.every(h=>h.mode==='later'));
    assert.equal(o.faces.find(f=>f.kind==='opening').mode,'later');
    assert.ok(o.interpretation.rules.filter(r=>r.outsideList).every(r=>r.operation.goal==='solid'));
  }
  const m=order(await preflight('板厚8，外形80×120mm按图切，普通孔全部留实。',true));
  assert.ok(m.plate.holes.every(h=>h.mode==='later'));
  const p=resolveIntake(sample(true),name,request('板厚8，外形122×82mm，通孔切割','plate'));
  assert.ok(p.block.some(x=>/外形.*与模型/.test(x)));
});

test('从同一句中的并列、排除与长短配对选取加工面，不跨句猜范围',async()=>{
  const make=async word=>order(await preflight('一般单边留1.5，'+word));
  const outer=async word=>(await make(word)).faces.filter(r=>r.kind==='outer')
    .sort((a,b)=>a.face-b.face).map(r=>r.target);
  for(const word of ['前凸台除外，其余外圆留2','外圆留2（前凸台除外）','不含前凸台的外圆留2'])
    assert.deepEqual(await outer(word),['Φ64','Φ104','Φ63'],word);
  for(const word of ['前凸台和后凸台留2','前后凸台均留2','前凸台、后凸台留2'])
    assert.deepEqual(await outer(word),['Φ64','Φ103','Φ64'],word);
  assert.deepEqual(await outer('除前凸台、后凸台外，其余外圆留2'),['Φ63','Φ104','Φ63']);
  assert.deepEqual(await outer('Φ60外圆长段留2，短段留1'),['Φ64','Φ103','Φ62']);
  assert.deepEqual(await outer('Φ60外圆短段留1，长段留2'),['Φ64','Φ103','Φ62']);
  assert.equal((await make('内孔禁止本次加工')).faces.find(x=>x.kind==='inner').mode,'later');
  for(const text of ['图中标红外圆，单边留2','外圆按标记留实','前凸台或后凸台留3','Φ60外圆长段留2。短段留1']){
    const p=resolveIntake(sample(),name,request('一般单边留1.5，'+text));
    assert.ok(Object.values(p.intent.pending).length,text);
    assert.ok(Object.values(p.intent.pending).every(v=>v.quote.length));
  }
});

test('只允许能落到本序整组面的 Ra，局部要求不会被扩大',async()=>{
  const m=order(await preflight(mix+'。外圆，内孔Ra3.2，其余Ra6.3，端面精车要求Ra0.8。'));
  assert.deepEqual(m.confirmed.raBySurface,{outer:'3.2',inner:'3.2'});
  assert.equal(m.confirmed.ra,'6.3');
  assert.ok(m.interpretation.rules.some(r=>r.stage==='later'&&r.value==='0.8'));
  for(const term of ['右端面','法兰外圆','标记的孔','Φ60外圆短段']){
    const req=request(mix+'。'+term+'Ra3.2，其余Ra6.3');
    assert.match(requestErrors(req).text,/局部粗糙度/);
  }
});

test('有实质冲突的留量或未读出的 Ra 阻止预检，不沿用首个值或缺省值',()=>{
  for(const text of [mix+'、内孔留2',mix+'，Ra≤',mix+'，Ra≤3.2，Ra6.3',
    '外圆单边留1~2、内孔留1','外圆、端面、内孔分别留1、2','外圆单边留2、内孔单边留','外圆双边留2']){
    assert.ok(requestErrors(request(text)).text,text);
  }
});

test('通孔按最终选择与复开的实体比对，翻面、换厚度轴和开口圆弧仍能正确放行',async()=>{
  const j=await preflight('板厚8，普通通孔切到位，Φ16通孔留后序。',true);
  const o=order(j);
  assert.deepEqual(o.plate.holes.filter(h=>h.mode==='laser').map(h=>h.diameter),[10,10]);
  const group=(x,y,d,complete=true)=>({axis:'X',center:[x,y],walls:[{complete,side:'inner',diameter:d,span:[4,12]}]});
  const groups=[group(35,30,10),group(90,30,10),group(102,40,10,false)];
  const scan={bounds:[4,0,0,12,120,80],model:{cylindrical_axes:groups}};
  const dims=[{model_mm:10,display:['2-Φ10 通孔']}];
  const verify=()=>verifyPlate(j,scan,dims,d=>dims.some(m=>m.model_mm===d));
  assert.equal(verify().measured.length,2);
  groups[0].center[0]=36;
  assert.throws(verify,/孔心/);
  groups[0].center[0]=35;
  groups.push(group(35,60,16));
  assert.throws(verify,/孔径或数量/);
  groups.pop();
  dims[0].display=['4-Φ10 通孔'];assert.throws(verify,/数量不符/);
  dims[0].display=['2-Φ10 通孔'];
  const [first]=o.plate.holes.filter(h=>h.mode==='laser');
  j.plan.picks[first.face-1].mode='later';
  assert.equal(order(j).plate.holes.find(h=>h.face===first.face).mode,'later');
  assert.throws(verify,/孔径或数量/);
  groups.shift();
  dims[0].display=['Φ10 通孔'];
  assert.equal(verify().measured.length,1);
});

test('复开优先读取实际原生 Ra，不把其他尺寸当成粗糙度，也不因格式无法读取就误退',async()=>{
  const j=await preflight(mix+'，Ra≤3.2');
  const scan={sheets:[{sheetFinish:[{symbol:1,display:['3.2']}]}],finished:{marks:[{kind:4,display:['3.2']}]}};
  assert.deepEqual(verifyFinish(j,scan).general,[3.2]);
  scan.sheets[0].sheetFinish[0].display=['6.3'];
  assert.throws(()=>verifyFinish(j,scan),/粗糙度/);
  scan.sheets[0].sheetFinish=[];
  assert.ok(verifyFinish(j,scan).review);
});

test('从预检到正式派工输入，一份最终选择同时决定网页、JSON 和文字，旧确认不能覆盖新要求',async t=>{
  const root=await mkdtemp(join(tmpdir(),'process-confirm-'));
  const db=new Store(root,5),cfg={station:root,parallel:5,outputRoot:root};
  t.after(async()=>{db.close();await rm(root,{recursive:true,force:true});});
  const portal=new Portal(db,cfg,root);
  const slots=Array.from({length:5},(_,i)=>({no:i+1,id:'00000000-0000-0000-0000-00000000000'+(i+1),group:'rough'}));
  const scheduler=new Scheduler(db,cfg,root,portal.native,slots,{factory(){throw Error('No live worker in this test');}});
  const assigned=[];
  scheduler.begin=(job,d)=>assigned.push({job,d});
  const at=Date.UTC(2026,0,1,1);
  t.mock.timers.enable({apis:['Date'],now:at});
  portal.scheduler=scheduler;
  for(const [text,plate] of [[mix+'，Ra≤3.2',false],['板厚8，通孔均不切。',true],
    ['板厚8，所有孔由钳工配钻。',true],['板厚8，四个通孔按临时方案处置。',true],
    ['板厚8，2-Φ16通孔本序切割，所有孔本序严禁激光切割。',true]]){
    const fake=sample(plate);
    const spec=request(text,plate?'plate':'turn'),user={id:'demo',name:'试用'};
    const files=[name,'试件成品图.SLDDRW'].map(name=>({name,size:3}));
    const {id}=portal.create(user,{spec,files});
    const intake=db.intake(id);
    const dir=previewDir(root,intake,0);
    await mkdir(sourceDir(root,intake,0),{recursive:true});await mkdir(dir,{recursive:true});
    for(const [i,f] of files.entries()){
      const file=join(sourceDir(root,intake,0),f.name);
      await writeFile(file,'A0'+i);
      f.digest=await hash(file);
    }
    fake.model.model_digest=files[0].digest;fake.finished.drawing_digest=files[1].digest;
    await writeFile(join(dir,'scan.json'),JSON.stringify(fake));
    await writeFile(join(dir,'page-0.png'),'synthetic');
    const p=await portal.native.resolveTurning(fake,files,intake.pairs[0].spec,{},dir);
    const d=db.saveIntake(id,{files,state:'ready',revision:1,parts:[p]},'uploading');
    const plan={...suggest(p),blankConfirmed:true};
    let revision=1;
    if(text.includes('临时方案')||text.includes('严禁')){
      const ids=Object.keys(p.intent.pending);
      assert.equal(ids.length,text.includes('严禁')?2:4);
      for(const state of ['unset','stale']){
        if(state==='stale')for(const id of ids)plan.picks[id]={mode:'laser',allow:''};
        const draft=portal.saveDraft(d,{revision,selected:[true],plans:[plan]});
        assert.throws(()=>portal.confirm(d,draft),/选择加工方式/);
        assert.equal(db.active().length,0);
        revision=draft.revision;
      }
      for(const id of ids)plan.picks[id]={mode:'later',allow:'',decided:true};
    }
    const saved=portal.saveDraft(d,{revision,selected:[true],plans:[plan]});
    const proof=portal.confirm(d,saved),item=proof.items[0];
    const send=()=>portal.submit(d,{revision:proof.revision,ticket:proof.ticket,complete:true,acknowledged:[item.code]});
    const changed=structuredClone(p);
    if(plate)changed.plateRules.hole='laser';else changed.spec.ra='6.3';
    db.saveIntake(id,{parts:[changed]});
    assert.throws(send,/加工要求/);assert.equal(db.active().length,0);
    db.saveIntake(id,{parts:[p]});
    const [j]=send();
    assert.equal(assigned.at(-1).job.id,j.id);
    const packet=await prepare(cfg,root,db.intake(id),j);
    const record=JSON.parse(await readFile(join(packet.root,'order.json'),'utf8'));
    assert.deepEqual(record.faces,order(j).faces);
    assert.deepEqual(record.interpretation,order(j).interpretation);
    if(text.includes('临时方案'))assert.equal(record.interpretation.decisions.filter(q=>q.clarified).length,4);
    if(text.includes('严禁')){
      const resolved=record.interpretation.decisions.filter(q=>q.conflictingRules);
      assert.equal(resolved.length,2);
      assert.ok(resolved.every(q=>q.reason==='manual'&&!q.excludedBy));
      assert.match(inputText(j),/已裁定冲突/);
    }
    assert.equal(record.requirements,text);
    assert.equal(await readFile(join(packet.root,'工艺输入单.txt'),'utf8'),inputText(j));
    if(plate){
      assert.deepEqual(item.plate,record.plate);
      assert.equal(record.plate.holes.length,4);
      assert.ok(record.plate.holes.every(h=>h.mode==='later'));
    }else{
      assert.deepEqual(record.turning,item.turning);
      assert.deepEqual(record.turning.inner,[30]);assert.equal(record.confirmed.ra,'3.2');
      assert.deepEqual(record.initial.bySurface,by);
    }
    db.move(j.id,[j.state],{state:'interrupted',reason:'虚构件仅核对派工内容，未启动 CAD'});
  }
});
