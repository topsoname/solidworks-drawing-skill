import {test} from 'node:test';
import assert from 'node:assert/strict';
import {buildHoleSides,fixtureScope} from '../lib/fixture-scope.mjs';
import {fixtureScope as previewScope} from '../public/fixture-hole-scope.mjs';
import {fixtureErrors} from '../public/fixture.mjs';
import {fixtureTask,fixtureGuidance} from '../lib/fixture-task.mjs';
import {verifyFixture} from '../lib/fixture-verify.mjs';

// Artificial plate-shaped clamp, modelled in millimetres for this suite.
// The clamp mounts at Z=66. On its underside are two pads with three
// openings, one machined in two separate features. All input is generated.
function clamp({mirror=1,rotate=0,stepped=true}={}){
  const point=(x,y,z)=>{
    const xyz=[x,y,z*mirror];
    return xyz.slice(rotate).concat(xyz.slice(0,rotate));
  };
  const vector=dz=>point(0,0,dz);
  const faces=[],bores={},operations=[],issues=[],wizards=[],native_fits=[];
  const add=(ft,type,area,lo,hi,props)=>{
    const a=point(...lo),b=point(...hi);
    const bounds=[...a.map((v,i)=>Math.min(v,b[i])),...a.map((v,i)=>Math.max(v,b[i]))];
    const j=faces.length;
    faces.push({j,ft,code:[type,area,bounds],props,rev:true});
    return j;
  };
  const plane=(x1,x2,z,n)=>add('pad',4001,(x2-x1)*36,[x1,0,z],[x2,36,z],vector(n));
  const mount=plane(0,82,66,1),padA=plane(0,45,3,-1),padB=plane(45,82,6,-1);
  function surface(ft,kind,x,y,z,r,end,axis,origin=z){
    const area=kind===4002?2*Math.PI*r*Math.abs(end-z):Math.PI*r*Math.hypot(end-z,r);
    const id=add(ft,kind,area,[x-r,y-r,z],[x+r,y+r,end],[...point(x,y,origin),...vector(axis),r]);
    if(kind===4003)faces[id].cone_edges=1;
    return id;
  }
  function blind(entry,x,y,d,depth,thread=null){
    const z=entry===mount?66:entry===padA?3:6;
    const direction=entry===mount?-1:1,end=z+depth*direction;
    const feature='hole-'+entry+'-'+x;
    const id=surface(feature,4002,x,y,z,d/2,end,direction);
    const tip=surface(feature,4003,x,y,end,d/2,end+direction,direction);
    bores[id]=[[entry,id],[tip,id]];
    const operation={id,entry,d,feature,faces:[id],xyz:point(x,y,z),depth_axis:vector(direction),
      through:false,exit:null,kind:thread?'tap':'blind',pilot:depth,thread,thread_depth:thread?13:null};
    operations.push(operation);
    return operation;
  }
  const tapped=[14,33,52].map(x=>blind(mount,x,11,4.2,18,'M5'));
  const dowel=blind(mount,68,24,6,10);
  native_fits.push([dowel.feature,'dimension',6,8,0,.018,'H8',''],['another-feature','dimension',6,8,0,.012,'H7','']);
  const reverse=blind(padA,14,22,4.2,18,'M5');
  blind(padA,33,22,9,12);
  let outer,inner,shoulder;
  if(stepped){
    outer=surface('recess',4002,60,19,6,4,9,1);
    shoulder=add('recess',4001,Math.PI*(4**2-1.65**2),[56,15,9],[64,23,9],vector(-1));
    inner=surface('tap',4002,60,19,9,1.65,20,1,6);
    const tip=surface('tap',4003,60,19,20,1.65,21,1);
    bores[outer]=[[outer,padB],[outer,shoulder]];
    bores[inner]=[[inner,shoulder],[inner,tip]];
    issues.push({code:'layer',faces:[outer]},{code:'layer',faces:[inner]});
    wizards.push({feature:'tap',codes:[inner,tip],FastenerSize:'M4',ThreadDiameter:4,TapDrillDiameter:3.3,
      TapDrillDepth:14,ThreadDepth:9,EndCondition:0,ThreadEndCondition:0});
  }else blind(padB,60,19,5,8);
  const config='example',geometryKey='generated-clamp';
  const input={config,geometryKey,faces,bores,wizards,bodies:1,native_fits,holes:{operations,issues}};
  const rows=faces.map(({j,code,props})=>({id:j,normal:code[0]===4001?props:null,box:code[2],mountable:code[0]===4001}));
  const request={type:'fixture',text:'安装面对侧的三处孔本序不加工。',technical:'1. 清洁表面。'};
  const part={config,geometryKey,configChosen:true,configIndex:7,operations,rows,request,brief:request.text,
    role:'block',block:[],name:'示例夹块',id:'007',outputId:'007',rev:'03',material:'6061',
    extent:[82,36,63],sources:[{name:'demo.SLDPRT',digest:'example'}],nativeReview:issues.length};
  const plan={configuration:7,mount,role:part.role,contacts:[],noContact:false,datumFaces:[],tableOrigin:'corner',
    picks:{},confirmed:true,reviewed:true};
  function resolve(){
    part.holeSides=JSON.parse(JSON.stringify(buildHoleSides(input,part)));
    return fixtureScope(part,plan);
  }
  resolve();
  return {input,part,plan,mount,padA,padB,outer,inner,shoulder,tapped,dowel,reverse,resolve};
}

