import {test} from 'node:test';
import assert from 'node:assert/strict';
import {verifyFixture} from '../lib/fixture-verify.mjs';

// Construct independent drawings and a reduced solid. No CAD installation or
// private model data is needed. Two pads have different face IDs at the same level.
function sample({tap=false,complete=true}={}){
  const front=[0,0,1],back=[0,0,-1];
  const rows=[{normal:front},{normal:front},{normal:back,box:[0,0,0,80,40,0]}];
  const operations=[10,28,52,70].map((x,i)=>{
    const id=rows.length;
    rows.push({id,surface:4002,box:[x-4,6,tap?10:0,x+4,14,30]});
    return {id,entry:tap?0:i<2?0:1,exit:tap?null:2,faces:[id],d:8,depth_axis:back,
      xyz:[x,10,30],through:!tap,kind:tap?'tap':'diameter',
      ...(tap?{thread:'M10',thread_depth:14,pilot:20}:{})};
  });
  const part={id:'AX',outputId:'AX',name:'试件',rev:'00',material:'45',extent:[80,40,30],
    config:'A',configIndex:1,configChosen:true,sources:[{name:'AX.SLDPRT',digest:'abc'}],
    request:{text:'锐角倒钝。'},operations,rows,holeSides:{complete,holes:[],fits:{}}};
  const plan={role:'block',configuration:1};
  const links=Object.entries({图号:'AX',名称:'试件',版本:'00',图类:'工装图',材质:'45'}).map(([k,v])=>['"'+k+'"',v]);
  const views=[['正',front],['背',back],['侧',[0,1,0]]].map(([name,viewNormal])=>({sheet:'页',name,viewNormal}));
  const scan={fixture:true,fixtureHoleEvidence:1,model:{config:part.config},sheets:[{links}],finished:{views,marks:[]}};
  const dim={sheet:'页',view:'背',kind:4,name:'RD1',dim_type:6,hole_callout:tap,primary_si:.008,
    ...(tap?{viewNormal:back,circles:[{center:[52,10,10],normal:null,axis:front,radius:4,sweep:Math.PI*2}],
      display:['反面 4-M10','<HOLE-DEPTH>','14','<MOD-DIAM>','8','<HOLE-DEPTH>','20']}:
      {model_mm:8,display:['4-','<MOD-DIAM>','8 通孔']})};
  const verify=(...dims)=>verifyFixture({part,plan},scan,[{digest:'abc'},{}],part.extent,()=>true,dims);
  return {part,scan,dim,verify,front,back};
}

test('同一高度的两个独立平面上的普通通孔可共用原生智能直径',()=>{
  const {dim,verify}=sample();
  assert.equal(verify(dim),true);
  assert.equal(verify({...dim,view:'正',display:['4×Φ8 完全贯穿']}),true);
  const two={...dim,display:['2-Φ8 通孔']};
  assert.equal(verify(two,{...two,name:'RD2'}),true);
  for(const change of [{display:['3-Φ8 通孔']},{display:['5-Φ8 通孔']},{display:['4-Φ9 通孔']},
    {view:'侧'},{model_mm:7},{primary_si:.007},{dim_type:2},{dangling:true},{override:true},{unmeasured:true}])
    assert.throws(()=>verify({...dim,...change}),/孔|直径/);
  assert.throws(()=>verify(dim,{...dim,name:'RD2'}),/孔/);
});

test('普通智能直径不能冒充盲孔、螺纹、配合或沉孔，也不能跨高度合并',()=>{
  for(const change of [{through:false,pilot:12},{thread:'M10'},{cb:14,cb_depth:6},{xyz:[10,10,32]}]){
    const {part,dim,verify}=sample();
    Object.assign(part.operations[0],change);
    assert.throws(()=>verify(dim),/孔/);
  }
  const {part,dim,verify}=sample();
  part.holeSides.fits[part.operations[0].id]={code:'H7',high:.015,low:0};
  assert.throws(()=>verify(dim),/孔/);
  for(const text of ['4-M10 通孔','4-Φ8 深20','4-Φ8 通孔⌴Φ12深3'])
    assert.throws(()=>verify({...dim,display:[text]}),/孔/);
});

for(const complete of [true,false]){
  test('盲螺孔合标允许反面或背面标记，挂接实际底孔圆。全件孔向已完整识别 '+complete,()=>{
    const {dim,verify,front}=sample({tap:true,complete});
    for(const prefix of ['反面 4-','背面 4×','4-背面 '])
      assert.equal(verify({...dim,display:[prefix+'M10',...dim.display.slice(1)]}),true);
    const direct={...dim,view:'正',viewNormal:front,display:['4-M10',...dim.display.slice(1)],
      circles:[{...dim.circles[0],center:[52,10,30],normal:front}]};
    assert.equal(verify(direct),true);
    assert.throws(()=>verify({...direct,display:dim.display}),/孔/);
    assert.throws(()=>verify({...dim,display:direct.display}),/孔/);
    for(const [i,value] of [[0,'反面 3-M10'],[0,'背面 5-M10'],[0,'反面 背面 4-M10'],[2,'15'],[4,'9'],[6,'19']]){
      const display=dim.display.slice();display[i]=value;
      assert.throws(()=>verify({...dim,display}),/孔/);
    }
    for(const props of [{center:[52,10,16]},{center:[52,10,30]},{center:[30,10,10]},
      {axis:[1,0,0]},{radius:5},{normal:[0,0,-1]},{sweep:0}])
      assert.throws(()=>verify({...dim,circles:[{...dim.circles[0],...props}]}),/孔/);
    for(const props of [{view:'侧'},{viewNormal:front},{circles:[]},{primary_si:.009},{hole_callout:false}])
      assert.throws(()=>verify({...dim,...props}),/孔/);
  });
}

test('历史普通图读回没有视向时仍核对反面合标数量与两层深度',()=>{
  const {scan,dim,verify}=sample({tap:true,complete:false});
  delete scan.fixtureHoleEvidence;
  delete dim.viewNormal;delete dim.circles;
  assert.equal(verify(dim),true);
  assert.throws(()=>verify({...dim,display:['反面 5-M10',...dim.display.slice(1)]}),/孔/);
  assert.throws(()=>verify({...dim,display:[...dim.display.slice(0,-1),'18']}),/孔/);
});
