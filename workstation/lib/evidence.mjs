import {roughShoulders} from './rough-shoulders.mjs';
import { stem, grade, round, axes, isPlate, drawingId, defaults, validMaterial } from '../public/spec.mjs';
import {parseBrief,combinedValues,stockChart} from '../public/instructions.mjs';
const near=(a,b,t=.001)=>Math.abs(a-b)<t;
const bySize=(a,b)=>b.size-a.size;
const intervals=(box,i)=>[box[i],box[i+3]];
const compact=s=>String(s).normalize('NFKC').replace(/\s/g,'');
const number=v=>Number.isFinite(v)?round(v):null;
const dims=v=>v.map(number).join(' ～ ');
const same=(p,q)=>p.length===q.length&&p.every((x,i)=>near(x,q[i]));
function mainAxis(model,bounds,plate) {
  if(plate){
    const d=Array.from(axes,(_,i)=>bounds[i+3]-bounds[i]);
    const i=d.indexOf(Math.min(...d));
    return {axis:axes[i],center:[],walls:[]};
  }
  const choices=model.cylindrical_axes.map(g=>({...g,size:g.walls.reduce((n,w)=>n+w.area,0)})).sort(bySize);
  return choices[0];
}

// A shoulder of a drilled hole is normal to the turning axis too. Its two circles
// share the drill's centre, not the turning centre. Keep these seats with the holes.
function drillingFaces(model,faces,axis){
  const holes=new Map(),planes=new Map(model.planes.map(p=>[p.face,p]));
  for(const group of model.cylindrical_axes){
    const i=axes.indexOf(group.axis);
    const across=[0,1,2].filter(k=>k!==i);
    const off=group.axis!==axis.axis||!same(group.center,axis.center);
    const walls=group.walls.filter(w=>w.side==='inner'&&(off||/螺纹|攻丝|thread|tapped/i.test(faces.find(f=>f.j===w.face)?.ft||'')));
    if(!walls.length)continue;
    for(const w of walls)holes.set(w.face,(off?'偏置孔':'螺纹底孔')+' Φ'+number(w.diameter));
    for(const f of faces){
      const [code,area,b]=f.code,p=planes.get(f.j),r=f.props||[];
      if(code===4003&&r.length===8&&near(Math.abs(r[i+3]),1000)&&same(across.map(k=>r[k]),group.center)){
        const attached=walls.some(w=>w.span.some(t=>intervals(b,i).some(x=>near(t,x))&&
          near(w.diameter,2*(r[6]-(t-r[i])*Math.sign(r[i+3])*Math.tan(r[7]/1000)),.005)));
        if(attached)holes.set(f.j,'孔口或孔底锥面');
      }
      if(!p||p.axis!==group.axis||!same(across.map(k=>(b[k]+b[k+3])/2),group.center))continue;
      const rims=walls.filter(w=>w.span.some(t=>near(t,p.station))).map(w=>w.diameter/2);
      if(!rims.length)continue;
      const outer=Math.max(...rims);
      if(!across.every(k=>near(b[k+3]-b[k],outer*2,.005)))continue;
      const inside=rims.length===1?0:Math.min(...rims);
      if(near(area,Math.PI*(outer**2-inside**2),Math.max(.03,area*.0001)))
        holes.set(f.j,inside?'孔内台肩':'孔底平面');
    }
  }
  return holes;
}