test('三个方向及镜像按实体入口计数，独立加工的孔层共享一个孔口',()=>{
  for(const rotate of [0,1,2])for(const mirror of [-1,1]){
    const {part,plan,padA,padB,outer,inner,tapped,dowel}=clamp({rotate,mirror});
    const original=structuredClone(part);
    const result=fixtureScope(part,plan);
    assert.deepEqual(result,previewScope(part,plan));
    assert.equal(part.holeSides.complete,true);
    assert.deepEqual(result.operations,[...tapped,dowel]);
    assert.deepEqual(result.omitted.map(h=>h.entry),[padA,padA,padB]);
    assert.deepEqual(result.omitted.at(-1).faces,[outer,inner]);
    assert.deepEqual(result.omitted.at(-1).layers.map(l=>l.length),[3,11]);
    assert.match(result.summary,/3 个孔.*M5.*Φ9.*Φ8.*M4/);
    assert.deepEqual(part,original);
  }
});

test('按当前配置读面号，允许不同孔数和未分层的入口',()=>{
  const {part,plan,padA,padB,resolve}=clamp({stepped:false});
  part.request.text='面'+(padA+1)+'的两个孔均不加工。';
  assert.deepEqual(resolve().omitted.map(h=>h.entry),[padA,padA]);
  assert.equal(resolve().operations.length,5);
  part.request.text='面'+(padA+1)+'与面'+(padB+1)+'的３个孔无需加工。';
  assert.equal(resolve().operations.length,4);
  plan.role='base';
  assert.deepEqual(resolve().operations,part.operations);
  assert.equal(resolve().omitted.length,0);
});

