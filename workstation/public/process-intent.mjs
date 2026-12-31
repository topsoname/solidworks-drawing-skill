// Shared by the form, the offline exercises and the native intake. Parse an
// operation against its own targets. Separators alone never decide the scope.
export const intentVersion=2;
export const surfaceNames={outer:'外圆',inner:'内孔',end:'端面'};
const families={outer:/外圆|外径|外园|外圈/,inner:/内孔|内径|内圆|内园/,end:/端面|端头|两端|总厚度方向/};
const num=/\d+(?:\.\d+)?|\.\d+/g;
const unique=xs=>[...new Set(xs)];
const value=s=>String(Number(s));
const valid=s=>/^(?:\d{1,4}(?:\.\d{1,4})?|\.\d{1,4})$/.test(s)&&Number(s)>0&&Number(s)<=1000;
const diameters=s=>[...s.matchAll(/Φ(\d+(?:\.\d+)?)/g)].map(m=>+m[1]);
const later=/不(?:要|予|用|需|再|必)?(?:进行)?(?:激光)?(?:切(?:割)?|加工|开(?:孔)?|钻(?:孔)?|车(?:削)?|粗车|做|下料)|暂缓|留实|留料不切|(?:留|放|移|推迟|改)(?:给|待|在|到|至|作)?(?:下道|下一|后续|后道|后|下)(?:工)?序|后(?:续|道|序)?(?:再)?(?:加工|做|制孔|切割|钻|开孔)|留待后续|留后做|留到后面/;
const temperCondition=/(?:有调质要求|调质件|调质时|若调质|如需调质|如调质|需调质的|调质的零件)/;
const ordinary=/(?:不|无|非)调质|正常件|普通件/;
// An axial interval is a selector, not a range of permissible allowances.
// Signed model coordinates are measured in mm and stay on their stated axis.
const axisRange=/([XYZ])(?:轴)?[:=]?([+-]?\d+(?:\.\d+)?)(?:mm)?(?:~|至|到|…|—|–|[-])(?:([XYZ])(?:轴)?[:=]?)?([+-]?\d+(?:\.\d+)?)(?:mm)?/i;
const atStation=/([XYZ])(?:轴)?[:=]([+-]?\d+(?:\.\d+)?)(?:mm)?/i;
function selector(s,errors){
  const m=axisRange.exec(s),z=!m&&atStation.exec(s);
  const limit={};
  if(m){
    limit.axis=m[1].toUpperCase();
    limit.span=[+m[2],+m[4]].sort((a,b)=>a-b);
    if(m[3]&&m[3].toUpperCase()!==limit.axis||limit.span[0]===limit.span[1])
      errors.push('请在同一模型轴上写明起止位置');
  }else if(z){
    limit.axis=z[1].toUpperCase();limit.station=+z[2];
  }
  const count=s.match(/(\d+|一|两|二|三|四|五|六|七|八|九|十)(?:处|段)(?!余量)/);
  if(count)limit.count=Number(count[1])||'零一二三四五六七八九十'.indexOf(count[1].replace('两','二'));
  const named=s.match(/(?:前|后|左|右|上|下|中间|首|末)(?:侧|面|端)?(?:凸台|轴颈|止口|法兰|轴段|台肩|端面|台阶|段)|法兰(?:外圆|正面|背面)|中心孔|孔口台阶|孔肩端面/);
  if(named)limit.name=named[0];
  if(!m&&!z&&/其中|靠近|第[一二三四五六七八九\d]|这段|那段|左侧|右侧|左端|右端|仅一|其中一|左边|右边|中间|首段|末段/.test(s))
    limit.local=true;
  return limit;
}
function surfaces(s){
  const t=s.replace(/内外(?:圆|径)/g,'内孔外圆').replace(/外(?:圆|径)内(?:圆|径)/g,'外圆内孔');
  return Object.keys(families).filter(k=>families[k].test(t)).sort((a,b)=>t.search(families[a])-t.search(families[b]));
}
function setRule(dict,k,v,label,errors){
  if(Object.hasOwn(dict,k)&&dict[k]!==v)errors.push(label+'有两种不同要求，请按本件实际做法保留一项，局部例外可写明 Φ 尺寸');
  else dict[k]=v;
}

