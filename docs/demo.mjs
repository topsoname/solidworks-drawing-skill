// All dimensions and faces here are synthetic teaching data, in millimetres.
// No network or file picker. The same Review, MeshView and planning modules run in production.
import {Review} from 'sw-review';
import {newBrief,parseBrief,combinedValues} from 'sw-instructions';
import {standardTechnical} from 'sw-fixture-technical';
import {suggest,planErrors} from 'sw-plan';
import {app,$,esc,toast} from 'sw-app';

const pi=Math.PI,c=Math.cos,s=Math.sin;
const modes={disc:'粗车',plate:'板材下料',fixture:'夹具'};
function make(type,request,patch={}){
  const info=parseBrief(request);
  if(info.errors.length)throw Error(info.errors.join('。'));
  const plate=type==='plate',fx=type==='fixture',rows=[],facets=[];
  const number=patch.number||(fx?'700031':plate?'070002':'070001');
  const name=fx?'定位块':plate?'连接板':'带肩法兰';
  const material=patch.material||(plate?'Q235':'45');
  const p={name,id:number,outputId:fx?number:'W'+number.slice(1),file:number+' '+name+'.SLDPRT',
    config:'加工',rev:'00',configIndex:0,configChosen:true,knownNumber:true,knownMaterial:true,numberOptions:[number],
    request:{...request},brief:request.text,material,spec:{type:request.type,material},rows,pages:[],block:[],hints:[],
    axis:plate?'Z':'X',center:[0,0],sources:[],configOptions:[{name:'加工',index:0}],modelDigest:'synthetic'};
  const face=(title,kind,opts={})=>{
    const id=rows.length;
    rows.push({id,title,kind,label:title,area:100,surface:4001,
      allowed:kind==='hole'?['later','cast']:['rough','exact','cast','later'],...opts});
    facets.push([]);
    return (a,b,c,d)=>facets[id].push(...a,...b,...c,...a,...c,...d);
  };
  if(type==='disc'){
    const values=combinedValues(info,false);
    Object.assign(p,{extent:[62,148,148],bounds:[-38,-74,-74,24,74,74],maxDia:148});
    Object.assign(p.request,{surfaces:['outer','inner','end'],bySurface:values});
    Object.assign(p.spec,{blank:'',heat:'none',level:'',ra:info.ra||'6.3',small:'later',taper:'straight',
      outer:'1.5',inner:'1.5',end:'1.5',...Object.fromEntries(Object.entries(values).filter(([k,v])=>Number.isFinite(+v)))});
    const at=(x,r,t)=>[x,r*c(t),r*s(t)];
    function ring(title,x1,r1,x2,r2,kind,sign=1){
      const end=kind==='end';
      const draw=face(title,kind,end?{station:x1,sign,boundary:x1===-38||x1===24,label:'X = '+x1,area:pi*Math.abs(r1*r1-r2*r2)}:
        {diameter:2*r1,span:[Math.min(x1,x2),Math.max(x1,x2)],label:'Φ'+2*r1,surface:4002});
      for(let i=0;i<144;i++){
        const a=i*pi/72,b=(i+1)*pi/72;
        draw(at(x1,r1,a),at(x2,r2,a),at(x2,r2,b),at(x1,r1,b));
      }
    }
    ring('左端面',-38,19,-38,31,'end',-1);
    ring('左止口',-38,31,-28,31,'outer');
    ring('台肩端面',-28,31,-28,40,'end',-1);
    ring('前凸台',-28,40,-9,40,'outer');
    ring('法兰外圆',-9,74,10,74,'outer');
    ring('后凸台',10,40,24,40,'outer');
    ring('右端面',24,40,24,19,'end');
    ring('中心孔',24,19,-38,19,'inner');
    const layers=[-9,10].map((x,j)=>face(j?'法兰背面':'法兰正面','end',
      {station:x,boundary:false,sign:j?1:-1,label:'X = '+x,area:11000}));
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
  }else{
    const L=fx?120:180,B=fx?64:90,T=fx?34:8;
    Object.assign(p,{bounds:[0,0,0,L,B,T],extent:[L,B,T]});
    if(fx){
      Object.assign(p,{role:'block',autoMount:0,autoContacts:[],holes:[],technical:request.technical});
    }else{
      Object.assign(p.spec,{thickness:T,adjustment:0,stock:patch.stock||((info.stock==='auto'||!info.stock)?'8':info.stock),holes:'through',corners:'drawn'});
    }
    const surface=(title,normal,box,area,kind='outline')=>face(title,kind,{
      normal,box,feature:'基体',area,mountable:true,allowed:kind==='skin'?['stock']:['laser']
    });
    const ends=[0,T].map((z,i)=>surface(i?'上表面':'安装底面',[0,0,i?1:-1],[0,0,z,L,B,z],L*B,'skin'));
    // Four identical cells. Each face is tessellated around the opening.
    for(let i=0;i<4;i++){
      const x=L/4+(i%2)*L/2,y=B/4+Math.floor(i/2)*B/2,r=fx?6:8;
      const hole=face('通孔 '+(i+1),'hole',{label:'Φ'+r*2,diameter:r*2,surface:4002,
        allowed:['laser','later'],mountable:false,box:[x-r,y-r,0,x+r,y+r,T]});
      const pt=(z,i,r)=>{let t=i*pi/36;const a=c(t),b=s(t);
        const q=r||1/Math.max(Math.abs(a)*4/L,Math.abs(b)*4/B);
        return [x+q*a,y+q*b,z];};
      const angles=[...Array.from({length:72},(_,i)=>i),...[-1,1].flatMap(a=>[-1,1].map(b=>
        (Math.atan2(B*b,L*a)*36/pi+72)%72))].sort((a,b)=>a-b);
      angles.forEach((a,j)=>{
        const b=angles[(j+1)%angles.length];
        [0,T].forEach((z,k)=>ends[k](pt(z,a),pt(z,b),pt(z,b,r),pt(z,a,r)));
        hole(pt(0,a,r),pt(0,b,r),pt(T,b,r),pt(T,a,r));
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
let viewer,job,receipt,kind;
function prepare(type,req,patch){
  const demo=make(type,req,patch);
  job={id:'sample-'+type,revision:1,spec:demo.p.spec,parts:[demo.p],bytes:demo.bytes};
  receipt=[suggest(demo.p)];
}
globalThis.sampleMesh=()=>Promise.resolve({ok:true,arrayBuffer:async()=>job.bytes});
globalThis.sampleRequest=async (url,data)=>{
  if(!url.startsWith('intakes/'+job.id+'/'))throw Error('仅演示当前工单');
  const action=url.split('/').pop();
  if(action==='revise'){
    prepare(kind,{...job.parts[0].request,...data.request},data);
    return job;
  }
  if(action==='save'){receipt=structuredClone(data.plans);return {revision:job.revision+1};}
  if(action==='confirm'){
    const p=job.parts[0];
    const errors=planErrors({...receipt[0],reviewed:true,confirmed:true},p,p.spec);
    if(Object.keys(errors).length)throw Error(Object.values(errors)[0]);
    return {revision:job.revision,prepareOnly:true,ticket:'sample',
      items:[{index:0,files:[p.file,...(kind==='fixture'?[]:[p.file.replace('SLDPRT','SLDDRW')])]}]};
  }
  if(action==='submit')return {orders:[{demo:true,dispatched:false,request:job.parts[0].request,plan:receipt[0]}]};
  throw Error('演示版仅使用内置虚构件');
};
function start(type){
  if(viewer){viewer.unsaved=false;viewer.close();}
  kind=type;
  const req=newBrief(type==='disc'?'turn':type);
  if(type==='fixture')req.technical=standardTechnical;
  prepare(type,req);
  app.innerHTML='<header><div class="wrap top"><div class="brand"><img src="__LOGO__" width="34" height="34" alt="">工艺出图工作站</div><nav>'+
    Object.entries(modes).map(([v,k])=>'<button data-sample="'+v+'" class="'+(type===v?'active':'')+'">'+k+'</button>').join('')+
    '</nav><div class="profile"><span class="mode">离线演示</span><a href="https://github.com/topsoname/solidworks-drawing-skill" target="_blank" rel="noopener">GitHub ↗</a></div></div></header>'+
    '<main class="wrap main" id="view"><div class="title"><h1>核对加工面</h1><span class="demo-tag">虚构样件 · 可旋转选面、修改要求、下载示例工单</span></div><div class="layout"></div></main>';
  for(const b of document.querySelectorAll('[data-sample]'))b.onclick=()=>start(b.dataset.sample);
  viewer=new Review(job,{back:()=>start(type),done:()=>{},change:()=>{},
    quota:()=>({open:true,left:1,free:1,prepareOnly:true})});
  if(type==='disc')viewer.expanded.add('outer');
  viewer.mount();
}
start(Object.hasOwn(modes,location.hash.slice(1))?location.hash.slice(1):'disc');
