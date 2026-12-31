import test from 'node:test';
import assert from 'node:assert/strict';
import {temperCode} from '../lib/evidence.mjs';
import {deriveTurnScope} from '../lib/turn-scope.mjs';
import {bevelShoulders} from '../lib/bevel-shoulders.mjs';
import {suggest} from '../public/plan.mjs';
import {newBrief,parseBrief} from '../public/instructions.mjs';
import {fixtureErrors,fixturePlan} from '../public/fixture.mjs';

test('热处理同条允许先写硬度或换行，标准号、材质和其他淬火要求不填作调质代码',()=>{
  for(const s of ['热处理：调质 HRC 24~27，T245；局部淬火 HRC50-54。',
                  '调质处理 245','热处理: T245','调质 HRC24-27 (t245)','调质 HRC 24-27\nT245']){
    assert.equal(temperCode(s),'T245',s);
  }
  for(const s of ['无需调质，材料 QT450','热处理：HRC50','调质处理按 GB/T 699','调质 T245；调质 T255',
                   '调质HRC24-27；材料 HT250','热处理按 GB/T 1804','不调质 T245'])
    assert.equal(temperCode(s),'',s);
});

test('断续外圆采用确认文字的整圆方案，明确铣平面时不预选整圆',async()=>{
  const text=newBrief('turn').text;
  const p={brokenOuter:true,request:{text,surfaces:['outer','end','inner']},spec:{type:'turn',outer:'1.5'},
    hints:[],rows:[{kind:'outer',diameter:90,id:0,partial:true,allowed:['rough','later']},
      {kind:'side',id:1,allowed:['cast','mill','later']}]};
  assert.deepEqual(parseBrief({type:'turn',text}).errors,[]);
  await deriveTurnScope({},p);
  assert.equal(suggest(p).outline,'round');
  assert.equal(suggest(p).picks[1].mode,'later');
  p.request.text+='本序铣侧平面到位。';
  await deriveTurnScope({},p);
  assert.equal(suggest(p).outline,'');
});

test('相邻实壁经过整条斜边接续，可合并小台阶；同坐标无共边不合并',()=>{
  const a=[8,0,0],b=[0,8,0],c=[0,7,1],d=[7,0,1];
  const values=[a,b,[0,8,-3],a,b,c,a,c,d,c,d,[0,7,4]].flat();
  const mesh=Buffer.alloc(values.length*4);
  values.forEach((x,j)=>mesh.writeFloatLE(x,j*4));
  const ranges=new Map([[0,[0,36]],[1,[36,108]],[2,[108,144]]]);
  const part={shoulders:[],rows:[{kind:'outer',id:0,diameter:16,span:[-3,0]},
    {kind:'bevel',id:1,span:[0,1],rimDiameters:[16,14],inside:false},
    {kind:'outer',id:2,diameter:14,span:[1,4],partial:true}]};
  const [s]=bevelShoulders(part,mesh,ranges,2);
  assert.equal(s.kind,'radial');assert.equal(s.keep,0);assert.equal(s.drop,2);
  assert.equal(s.height,1);assert.deepEqual(s.joins,[1]);
  mesh.writeFloatLE(2,108);
  assert.deepEqual(bevelShoulders(part,mesh,ranges,2),[]);
});

test('角焊缝尺寸可明确交由焊接工艺，Ra 不充当焊脚',()=>{
  const request=newBrief('fixture','焊接支座');
  const p={configChosen:true,configIndex:0,role:'pier',name:'焊接支座',request,brief:request.text,operations:[],
    weld:true,spec:{type:'fixture',material:'Q235'},material:'Q235',id:'DEMO-A',geometryKey:'sample',autoContacts:[],
    rows:[{id:0,mountable:true,normal:[0,-1,0],box:[0,0,0,20,0,30],area:600}],bounds:[0,0,0,20,10,30],extent:[20,10,30],block:[]};
  const check=extra=>{
    p.brief=request.text=newBrief('fixture','墩子').text+'接头处标角焊缝。'+extra;
    const errors=fixtureErrors({...fixturePlan(p),confirmed:true,reviewed:true},p);
    assert.ok(!errors.choices&&!errors.text,JSON.stringify(errors));
    return errors.weld;
  };
  assert.ok(check(''));assert.ok(!check('焊脚 4。'));
  assert.ok(!check('焊缝尺寸及施焊范围按焊接工艺执行。'));
});