// Remove measured roughness from the allowance stream, including its unit.
// A written but unreadable value must never become a default.
export function roughness(raw,out,plate){
  const rules={},limits={},errors=out.errors;
  const cleaned=raw.replace(/[^,。;\n]+/g,clause=>{
    let start=0;
    return clause.replace(/(?:(?:表面)?粗糙度(?:要求)?[:=]?(?:Ra)?|Ra)(?![A-Za-z])(?:值|要求)?(?:为|取|是|[:=])?(不大于|不高于|小于等于|不超过|≤|≦|<=|≤=)?(\d+(?:\.\d+)?|\.\d+)?(?:[µμu]m|微米)?/gi,
      (all,limit,n,index)=>{
        const before=clause.slice(start,index);
        start=index+all.length;
        if(!n&&!/Ra/i.test(all)&&/^(?:按|同|依|参照)/.test(clause.slice(start)))return all;
        if(!n||!valid(n)||/^(?:\.\d|[~至—/-](?:Ra)?\d|mm|毫米)/i.test(clause.slice(start))){
          errors.push('请明确本序粗糙度，例如 Ra 3.2 或 Ra≤3.2');return '';
        }
        const context=before.split(/(?<=\d|mm|到位)[、以及和]/i).at(-1);
        const labels=/留|到位|加工完|其余|其他|全部|所有/.test(context)?[]:surfaces(context);
        if(!/留|到位/.test(context)&&/Φ|凸台|左端|右端|台阶/.test(context))
          errors.push('局部粗糙度请按外圆、内孔或端面区分，不能把单段要求套用到其他面');
        for(const k of labels.length?labels:['all']){
          setRule(rules,k,value(n),(surfaceNames[k]||'本序')+'粗糙度',errors);
          if(limit)limits[k]=true;
        }
        return labels.length?'\u0001':'';
      });
  });
  if(Object.keys(rules).length){
    out.raSpecified=true;
    const scoped=Object.keys(rules).filter(k=>k!=='all');
    if(plate&&scoped.length)errors.push('板材下料请写明本序切割面的 Ra 要求');
    if(scoped.length)out.raBySurface=Object.fromEntries(scoped.map(k=>[k,rules[k]]));
    if(Object.keys(limits).length)out.raLimits=limits;
    if(rules.all)out.ra=rules.all;
  }
  return cleaned;
}
function phrases(sentence){
  // A shared list ("外圆、内孔各留…") is accumulated until its predicate.
  // A list of numbers ("分别留 2、1、0.5") remains with that predicate.
  return sentence
    .replace(/(?<=\d|mm|到位|留实|不加工|不粗车|后序|切割|不切)(?:以及|并且|并|和|及|与)?(?=外圆|外径|内孔|内径|两?端面|调质件|调质时|(?:普通)?通孔|开口槽|倒角)/gi,
      (conjunction,i,src)=>{
        const prev=src.slice(0,i).split(/[,、]/).at(-1);
        if(!conjunction&&/(?:Φ|M)\d+(?:\.\d+)?(?:mm)?$/i.test(prev))return '';
        if(/(?:不切|切割|不加工|不粗车)$/.test(prev)&&!surfaces(prev).length&&!plateObjects(prev).length)return conjunction;
        return ',';
      })
    .split(/[,、](?!(?:\d+(?:\.\d+)?|\.\d+)(?:mm)?(?:[,、。;和及与]|$))/i).filter(Boolean);
}
function allowances(s,errors){
  const trimmed=s.replace(/Φ\d+(?:\.\d+)?/g,'').replace(/(?:T\d{3}|[RC]\d+(?:\.\d+)?)/gi,'');
  const exact=/到位|不留(?:加工)?(?:余量|量)|留量为?零|按成品尺寸/.test(trimmed);
  const cast=/保留(?:原)?毛坯|保持毛坯/.test(trimmed),skip=later.test(trimmed);
  const cue=/(?:留(?:有|足|量|余量|出)?|余量|单边|每边|留量)(?:单边|均|各自?|为|是|按|取|约|:|=|分别|留|量)*(?=[+-]?[\d.])/;
  const start=trimmed.search(cue);
  const shorthand=/^(?:粗车|车|各|均|为|按|是|:|=|分别|单面|正常)*(?:\d+(?:\.\d+)?|\.\d+)(?:mm)?(?:加工)?(?:余量)?$/i;
  const body=trimmed.replace(/(?:外圆|外径|外园|外圈|内孔|内径|内圆|内园|两?端面|端头|两端|总厚度方向)/g,'');
  const explicit=start>=0||shorthand.test(body)||/分别(?:为|:|=)?[\d.]|\dmm(?:加工)?余量/i.test(body);
  if(/双边|直径余量|总余量|合计留/.test(s)&&explicit)errors.push('请将余量写成单边值，避免直径与半径混用');
  if(/(?:留|余量|单边|留量)[有为取按各:=]*[-+±]/.test(s))errors.push('单边余量请写正数');
  if(explicit&&/\d(?:mm)?(?:~|至|到|—|-|±|或|还是|\/)\d/i.test(trimmed))errors.push('余量有多个可能值，请明确每个面的单边值');
  const numbers=explicit?(trimmed.slice(Math.max(start,0)).match(num)||[]):[];
  if(exact&&(skip||cast)||numbers.some(n=>+n!==0)&&(skip||cast||exact))
    errors.push('同一处同时写了留量、到位或不加工，请分开写明对应面');
  if(cast)return ['cast'];
  if(skip)return ['skip'];
  if(exact)return ['exact'];
  if(!numbers.length&&/(?:单边|余量|留量|各留|均留|预留|留)(?:为|:|=|取|按|约)?$/.test(s)&&!/高差|保留面|不重复|实际/.test(s))
    errors.push('请补充对应面的单边余量，例如“端面单边留 1 mm”');
  return numbers.map(n=>{
    if(!valid(n))errors.push('单边余量须为大于 0 的毫米数，到位面请写“到位”');
    return value(n);
  });
}
export function turningRequirements(raw,out){
  const {errors,values,conditional,overrides}=out;
  const local=new Map();
  for(const sentence of raw.split(/[。;\n!]+/)){
    let pending=[],conditionalPart=false;
    for(const phrase of phrases(sentence)){
      if(ordinary.test(phrase))conditionalPart=false;
      else if(temperCondition.test(phrase))conditionalPart=true;
      // Other operations (e.g. deferred reliefs) cannot consume an unfinished
      // list of turning faces or be mistaken for a general machining allowance.
      if(/环(?:形)?槽|螺纹|退刀槽|小台阶|孔系|键槽|高差|侧平面|不标注|不重复加量/.test(phrase)){
        pending=[];continue;
      }
      const s=phrase.replace(/\u0001/g,'');
      const keys=surfaces(s),ds=diameters(s);
      const scope=selector(s,errors);
      const subjects=ds.length?ds.map(diameter=>({diameter,kind:keys.length===1?keys[0]:null,...scope})):
        !keys.length&&scope.name?[{kind:null,...scope}]:keys.map(kind=>({kind,...scope}));
      if(ds.length&&keys.length>1)errors.push('请把 Φ 尺寸与对应内孔、外圆分开写明');
      const targets=[...pending,...subjects];
      const amounts=allowances(s.replace(axisRange,'').replace(atStation,''),errors);
      if(!amounts.length){
        pending=phrase.includes('\u0001')?[]:targets;
        continue;
      }
      pending=[];
      if(!targets.length&&conditionalPart&&Object.keys(values).length)
        targets.push(...Object.keys(values).map(kind=>({kind})));
      if(!targets.length&&(conditionalPart||ordinary.test(s)||/(?:各面|所有面|全部加工面|全件|统一|均留|全都留|一般|常规|正常|默认|^(?:单边|加工余量|余量))/.test(s)))
        targets.push(...Object.keys(surfaceNames).map(kind=>({kind})));
      if(!targets.length)continue;
      const selected=[...new Map(targets.map(x=>[JSON.stringify(x),x])).values()];
      if(amounts.length>1&&(!/分别|依次|对应/.test(s)||selected.length!==amounts.length)){
        errors.push('加工面和单边余量无法一一对应，请逐项写明，或按顺序写“分别留”');continue;
      }
      for(const [i,target]of selected.entries()){
        const {diameter,kind}=target;
        const v=amounts.length===1?amounts[0]:amounts[i];
        if(diameter!=null||target.axis||target.local||target.name||target.count){
          const id=JSON.stringify([conditionalPart,target]);
          if(local.has(id)&&local.get(id)!==v)errors.push((diameter?'Φ'+diameter:surfaceNames[kind])+' 的局部要求不一致');
          if(!local.has(id))overrides.push({...target,value:v,...(conditionalPart?{tempered:true}:{})});
          local.set(id,v);
        }else setRule(conditionalPart?conditional:values,kind,v,surfaceNames[kind],errors);
      }
    }
  }
  if(![...Object.values(values),...Object.values(conditional),...overrides.map(v=>v.value)].some(v=>!['skip','cast'].includes(v)))
    errors.push('请写明加工面和单边余量，例如“外圆、内孔到位，两端面各留 0.1 mm”');
}

