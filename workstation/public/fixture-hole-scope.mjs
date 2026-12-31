// The browser, confirmation ticket, work order and acceptance code use this
// same decision. Input contains selected-configuration evidence from the server.
const near=(a,b)=>Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<.002;
const vector=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
const same=(a,b)=>vector(a)&&vector(b)&&a.every((x,i)=>near(x,b[i]));
// Only an explicit relation to the selected mounting plane has a defined
// direction. A model's global "top" need not be opposite that plane.
const opposite='安装(?:底)?面(?:的)?(?:顶上|上方|对侧|(?:正)?对面|背面|反面|相对(?:的)?(?:那一)?面)|(?:与|和)安装(?:底)?面相对的面';
const numbered='面[1-9]\\d*(?:(?:和|与|、)面?[1-9]\\d*)*';
const count='([1-9]\\d*|两|[一二三四五六七八九]|[一二三四五六七八九]?十[一二三四五六七八九]?)(?:个|处)?孔';
const defer='(?:本(?:次|序|工序))?(?:均|都)?(?:不加工|不用加工|无需加工|不做)';
const omission=new RegExp('^(?:请)?('+opposite+'|'+numbered+')上?的?(?:这|那)?'+count+
  '(?:(?:在|位于)(?:这[个一]|那[个一]|该|此|指定|同一)面)?(?:(?:这|那|该)'+count+')?'+defer+'$');
const specify='请在本件工艺要求中写明不加工的孔口面和孔数，例如“安装面对侧3个孔本序不加工”或“面12的1个孔本序不加工”。';
const conflict='不加工的孔与其他要求不一致，请核对入口面、孔数和技术要求，删去已作废的说明。';
function quantity(s){
  if(/^\d+$/.test(s))return Number(s);
  const digit=x=>'零一二三四五六七八九'.indexOf(x);
  const [ten,units]=s.replace('两','二').split('十');
  return units===undefined?digit(ten):10*(ten?digit(ten):1)+digit(units);
}
function clauses(s){
  if(typeof s!=='string')return [];
  return s.normalize('NFKC').split(/[。;!\r\n]|(?<!\d)\.|\.(?!\d)/).flatMap(raw=>{
    const line=raw.replace(/\s/g,'').replace(/^\d+[、)]/,'');
    // Preserve conditions, questions and negations even when separated by a comma.
    if(/如果|如有|若|除非|是否|[?？]|不是|不要把|并非/.test(line))return [line];
    return line.replace(/(孔(?:(?:在|位于)(?:这[个一]|那[个一]|该|此|指定|同一)面)?),(?=(?:这|那|该|本|都|均|不|无需))/g,'$1').split(',');
  }).filter(Boolean);
}

function intent(request){
  const text=clauses(request?.text),technical=clauses(request?.technical);
  let spec,printed,other=false,mountInstruction=false;
  for(const [source,lines] of [['order',text],['drawing',technical]]){
    for(const line of lines){
      const match=line.match(omission);
      if(match){
        const n=quantity(match[2]);
        if(match[3]&&quantity(match[3])!==n)return {error:conflict};
        const entries=match[1].startsWith('面')?match[1].match(/\d+/g).map(v=>+v-1).sort((a,b)=>a-b):[];
        const next={n,entries},key=JSON.stringify(next);
        if([printed,spec].some(s=>s&&JSON.stringify(s)!==key)||new Set(entries).size!==entries.length)return {error:conflict};
        if(source==='order')spec=next;else printed=next;
        continue;
      }
      // A general edge finish does not change which bores are made. A separate
      // affirmative instruction about the mounting face is not its opposite.
      if(/^(?:未注|其余|所有)?(?:螺纹|销)?孔口(?:均|全部)?(?:倒角|去毛刺|倒钝|锐边倒钝)/.test(line))continue;
      if(/孔/.test(line)&&/不加工|不做|无需加工|不用加工|免加工/.test(line))return {error:specify};
      if(/^安装(?:底)?面(?:上|的|[一二两三四五六七八九\d]|M|销孔)/i.test(line)&&
         !/(?:上方|顶上|背面|反面|对侧|对面|作废|取消|撤销)/.test(line)){
        if(/孔|攻丝|攻牙|螺纹|M\d/i.test(line))mountInstruction=true;
        continue;
      }
      if(/孔|攻丝|攻牙|螺纹|顶面|顶上|对侧|对面|背面|反面|M\d|全(?:部|都)(?:要|应|须)?加工|作废|取消|撤销|改为|以此为准|全部(?:照|按)模型/i.test(line))other=true;
    }
  }
  // A technical note alone is never an authorization to omit model features.
  if(printed&&!spec)return {error:'技术要求里有不加工孔的说明，请在本件工艺要求中明确相应孔口面和孔数。'};
  if(spec&&other)return {error:conflict};
  return spec&&{...spec,mountInstruction};
}