// A turned relief has a recessed wall, a tangent root radius and a small
// annular land behind the working shoulder. A short axial span alone is
// insufficient evidence. Keep short, full shoulders such as a locating lip.
function recessFaces(model,faces,g){
  const found=new Set(),i=axes.indexOf(g.axis),across=[0,1,2].filter(k=>k!==i);
  const axial=f=>f.props?.length===8&&near(Math.abs(f.props[i+3]),1000)&&same(across.map(k=>f.props[k]),g.center);
  const cones=faces.filter(f=>f.code[0]===4003&&axial(f));
  const lands=model.planes.filter(p=>p.axis===g.axis);
  for(const f of faces){
    if(f.code[0]!==4005||!f.rev||!axial(f))continue;
    const r=f.props,root=r[i],major=r[6],rad=r[7];
    if(!(rad>0&&rad<3))continue;
    const edge=intervals(f.code[2],i).find(x=>near(Math.abs(x-root),rad));
    if(edge==null)continue;
    const direction=Math.sign(edge-root);
    for(const w of g.walls){
      const sign=w.side==='inner'?1:-1;
      if(!near(w.diameter/2,major+sign*rad)||!w.span.some(u=>near(u,root)))continue;
      const far=w.span.find(u=>direction*(u-root)<-.001);
      if(far==null)continue;
      const land=lands.find(p=>{
        if(!near(p.station,edge)||p.sign!==-direction)return false;
        const a=faces.find(v=>v.j===p.face);
        if(!a)return false;
        const [,area,b]=a.code;
        if(!same(across.map(k=>(b[k]+b[k+3])/2),g.center))return false;
        const outer=(b[across[0]+3]-b[across[0]])/2;
        const inner=Math.sqrt(Math.max(0,outer**2-area/Math.PI));
        return near(sign<0?inner:outer,major,.005)&&outer-inner<4*rad+.001;
      });
      if(!land||!lands.some(p=>p.sign===land.sign&&direction*(edge-p.station)>.001&&direction*(p.station-far)>0))continue;
      const transition=cones.find(c=>{
        const v=c.props,span=intervals(c.code[2],i);
        if(!span.some(u=>near(u,far)))return false;
        const other=span.find(u=>direction*(u-far)<-.001);
        const radius=u=>v[6]-(u-v[i])*Math.sign(v[i+3])*Math.tan(v[7]/1000);
        if(other==null||!near(radius(far),w.diameter/2,.003)||sign*(radius(far)-radius(other))<=0)return false;
        return g.walls.some(n=>n.side===w.side&&near(n.diameter/2,radius(other),.003)&&n.span.some(u=>near(u,other)));
      });
      if(transition)for(const face of [w.face,f.j,land.face,transition.j])found.add(face);
    }
  }
  return found;
}