const plateNames={hole:'普通通孔',opening:'开口槽',bevel:'外形倒角',outline:'外形'};
const nonLaser=/螺纹(?:通)?孔|螺孔|丝孔|攻丝孔|侧(?:向)?孔|盲孔|不通孔|非通孔|沉(?:头)?孔|底孔/;
const plateLater=s=>later.test(s)||/缓切|取消|除外|不下料|后(?:道|续)?工序|后序|下道工序|留待后加工|后续处理|暂留|不开|不(?:制|冲|打)孔|不割|不在本(?:序|次)|本序不|不予开|不随|留待机加|交给后/.test(s);
const plateCut=s=>/切|割|到位|开孔|钻孔|制孔|本序(?:加工|做)|一起下料|同时下料|需加工|随外形|按成品(?:图|加工)/.test(s);
const countValue=s=>Number(s)||'零一二三四五六七八九十'.indexOf(s.replace('两','二'));
function plateObjects(s){
  const types=[];
  const main=s.replace(new RegExp(nonLaser.source,'g'),'');
  if(/孔/.test(main))types.push('hole');
  if(/开口(?:槽)?|切口|缺口|通槽|U形槽|U型槽/i.test(main))types.push('opening');
  if(/倒角|倒边/.test(main))types.push('bevel');
  if(/外形|外轮廓|外廓/.test(main))types.push('outline');
  return types;
}
// An exception reverses the action of its parent set. Do this before
// splitting the sentence, so a comma after 外 does not detach the subject.
function plateClauses(text,errors){
  const expanded=text.replace(/除(?:了)?([^,、]{1,28}?)(?:以|之)?外[,、]?(?:其余|其它|其他|剩余)([^,、]*)/g,
    (all,except,rest)=>{
      if(!plateLater(rest)&&!plateCut(rest)){
        errors.push('请写明其余部分本序切割还是留后序');return '';
      }
      const keep=plateLater(rest),op=keep?'不切':'切到位';
      const types=plateObjects(except);
      if(diameters(except).length)return except+(keep?'切到位':'不切')+',普通通孔'+op;
      if(!types.length||keep&&types.includes('outline')){
        errors.push('请写明例外的孔径、开口槽或外形');return '';
      }
      const others=plateObjects(rest).filter(k=>!types.includes(k));
      return [except+(keep?'切到位':'不切'),...others.map(k=>plateNames[k]+op)].join(',');
    });
  const list=phrases(expanded);
  return list.map((part,i)=>{
    if(!/^(?:本序|本次|下料)?(?:只|仅)(?:需|要|作|做|加工|保留|切割|激光|下料|切|割)*(?:外形|外轮廓|外廓)/.test(part))return part;
    while(i+1<list.length&&plateObjects(list[i+1]).length&&!plateLater(list[i+1])&&!plateCut(list[i+1])){
      part+='和'+list[i+1];list[++i]='';
    }
    return part;
  }).filter(Boolean);
}
export function plateRequirements(raw,out){
  const rules={},holes={},counts={},errors=out.errors;
  for(const sentence of raw.split(/[。;\n!]+/)){
    let pending=[];
    for(const s of plateClauses(sentence,errors)){
      const keys=plateObjects(s),diam=diameters(s);
      if((keys.length||diam.length)&&/(?:是否|或者|或|还是|可能|待定|任选|按需|视情况)/.test(s))
        errors.push('请明确本序切割与后序加工的范围，去掉待选项');
      if((keys.length||diam.length||pending.length)&&/不留(?:到|至|给)?后|不(?:是|用|要)?不(?:切|割|加工)/.test(s))
        errors.push('请直接写明本序切割或留到后序，避免双重否定');
      const skip=plateLater(s),cut=!skip&&plateCut(s);
      if(/(?:只|仅)(?:需|要|作|做|加工|保留|切割|激光|下料|切|割)*(?:外形|外轮廓|外廓)/.test(s)){
        for(const k of ['hole','opening'])if(!keys.includes(k)||k==='hole'&&diam.length)
          setRule(rules,k,'later',plateNames[k],errors);
      }
      if(nonLaser.test(s)&&!keys.length){
        if(cut)errors.push('螺纹孔、侧孔或非贯通结构不能按普通通孔激光切割');
        if(!skip)continue;
      }
      if(!keys.length&&!diam.length&&!pending.length)continue;
      const specific=diam.length&&!nonLaser.test(s);
      const targets=pending.concat(specific?diam.map(d=>({d})):[],keys.filter(k=>!specific||k!=='hole').map(k=>({k})));
      if(targets.some(t=>t.k==='hole'||t.d!=null)){
        const amounts=[...s.matchAll(/(\d+|[一两二三四五六七八九十])(?:个|处|只|[-×xX](?=Φ))/g)].map(m=>countValue(m[1]));
        if(amounts.length>1||/任选|靠[左右]|左侧|右侧|左边|右边|上方|下方|靠近|仅第|第[一二三四五六七八九十\d]/.test(s)||
            !diam.length&&/部分|其中|个别|有的|少数/.test(s))errors.push('需要区分的通孔请写明孔径，同径孔可在预检中逐面选择');
        if(amounts.length===1)setRule(counts,diam[0]??'all',amounts[0],'通孔数量',errors);
      }
      if(!skip&&!cut){
        pending=targets;
        if(/待定|选择|部分|另议|酌情|看情况|可能|暂不确定|是否|按需|或|任选|暂缓|后续|例外|不|缓|推迟/.test(s))
          errors.push('请写明要切割或留到后序的孔、槽，局部例外可指定 Φ 尺寸');
        continue;
      }
      pending=[];
      const mode=skip?'later':'laser';
      for(const {d,k} of targets){
        if(d!=null)setRule(holes,d,mode,'Φ'+d+' 通孔',errors);
        else setRule(rules,k,mode,plateNames[k],errors);
      }
    }
  }
  if(rules.outline==='later')errors.push('板材下料须切割外轮廓，请核对本序加工范围');
  out.holes=rules.hole||'laser';
  out.plateRules={...rules,diameters:holes,...(Object.keys(counts).length?{counts}:{})};
}

