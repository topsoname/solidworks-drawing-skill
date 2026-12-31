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

// Invented sleeve. Two symmetric blind holes interrupt a 1.25 mm land.
// The opposite recess has a 1 mm straight wall plus a .75 mm chamfer.
function sleeve(){
  const area=(a,b)=>Math.PI*(b*b-a*a);
  const rows=[],faces=[],spec={type:'turn',heat:'none',inner:'2',outer:'2',end:'1.25'};
  const plane=(id,z,sign,r,area,boundary=false)=>{
    rows.push({id,kind:'end',station:z,sign,area,boundary,allowed:['rough','later','exact','cast']});
    faces.push({j:id,code:[4001,area,[-r,-r,z,r,r,z]]});
  };
  const bore=(id,d,a,b,partial=false)=>rows.push({id,kind:'inner',diameter:d,span:[a,b],partial,
    allowed:['rough','later','exact','cast']});
  plane(0,0,-1,65,area(35,65),true);
  // Construct the two missing circular segments from the chord length.
  const xCut=(30**2+27**2-4**2)/(2*27),yCut=Math.sqrt(30**2-xCut**2);
  const cap=(r,x)=>r*r*Math.acos(x/r)-x*yCut;
  const cut=cap(4,xCut-27)-cap(30,xCut);
  const patchArea=2*30*Math.asin(xCut/30)*1.25;
  const holeArea=4*(2*Math.PI*(32-21.25)+2*Math.acos((xCut-27)/4)*1.25);
  plane(1,20,-1,35,area(30,35)-2*cut);
  plane(2,21.25,-1,30,area(20,30)-2*(Math.PI*16-cut));
  for(const sign of [-1,1]){
    const i=sign<0?3:4,h=sign<0?11:12,x=sign*27;
    bore(i,60,20,21.25,true);
    const ys=sign<0?[-30,-yCut]:[yCut,30];
    faces.push({j:i,code:[4002,patchArea,[-xCut,ys[0],20,xCut,ys[1],21.25]],
      props:[0,0,20,0,0,1000,30],rev:true});
    rows.push({id:h,kind:'hole',allowed:['later','exact']});
    faces.push({j:h,code:[4002,holeArea,[x-4,-4,20,x+4,4,32]],props:[x,0,20,0,0,1000,4],rev:true});
  }
  bore(5,70,0,20);bore(6,40,21.25,38.25);
  plane(7,38.25,1,50,area(20,50));
  bore(8,100,38.25,39.25);
  rows.push({id:9,kind:'bevel',allowed:['later','exact']});
  faces.push({j:9,code:[4003,Math.PI*100.75*.75*Math.SQRT2,[-50.75,-50.75,39.25,50.75,50.75,40]],
    props:[0,0,39.25,0,0,-1000,50,Math.PI*250],rev:true});
  plane(10,40,1,65,area(50.75,65),true);
  const p={spec,rows,axis:'Z',center:[0,0],extent:[130,130,40],request:{type:'turn',surfaces:['inner','outer','end']},
    hints:[],block:[],file:'sample.SLDPRT',name:'示例'};
  const identify=()=>p.shoulders=roughShoulders(rows,faces,p.axis,p.center);
  identify();
  return {p,identify,face:id=>faces.find(f=>f.j===id),row:id=>rows.find(r=>r.id===id)};
}
test('孔切分的圆壁按一处合并，倒角取真实端面高差而非直壁轴长',()=>{
  const {p}=sleeve(),plan=planFor(p);
  assert.deepEqual(p.shoulders.map(s=>[s.keep,s.drop,s.joins,s.height]),[[1,2,[3,4],1.25],[10,7,[8,9],1.75]]);
  assert.deepEqual(stepPlan(p,plan).map(s=>s.to),['Z = 18.75','Z = 41.25']);
  assert.deepEqual(planErrors(plan,p,p.spec),{});
  const job={id:'local',part:p,plan,spec:p.spec,created:0,submitter:'甲'};
  assert.deepEqual(order(job).smallSteps.map(t=>t.deferFaces),[[3,4,5],[8,9,10]]);
  assert.equal(inputText(job).split('台阶合并').length-1,2);
  const edited=structuredClone(plan);
  edited.picks[4]={mode:'rough',allow:'2'};
  assert.ok(planErrors(edited,p,p.spec).face2);
  p.faceRules={4:'exact'};
  const manual=planFor(p);
  assert.equal(manual.picks[4].mode,'exact');
  assert.equal(manual.picks[3].mode,'rough');
  assert.deepEqual(stepPlan(p,manual).map(s=>s.keep),[10]);
});
test('翻转主轴并平移原点后，倒角和被孔切开的整组圆壁仍对应同一组原生面',()=>{
  const {p,face,identify}=sleeve(),expected=p.shoulders;
  p.axis='X';p.center=[4,-6];
  for(const row of p.rows){
    if(row.kind==='end'){row.sign*=-1;row.station=80-row.station;}
    if(row.span)row.span=[80-row.span[1],80-row.span[0]];
    const f=face(row.id);
    if(!f)continue;
    const [x,y,z,X,Y,Z]=f.code[2];
    f.code[2]=[80-Z,x+4,y-6,80-z,X+4,Y-6];
    if(f.props){
      const [u,v,w,a,b,c,...rest]=f.props;
      f.props=[80-w,u+4,v-6,-c,a,b,...rest];
    }
  }
  assert.deepEqual(identify(),expected);
});
test('断片位置、弧长、孔深或台面不符不合并，错侧或缺失倒角不能续接',()=>{
  for(const alter of [
    ({face})=>{face(3).code[2][0]++},
    ({face})=>{face(4).code[1]--},
    ({face})=>{face(11).code[2][5]=20.5},
    ({face})=>{face(12).props[0]=25},
    ({row})=>{row(1).area-=3},
    ({row})=>{row(4).span[1]=22}
  ]){
    const s=sleeve();alter(s);
    assert.deepEqual(s.identify().map(q=>q.keep),[10]);
  }
  for(const alter of [
    ({face})=>{face(9).rev=false},
    ({face})=>{face(9).props[0]=1},
    ({face})=>{face(9).code[1]--},
    ({row})=>{row(9).kind='taper'},
    ({row})=>{row(10).sign=-1},
    ({row})=>{row(7).station=37.6;row(8).span[0]=37.6}
  ]){
    const s=sleeve();alter(s);
    assert.deepEqual(s.identify().map(q=>q.keep),[1]);
  }
});
test('R3 恰好接到原台阶半径，必须由同轴实壁、实面及相切四分之一圆环共同证明',()=>{
  const {p}=sleeve(),plan=planFor(p);
  plan.radius='R3';
  const ring=(j,z,r,R)=>({j,code:[4001,Math.PI*(R**2-r**2),[-R,-R,z,R,R,z]]});
  const torus={j:22,code:[4005,2*Math.PI*3*(30*Math.PI/2+3),[-33,-33,15.75,33,33,18.75]],
    props:[0,0,15.75,0,0,1000,30,3],rev:true};
  const group={axis:'Z',center:[0,0],walls:[{side:'inner',diameter:66,span:[-1.25,15.75],complete:true},
    {side:'inner',diameter:36,span:[18.75,41.25],complete:true}]};
  const scan={bounds:[-67,-67,-1.25,67,67,41.25],faces:[ring(20,18.75,18,30),ring(21,41.25,18,67),torus],
    model:{planes:[{face:20,axis:'Z',station:18.75,sign:-1},{face:21,axis:'Z',station:41.25,sign:1}],cylindrical_axes:[group]}};
  const verify=()=>checkRoughSteps(p,plan,scan,[]);
  verify();
  group.walls[0].span[1]=14;assert.throws(verify,/小台阶/);group.walls[0].span[1]=15.75;
  torus.props[0]=2;assert.throws(verify,/小台阶/);torus.props[0]=0;
  torus.code[1]--;assert.throws(verify,/小台阶/);torus.code[1]++;
  scan.faces.pop();assert.throws(verify,/小台阶/);
  scan.faces[0]=ring(20,18.75,18,33);group.walls[0].span[1]=18.75;verify();
  scan.faces[0]=ring(20,18.75,28,33);group.walls.push({side:'inner',diameter:56,span:[18.75,20],complete:true});
  assert.throws(verify,/小台阶/);
});
