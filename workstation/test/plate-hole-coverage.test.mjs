import {test} from 'node:test';
import assert from 'node:assert/strict';
import {verifyResult} from '../lib/native.mjs';

// Synthetic reopened plate. Keep the measured walls, selected operations and
// dimensions separate so that each can disagree independently.
function plate(diameters=[16,16,16,16],later=[],detail={}){
  const spec={type:'plate',stock:8,material:'45'};
  const bounds=[0,0,0,180,90,8];
  const rows=diameters.map((diameter,id)=>({id,kind:'hole',diameter,center:[25+40*id,25]}));
  const part={spec,axis:'Z',extent:[180,90,8],bounds,rows,outputId:'P001',name:'试板'};
  const plan={picks:rows.map(r=>({mode:later.includes(r.id)?'later':'laser'}))};
  const props={图号:part.outputId,版本:'00',名称:part.name,图类:'下料图'};
  const fields={...props,比例:'1:1'};
  for(const role of ['设计','工艺','标准化','批准']){
    fields[role+'人员']='试验';
    fields[role+'日期']='2026/01/01';
  }
  const links=Object.entries(fields).map(([key,v])=>['$PRP:"'+key+'"',v]);
  const axes=rows.filter(r=>!later.includes(r.id)).map(({diameter,center})=>({
    axis:'Z',center,walls:[{side:'inner',complete:true,diameter,span:[0,8]}]
  }));
  const scan={ok:true,revision:'29.5.1',bounds,flags:[],partProps:props,drawingProps:props,
    sheets:[{name:'页',links,format:'A4ME.slddrt'}],
    model:{material:spec.material,cylindrical_axes:axes,model_digest:'part'}};
  const views=['正','侧'].map(name=>({sheet:'页',name}));
  const sizes=part.extent.map(model_mm=>({kind:4,dim_type:2,model_mm,display:[String(model_mm)]}));
  return (...marks)=>{
    const finished={drawing_digest:'drawing',views,marks:[...sizes,...marks]};
    assert.equal(verifyResult({part,plan,spec},{...scan,finished},
      [{digest:'part'},{digest:'drawing'}],{},detail),true);
    return detail.plate.holeCoverage;
  };
}

const dim=(text,change={})=>({kind:4,dim_type:6,hole_callout:true,model_mm:16,
  display:[text],sheet:'页',view:'正',name:'RD1',...change});

test('四个实体孔的合注须完整，单孔省略数量只算一个',()=>{
  const verify=plate();
  assert.deepEqual(verify(dim('4-Φ16 通孔')),[{diameter:16,expected:4,stated:4}]);
  for(const n of [3,5,1]){
    assert.throws(()=>verify(dim(n===1?'Φ16 通孔':n+'-Φ16 通孔')),
      new RegExp('Φ16 应标 4 个，实际标注 '+n+' 个'));
  }
  assert.throws(()=>verify(),/实际标注 0 个/);
  assert.throws(()=>verify({kind:6,note:'4-Φ16 通孔'}),/实际标注 0 个/);
  plate([16])(dim('Φ16 通孔'));
});

test('两个独立合注可同文，重复读取同一条或多算一组均拒绝',()=>{
  const verify=plate();
  const two=dim('2-Φ16 通孔'),other={...two,name:'RD2'};
  verify(two,other);
  verify(dim('3×φ16 贯穿'),dim('Ø16 THRU',{name:'RD2'}));
  assert.throws(()=>verify(two,{...two}),/重复/);
  const anonymous=dim('2-Φ16 通孔',{name:''});
  assert.throws(()=>verify(anonymous,anonymous),/重复/);
  assert.throws(()=>verify(two,dim('Φ16 通孔',{name:'RD2'})),/实际标注 3 个/);
  assert.throws(()=>verify(two,other,{...two,name:'RD3'}),/实际标注 6 个/);
  assert.throws(()=>verify(two,{...other,parenthesized:true}),/实际标注 2 个/);
});

const rim=x=>({center:[x,25,8],axis:[0,0,1],radius:8,sweep:6.283185307});
const pair=(name,x)=>dim('',{name,display:[' 2-','<MOD-DIAM>','16通孔 '],hole_callout:false,
  primary_si:.016,plateRim:rim(x)});

