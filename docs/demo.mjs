// All dimensions and faces here are synthetic teaching data, in millimetres.
// No network or file picker. The same Review, MeshView and planning modules run in production.
import {Review} from 'sw-review';
import {newBrief,parseBrief,combinedValues} from 'sw-instructions';
import {standardTechnical,technicalItems} from 'sw-fixture-technical';
import {fixtureDecisions,fixtureText} from 'sw-fixture';
import {fixtureScope} from 'sw-fixture-hole-scope';
import {blankFacts} from 'sw-blank-info';
import {blankInfoError,blankStock,methods,types} from 'sw-spec';
import {planErrors,stepPlan,deferredIds,turningCuts,humanTarget,plateOrigin} from 'sw-plan';
import {app} from 'sw-app';

const pi=Math.PI,c=Math.cos,s=Math.sin;
const modes={disc:'粗车',plate:'板材下料',fixture:'夹具'};
function make(type,request,patch={}){
  if(request.type!==(type==='disc'?'turn':type))throw Error('请用顶部标签切换到对应工序的示例。');
  const info=parseBrief(request);
  if(info.errors.length)throw Error(info.errors.join('。'));
  const blankError=blankInfoError(request,true);
  if(blankError)throw Error(blankError);
  const plate=type==='plate',fx=type==='fixture',rows=[],facets=[];
  const number=patch.number||(fx?'700031':plate?'070002':'070001');
  const name=fx?'定位块':plate?'连接板':'带肩法兰';
  const material=patch.material||(plate?'Q235A':'45');
  const p={name,id:number,outputId:fx?number:'W'+number.slice(1),file:number+' '+name+'.SLDPRT',
    config:'加工',rev:'00',configIndex:0,configChosen:true,knownNumber:true,knownMaterial:true,numberOptions:[number],
    request:{...request},brief:request.text,material,spec:{type:request.type,material},rows,pages:[],block:[],hints:[],
    axis:plate?'Z':'X',center:[0,0],sources:[],configOptions:[{name:'加工',index:0}],modelDigest:'synthetic'};
  const face=(title,kind,opts={})=>{
    const id=rows.length;
    rows.push({id,title,kind,label:title,area:100,surface:4001,
      allowed:kind==='hole'?['later','cast']:['rough','exact','cast','later'],...opts});
    facets.push([]);
    return (a,b,c,d)=>{
      facets[id].push(...a,...b,...c);
      if(d)facets[id].push(...a,...c,...d);
    };
  };
  if(type==='disc'){
    if(info.thermal==='required')throw Error('示例件没有预设调质代号，请在要求中写明调质代号。');
    const temper=/^T\d{3}$/.test(info.thermal),values=combinedValues(info,temper);
    Object.assign(p,{extent:[62,148,148],bounds:[-38,-74,-74,24,74,74],maxDia:148});
    Object.assign(p.request,{surfaces:Object.keys(values).filter(k=>values[k]!=='skip'),bySurface:values});
    Object.assign(p.spec,{heat:temper?'temper':'none',level:temper?info.thermal:'',ra:info.ra||'6.3',small:'later',taper:'straight',
      outer:'1.5',inner:'1.5',end:'1.5',...Object.fromEntries(Object.entries(values).filter(([k,v])=>Number.isFinite(+v)))});
    const at=(x,r,t)=>[x,r*c(t),r*s(t)];
    function ring(title,x1,r1,x2,r2,kind,sign=1){
      const end=kind==='end';
      const draw=face(title,kind,end?{station:x1,sign,boundary:x1===-38||x1===24,label:'X = '+x1,
        radialBand:[Math.min(r1,r2),Math.max(r1,r2)],area:pi*Math.abs(r1*r1-r2*r2)}:
        {diameter:2*r1,span:[Math.min(x1,x2),Math.max(x1,x2)],label:'Φ'+2*r1,surface:4002});
      for(let i=0;i<144;i++){
        const a=i*pi/72,b=(i+1)*pi/72;
        draw(at(x1,r1,a),at(x2,r2,a),at(x2,r2,b),at(x1,r1,b));
      }
    }
    ring('左端面',-38,21,-38,31,'end',-1);
    ring('左止口',-38,31,-28,31,'outer');
    ring('台肩端面',-28,31,-28,40,'end',-1);
    ring('前凸台',-28,40,-9,40,'outer');
    ring('法兰外圆',-9,74,10,74,'outer');
    ring('后凸台',10,40,24,40,'outer');
    ring('右端面',24,40,24,19,'end');
    // The finished counterbore is 2 mm deeper radially. Keep the main bore
    // and let the shared planner compute the actual remaining stock.
    const keep=rows.length;
    ring('中心孔',24,19,-34,19,'inner');
    ring('孔口台阶',-34,21,-38,21,'inner');
    ring('孔肩端面',-34,19,-34,21,'end',-1);
    p.shoulders=[{kind:'radial',height:2,keep,drop:keep+1,join:keep+2}];
    p.turnScope={version:1,grooves:[]};
    const layers=[-9,10].map((x,j)=>face(j?'法兰背面':'法兰正面','end',
      {station:x,boundary:false,sign:j?1:-1,label:'X = '+x,radialBand:[40,74],area:11000}));
    // Each sector is a real annular patch with one open through-hole.
    for(let h=0;h<8;h++){
      const mid=h*pi/4,from=mid-pi/8,to=mid+pi/8,edges=[];
      const hole=face('螺钉孔 '+(h+1),'hole',{surface:4002,label:'Φ13',diameter:13});
      for(let i=0;i<18;i++)edges.push([40+34*i/18,from]);
      for(let i=0;i<18;i++)edges.push([74,from+(to-from)*i/18]);
      for(let i=0;i<18;i++)edges.push([74-34*i/18,to]);
      for(let i=0;i<18;i++)edges.push([40,to-(to-from)*i/18]);
      const point=(x,i)=>at(x,...edges[i%edges.length]);
      const bore=(x,i)=>{
        const [,u,v]=point(x,i),y=57*c(mid),z=57*s(mid),d=Math.hypot(u-y,v-z);
        return [x,y+6.5*(u-y)/d,z+6.5*(v-z)/d];
      };
      for(let i=0;i<edges.length;i++){
        [-9,10].forEach((x,j)=>layers[j](point(x,i),point(x,i+1),bore(x,i+1),bore(x,i)));
        hole(bore(-9,i),bore(10,i),bore(10,i+1),bore(-9,i+1));
      }
    }
    p.faceRules={};
    for(const rule of info.overrides){
      const matches=rows.filter(r=>['outer','inner'].includes(r.kind)&&
        (!rule.kind||r.kind===rule.kind)&&r.diameter===rule.diameter);
      if(!matches.length)throw Error('示例法兰上找不到对应加工面 Φ'+rule.diameter);
      for(const row of matches){
        if(p.faceRules[row.id]!=null&&p.faceRules[row.id]!==rule.value)throw Error('同一面的余量要求不一致。');
        p.faceRules[row.id]=rule.value;
      }
    }
    const stock=request.blankMode==='default'?'圆钢 Φ160 × 72 mm':request.blankInfo;
    p.blankSummary=(request.blankMode==='default'?'默认毛坯':'自填毛坯')+' · '+stock;
    p.blankFacts=blankFacts(stock,rows);
    p.spec.blank=p.blankFacts.kind||'';
  }else{
    const L=fx?120:180,B=fx?64:90,T=fx?34:8;
    Object.assign(p,{bounds:[0,0,0,L,B,T],extent:[L,B,T]});
    if(fx){
      Object.assign(p,{role:'block',autoMount:info.mount??0,autoContacts:info.contacts,technical:request.technical,
        geometryKey:'demo-block',operations:[],configOptions:[{index:0,name:p.config,extent:p.extent,holes:4}]});
      p.holeSides={version:2,geometryKey:p.geometryKey,config:p.config,holes:[],complete:true};
    }else{
      const stock=blankStock(request)||(info.stock==='auto'?String(T):info.stock);
      p.holes=info.holes;
      Object.assign(p.spec,{blank:'sheet',thickness:T,adjustment:0,stock,holes:p.holes==='later'?'later':'through',corners:'drawn'});
      p.blankSummary=(request.blankMode==='default'?'默认毛坯':'自填毛坯')+' · '+p.material+' 板厚 '+stock+' mm';
    }
    const surface=(title,normal,box,area,kind='outline')=>face(title,kind,{
      normal,box,feature:'基体',area,mountable:true,allowed:kind==='skin'?['stock']:['laser']
    });
    const ends=[0,T].map((z,i)=>surface(i?'上表面':'下表面',[0,0,i?1:-1],[0,0,z,L,B,z],L*B,'skin'));
    // The plate has through holes. The block has two distinct sets of
    // blind holes. Geometry and hole metadata share the same parameters.
    for(let i=0;i<4;i++){
      const entry=fx&&i>=2?1:0,dir=entry?-1:1,start=entry*T,depth=fx?(entry?16:12):T,end=start+dir*depth;
      const x=L/4+(i%2)*L/2,y=B/4+Math.floor(i/2)*B/2,r=fx?(entry?6:5):8,id=rows.length;
      rows[entry].area-=pi*r*r;
      if(!fx)rows[1].area-=pi*r*r;
      const hole=face((fx?'盲孔 ':'通孔 ')+(i+1),'hole',{label:'Φ'+r*2,diameter:r*2,surface:4002,
        area:2*pi*r*depth,allowed:['laser','later'],mountable:false,box:[x-r,y-r,Math.min(start,end),x+r,y+r,Math.max(start,end)]});
      let floor;
      if(fx){
        floor=face('孔底 '+(i+1),'detail',{area:pi*r*r,mountable:false,box:[x-r,y-r,end,x+r,y+r,end],normal:[0,0,-dir]});
        const op={id,entry,xyz:[x,y,start],depth_axis:[0,0,dir],through:false,thread:null,d:r*2,
          pilot:depth,kind:'blind',faces:[id]};
        p.operations.push(op);
        p.holeSides.holes.push({...op,normal:[0,0,-dir],layers:[{d:r*2,length:depth}],operationIds:[id]});
      }
      const pt=(z,i,r)=>{let t=i*pi/36;const a=c(t),b=s(t);
        const q=r||1/Math.max(Math.abs(a)*4/L,Math.abs(b)*4/B);
        return [x+q*a,y+q*b,z];};
      const angles=[...Array.from({length:72},(_,i)=>i),...[-1,1].flatMap(a=>[-1,1].map(b=>
        (Math.atan2(B*b,L*a)*36/pi+72)%72))].sort((a,b)=>a-b);
      angles.forEach((a,j)=>{
        const b=angles[(j+1)%angles.length];
        [0,T].forEach((z,k)=>{
          if(!fx||entry===k)ends[k](pt(z,a),pt(z,b),pt(z,b,r),pt(z,a,r));
          else ends[k](pt(z,a),pt(z,b),[x,y,z]);
        });
        hole(pt(start,a,r),pt(start,b,r),pt(end,b,r),pt(end,a,r));
        if(fx)floor(pt(end,a,r),pt(end,b,r),[x,y,end]);
      });
    }
    for(const x of [0,L])surface(x?'右端面':'左端面',[x?1:-1,0,0],[x,0,0,x,B,T],B*T)(
      [x,0,0],[x,B,0],[x,B,T],[x,0,T]);
    for(const y of [0,B])surface(y?'后侧面':'前侧面',[0,y?1:-1,0],[0,y,0,L,y,T],L*T)(
      [0,y,0],[L,y,0],[L,y,T],[0,y,T]);
  }
  const bytes=new ArrayBuffer(4+facets.reduce((n,t)=>n+8+4*t.length,0));
  new Uint8Array(bytes).set(new TextEncoder().encode('RPM1'));let off=4;
  facets.forEach((a,id)=>{new Uint32Array(bytes,off,2).set([id,a.length]);off+=8;
    new Float32Array(bytes,off,a.length).set(a);off+=a.length*4;});
  return {p,bytes};
}