export function fixtureScope(part,plan){
  const operations=part?.operations||[];
  const all={operations,omitted:[],summary:''};
  if(plan?.role==='base'||part?.role==='base')return all;
  const rule=intent(part?.request);
  if(!rule)return all;
  const stop=error=>({...all,error});
  if(rule.error)return stop(rule.error);
  const sides=part?.holeSides;
  if(!part.configChosen||part.configIndex!==plan?.configuration)return stop('请先选择实际加工配置，再核对不加工孔。');
  if(!sides?.complete||part.geometryKey!==sides.geometryKey||part.config!==sides.config||!Array.isArray(sides.holes))
    return stop('当前配置的孔口或孔层无法全部核实，请核对模型配置，选择已压制非本序孔的加工配置或修正孔要求。');
  const {n:number,entries}=rule;
  let omitted;
  if(entries.length){
    if(rule.mountInstruction&&entries.includes(plan.mount))return stop(conflict);
    omitted=sides.holes.filter(h=>entries.includes(h.entry));
    if(entries.some(id=>!omitted.some(h=>h.entry===id)))return stop('指定的面没有可核实的孔口，请按当前配置核对面号。');
  }else{
    const mount=part.rows?.[plan?.mount],n=mount?.normal;
    const a=vector(n)?n.findIndex(t=>near(Math.abs(t),1)):-1;
    if(a<0||!Number.isInteger(plan?.mount)||mount.id!==plan.mount||!near(mount.box[a],mount.box[a+3]))
      return stop('请先在模型上选择实际安装平面，或直接按孔口面号写明不加工孔。');
    const normal=n.map(x=>-x);
    omitted=sides.holes.filter(h=>same(h.normal,normal));
    if(sides.holes.some(h=>h.through&&same(h.normal,n))||omitted.some(h=>!same(h.depth_axis,n)||
       !vector(h.xyz)||(h.xyz[a]-mount.box[a])*normal[a]<=0))
      return stop('安装面对侧存在贯通出口或方向不明确，请按实际加工配置核对不加工孔。');
    if(omitted.some((h,i)=>omitted.slice(0,i).some(k=>h.xyz.every((x,t)=>t===a||near(x,k.xyz[t])))))
      return stop('安装面对侧存在同轴重叠孔口，请明确孔口面号和不加工范围。');
  }
  if(omitted.length!==number)return stop('指定范围实测有 '+omitted.length+' 个孔口，要求写了 '+number+' 个。请核对所选面和不加工孔数。');
  if(omitted.some(h=>h.through||!vector(h.xyz)||!same(part.rows[h.entry]?.normal,h.normal)||
    !h.normal.every((x,i)=>Math.abs(x)<.999||near(part.rows[h.entry].box[i],h.xyz[i]))))
    return stop('孔口或加工方向不明确，请核对实际配置及不加工范围。');
  const ids=new Set(omitted.flatMap(h=>h.operationIds)),indexed=new Map(operations.map(h=>[h.id,h]));
  const evidenceIds=sides.holes.flatMap(h=>h.operationIds);
  if(indexed.size!==operations.length||evidenceIds.length!==indexed.size||new Set(evidenceIds).size!==indexed.size||
     sides.holes.some(h=>h.operationIds.some(id=>{
       const op=indexed.get(id);
       return !op||op.entry!==h.entry||!same(op.xyz,h.xyz)||!same(op.depth_axis,h.depth_axis)||
         (op.thread||null)!==h.thread||op.faces.length!==h.faces.length||!op.faces.every(i=>h.faces.includes(i));
     })))return stop('模型或配置已变化，请重新预检后核对不加工孔。');
  const describe=h=>'面 '+(h.entry+1)+'（'+(h.layers.length>1?'Φ'+h.layers[0].d+' 入口、':'')+
    (h.thread||'Φ'+h.layers.at(-1).d)+'）';
  return {operations:operations.filter(h=>!ids.has(h.id)),omitted,
    summary:(entries.length?'指定面':'安装面对侧')+' '+number+' 个孔本序不加工，'+omitted.map(describe).join('、')+'。'};
}
