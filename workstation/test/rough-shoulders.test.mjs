import {test} from 'node:test';
import assert from 'node:assert/strict';
import {roughShoulders} from '../lib/rough-shoulders.mjs';
import {newBrief,parseBrief} from '../public/instructions.mjs';
import {applySteps,stepPlan,planErrors,suggest} from '../public/plan.mjs';
import {order,inputText} from '../lib/files.mjs';
import {checkRoughSteps} from '../lib/check-rough-steps.mjs';

function partFor({bore=true,radial=2,axial=2,mirror=false,opposite=false,partial=false}={}){
  // Invented coaxial land and boss, profile along Z. IDs are deliberately sparse.
  const spec={type:'turn',heat:'none',inner:'1.5',outer:'1.5',end:'1.5',material:'45'};
  const faces=[],rows=[],dir=mirror?-1:1;
  const plane=(id,at,sign,r,boundary=false)=>{
    const station=dir*at;
    rows.push({id,kind:'end',sign:dir*sign,station,boundary,allowed:['rough','later','exact','cast'],title:'端面 '+station});
    faces.push({j:id,code:[4001,100,[-r,-r,station,r,r,station]]});
  };
  const wall=(id,kind,d,a,b,cut=false)=>rows.push({id,kind,diameter:d,partial:cut,
    span:[dir*a,dir*b].sort((x,y)=>x-y),allowed:['rough','later','exact','cast'],title:'Φ'+d});
  plane(2,0,-1,36,true);
  plane(4,12,bore?-1:1,12+radial);
  wall(9,bore?'inner':'outer',24+2*radial,0,12,partial);
  wall(17,bore?'inner':'outer',24,12,31);
  plane(26,50-axial,1,48);
  wall(28,'outer',64,50-axial,50);
  plane(33,50,opposite?-1:1,32,true);
  const shoulders=roughShoulders(rows,faces,'Z',[0,0]);
  return {spec,rows,shoulders,axis:'Z',center:[0,0],extent:[96,96,50],file:'case.SLDPRT',
    request:{type:'turn',surfaces:['outer','inner','end']},hints:[],block:[],id:'sample',name:'样件'};
}
function planFor(p){
  return {...suggest(p),reviewed:true,confirmed:true};
}
test('内孔按较小孔、外圆按较大径、同向端面按最外面，正反向均可识别',()=>{
  for(const mirror of [true,false])for(const bore of [true,false]){
    const p=partFor({mirror,bore}),plan=planFor(p);
    assert.deepEqual(p.shoulders.map(s=>s.height),[2,2]);
    assert.equal(plan.picks[bore?9:17].mode,'later');
    assert.equal(plan.picks[bore?17:9].mode,'rough');
    for(const id of [4,26,28])assert.deepEqual(plan.picks[id],{mode:'later',allow:''});
    assert.equal(plan.picks[33].mode,'rough');
    const [r,a]=stepPlan(p,plan);
    assert.match(r.label,/成品 Φ(28 和 Φ24|24 和 Φ28)，粗车统一到/);
    assert.equal(r.to,bore?'Φ21':'Φ31');
    assert.equal(a.to,mirror?'Z = -51.5':'Z = 51.5');
    assert.deepEqual(planErrors(plan,p,p.spec),{});
    const again=structuredClone(plan);applySteps(p,again);
    assert.deepEqual(again,plan);
  }
});
test('2.3 mm 含等号，比较单边高差，独立于整件常规余量',()=>{
  for(const n of [.3,1.99,2,2.0001,2.25,2.3,2.3001,2.5,3]){
    const p=partFor({radial:n,axial:n});
    for(const a of ['1.5','2','2.5']){
      p.spec.inner=a;p.spec.outer=a;p.spec.end=a;
      assert.equal(stepPlan(p,planFor(p)).length,n<=2.3?2:0);
    }
  }
  assert.match(newBrief('turn').text,/单边高差不超过 2\.3 mm/);
  const parsed=parseBrief(newBrief('turn'));
  assert.deepEqual(parsed.errors,[]);
  assert.deepEqual(parsed.values,{outer:'1.5',inner:'1.5',end:'1.5'});
  assert.deepEqual(parsed.conditional,{outer:'2',inner:'2',end:'2'});
  assert.doesNotMatch(newBrief('plate').text,/台阶合并|单边高差/);
});
test('断续壁、异向薄边及非本序对象不按小台阶删除，单件明确到位优先',()=>{
  const other=partFor({partial:true,opposite:true});
  assert.deepEqual(other.shoulders,[]);
  const p=partFor();p.faceRules={9:'exact'};
  const plan=planFor(p);
  assert.equal(plan.picks[9].mode,'exact');
  assert.equal(plan.picks[4].mode,'rough');
  for(const type of ['plate','fixture']){
    assert.deepEqual(stepPlan({...p,spec:{type}},plan),[]);
  }
});
test('复用旧计划时仅撤掉台阶控制面，工单和服务端保持一致',()=>{
  const p=partFor(),original=planFor({...p,shoulders:[]});
  const originalSnapshot=structuredClone(original);
  assert.ok(Object.keys(planErrors(original,p,p.spec)).length);
  const plan=applySteps(p,structuredClone(original));
  assert.deepEqual(original,originalSnapshot);
  const job={id:'local',part:p,plan,spec:p.spec,created:0,submitter:'甲'};
  const doc=order(job);
  assert.deepEqual(doc.smallSteps.map(s=>s.deferFaces),[[10,5],[27,29]]);
  assert.equal(doc.smallSteps[0].retainFace,18);
  assert.equal(doc.smallSteps[0].target,'Φ21');
  assert.equal(doc.faces.find(f=>f.face===10).mode,'later');
  assert.equal(inputText(job).split('台阶合并').length-1,2);
  assert.deepEqual(planErrors(plan,p,p.spec),{});
});
test('不接受异处同径替代连续孔壁或保留端面短凸台，支持模型翻转与换轴',()=>{
  const p=partFor(),plan=planFor(p);
  const ring={j:7,code:[4001,0,[56,-50,-50,56,50,50]]};
  const group={axis:'X',center:[0,0],walls:[{side:'inner',diameter:21,span:[3,33]}]};
  const scan={bounds:[3,-50,-50,56,50,50],faces:[ring],model:{planes:[{face:7,axis:'X',station:56,sign:1}],cylindrical_axes:[group]}};
  const verify=()=>checkRoughSteps(p,plan,scan,[{side:'inner',diameter:21}]);
  verify();
  group.walls[0].span=[15,33];
  assert.throws(verify,/小台阶/);
  group.walls[0].span=[3,33];
  group.walls.push({side:'outer',diameter:67,span:[54,56]});
  assert.throws(verify,/小台阶/);
  group.walls.pop();
  group.walls[0].span=[26,56];
  scan.model.planes[0]={face:7,axis:'X',station:3,sign:-1};
  ring.code[2]=[3,-50,-50,3,50,50];verify();
});