test('同视图分组合注以挂接的通孔判重，同孔两端只算一个孔',()=>{
  const detail={},verify=plate(undefined,[],detail);
  const a=pair('RD1',25),b=pair('RD2',145),same=pair('RD2',25);
  verify(a,b);
  assert.deepEqual(detail.plate.holeAnchors.anchors.map(x=>x.center),[[25,25],[145,25]]);
  assert.equal(detail.plate.holeAnchors.checked,2);
  assert.throws(()=>verify(a,same),/RD1 与 RD2 重复挂接同一孔/);
  const opposite={...rim(25),center:[25,25,0],axis:[0,0,-1]};
  assert.throws(()=>verify(a,{...same,plateRim:opposite}),/重复挂接同一孔/);
  assert.throws(()=>verify(a,{...same,view:'背',plateRim:opposite}),/正.*RD1.*背.*RD2.*重复挂接同一孔/);
  assert.throws(()=>verify(a,{...same,sheet:'第二页'}),/第二页.*重复挂接同一孔/);
  verify(a,{...b,view:'背',plateRim:{...rim(145),center:[145,25,0]}});
  verify(a,{...b,sheet:'第二页'});
  verify(dim('4-Φ16 通孔',{plateRim:rim(25)}));
  assert.equal(detail.plate.holeAnchors.total,1);
});

test('两个单孔不可由同一个孔的正背投影凑足，参考标注不参与数量',()=>{
  const detail={},verify=plate([16,16],[],detail);
  const front=dim('Φ16 通孔',{plateRim:rim(25)});
  const back=dim('Φ16 通孔',{view:'背',plateRim:{...rim(25),center:[25,25,0]}});
  assert.throws(()=>verify(front,back),/重复挂接同一孔/);
  verify(front,{...back,plateRim:{...rim(65),center:[65,25,0]}});
  assert.equal(detail.plate.holeAnchors.checked,2);
  assert.doesNotMatch(detail.plate.holeAnchors.scope,/合注/);
  verify({...front,display:['2-Φ16 通孔']},{...back,parenthesized:true});
  assert.equal(detail.plate.holeAnchors.total,1);
  verify(front,{...back,plateRim:null});
  assert.match(detail.plate.holeAnchors.scope,/1\/2.*人工核对.*跨视图/);
});

test('挂接证据不完整时只计孔数，不能用同径或圆弧猜测重复落点',()=>{
  const detail={},verify=plate(undefined,[],detail);
  const a=pair('RD1',25),b=pair('RD2',25);
  for(const plateRim of [undefined,{}, {...rim(25),sweep:Math.PI},rim(26),{...rim(25),radius:4},
    {...rim(25),axis:[1,0,0]},{...rim(25),center:[25,25,4]}]){
    verify(a,{...b,plateRim});
    const anchors=detail.plate.holeAnchors;
    assert.equal(anchors.checked,1);
    assert.equal(anchors.anchors[1].center,null);
    assert.match(anchors.scope,/1\/2.*仅核对直径和数量/);
  }
  verify(dim('4-Φ16 通孔'));
  assert.equal(detail.plate.holeAnchors.checked,0);
  assert.throws(()=>verify(dim('3-Φ16 通孔')),/实际标注 3 个/);
});

test('按本序各孔径分别核对，后序孔和不同孔径不能凑数',()=>{
  const ten=dim('2-Φ10 通孔',{model_mm:10,name:'RD2'});
  const verify=plate([10,16,10,16]);
  verify(ten,dim('2-Φ16 通孔'));
  assert.throws(()=>verify({...ten,display:['Φ10 通孔']},dim('3-Φ16 通孔')),/Φ10 应标 2 个/);
  const partial=plate([16,16,16,16],[1,3]);
  partial(dim('2-Φ16 通孔'));
  assert.throws(()=>partial(dim('4-Φ16 通孔')),/应标 2 个/);
  const selected=plate([10,16,10,16],[1,3]);
  selected(ten);
  assert.throws(()=>selected(ten,dim('2-Φ16 通孔')),/后序/);
  const blank=plate([16],[0]);
  assert.deepEqual(blank(),[]);
  assert.throws(()=>blank(dim('Φ16 通孔')),/后序/);
});

test('原生孔标注按米读回，智能直径按毫米读回，图面值须与关联一致',()=>{
  const verify=plate();
  const native=dim('',{display:['４－','<MOD-DIAM>','16.00','完全贯穿'],primary_si:.016});
  delete native.model_mm;
  verify(native);
  verify(dim('4x⌀16 THRU ALL',{hole_callout:false,primary_si:.016}));
  for(const change of [{primary_si:.010},{model_mm:10},{override:true},{dangling:true},
    {unmeasured:true},{dim_type:2},{display:['4-Φ10 通孔']},{display:['0-Φ16 通孔']},
    {display:['4-Φ16']},{display:['4-Φ16 通孔 2-Φ16 通孔']},{display:['2.4-Φ16 通孔']}]){
    assert.throws(()=>verify({...native,...change}),/通孔/);
  }
  assert.throws(()=>verify(dim('Φ16',{hole_callout:false})),/实际标注 0 个/);
  assert.throws(()=>verify(dim('4-Φ16 通孔',{model_mm:10,primary_si:.016})),/关联/);
});