test('工艺要求才可改变范围，技术正文、矛盾和不明指代在提交前提示',()=>{
  const {part,plan,mount}=clamp();
  const errors=(text,technical='')=>{
    part.brief=part.request.text=text;
    part.request.technical=technical;
    return fixtureErrors(plan,part);
  };
  assert.deepEqual(errors('与安装面相对的面上３孔不加工。安装面销孔按模型。','1. 孔口去毛刺。'),{});
  assert.match(errors('安装面对侧2个孔本次不加工。').text,/实测有 3 个/);
  assert.match(errors('面'+(mount+1)+'的四个孔不加工。安装面螺纹孔照常攻丝。').text,/不一致/);
  assert.match(errors('安装面对面三孔不加工。','1. M5 螺纹孔必须全部加工。').text,/不一致/);
  assert.match(errors('本件按模型加工。','1. 安装面对面三孔本序不加工。').text,/工艺要求/);
  for(const text of ['安装面对面三孔不加工。取消上一条。','若必要，安装面对面三孔不加工。',
    '面77的一个孔不加工。','安装面对侧3个孔，那2个孔不加工。','顶面3个孔不加工。']){
    assert.ok(errors(text).text,text);
    assert.deepEqual(fixtureScope(part,plan).operations,part.operations);
  }
  assert.deepEqual(errors('本件按模型加工。'),{});
  assert.deepEqual(fixtureScope(part,plan).operations,part.operations);
});

test('孔肩没有共享拓扑、几何或配置不符时不自动减项',()=>{
  const mutations=[
    f=>delete f.input.bores[f.outer],
    f=>f.input.bores[f.inner][0][1]=f.padA,
    f=>f.input.faces[f.shoulder].code[1]+=2,
    f=>f.input.faces[f.inner].props[0]+=1,
    f=>f.input.faces[f.outer].rev=false,
    f=>f.input.wizards[0].TapDrillDepth=11,
    f=>f.input.wizards[0].ThreadDiameter=5,
    f=>f.input.geometryKey='changed',
    f=>f.plan.mount=f.padA,
    f=>f.part.configChosen=false,
    f=>f.plan.configuration=0,
    f=>f.input.bodies=2
  ];
  for(const change of mutations){
    const f=clamp();
    change(f);
    const scope=f.resolve();
    assert.ok(scope.error,change.toString());
    assert.deepEqual(scope.operations,f.part.operations);
    assert.deepEqual(scope.omitted,[]);
  }
  const {part,plan}=clamp();
  part.operations[0].xyz[1]+=2;
  assert.match(fixtureScope(part,plan).error,/变化/);
});

test('仅向工位传递最终排除范围和选择的实体',()=>{
  const {part,plan}=clamp();
  const {summary,omitted}=fixtureScope(part,plan);
  const deferredHoles=omitted.map(h=>({entryFace:h.entry+1,wallFaces:h.faces.map(j=>j+1),xyz:h.xyz}));
  const confirmed={contacts:[],mount:{face:plan.mount+1},datumFaces:[],holeScope:summary,deferredHoles};
  const record={requirements:part.brief,confirmed,originalText:'旧草稿',originalTechnicalItems:['草稿条目']};
  const job={part,plan},order=fixtureTask(record,job);
  assert.equal(order.confirmed.holeScope,summary);
  assert.deepEqual(order.confirmed.deferredHoles,deferredHoles);
  assert.equal(order.originalText,undefined);
  assert.equal(order.originalTechnicalItems,undefined);
  assert.match(fixtureGuidance(job).join(' '),/confirmed\.deferredHoles/);
});

function drawing(){
  const {part,plan,tapped,dowel,reverse}=clamp();
  const links=Object.entries({图号:part.id,名称:part.name,版本:part.rev,图类:'工装图',材质:part.material})
    .map(([k,v])=>['"'+k+'"',v]);
  const sheet='test',views=[['a',[0,0,1]],['b',[0,0,-1]],['c',[1,0,0]]]
    .map(([name,viewNormal])=>({name,sheet,viewNormal}));
  const marks=[{kind:6,note:'技术要求\n'+part.request.technical}];
  const scan={fixture:true,fixtureHoleEvidence:1,model:{config:part.config},sheets:[{links}],finished:{views,marks}};
  const mark=(name,op,display)=>{
    const axis=op.depth_axis,normal=axis.map(x=>-x);
    return {kind:4,name,view:normal[2]===1?'a':'b',sheet,viewNormal:normal,dim_type:6,primary_si:op.d/1000,
      hole_callout:true,display,circles:[{center:[...op.xyz],axis,radius:op.d/2,normal,sweep:2*Math.PI}]};
  };
  const tap=mark('threads',tapped[0],['3-M5','<HOLE-DEPTH>','13','<MOD-DIAM>','4.2','<HOLE-DEPTH>','18']);
  const back=mark('other-side',reverse,['M5',...tap.display.slice(1)]);
  const pin=mark('dowel',dowel,['<MOD-DIAM>','6','H8','+0.018','0','<HOLE-DEPTH>','10']);
  const verify=(...dims)=>verifyFixture({part,plan},scan,[{digest:part.sources[0].digest},{}],part.extent,()=>true,dims);
  return {scan,tap,back,pin,verify};
}
const edit=(d,index,value)=>{
  const copy=structuredClone(d);
  copy.display[index]=value;
  return copy;
};