function buildRows(scan,g,plate) {
  const {model,bounds,faces}=scan;
  const axis=g.axis,i=axes.indexOf(axis),across=[0,1,2].filter(k=>k!==i);
  const planes=new Map(model.planes.map(p=>[p.face,p]));
  const cylinders=new Map();
  for(const group of model.cylindrical_axes)for(const w of group.walls)cylinders.set(w.face,{...w,axis:group.axis,center:group.center});
  const holes=plate?new Map():drillingFaces(model,faces,g);
  const reliefs=plate?new Set():recessFaces(model,faces,g);
  const rows=[];
  const maxDia=Math.max(0,...g.walls.filter(w=>w.side==='outer').map(w=>w.diameter));
  const brokenOuter=!plate&&maxDia>0&&g.walls.some(w=>w.side==='outer'&&near(w.diameter,maxDia)&&!w.complete);
  for(const f of faces){
    const [code,area,b]=f.code,k=f.j,p=planes.get(k),c=cylinders.get(k),r=f.props||[],span=intervals(b,i);
    const atEnd=p?.axis===axis&&(near(p.station,bounds[i])||near(p.station,bounds[i+3]));
    let row={id:k,area,kind:'detail',title:f.ft||'局部特征',label:'面 '+(k+1),allowed:['later','exact','cast'],color:f.fc||f.ftc||null};
    if(plate){
      if(atEnd){
        row={...row,kind:'skin',title:p.sign>0?'板材上表面':'板材下表面',label:'厚度方向 '+axis+' = '+p.station,allowed:['stock'],station:p.station};
      }else if(!near(span[0],bounds[i])||!near(span[1],bounds[i+3])){
        row={...row,kind:'detail',title:c?'侧向孔 Φ'+number(c.diameter):'非贯通结构',label:f.ft,allowed:['later']};
      }else if(c&&c.side==='inner'&&/螺纹|攻丝|thread|tapped/i.test(f.ft||'')){
        row={...row,kind:'detail',title:'螺纹孔留后序',label:f.ft,allowed:['later']};
      }else if(c&&c.axis===axis&&c.side==='inner'&&c.complete){
        row={...row,kind:'hole',title:'贯穿孔 Φ'+number(c.diameter),label:'孔心 '+c.center.join('，'),allowed:['laser','later'],diameter:c.diameter};
      }else if(/倒角|chamfer/i.test(f.ft)){
        row={...row,kind:'bevel',title:'外形倒角',label:f.ft,allowed:['laser','later']};
      }else{
        const opening=c||/切除|cut|孔/i.test(f.ft);
        row={...row,kind:opening?'opening':'outline',title:c?'轮廓圆弧 R'+number(c.diameter/2):opening?'开口槽 / 切口':'切割外轮廓',label:f.ft,allowed:['laser','later']};
      }
    }else if(holes.has(k)){
      row={...row,kind:'hole',title:holes.get(k),label:(c?.axis||p?.axis||axis)+' 向 · '+f.ft};
    }else if(reliefs.has(k)){
      row={...row,kind:'detail',title:'退刀槽'+(p?'端面':c?'槽底 Φ'+number(c.diameter):code===4005?'根部':'过渡'),label:axis+' '+dims(span)};
    }else if(c&&c.axis===axis&&same(c.center,g.center)){
      const inner=c.side==='inner',partial=!c.complete;
      row={...row,kind:c.side,diameter:c.diameter,span:c.span,partial,
        title:(inner?'内孔':'外圆')+' Φ'+number(c.diameter),
        label:axis+' '+dims(c.span)+(partial?' · 断续面':''),
        allowed:['rough','exact','cast','later']};
    }else if(p?.axis===axis){
      row={...row,kind:'end',title:(atEnd?'端面':'台阶面')+' '+axis+' = '+number(p.station),
        label:(p.sign>0?'正向':'负向')+' · '+number(area)+' mm²',station:p.station,sign:p.sign,
        boundary:atEnd,allowed:atEnd?['rough','exact','cast']:['rough','exact','cast','later']};
    }else if(p&&p.axis!==axis&&[0,3].some(k=>near(p.station,bounds[axes.indexOf(p.axis)+k]))){
      row={...row,kind:'side',title:'外侧平面 '+p.axis+' = '+number(p.station),label:f.ft,normal:p.axis,
        sign:p.sign,station:p.station,allowed:['mill','cast','later','exact']};
    }else if(code===4003&&r.length===8&&near(Math.abs(r[i+3]),1000)&&same(across.map(k=>r[k]),g.center)){
      const length=span[1]-span[0],slope=Math.tan(r[7]/1000);
      const ends=span.map(q=>round(2*(r[6]-(q-r[i])*Math.sign(r[i+3])*slope)));
      const max=Math.max(...ends),delta=round(max-Math.min(...ends));
      if(length>=3&&max>delta){
        row={...row,kind:'taper',title:(f.rev?'内':'外')+'锥面 Φ'+number(max-delta)+' ～ '+number(max),
          label:axis+' '+dims(span),diameter:number(f.rev?max-delta:max),span,inside:f.rev,
          allowed:['straight','exact','later','cast']};
      }else row={...row,kind:'bevel',title:'倒角 / 短斜面',label:axis+' '+dims(span)};
    }else if(code===4005&&r.length>=8){
      row={...row,kind:'fillet',title:'圆角 R'+number(r[7]),label:f.ft,radius:r[7],allowed:['radius','later','cast']};
    }else if(c){
      row={...row,kind:'hole',title:(c.side==='inner'?'偏置孔 Φ':'偏置圆面 Φ')+number(c.diameter),
        label:c.axis+' 向 · '+f.ft,diameter:c.diameter,span:c.span};
    }else if(code===4003)row={...row,kind:'detail',title:'孔口 / 孔底斜面',label:f.ft};
    rows.push(row);
  }
  const order=plate?['skin','outline','opening','hole','bevel','detail']:['outer','inner','end','side','taper','fillet','bevel','hole','detail'];
  rows.sort((a,b)=>order.indexOf(a.kind)-order.indexOf(b.kind)||(a.station??a.span?.[0]??0)-(b.station??b.span?.[0]??0)||a.id-b.id);
  return {rows,brokenOuter:brokenOuter&&rows.some(r=>r.kind==='side'),maxDia,
    ...(!plate?{shoulders:roughShoulders(rows,faces,axis,g.center)}:{})};
}
export function evidence(scan,filename,spec){
  if(!scan.ok)throw Error('SOLIDWORKS 无法核对该组文件，请检查本机可打开性、内部引用和配置。');
  const {model,bounds,finished,partProps}=scan;
  const plate=isPlate(spec),g=mainAxis(model,bounds,plate);
  if(!g)throw Error('未识别可用的回转轴，请检查工序类别和模型。');
  const i=axes.indexOf(g.axis),profile=buildRows(scan,g,plate);
  const extent=Array.from(axes,(_,i)=>round(bounds[i+3]-bounds[i]));
  const hints=[],block=[];
  const marks=finished.marks;
  const notes=marks.filter(m=>m.kind===6&&/技术要求|热处理|调质|硬度/.test(m.note||'')).map(m=>compact(m.note));
  const heat=notes.join(' ').match(/(?:调质(?:处理)?[：:至为]?[Tt]?|热处理[：:]?[Tt])(\d{3})/);
  const full=marks.filter(m=>m.kind===4&&Number.isFinite(m.model_mm)).map(m=>[m.model_mm,compact(m.display.join(''))]);
  const adjust=full.map(([v,t])=>[v,t.match(/^(\d+(\.\d+)?).*含调整量[:：]?(\d+(\.\d+)?)/)]).find(([v,m])=>m&&near(v,extent[i]));
  const id=String(partProps['图号']||'').trim().toUpperCase();
  const name=String(partProps['名称']||'').trim().slice(0,48);
  const rev=String(partProps['版本']||'').trim().toUpperCase();
  const file=stem(filename).toUpperCase();
  if(!/^[A-Z0-9][A-Z0-9.-]{2,40}$/.test(id)||id.includes('..'))block.push('零件自定义属性缺少有效图号，请核对三维原件');
  else if(![id,id+rev,id+'-'+rev,id+'_'+rev].some(key=>file===key||file.startsWith(key+' ')||file.startsWith(key+'（')))block.push('文件名与模型图号或版本不一致，模型为 '+id+' 版次 '+rev);
  if(id&&!drawingId(id))block.push('模型图号不能直接生成 W 图号，请核对所选零件');
  const material=grade(model.material);
  const fromDrawing=scan.drawingProps?.['图号'];
  if(fromDrawing&&/^[a-z0-9][a-z0-9.-]+$/i.test(fromDrawing)&&![id,id+rev].includes(fromDrawing.toUpperCase()))
    block.push('工程图属性图号与三维图号不一致');
  if(material && grade(spec.material)!==material)block.push('模型材料为 '+material+'，与填写的 '+spec.material+' 不一致');
  if(!material&&!spec.material)block.push('模型未注明材料，请补充实际材料牌号');
  if(!plate&&heat&&(spec.heat!=='temper'||spec.level!=='T'+heat[1]))block.push('成品图注明调质 T'+heat[1]+'，请核对本序热处理代号');
  if(scan.flags.some(f=>['dangling','override','empty_display','unmeasured'].includes(f.reason)))hints.push('成品图存在悬空、覆盖或未读出尺寸，请在预览中核实');
  if(plate){
    const total=round(+spec.thickness + +spec.adjustment);
    if(+spec.stock<total)block.push('板厚至少需 '+total+' mm，请调整选板');
    if(/^([HQ]T|ZG)/.test(grade(spec.material)))block.push('该牌号为铸造材料，请核对所选工序');
    if(!near(extent[i],+spec.thickness)&&!near(extent[i],total))block.push('模型厚度 '+extent[i]+' mm 与填写的厚度不符');
    if(adjust){
      const gross=Number(adjust[1][1]),extra=Number(adjust[1][3]);
      hints.push('三维厚 '+extent[i]+'，成品图标 '+gross+'（含调整量 '+extra+'）');
      if(!near(gross,total)||!near(extra,+spec.adjustment))
        block.push('成品图厚 '+gross+' mm，含调整量 '+extra+' mm，请修改厚度和选板');
    }
    if(extent[i]>=Math.min(...extent.filter((_,k)=>k!==i)))block.push('无法识别唯一板厚方向');
  }else{
    if(!profile.rows.some(r=>r.kind==='end'&&r.boundary))block.push('未识别可用的轴向端面，请核对模型');
    if(!profile.rows.some(r=>r.kind==='outer'||r.kind==='taper'&&!r.inside))block.push('未识别回转外形，请核对工序类别');
    if(profile.brokenOuter)hints.push('识别到外圆断续且含外侧平面，请明确本序保留形状');
    if(profile.rows.some(r=>r.kind==='taper'))hints.push('锥面默认按直柱留量，请核实大端、小端和长度');
  }
  const written=compact(partProps['型号']||'').toLowerCase().match(/^([0-9.]+)[x×]([0-9.]+)[x×]([0-9.]+)$/);
  if(!plate&&written&&Math.abs(Number(written[3])-extent[i])>.001&&full.some(([v])=>near(v,extent[i])))
    hints.push('型号栏原有 '+written[3]+'，当前三维与成品图有效标注均为 '+extent[i]+'，沿用 '+extent[i]+' mm');
  if(!scan.triangles)block.push('未读出实体显示网格，请用完整模式重新保存三维');
  if(!finished.views.length||!full.length)block.push('成品图无有效视图或原生尺寸');
  if(!scan.sheets?.length)block.push('未找到有效图纸页');
  return {
    id,rev,name,material,outputId:drawingId(id),axis:g.axis,center:g.center,extent,bounds,
    file:filename,pages:scan.sheets.map(s=>s.name),viewCount:finished.views.length,config:model.config,
    heat:heat?'T'+heat[1]:null,thickness:plate?extent[i]:null,adjustment:adjust?+adjust[1][3]:null,
    hints,block,...profile
  };
}

