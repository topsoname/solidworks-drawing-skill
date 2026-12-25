// Native face IDs are kept per triangle. The same depth buffer drives drawing and picking.
const colours = {work:[60,127,231],keep:[158,175,198],later:[214,221,232],picked:[255,166,58],contact:[47,173,142],datum:[88,105,217]};
const f3=(x,y,z)=>Math.sqrt(x*x+y*y+z*z);
const work=new Set(['rough','exact','straight','mill','laser','radius']);
export function readMesh(buf,part){
  if(buf.byteLength<12||new TextDecoder().decode(new Uint8Array(buf,0,4))!=='RPM1')throw Error('模型显示网格无效');
  let cursor=4;
  const ranges=[];
  const dv=new DataView(buf);
  const coords=new Float32Array(buf);
  let count=0;
  while(cursor<buf.byteLength){
    const id=dv.getUint32(cursor,true),n=dv.getUint32(cursor+4,true);
    if(id>=part.rows.length||n%9||n<=0||cursor+8+4*n>buf.byteLength)throw Error('模型显示数据不完整');
    ranges.push({id,start:(cursor+8)/4,end:(cursor+8)/4+n});
    count+=n;cursor+=8+4*n;
  }
  if(!count)throw Error('没有可显示的面');
  const b=part.bounds,ctr=[0,1,2].map(i=>(b[i]+b[i+3])/2);
  const idx='XYZ'.indexOf(part.axis);
  const plate=part.request.type==='plate';
  const orient=plate?[[1,2,0],[0,2,1],[0,1,2]][idx]:[[0,1,2],[1,2,0],[2,1,0]][idx];
  const points=new Float32Array(count),ids=new Uint32Array(count/9);
  const scale=Math.max(...part.extent);
  let t=0;
  for(const r of ranges)for(let i=r.start;i<r.end;i+=3){
    if(t%9===0)ids[t/9]=r.id;
    for(let k=0;k<3;k++){
      const j=orient[k];
      const val=(coords[i+j]-ctr[j])/scale;
      if(!Number.isFinite(val)||Math.abs(val)>1.5)throw Error('模型范围与预览不一致');
      points[t++]=val*(plate&&idx===1&&k===2||!plate&&idx===2&&k===2?-1:1);
    }
  }
  return {points,ids};
}
export class MeshView{
  constructor(canvas,buf,part,picks,select){
    this.canvas=canvas;this.ctx=canvas.getContext('2d',{alpha:true});
    this.part=part;this.picks=picks;
    const {points,ids}=readMesh(buf,part);this.points=points;this.ids=ids;this.screen=new Float32Array(points.length);
    this.selected=new Set();this.cut=false;
    this.reset();
    const pick=e=>{
      const box=canvas.getBoundingClientRect();
      const x=Math.floor((e.clientX-box.left)*canvas.width/box.width),y=Math.floor((e.clientY-box.top)*canvas.height/box.height);
      return this.buffer?.[y*canvas.width+x]??-1;
    };
    canvas.onpointerdown=e=>{if(e.button!==0)return;this.drag=[e.clientX,e.clientY,this.yaw,this.pitch];canvas.setPointerCapture(e.pointerId);};
    canvas.onpointermove=e=>{
      if(!this.drag){canvas.style.cursor=pick(e)>=0?'pointer':'grab';return;}
      this.yaw=this.drag[2]+(e.clientX-this.drag[0])*.011;
      this.pitch=this.drag[3]-(e.clientY-this.drag[1])*.011;
      this.paint();
    };
    canvas.onpointerup=e=>{
      if(this.drag&&Math.hypot(e.clientX-this.drag[0],e.clientY-this.drag[1])<5){
        const id=pick(e);if(id>=0)select(id);
      }
      this.drag=null;
    };
    canvas.onpointercancel=()=>{this.drag=null;};
    canvas.onwheel=e=>{e.preventDefault();this.zoom(e.deltaY<0?1.13:1/1.13);};
    canvas.onkeydown=e=>{
      const v={ArrowLeft:[-.18,0],ArrowRight:[.18,0],ArrowUp:[0,.18],ArrowDown:[0,-.18]}[e.key];
      if(v){e.preventDefault();this.yaw+=v[0];this.pitch+=v[1];this.paint();}
    };
    this.resize=new ResizeObserver(()=>this.paint());this.resize.observe(canvas);
  }
  reset(){const type=this.part.request.type;this.pitch=type==='plate'?.34:.35;this.yaw=type==='plate'?-.33:type==='disc'?1.13:.36;this.factor=1;this.paint();}
  fixtureView(mount,contact){
    if(!mount||!contact||Math.abs(mount[0]*contact[0]+mount[1]*contact[1]+mount[2]*contact[2])>.95){
      this.faceView(contact||mount);return;
    }
    const bisect=mount.map((v,i)=>v+contact[i]),n=Math.hypot(...bisect);
    const cross=mount.map((_,i)=>mount[(i+1)%3]*contact[(i+2)%3]-mount[(i+2)%3]*contact[(i+1)%3]);
    const k=(cross.findLast(x=>Math.abs(x)>.001)<0?-1:1)*.67/Math.hypot(...cross);
    const [x,y,z]=bisect.map((v,i)=>v/n+cross[i]*k);
    this.yaw=Math.atan2(-x,z);this.pitch=Math.atan2(y,Math.hypot(x,z));
    this.factor=1;this.paint();
  }
  faceView(normal){
    if(!normal)return;
    const [x,y,z]=normal;
    this.yaw=Math.hypot(x,z)<.001?.25:Math.atan2(-x,z)+.18;
    this.pitch=Math.asin(Math.max(-1,Math.min(1,y)))*.85+.06;
    this.factor=1;
    this.paint();
  }
  zoom(n){this.factor=Math.min(4,Math.max(.48,n*this.factor));this.paint();}
  focus(ids,roles=null){this.selected=new Set(ids);this.roles=roles;this.paint();}
  dispose(){cancelAnimationFrame(this.pending);this.resize?.disconnect();this.canvas=null;}
  paint(){
    cancelAnimationFrame(this.pending);
    this.pending=requestAnimationFrame(()=>{if(this.canvas?.isConnected)this.render();});
  }
  render(){
    const c=this.canvas,dpr=Math.min(2,Math.max(1.35,devicePixelRatio));
    const W=Math.max(1,Math.round(c.clientWidth*dpr)),H=Math.max(1,Math.round(c.clientHeight*dpr));
    if(c.width!==W||c.height!==H||!this.buffer){
      c.width=W;c.height=H;this.depth=new Float32Array(W*H);this.buffer=new Int32Array(W*H);
      this.image=this.ctx.createImageData(W,H);
    }
    const src=this.points,v=this.screen,d=this.depth,buf=this.buffer,img=this.image.data;
    d.fill(-10000);buf.fill(-1);img.fill(0);
    const a=Math.cos(this.yaw),b=Math.sin(this.yaw),m=Math.cos(this.pitch),n=Math.sin(this.pitch);
    const k=this.factor*.76*Math.min(W,H*1.15);
    for(let i=0;i<src.length;i+=3){
      const x=src[i],y=src[i+1],z=src[i+2],q=-x*b+z*a;
      v[i]=(x*a+z*b)*k+W/2;v[i+1]=H/2-(y*m-q*n)*k;v[i+2]=(q*m+y*n)*k;
    }
    // Use the projected mesh extents so an angled face of a tall support
    // remains fully visible. Leave the bottom toolbar clear on small screens.
    if(this.part.request.type==='fixture'){
      let l=Infinity,r=-Infinity,t=Infinity,bottom=-Infinity;
      for(let i=0;i<v.length;i+=3){
        l=Math.min(l,v[i]);r=Math.max(r,v[i]);t=Math.min(t,v[i+1]);bottom=Math.max(bottom,v[i+1]);
      }
      const h=Math.max(.7*H,H-48*dpr),fit=this.factor*.9*Math.min(W/(r-l||1),h/(bottom-t||1));
      for(let i=0;i<v.length;i+=3){
        v[i]=(v[i]-(l+r)/2)*fit+W/2;
        v[i+1]=(v[i+1]-(t+bottom)/2)*fit+h/2;
        v[i+2]*=fit;
      }
    }
    for(let i=0;i<v.length;i+=9){
      const id=this.ids[i/9],mode=this.picks[id]?.mode;
      const u=v[i],w=v[i+1],z0=v[i+2],bx=v[i+3]-u,by=v[i+4]-w,bz=v[i+5]-z0,cx=v[i+6]-u,cy=v[i+7]-w,cz=v[i+8]-z0;
      const det=bx*cy-by*cx;
      if(Math.abs(det)<.00003)continue;
      const l=Math.max(0,Math.ceil(u+Math.min(0,bx,cx))),r=Math.min(W-1,Math.floor(u+Math.max(0,bx,cx)));
      const y1=Math.max(0,Math.ceil(w+Math.min(0,by,cy))),y2=Math.min(H-1,Math.floor(w+Math.max(0,by,cy)));
      const nx=by*cz-bz*cy,ny=bz*cx-bx*cz,mag=f3(nx,ny,det);
      const glow=.77+.34*Math.max(0,(-nx*.45-ny*.59+det*.66)*Math.sign(det)/mag);
      const col=this.selected.has(id)?colours[this.roles?.get(id)||'picked']:work.has(mode)?colours.work:mode==='later'?colours.later:colours.keep;
      const R=col[0]*glow,G=col[1]*glow,B=col[2]*glow;
      for(let y=y1;y<=y2;y++){
        const dy=y-w;
        for(let x=l;x<=r;x++){
          const dx=x-u,s=(dx*cy-dy*cx)/det,t=(dy*bx-dx*by)/det;
          if(s<-.00001||t<-.00001||s+t>1.00001)continue;
          const slot=y*W+x,z=z0+s*bz+t*cz;
          if(d[slot]>=z)continue;
          if(this.cut&&src[i+1]+s*(src[i+4]-src[i+1])+t*(src[i+7]-src[i+1])>0)continue;
          d[slot]=z;buf[slot]=id;
          const j=slot*4;img[j]=R;img[j+1]=G;img[j+2]=B;img[j+3]=255;
        }
      }
    }
    for(let i=W;i<buf.length-W;i++){
      const id=buf[i];
      if(id<0)continue;
      const edge=buf[i-1]!==id||buf[i-W]!==id||Math.abs(d[i]-d[i+1])>6||Math.abs(d[i]-d[i+W])>6;
      if(edge){const x=i*4;img[x]*=.5;img[x+1]*=.56;img[x+2]*=.67;}
    }
    this.ctx.putImageData(this.image,0,0);
  }
}
