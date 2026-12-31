// Shared by the form, the offline exercises and the native intake. Parse an
// operation against its own targets. Separators alone never decide the scope.
import {stepContext,otherPass,joinExceptions,scopeParts,unusedTurnWords,evidence,unclear,plateSize} from './operation-scope.mjs';
import {plateOperation,splitCare} from './plate-action.mjs';
export const intentVersion=5;
export const surfaceNames={outer:'外圆',inner:'内孔',end:'端面'};
const families={outer:/外圆|外径|外园|外圈/,inner:/内孔|内径|内圆|内园/,end:/端面|端头|两端|总厚度方向/};
const num=/\d+(?:\.\d+)?|\.\d+/g;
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
  const named=s.match(/(?:前|后|左|右|上|下|中间|首|末)(?:侧|面|端)?(?:凸台|轴颈|止口|法兰|轴段|台肩|端面|台阶|段)|法兰(?:外圆|正面|背面)?|中心孔|孔口台阶|孔肩端面/);
  if(named)limit.name=named[0];
  const pair=s.match(/(前后|左右|上下)(?:两[处个段]?)?(凸台|轴颈|止口|端面|台阶|轴段)/);
  if(pair){
    delete limit.name;
    limit.names=[...pair[1]].map(d=>d+pair[2]);
  }
  const extreme=s.match(/最?([长短])(?:的)?(?:一?段|轴段|那段|一侧|的|凸台)/);
  if(extreme)limit.length=extreme[1]==='短'?'short':'long';
  if(!m&&!z&&!pair&&/其中|靠近|第[一二三四五六七八九\d]|这段|那段|[前后左右](?:侧|边|面|端)|仅一|其中一|中间|首段|末段/.test(s))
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
function finishStage(text){
  // Finishing operations can carry a grade without an explicit "after".
  // Preserve a more recent reference to the roughing operation.
  return stepContext(text.replace(/(?:精车|精磨|精加工|精铣|抛光|研磨|磨削)(?!后|时|完成|完)/g,'后序'));
}
function finishTargets(text,plate,errors){
  const region=text.replace(/(?:本次|本序|本工序|本工步|此序|本件|这次|当前|粗加工|粗车)(?:完成|完|后|时|的)?/g,'')
    .replace(/(?:其余|其他|其它|剩余|未注|一律|所有|全件|全部|通常|一般|各|均|统一|都|只要求|要求|加工后|加工完|表面|加工面|切割面|各面|所有面|的|为)/g,'');
  const list=surfaces(region);
  // In a clause such as "单边留 2 mm Ra 6.3" retain the allowance in
  // its own stream. Only whole families can receive a scoped Ra here.
  const residue=region.replace(/(?:正常|普通件|调质件)?(?:单边)?(?:留(?:量)?|余量)(?:为|取)?(?:\d+(?:\.\d+)?|\.\d+)(?:mm)?|到位/gi,'')
    .replace(/内外[圆径]|外[圆径园圈]|内[孔径圆园]|两?端面|端头|两端|总厚度方向/g,'')
    .replace(/以及|和|及|与|并|[、:=(）)面]/g,'');
  if(residue)errors.push('无法把“'+text+'”的局部粗糙度分配到整组面。'+
    (plate?'请明确本序切割面的 Ra 要求':'请写明本序统一 Ra，或分别指定整组外圆、内孔和端面'));
  return list;
}
export function roughness(raw,out,plate){
  const rules={},limits={},errors=out.errors;
  const grouped=raw.replace(/((?:外圆|外径|内孔|内径|两?端面))[,](?=(?:(?:外圆|外径|内孔|内径|两?端面)[,、]*)+(?:粗糙度|Ra))/gi,'$1、');
  const cleaned=grouped.replace(/[^,。;\n]+/g,clause=>{
    let start=0;
    return clause.replace(/(?:(?:表面)?粗糙度(?:要求)?[:=]?(?:Ra)?|Ra)(?![A-Za-z])(?:值|要求)?(?:为|取|是|[:=])?(不大于|不高于|小于等于|不超过|≤|≦|<=|≤=)?(\d+(?:\.\d+)?|\.\d+)?(?:[µμu]m|微米)?/gi,
      (all,limit,n,index)=>{
        const before=clause.slice(start,index);
        start=index+all.length;
        const context=before.split(/(?<=\d|mm|到位)[、以及和]/i).at(-1);
        const stage=finishStage(context)||finishStage(clause.slice(start).match(/^[（(][^）)]*[）)]/)?.[0]||'');
        if(stage==='later'){
          evidence(out,clause,'ra',n||null,{stage:'later'});
          return '\u0001';
        }
        if(!n&&!/Ra/i.test(all)&&/^(?:按|同|依|参照)/.test(clause.slice(start)))return all;
        if(!n||!valid(n)||/^(?:\.\d|[~至—/-](?:Ra)?\d|mm|毫米)/i.test(clause.slice(start))){
          errors.push('请明确本序粗糙度，例如 Ra 3.2 或 Ra≤3.2');return '';
        }
        const labels=finishTargets(context,plate,errors);
        for(const k of labels.length?labels:['all']){
          setRule(rules,k,value(n),(surfaceNames[k]||'本序')+'粗糙度',errors);
          evidence(out,clause,'ra',value(n),{surface:k,stage:'current',upperLimit:!!limit});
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
function turnSet(s,errors){
  // Build a union of *independent* named features. Never share the first
  // feature's name across the rest of the list. A diameter can qualify a
  // coordinated long/short pair but not a different, named neighbour.
  const list=s.split(/以及|和|与|及/);
  if(list.length>1){
    const selectors=list.map(x=>selector(x,errors));
    const scoped=selectors.map((item,i)=>!!(item.name||item.names||item.length||item.axis||diameters(list[i]).length));
    if(scoped.some(Boolean)&&list.every((v,i)=>scoped[i]||surfaces(v).length)){
      const common=surfaces(s);
      const allLengths=selectors.every(t=>t.length);
      const ds=diameters(s);
      const rows=list.flatMap((term,i)=>turnSet(term,errors).map(item=>{
        if(!item.kind&&common.length===1&&scoped.every(Boolean))item.kind=common[0];
        if(allLengths&&ds.length===1&&!item.diameter)item.diameter=ds[0];
        if(item.count===list.length&&i===list.length-1&&selectors.every(t=>t.name))
          delete item.count;
        return item;
      }));
      return rows;
    }
  }
  const keys=surfaces(s),ds=diameters(s),scope=selector(s,errors);
  if(ds.length&&keys.length>1)errors.push('请把 Φ 尺寸与对应内孔、外圆分开写明');
  if(ds.length)return ds.map(diameter=>({diameter,kind:keys[0]||null,...scope}));
  if(keys.length)return keys.map(kind=>({kind,...scope}));
  if(scope.name||scope.names||scope.axis||scope.length)return [{kind:null,...scope}];
  return [];
}
const isLocal=t=>t.diameter!=null||t.axis||t.local||t.name||t.names||t.count||t.length||t.except;
const identity=t=>JSON.stringify(t);
const allSurfaces=()=>Object.keys(surfaceNames).map(kind=>({kind}));
// Only an actual ban on machining has skip semantics. "不得车到位"
// still needs a machining target, and "不留余量" means finish to size.
const deniedTurn=/(?:严禁|禁止|请勿|切勿|勿|不得|不允许|不准|不许|不可(?:以)?|不能|不应|无需|无须|不需要|不必|不)(?:在)?(?:本工序|本序|本次)?(?:再|进行)?(?:粗车|车削|加工|车|做)(?!到位)/g;
function turnPredicate(s){
  return s.replace(deniedTurn,'不加工').replace(/按成品(?:尺寸)?(?:车削|加工|车)(?!到位)/g,'按成品尺寸');
}
export function turningRequirements(raw,out){
  const {errors,values,conditional,overrides}=out,assigned=new Map();
  const refs=out.familySources={standard:{},tempered:{}};
  function assign(target,v,text,tempered,rank){
    const {diameter,kind}=target;
    const explicit=isLocal(target);
    const key=identity([tempered,target]),prior=assigned.get(key);
    if(prior&&prior.rank>rank)return;
    if(prior&&prior.rank===rank&&prior.value!==v){
      errors.push((diameter?'Φ'+diameter:surfaceNames[kind]||'同一面')+' 有不同要求，请保留实际采用的一项或指定局部范围');return;
    }
    if(prior&&prior.rank===rank)return;
    const ref=evidence(out,text,kind||'local',v,{...target,...(tempered?{tempered:true}:{}),rank});
    assigned.set(key,{rank,value:v});
    if(explicit)overrides.push({...target,value:v,ref,...(tempered?{tempered:true}:{})});
    else{
      (tempered?conditional:values)[kind]=v;
      (tempered?refs.tempered:refs.standard)[kind]=ref;
    }
  }
  for(const sentence of raw.split(/[。;\n!]+/)){
    let pending=[],fragments=[],conditionalPart=false,paired;
    for(const phrase of phrases(joinExceptions(sentence))){
      const prior=paired;
      paired=undefined;
      if(ordinary.test(phrase))conditionalPart=false;
      else if(temperCondition.test(phrase))conditionalPart=true;
      // Process notes about the tool, heat treatment or deferred reliefs
      // do not define a cut on an unrelated, still pending wall.
      if(/环(?:形)?槽|螺纹|退刀槽|小台阶|孔系|键槽|高差|侧平面|不标注|不重复加量/.test(phrase)&&
          !/(?:外圆|内孔|端面).*(?:单边|各留|均留|到位|留\d)/.test(phrase)){
        pending=[];fragments=[];continue;
      }
      const {subject,except}=scopeParts(phrase.replace(/\u0001/g,''));
      const s=turnPredicate(subject.replace(axisRange,'').replace(atStation,''));
      // A later operation can mention the same surface, with a different
      // finish or allowance. Keep its text, never apply it to this pass.
      const future=otherPass(s);
      if(future&&(/Ra|单边|余量|留\d|到位/.test(s)||phrase.includes('\u0001'))){
        if(!phrase.includes('\u0001'))evidence(out,phrase,'turn','later',{stage:'later'});
        pending=[];fragments=[];continue;
      }
      const amounts=allowances(s,errors);
      if(pending.length&&/^(?:其余|其他|其它|剩余)/.test(s)){
        for(const t of pending)unclear(out,fragments.join('、'),t,'该处未明确做法，未套用其余面的要求');
        pending=[];fragments=[];
      }
      const terms=turnSet(subject,errors),targets=[...pending,...terms];
      let text=fragments.length?sentence:phrase;
      // A coordinated long/short pair has one stated family and diameter.
      // Bind the second half only to the complementary measured span,
      // in the same sentence, immediately after the first.
      if(!except&&terms.length===1&&!pending.length&&terms[0].length&&amounts.length===1){
        const item=terms[0];
        if(prior&&prior.length!==item.length&&item.diameter==null&&!item.name&&!item.axis&&
            (!item.kind||item.kind===prior.kind)){
          item.kind=prior.kind;item.diameter=prior.diameter;text=sentence;
        }else if(item.diameter!=null&&!item.name&&!item.axis)paired=item;
      }
      const not=except?turnSet(except,errors):[];
      if(except&&(!not.length||unusedTurnWords(except))){
        if(!targets.length)errors.push('无法识别排除的范围，请写明例外的面名、Φ 尺寸或模型坐标');
        else for(const t of targets)unclear(out,text,t,'排除范围未能唯一对应');
        pending=[];fragments=[];continue;
      }
      if(!amounts.length){
        if(phrase.includes('\u0001')){
          pending=[];fragments=[];
        }else if(targets.length){
          pending=targets;fragments.push(phrase);
        }
        continue;
      }
      // Coverage includes the whole pending subject list. A qualifier
      // before a comma is just as important as one next to the number.
      const unknown=[...fragments.map(f=>turnPredicate(f.replace(axisRange,'').replace(atStation,''))),s]
        .map(unusedTurnWords).filter(Boolean).join('、');
      pending=[];fragments=[];
      const generic=!targets.length;
      if(generic&&except)targets.push(...allSurfaces());
      if(!targets.length&&conditionalPart&&Object.keys(values).length)
        targets.push(...Object.keys(values).map(kind=>({kind})));
      if(!targets.length&&(conditionalPart||ordinary.test(s)||/(?:各面|所有面|全部加工面|全件|统一|均留|全都留|一般|常规|正常|默认|^(?:单边|加工余量|余量))/.test(s)))
        targets.push(...allSurfaces());
      if(!targets.length){
        if(/单边|余量|留\d/.test(s))errors.push('请指出“'+phrase+'”的加工面，或写明一般单边留量');
        continue;
      }
      const selected=[...new Map(targets.map(x=>[identity(x),x])).values()];
      if(amounts.length>1&&(!/分别|依次|对应/.test(s)||selected.length!==amounts.length)){
        errors.push('加工面和单边余量无法一一对应，请逐项写明，或按顺序写“分别留”');continue;
      }
      for(const [i,target]of selected.entries()){
        const v=amounts.length===1?amounts[0]:amounts[i];
        if(unknown){
          unclear(out,text,target,'尚未识别“'+unknown.slice(0,18)+'”的适用范围');
          continue;
        }
        if(not.length)target.except=not;
        assign(target,v,text,conditionalPart,not.length?3:isLocal(target)?4:generic?1:2);
      }
    }
    if(pending.length&&!errors.length)
      for(const t of pending)unclear(out,fragments.join('、'),t,'该处尚未明确本序做法');
  }
  if(!out.questions.length&&![...Object.values(values),...Object.values(conditional),...overrides.map(v=>v.value)].some(v=>!['skip','cast'].includes(v)))
    errors.push('请写明加工面和单边余量，例如“外圆、内孔到位，两端面各留 0.1 mm”');
}

const plateNames={hole:'普通通孔',opening:'开口槽',bevel:'外形倒角',outline:'外形'};
const nonLaser=/螺纹(?:通)?孔|螺孔|丝孔|攻丝孔|侧(?:向)?孔|盲孔|不通孔|非通孔|沉(?:头)?孔|底孔/;
const countValue=s=>Number(s)||'零一二三四五六七八九十'.indexOf(s.replace('两','二'));
function plateObjects(s){
  const types=[];
  const main=s.replace(new RegExp(nonLaser.source,'g'),'').replace(/孔口(?:倒角|倒边)/g,'');
  if(/孔/.test(main))types.push('hole');
  if(/开口(?:槽)?|切口|缺口|通槽|U形槽|U型槽/i.test(main))types.push('opening');
  if(/倒角|倒边/.test(main))types.push('bevel');
  if(/外形|轮廓|外廓|外边|四周|周边|四边|外沿/.test(main))types.push('outline');
  return types;
}
function plateSet(s){
  const terms=plateObjects(s),d=nonLaser.test(s)?[]:diameters(s);
  const targets=d.map(diameter=>({kind:'hole',diameter}));
  for(const kind of terms)if(kind!=='hole'||!d.length)targets.push({kind});
  return targets;
}
const quantity=/(?<![Φ.\d])(\d+|[一两二三四五六七八九十])(?:个|处|只|[-×xX](?=Φ)|(?=(?:个)?(?:圆|通)?孔))/g;
const subjectWords=/孔系|贯穿孔|贯通孔|通孔|圆孔|光孔|开口槽?|切口|缺口|通槽|U[型形]槽|倒角|倒边|外轮廓|外形|外廓|轮廓|外边|孔|普通|所有|全部|各|全|均|都|一律|这些?|的|及|以及|和|与|并|还有|其余|其他|其它|本件|共计|共|Φ\d+(?:\.\d+)?(?:mm)?/gi;
function bareSubjects(s){
  return !s.replace(quantity,'').replace(subjectWords,'');
}
function activePlateTargets(s){
  // The contour in "孔不随外形一起割" is a reference, not a second
  // object governed by the prohibition.
  return plateSet(s.replace(/随(?:同)?(?:外形|外轮廓|外廓|板材|钢板)/g,''));
}
function plateClauses(sentence){
  // Attach "Φ…孔除外" to the directive it qualifies, including a ban.
  const scoped=sentence.replace(/([割切料]|加工)[,、](除?)((?:\d+[-×x])?Φ\d+(?:\.\d+)?(?:普通)?(?:通|圆)?孔?)(除|以|之)?外(?=$|[,、](?!其[他余它]))/gi,
    (full,verb,lead,hole,end)=>lead||end==='除'?verb+'('+hole+'除外)':full);
  const parts=phrases(joinExceptions(scoped)),groups=[];
  for(const [i,s] of parts.entries()){
    if(!s)continue;
    // "只" can also be a measure word ("4只孔"). Restrict the operation
    // to the named list, regardless of the spelling of its members.
    const only=/(?<![\d一二三四五六七八九十两])(?:只|仅)(?!有)|(?:即可|就行)$/.test(s);
    let quote=s;
    if(only){
      for(let j=i+1;j<parts.length&&bareSubjects(parts[j]);j++){
        quote+='和'+parts[j];parts[j]='';
      }
    }
    const parsed=scopeParts(quote);
    const exception=/例外|特例|唯独|特许/.test(parsed.subject)&&!/(不|无|非|没有|不得)(是|作|为|属|属于)?(例外|特例)/.test(parsed.subject);
    const subject=exception?parsed.subject.replace(/(?:作为|属于|是|为)?(?:例外|特例)|唯独|特许/g,''):parsed.subject;
    const predicate=subject.replace(/其中(?=.{0,8}Φ)/g,'');
    const resolution=plateOperation(predicate);
    // A default for the family can be refined by diameter. A mandatory
    // instruction on the entire set cannot be silently demoted to a default.
    const remainder=/其[余他它]|剩余/.test(predicate);
    const mandatory=!remainder&&/(?:严禁|禁止|不允许|不得|不准|不许|不可|不能|切勿|必须|务必|一律|所有|全部|全都|任何|无例外)/.test(predicate);
    const {main}=splitCare(parsed.subject);
    const prior=groups.at(-1),local=activePlateTargets(main);
    // A comma can separate a subject from its directive. Carry the
    // operation back only to the immediately preceding subject, never to
    // stock, an unrelated feature or a follow-up finishing instruction.
    if(!local.length&&!parsed.except&&main&&prior?.local.length&&!prior.except&&
       !/板厚|厚度|板面|表面|毛坯|板材|螺纹|孔口|其[余他它]|剩余/.test(main)&&
       /切|割|开孔|激光|加工|留实|留到|留给|留后|后序|下序|下道|钻|不做|不动|不在/.test(main)){
      const earlier=prior.resolution;
      if(!earlier.mode||earlier.nominalOnly)
        prior.resolution=resolution;
      else if(earlier.mode!==resolution.mode)
        prior.resolution={mode:'unknown',why:'同一对象前后做法不一致，请确定本序动作'};
      prior.mandatory||=mandatory;
      prior.source=sentence;
      continue;
    }
    groups.push({...parsed,only,local,resolution,mandatory,exception,source:quote===s?s:sentence});
  }
  return groups;
}
function plateChoice(info,text,target,why){
  if(target.kind==='outline'){
    info.errors.push('下料外形仅支持按图切割，请核实“'+text+'”');return;
  }
  unclear(info,text,target,why||'没有确定本序切割还是留后序');
}
export function plateRequirements(raw,out){
  const rules={},holes={},counts={},errors=out.errors;
  const sizes=[...raw.matchAll(plateSize)];
  if(sizes.length){
    out.sizeChecks=sizes.map(m=>[+m[1],+m[2]]);
    for(const [i,m]of sizes.entries())evidence(out,m[0],'outlineSize',out.sizeChecks[i]);
    raw=raw.replace(plateSize,'外形按图');
  }
  const byKind={},byDiameter={};
  out.plateSources={byKind,byDiameter};
  const assign=(t,mode,quote,extra={})=>{
    if(mode!=='laser'&&mode!=='later'){plateChoice(out,quote,t);return;}
    const {kind,diameter}=t;
    const goal=mode==='later'?'solid':'finished-profile';
    const id=evidence(out,quote,kind,mode,{...t,...extra,operation:{...extra.operation,goal}});
    if(diameter!=null){
      // Retain both rules until they can be intersected on the model.
      holes[diameter]=mode;byDiameter[diameter]=id;
    }else{
      setRule(rules,kind,mode,plateNames[kind],errors);byKind[kind]=id;
    }
  };
  for(const sentence of raw.split(/[。;\n!]+/)){
    let pending=[],carry='';
    for(const {subject,except,only,source,local,resolution,mandatory,exception} of plateClauses(sentence)){
      const {main:s}=splitCare(subject);
      if(!s&&!except)continue;
      const omitted=except?plateSet(except):[];
      const {mode:act,why,operation}=resolution,src=carry||except?sentence:source;
      if(nonLaser.test(s)&&!local.length){
        if(act==='laser')errors.push('螺纹孔、侧孔或非贯通结构不能按普通通孔激光切割');
        if(!act||!pending.length)continue;
      }
      const targets=pending.concat(local);
      if(!targets.length&&!except){
        if(!/板面|毛坯|表面|螺纹|孔口|其[余他它]|剩余|切后|割后/.test(s)&&
           /(?:禁止|严禁|不得|不许|不允许|暂不|不要|不准|切勿|勿|不)(?:用|需|再|进行)?(?:切|割|激光|下料)/.test(s))
          errors.push('请在“'+source+'”中写明不切的孔、开口槽或其他具体对象');
        continue;
      }
      if(/是否|或者|或|还是|可能|待定|任选|按需|视情况/.test(s)){
        errors.push('请明确本序切割与后序加工的范围，去掉待选项');continue;
      }
      if(except){
        // "除 X 外，其余 Y" partitions Y. The predicate applies to Y \ X.
        // An ordinary hole group is not interchangeable with a slot.
        if(!omitted.length||!bareSubjects(except)||!['laser','later'].includes(act)){
          for(const t of targets.length?targets:omitted)plateChoice(out,src,t,'排除对象或本序动作不明确');
          if(!targets.length&&!omitted.length)errors.push('请写明例外的孔径、开口槽或外形');
          pending=[];carry='';continue;
        }
        for(const t of omitted){
          if(t.diameter!=null&&!targets.some(x=>x.kind==='hole'&&x.diameter==null))targets.push({kind:'hole'});
          assign(t,act==='laser'?'later':'laser',src,{exception:true,operation});
        }
      }
      if(only&&act==='laser'){
        for(const k of ['hole','opening']){
          if(!targets.some(t=>t.kind===k&&t.diameter==null))
            assign({kind:k},'later',src,{outsideList:true,operation,mandatory:true,except:targets.filter(t=>t.kind===k)});
        }
      }
      const amounts=[...s.matchAll(quantity)].map(m=>countValue(m[1]));
      if(targets.some(t=>t.kind==='hole')){
        const d=targets.find(t=>t.diameter!=null)?.diameter;
        if(amounts.length>1||/任选|靠[左右]|左侧|右侧|左边|右边|上方|下方|靠近|仅第|第[一二三四五六七八九十\d]/.test(s)||
            d==null&&/部分|其中|个别|有的|少数/.test(s))errors.push('需要区分的通孔请写明孔径，同径孔可在预检中逐面选择');
        if(amounts.length===1)setRule(counts,d??'all',amounts[0],'通孔数量',errors);
      }
      if(!act&&bareSubjects(s)){pending=targets;carry=src;continue;}
      pending=[];carry='';
      for(const t of targets){
        if(omitted.some(o=>o.kind===t.kind&&o.diameter==null))continue;
        if(!act||act==='unknown')plateChoice(out,src,t,why);
        else assign(t,act,src,{operation,...(except?{except:omitted}:{}),
          ...(t.kind==='hole'&&(mandatory||t.diameter==null&&amounts.length)?{mandatory:true}:{}),
          ...(t.kind==='hole'&&exception&&t.diameter!=null?{exception:true}:{})});
      }
    }
    for(const t of pending)plateChoice(out,carry||sentence,t);
  }
  if(rules.outline==='later')errors.push('板材下料须切割外轮廓，请核对本序加工范围');
  out.holes=rules.hole||'laser';
  out.plateRules={...rules,diameters:holes,...(Object.keys(counts).length?{counts}:{})};
}

// Resolve the selector on actual surfaces, independently from any allowance.
// A feature name may disambiguate equal diameters. Position in the file cannot.
const surface=x=>x.kind==='taper'?(x.inside?'inner':'outer'):x.kind;
const labelOf=rule=>(rule.name||'')+(rule.diameter?'Φ'+rule.diameter:'')+
  (surfaceNames[rule.kind]||plateNames[rule.kind]||'回转面');
function candidates(part,rule){
  return part.rows.filter(x=>{
    if(rule.kind?surface(x)!==rule.kind:!Object.hasOwn(surfaceNames,surface(x)))return false;
    if(rule.diameter!=null&&!(Math.abs(x.diameter-rule.diameter)<.001))return false;
    if(rule.axis&&rule.axis!==part.axis)return false;
    if(rule.span)return x.span?.length===2&&x.span[0]>=rule.span[0]-.001&&x.span[1]<=rule.span[1]+.001;
    if(rule.station!=null)return Math.abs(x.station-rule.station)<.001;
    return true;
  });
}
function select(part,rule,ref){
  let found=candidates(part,rule);
  if(!found.length){
    part.block.push('未找到指定的 '+labelOf(rule)+'，请核对尺寸、模型轴和区段');
    return null;
  }
  if(rule.name){
    const named=found.filter(x=>[x.title,x.feature,x.label].some(label=>label?.includes(rule.name)));
    if(!named.length&&!(rule.axis&&found.length===1)){
      requestChoice(part,found,ref,'模型未标明“'+rule.name+'”，请选择对应面');
      return null;
    }
    if(named.length)found=named;
  }
  if(rule.names){
    const groups=rule.names.map(name=>found.filter(r=>[r.title,r.feature,r.label].some(k=>k?.includes(name))));
    if(groups.every(group=>group.length===1)&&groups[0][0]!==groups[1][0])found=groups.flat();
    else if(found.length!==2||rule.diameter==null){
      requestChoice(part,found,ref,'模型未能唯一对应两处指定面');return null;
    }
  }
  if(rule.length){
    const length=r=>r.span?.length===2?Math.abs(r.span[1]-r.span[0]):NaN;
    const lengths=found.map(length);
    const limit=rule.length==='long'?Math.max(...lengths):Math.min(...lengths);
    const best=found.filter(r=>Math.abs(length(r)-limit)<.001);
    if(best.length!==1||found.length<2){
      requestChoice(part,found,ref,'无法用实测轴向长度唯一选段');
      return null;
    }
    found=best;
  }
  if(rule.count&&found.length!==rule.count||rule.local&&found.length!==1){
    part.block.push(labelOf(rule)+' 实测有 '+found.length+' 处，请按模型轴限定区段或在预检中逐面选择');
    return null;
  }
  if(rule.name&&found.length!==1||new Set(found.map(surface)).size>1){
    requestChoice(part,found,ref,'当前条件对应多个位置');
    return null;
  }
  return found;
}
function requestChoice(part,rows,id,why){
  const source=part.intent.rules[id-1]?.quote||'加工要求';
  if(!rows.length){
    part.block.push('未找到“'+source+'”对应的加工面，请核对模型与要求');return;
  }
  for(const row of rows)part.intent.pending[row.id]={id,why,quote:source};
}
function bindTurning(part,info,tempered){
  const {sources,excluded}=part.intent,priority={};
  for(const row of part.rows){
    const k=surface(row);
    const id=tempered&&info?.familySources?.tempered[k]||info?.familySources?.standard[k];
    if(id)sources[row.id]=id;
  }
  for(const rule of info?.overrides||[]){
    if(rule.tempered&&!tempered)continue;
    const {ref}=rule;
    const subset=select(part,rule,ref);
    if(!subset)continue;
    const omit=new Set();
    for(const ex of rule.except||[]){
      const where={...ex,kind:ex.kind||rule.kind};
      const rows=select(part,where,ref);
      // Uncertain exceptions affect only candidates for that exception.
      // A different diameter outside it still follows the affirmative set.
      for(const r of rows??candidates(part,where))if(subset.includes(r))omit.add(r);
    }
    if(rule.except&&!omit.size){
      requestChoice(part,subset,ref,'排除的对象不在指定范围内');continue;
    }
    for(const row of subset){
      if(omit.has(row)){
        (excluded[row.id]??=[]).push(ref);continue;
      }
      const rank=rule.except?3:4,previous=priority[row.id]||0;
      if(previous>rank)continue;
      if(previous===rank&&part.faceRules[row.id]!==rule.value){
        part.block.push(labelOf(rule)+' 的局部要求不一致');continue;
      }
      if(row.kind==='taper'&&rule.value==='exact')part.block.push('本序锥面须明确直柱余量');
      part.faceRules[row.id]=rule.value;
      sources[row.id]=ref;priority[row.id]=rank;
    }
  }
  for(const row of part.rows)if(excluded[row.id]&&!sources[row.id])
    requestChoice(part,[row],excluded[row.id][0],'此面被排除在新要求外，未给出原做法');
}
function conflictingHoles(part){
  const {rules,sources,excluded,pending}=part.intent;
  const directives=rules.filter(r=>r.target==='hole'&&['later','laser'].includes(r.value));
  const mandates=directives.filter(r=>r.diameter==null&&r.mandatory);
  for(const row of part.rows){
    if(row.kind!=='hole')continue;
    const matches=d=>d!=null&&Math.abs(d-row.diameter)<.001;
    const local=directives.filter(r=>matches(r.diameter));
    if(!local.length)continue;
    const general=mandates.filter(r=>!r.except?.some(x=>x.kind==='hole'&&matches(x.diameter)));
    const conflicts=new Set();
    for(const a of local){
      for(const b of local.concat(general)){
        if(a.value===b.value)continue;
        if(b.diameter==null&&a.exception)continue;
        conflicts.add(a.id);conflicts.add(b.id);
      }
    }
    if(!conflicts.size)continue;
    const refs=[...conflicts].sort((a,b)=>a-b);
    const quotes=[...new Set(refs.map(n=>rules[n-1].quote))];
    // This hole has no automatic answer. Do not expose a previously
    // selected diameter rule as evidence of a user-declared exception.
    delete part.faceRules[row.id];
    delete sources[row.id];delete excluded[row.id];
    pending[row.id]={id:refs[0],conflictingRules:refs,quotes,quote:quotes.join(' / '),
      why:'Φ'+row.diameter+' 通孔要求冲突，本序切割与留后序不能同时执行'};
  }
}
function bindPlate(part,info){
  const actualSize=(part.extent||[]).filter((_,i)=>'XYZ'[i]!==part.axis).sort((a,b)=>a-b);
  for(const size of info?.sizeChecks||[]){
    if(actualSize.length!==2||[...size].sort((a,b)=>a-b).some((v,i)=>Math.abs(v-actualSize[i])>.001))
      part.block.push('所填外形 '+size.join('×')+' 与模型 '+actualSize.join('×')+' mm 不符，请核对配套文件。下料暂不支持改变轮廓尺寸');
  }
  part.holes=info?.holes||'laser';
  part.plateRules=info?.plateRules||{diameters:{}};
  const {counts,diameters}=part.plateRules;
  for(const [d,n] of Object.entries(counts||{})){
    const actual=candidates(part,{kind:'hole',diameter:d==='all'?null:Number(d)}).length;
    if(n!==actual)part.block.push((d==='all'?'普通':'Φ'+d)+'通孔实测 '+actual+' 个，与指定的 '+n+' 个不同，请按孔径或逐面区分');
  }
  const {byKind={},byDiameter={}}=info?.plateSources||{};
  for(const row of part.rows)if(byKind[row.kind])part.intent.sources[row.id]=byKind[row.kind];
  for(const [d,mode] of Object.entries(diameters)){
    const matches=candidates(part,{kind:'hole',diameter:Number(d)});
    if(!matches.length)part.block.push('未找到指定的普通通孔 Φ'+d+'，请核对孔径或是否为螺纹孔');
    for(const row of matches){
      part.faceRules[row.id]=mode;
      part.intent.sources[row.id]=byDiameter[d];
      if(byKind.hole&&mode!==part.plateRules.hole)part.intent.excluded[row.id]=[byKind.hole];
    }
  }
}
export function bindProcessRules(part,info,tempered=false){
  const plate=part.spec.type==='plate';
  part.faceRules={};
  part.intent={rules:info?.rules||[],sources:{},excluded:{},pending:{}};
  if(plate)bindPlate(part,info);
  else bindTurning(part,info,tempered);
  for(const q of info?.questions||[]){
    const filter=q.selector;
    const rows=!plate&&(filter.name||filter.names||filter.length)?
      select(part,filter,q.id):candidates(part,filter);
    if(!rows)continue;
    requestChoice(part,rows,q.id,q.reason);
  }
  if(plate)conflictingHoles(part);
  if(info?.raBySurface)part.spec.raBySurface=info.raBySurface;
  if(info?.raLimits)part.spec.raLimits=info.raLimits;
  if(plate&&info?.raSpecified)part.spec.ra=info.ra;
  part.intentVersion=intentVersion;
  return part;
}