test('读回须核对攻丝层、钻孔层、数量、悬空和额外标注',()=>{
  const {tap,pin,back,verify}=drawing();
  assert.equal(verify(tap,pin),true);
  assert.throws(()=>verify(tap,pin,back),/孔/);
  assert.throws(()=>verify(tap,pin,{...tap,name:'duplicate'}),/多余/);
  for(const [index,value] of [[0,'3-M6'],[0,'2-M5'],[0,'4-M5'],[2,'18'],[4,'4.5'],[6,'13']])
    assert.throws(()=>verify(edit(tap,index,value),pin),/孔/);
  for(const difference of [{dangling:true},{override:true},{primary_si:.005},{dim_type:2},
    {hole_callout:false},{parenthesized:true},{unmeasured:true}])
    assert.throws(()=>verify({...tap,...difference},pin),/孔/);
  assert.equal(verify(tap,pin,{...back,display:['(M5深13)','(Φ4.2深18)']}),true);
});

test('同数错面与错误挂接不可抵数，圆轴的存储符号不影响实际孔向',()=>{
  const {tap,pin,back,verify}=drawing();
  assert.throws(()=>verify(edit(tap,0,'2-M5'),back,pin),/孔/);
  for(const difference of [{sheet:'other'},{view:'c'},{viewNormal:[0,0,-1]},{circles:[]},{circles:back.circles}])
    assert.throws(()=>verify({...tap,...difference},pin),/孔/);
  for(const difference of [{normal:[0,0,-1]},{radius:2.2},{axis:[1,0,0]},{center:[14,11,65]}])
    assert.throws(()=>verify({...tap,circles:[{...tap.circles[0],...difference}]},pin),/孔/);
  assert.equal(verify({...tap,circles:[{...tap.circles[0],axis:[0,0,1]}]},pin),true);
});

test('定位孔按本特征配合检查，兼容原生堆叠偏差',()=>{
  const {tap,pin,verify}=drawing();
  assert.throws(()=>verify(tap),/H8/);
  for(const [i,v] of [[1,'5'],[2,'H7'],[2,'h8'],[3,'-0.018'],[4,'1'],[6,'11']])
    assert.throws(()=>verify(tap,edit(pin,i,v)),/孔/);
  assert.throws(()=>verify(tap,{...pin,display:['Φ6深10']}),/孔/);
  assert.equal(verify(tap,{...pin,display:['Φ6<STACK>H8+0.018<OVER>0</STACK>深10']}),true);
});

test('旧读回仍能查核可见数值和漏标，不依赖原先未采集的方向',()=>{
  const {scan,tap,pin,verify}=drawing();
  delete scan.fixtureHoleEvidence;
  for(const view of scan.finished.views)delete view.viewNormal;
  for(const d of [tap,pin]){delete d.circles;delete d.viewNormal;}
  assert.equal(verify(tap,pin),true);
  assert.throws(()=>verify(tap),/H8/);
  assert.throws(()=>verify({...tap,primary_si:.004},pin),/孔/);
});