// A single in-memory job. Keep confirmation and download tied to the
// exact revision shown in the dialog, including the current blank choice.
let viewer,job,receipt,kind,approval,revision=0;
function prepare(type,req,patch={},keepPlan=false){
  const {p,bytes}=make(type,req,patch);
  job={id:'sample-'+type,revision:++revision,spec:p.spec,parts:[p],bytes,
    ...(keepPlan&&receipt?{saved:[structuredClone(receipt)]}:{})};
  receipt=approval=null;
}
function confirmation(p,plan){
  const files=[p.file];
  if(kind!=='fixture')files.push(p.file.replace(/\.SLDPRT$/,'.SLDDRW'));
  const common={demo:true,dispatched:false,files,process:types[p.spec.type],number:p.id,version:p.rev,name:p.name,
    configuration:p.config,material:p.material,modelDimensions:p.extent,units:'mm',requirements:p.brief};
  if(kind==='fixture'){
    const confirmed=fixtureDecisions(p,plan);
    const {omitted,summary,error}=fixtureScope(p,plan);
    if(error)throw Error(error);
    if(omitted.length){
      confirmed.holeScope=summary;
      confirmed.deferredHoles=omitted.map(h=>({entryFace:h.entry+1,wallFaces:h.faces.map(id=>id+1),xyz:h.xyz}));
    }
    return {...common,kind:'fixture',requirements:fixtureText(p,plan.role),
      technicalItems:technicalItems(p.request.technical),confirmed};
  }
  const datum=p.rows.find(r=>String(r.id)===plan.datum);
  const faces=p.rows.map(r=>{
    const pick=plan.picks[r.id];
    return {face:r.id+1,kind:r.kind,name:r.title,location:r.label,action:methods[pick.mode],
      allowance:pick.allow===''?null:+pick.allow,target:humanTarget(r,pick,p),mode:pick.mode};
  });
  const confirmed={...p.spec};
  if(kind==='disc'){
    for(const group of ['inner','outer','end']){
      const amounts=new Set(faces.filter(f=>f.kind===group&&f.mode==='rough').map(f=>f.allowance));
      if(amounts.size===1)confirmed[group]=String([...amounts][0]);
      else delete confirmed[group]; // mixed and exact cuts are specified per face
    }
  }
  return {...common,roughNumber:p.outputId,roughVersion:'00',axis:p.axis,center:p.center,
    blankMode:p.request.blankMode,blankInfo:p.request.blankInfo,blankConfirmed:plan.blankConfirmed,
    blankSummary:p.blankSummary,blankFacts:p.blankFacts,confirmed,datum:datum?datum.title:plateOrigin[plan.origin],
    corner:plan.radius,faces,...(kind==='disc'?{turning:turningCuts(p,plan),
      smallSteps:stepPlan(p,plan).map(t=>({kind:t.kind,height:t.height,retainFace:t.keep+1,
        deferFaces:deferredIds(t).map(id=>id+1),deferredFace:t.drop+1,transitionFace:t.join+1,
        target:t.to,description:t.label,...t.stock}))}:{})};
}
globalThis.sampleMesh=()=>Promise.resolve({ok:true,arrayBuffer:async()=>job.bytes});
globalThis.sampleRequest=async (url,data)=>{
  if(!url.startsWith('intakes/'+job.id+'/')||data.revision!==revision)throw Error('示例工单已变化，请重新核对。');
  const action=url.split('/').pop(),p=job.parts[0];
  if(action==='revise'){
    const req=data.request||p.request;
    prepare(kind,req,data,kind!=='fixture'&&req.text===p.request.text);
    return job;
  }
  if(action==='save'){
    if(data.plans.length!==1||data.selected.length!==1||!data.selected[0])throw Error('每次只确认一件示例。');
    receipt=structuredClone(data.plans[0]);
    approval=null;
    return {revision:++revision};
  }
  if(action==='confirm'){
    if(!receipt)throw Error('请先保存加工要求。');
    const plan={...receipt,reviewed:true,confirmed:true};
    const errors=planErrors(plan,p,p.spec);
    if(Object.keys(errors).length)throw Error(Object.values(errors)[0]);
    const manufacturing=confirmation(p,plan);
    const {files,blankMode,blankInfo,blankSummary,turning}=manufacturing;
    const ticket=job.id+'-'+revision,code=p.id+'-'+revision;
    approval={ticket,code,order:{demo:true,dispatched:false,request:structuredClone(p.request),plan,manufacturing}};
    return {revision,prepareOnly:true,ticket,items:[{index:0,code,files,blankMode,blankInfo,blankSummary,
      turning,holeScope:manufacturing.confirmed.holeScope}]};
  }
  if(action==='submit'){
    if(!approval||data.ticket!==approval.ticket||data.complete!==true||data.acknowledged?.length!==1||
      data.acknowledged[0]!==approval.code)throw Error('请核对并确认当前示例工单。');
    const {order}=approval;
    approval=null;
    return {orders:[order]};
  }
  throw Error('演示版仅使用内置虚构件');
};
function start(type){
  if(viewer){viewer.unsaved=false;viewer.close();}
  kind=type;
  const req=newBrief(type==='disc'?'turn':type);
  if(type==='fixture'){
    req.text+='\n安装面对侧2个孔本序不加工。';
    req.technical=standardTechnical;
  }else req.blankMode='default';
  prepare(type,req);
  app.innerHTML='<header><div class="wrap top"><div class="brand"><img src="__LOGO__" width="34" height="34" alt="">工艺出图工作站</div><nav>'+
    Object.entries(modes).map(([v,k])=>'<button data-sample="'+v+'" class="'+(type===v?'active':'')+'">'+k+'</button>').join('')+
    '</nav><div class="profile"><span class="mode">离线演示</span></div></div></header>'+
    '<main class="wrap main" id="view"><div class="title"><h1>核对加工面</h1><span class="demo-tag">虚构样件 · 可旋转选面、修改要求和下载工单，离线运行，不派单</span></div><div class="layout"></div></main>';
  for(const b of document.querySelectorAll('[data-sample]'))b.onclick=()=>start(b.dataset.sample);
  viewer=new Review(job,{back:()=>start(type),done:()=>{},change:()=>{},
    quota:()=>({open:true,left:1,free:1,prepareOnly:true})});
  if(type==='disc')viewer.expanded.add('outer');
  viewer.mount();
}
start(Object.hasOwn(modes,location.hash.slice(1))?location.hash.slice(1):'disc');