// Resolve exceptions against this model once. Row IDs are zero-based in the
// editor. Later decisions are always made from the final per-face choices.
export function bindProcessRules(part,info,tempered=false){
  const faceRules={},plate=part.spec.type==='plate';
  if(plate){
    part.holes=info?.holes||'laser';
    part.plateRules=info?.plateRules||{diameters:{}};
    for(const [d,n] of Object.entries(part.plateRules.counts||{})){
      const actual=part.rows.filter(x=>x.kind==='hole'&&(d==='all'||Math.abs(x.diameter-Number(d))<.001)).length;
      if(n!==actual)part.block.push((d==='all'?'普通':'Φ'+d)+'通孔实测 '+actual+' 个，与指定的 '+n+' 个不同，请按孔径或逐面区分');
    }
    for(const [diameter,mode] of Object.entries(part.plateRules.diameters)){
      const matches=part.rows.filter(x=>x.kind==='hole'&&Math.abs(x.diameter-Number(diameter))<.001);
      if(!matches.length)part.block.push('未找到指定的普通通孔 Φ'+diameter+'，请核对孔径或是否为螺纹孔');
      for(const row of matches)faceRules[row.id]=mode;
    }
  }else{
    for(const rule of info?.overrides||[]){
      if(rule.tempered&&!tempered)continue;
      const side=x=>x.kind==='taper'?x.inside?'inner':'outer':x.kind;
      const what=(rule.name||'')+(rule.diameter?'Φ'+rule.diameter:'')+(surfaceNames[rule.kind]||'回转面');
      let matches=part.rows.filter(x=>{
        if(!Object.hasOwn(surfaceNames,side(x))||rule.kind&&side(x)!==rule.kind)return false;
        if(rule.diameter!=null&&!(Math.abs(x.diameter-rule.diameter)<.001))return false;
        if(rule.axis&&rule.axis!==part.axis)return false;
        if(rule.span)return x.span?.length===2&&x.span[0]>=rule.span[0]-.001&&x.span[1]<=rule.span[1]+.001;
        if(rule.station!=null)return Math.abs(x.station-rule.station)<.001;
        return true;
      });
      if(rule.name){
        const named=matches.filter(x=>[x.title,x.feature,x.label].some(label=>label?.includes(rule.name)));
        // Model axes may be reversed relative to the drawing. A feature
        // name or an explicit coordinate can identify a land. Row order cannot.
        if(named.length||matches.length!==1||(!rule.axis&&(!rule.diameter||/前|后|左|右|上|下/.test(rule.name))))matches=named;
      }
      if(!matches.length)part.block.push('未找到指定的 '+what+'，请核对尺寸、模型轴和区段');
      else if((rule.local||rule.name)&&matches.length!==1||rule.count&&matches.length!==rule.count)
        part.block.push(what+' 实测有 '+matches.length+' 处，请按模型轴限定区段或在预检中逐面选择');
      else if(new Set(matches.map(side)).size>1)part.block.push(what+' 同时对应多个面，请写明内孔或外圆');
      else for(const row of matches){
        if(faceRules[row.id]&&faceRules[row.id]!==rule.value)part.block.push(what+' 的局部要求不一致');
        if(row.kind==='taper'&&rule.value==='exact')part.block.push('本序锥面须明确直柱余量');
        faceRules[row.id]=rule.value;
      }
    }
  }
  if(info?.raBySurface)part.spec.raBySurface=info.raBySurface;
  if(info?.raLimits)part.spec.raLimits=info.raLimits;
  if(plate&&info?.raSpecified)part.spec.ra=info.ra;
  part.faceRules=faceRules;
  part.intentVersion=intentVersion;
  return part;
}