export function resolveIntake(scan,filename,r,correction={}) {
  if(!scan?.ok)throw Error('原生文件核对未通过');
  const input=r;
  const instructions=typeof r.text==='string'?parseBrief(r):null;
  if(instructions?.errors.length)throw Error(instructions.errors[0]);
  const d=defaults(r.type),m=scan.model,plate=isPlate(r);
  const text=scan.finished.marks.filter(x=>x.kind===6&&/热处理|调质|硬度/.test(x.note||'')).map(x=>compact(x.note)).join(' ');
  const tn=text.match(/(?:调质(?:处理)?[：:至为]?[Tt]?|热处理[：:]?[Tt])(\d{3})/);
  const hr=text.match(/HRC(\d{2}(?:[-~至～]\d{2})?)/i);
  const mode=correction.temper&&correction.temper!=='auto'?correction.temper:instructions?.thermal||'follow';
  const gradeCode=/^T[1-9]\d{2}$/.test(mode)?mode:tn&&mode!=='none'?'T'+tn[1]:'';
  d.heat=!plate&&gradeCode?'temper':'none';
  if(d.heat==='temper')d.level=gradeCode;
  const recommended=gradeCode?'2':'1.5';
  if(instructions){
    const by=combinedValues(instructions,!!gradeCode);
    const surfaces=Object.keys(by).filter(k=>by[k]!=='skip');
    r={type:r.type,text:r.text,surfaces,stock:instructions.stock||'',allowance:'',bySurface:by};
    if(plate)delete r.bySurface;
  }
  const raw=String(m.material||'').split('|').pop();
  d.material=raw||correction.material||'';
  if(!raw&&!validMaterial(d.material))d.material='';
  d.blank=plate?'sheet':/^([HQ]T|ZG)/i.test(d.material)?'casting':'';
  if(plate) {
    const i=axes.indexOf(mainAxis(m,scan.bounds,true).axis);
    const t=round(scan.bounds[i+3]-scan.bounds[i]);
    const a=scan.finished.marks.filter(x=>x.kind===4&&near(x.model_mm,t)).map(x=>
      compact((x.display||[]).join('')).match(/^(\d+(?:\.\d+)?).*含调整量[:：]?(\d+(?:\.\d+)?)/)).find(Boolean);
    d.thickness=String(a?round(+a[1]- +a[2]):t);
    d.adjustment=a?a[2]:'0';
    const required=round(+d.thickness + +d.adjustment);
    const available=stockChart[grade(d.material)]||[];
    const selected=r.stock==='auto'?available.find(size=>size>=required):r.stock;
    d.stock=String(correction.stock||selected||'');
    d.holes='select';d.cut='laser';d.corners='select';
  }else{
    for(const k of ['outer','inner','end']){
      const val=r.bySurface?.[k]??r.allowance;
      d[k]=String(val&&val!=='auto'&&!['exact','skip'].includes(val)?val:recommended);
    }
    d.ra=instructions?.ra||'6.3';
    d.small='select';d.taper='straight';
  }
  const spec=d;
  const resolved=evidence(scan,filename,spec);
  if(plate){
    if(!d.stock){
      resolved.block=resolved.block.filter(t=>!t.startsWith('板厚至少需'));
      resolved.block.push('常用规格中没有能覆盖本件的板厚，请填写现场可用板厚');
    }
    if(r.stock==='auto'&&d.stock&&!correction.stock)resolved.hints.push('按说明选板厚 '+d.stock+' mm，请核实现货');
  }else{
    if(!gradeCode&&(/调质/.test(text)&&!/无需调质|不调质|无调质/.test(text)||mode==='required'))
      resolved.block.push('调质要求缺少代号，请按本件要求补充，例如 T235');
    if(hr&&!tn)resolved.hints.push('成品要求 HRC'+hr[1]+'，本序不自动改为调质要求');
    if(gradeCode&&r.surfaces.some(k=>r.bySurface?.[k]==='exact'||+d[k]!==2))
      resolved.hints.push('调质 '+gradeCode+'，本次有到位面或不同于常规 2 mm 的留量，请核对');
    if(!r.surfaces.some(k=>resolved.rows.some(row=>row.kind===k||(row.kind==='taper'&&(row.inside?'inner':'outer')===k)))&&!instructions?.overrides.length)
      resolved.block.push('选择的加工面与模型不符，请修改本序加工范围');
    if(resolved.rows.some(x=>x.kind==='taper'&&r.bySurface?.[x.inside?'inner':'outer']==='exact'))
      resolved.block.push('含锥面的粗车件需要直柱留量，请明确单边余量');
  }
  const faceRules={};
  for(const rule of instructions?.overrides||[]){
    const matches=resolved.rows.filter(x=>['inner','outer','taper'].includes(x.kind)&&near(x.diameter,rule.diameter)&&
      (!rule.kind||rule.kind===(x.kind==='taper'?(x.inside?'inner':'outer'):x.kind)));
    if(!matches.length)resolved.block.push('指定的 Φ'+rule.diameter+' 未找到对应回转面，请核对');
    else if(new Set(matches.map(row=>row.kind)).size>1)resolved.block.push('Φ'+rule.diameter+' 同时对应多个面，请写明内孔或外圆');
    else for(const row of matches){
      if(faceRules[row.id]&&faceRules[row.id]!==rule.value)resolved.block.push('Φ'+rule.diameter+' 的局部要求不一致');
      if(row.kind==='taper'&&rule.value==='exact')resolved.block.push('本序锥面须明确直柱余量');
      faceRules[row.id]=rule.value;
    }
  }
  resolved.material=spec.material;
  resolved.finishNotes=hr?'HRC'+hr[1]:tn?'T'+tn[1]:'';
  return {...resolved,spec,request:r,brief:input.text||'',temperOverride:correction.temper||'auto',faceRules,
    holes:instructions?.holes||'laser',sourcePair:scan.sourcePair||null};
}
