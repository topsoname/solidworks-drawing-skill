import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,rm,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {bindEndBands} from '../lib/end-bands.mjs';
import {suggest,planErrors} from '../public/plan.mjs';
import {loadReferences,verifiedIncoming,matchingTurnOps,roughPlateHistory} from '../lib/history-pack.mjs';
import {resolveStock,setBlankSummary} from '../lib/blank-default.mjs';

async function directory(t){
  const p=await mkdtemp(join(process.env.DRAWING_TEST_ROOT||tmpdir(),'face-demo-'));
  t.after(()=>rm(p,{recursive:true,force:true}));
  return p;
}

const end=(id,station,sign,boundary=false)=>({kind:'end',id,station,sign,boundary,allowed:['rough','exact','cast','later']});
function sample(axis='Z'){
  return {id:'090020',rev:'00',name:'练习轴',spec:{type:'turn',material:'45',outer:'1.5',inner:'1.5',end:'1.5'},
    request:{type:'turn',surfaces:['end','inner','outer'],blankMode:'default'},hints:[],block:[],
    axis,center:[7,-2],rows:[end(0,0,-1,true),end(1,5,1),end(2,7,-1),end(3,18,1,true),
      {kind:'outer',diameter:72,id:4,allowed:['rough','exact','cast','later']}]};
}

// Two triangulated annuli on opposite shoulders. Make a complete ring instead
// of inferring its opening from a projected bounding box.
function annulus(part,id,lo,hi){
  const n=96;
  const row=part.rows[id];
  row.area=Math.PI*(hi**2-lo**2);
  const b=Buffer.alloc(8+n*72);
  b.writeUInt32LE(id,0);
  b.writeUInt32LE(n*18,4);
  let cursor=8;
  function point(r,k){
    const a=k*2*Math.PI/n;
    const xyz=[part.center[0]+r*Math.cos(a),part.center[1]+r*Math.sin(a)];
    xyz.splice('XYZ'.indexOf(part.axis),0,row.station);
    for(const x of xyz){b.writeFloatLE(x,cursor);cursor+=4;}
  }
  for(let k=0;k<n;k++){
    point(lo,k);point(hi,k);point(hi,k+1);
    point(lo,k);point(hi,k+1);point(lo,k+1);
  }
  return b;
}

test('端面留量后投影相交，径向错开的两环面放行，实际交叠时提示',async t=>{
  const dir=await directory(t);
  for(const axis of ['X','Y','Z']){
    const part=sample(axis);
    const plan={...suggest(part),confirmed:true,reviewed:true,blankConfirmed:true};
    const snapshot=structuredClone(plan);
    const errors=()=>planErrors(plan,part,part.spec);
    const mesh=async radius=>{
      const buf=Buffer.concat([Buffer.from('RPM1'),annulus(part,2,radius,25),annulus(part,1,4,8)]);
      await writeFile(join(dir,'mesh.bin'),buf);
      await bindEndBands(part,dir);
    };
    await mesh(19);
    assert.deepEqual(errors(),{});
    assert.deepEqual(plan,snapshot);
    assert(part.rows[1].radialBand[1]<part.rows[2].radialBand[0]);
    await mesh(6);
    assert.match(errors().face1,/次序反转/);
    await mesh(19);
    assert.deepEqual(errors(),{});
    await writeFile(join(dir,'mesh.bin'),Buffer.from('RPM1'));
    await bindEndBands(part,dir);
    assert.equal(part.rows[1].radialBand,undefined);
    assert.match(errors().face1,/次序反转/);
  }
});

test('可选历史卡按实际件号、版本、牌号和有效性匹配，离线也可预检',async t=>{
  const home=await directory(t);
  const part=sample();
  const path=join(home,'process-cards.json');
  assert.deepEqual(loadReferences(home),[]);
  const turn={type:'turn',approved:true,number:part.id,version:part.rev,name:part.name,material:'45',
    incoming:'圆钢 Φ80×160',ops:[{row:2,step:'粗车',text:'外圆单边留 1.5 mm'}]};
  const plate={type:'plate',approved:true,number:'090010',version:'00',name:'练习垫片',material:'45',
    length:120,width:55,finished:8.2,stock:10};
  await writeFile(path,'\uFEFF'+JSON.stringify([turn,plate,{...turn,active:false},{...turn,approved:false},
    {...turn,number:'090030'},{...turn,material:'40Cr'},{...turn,version:'01',incoming:'圆钢 Φ90×180'}]));
  const cfg={cards:loadReferences(home)};
  assert.equal(cfg.cards.length,5);
  assert.deepEqual(await matchingTurnOps(cfg,part),turn.ops);
  assert.equal((await verifiedIncoming(cfg,part)).length,2);
  assert.deepEqual(roughPlateHistory(cfg.cards,{name:plate.name,material:'45',required:8.2}).map(x=>x.stock),[10]);
  assert.deepEqual(roughPlateHistory(cfg.cards,{name:plate.name,material:'45',required:10.1}),[]);
  await resolveStock(cfg,part);
  assert.equal(part.blankFacts.outerMm,80);
  assert.equal(part.blankFacts.lengthMm,160);
  part.rev='03';
  await resolveStock(cfg,part);
  assert.equal(part.blankFacts.kind,'bar');
  assert.equal(part.blankFacts.outerMm,undefined);
  assert.deepEqual(await matchingTurnOps(cfg,part),[]);
  await writeFile(path,'not JSON');
  const local=setBlankSummary(sample());
  await resolveStock({cards:loadReferences(home)},local);
  assert.equal(local.blankFacts.kind,'bar');
  assert.equal(local.blankFacts.lengthMm,undefined);
});
