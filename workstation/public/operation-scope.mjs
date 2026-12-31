// A clause states an operation on a set of surfaces. Numeric values, stage
// and set membership are independent. An unknown predicate has no default.
export const normalizeText=t=>t.normalize('NFKC').replace(/[ \t\u3000]/g,'').replace(/毫米/g,'mm')
  .replace(/[Øøφ∅⌀]/g,'Φ').replace(/\r\n?/g,'\n');
export function startScope(info,text){
  const original=String(text),index=[];
  let normalized='';
  // Point back to original characters for evidence. Do not reconstruct the
  // user's words from a formatted number or a machine-facing action.
  for(const m of original.matchAll(/\r\n?|毫米|./gs)){
    const part=normalizeText(m[0]);
    normalized+=part;
    for(let i=0;i<part.length;i++)index.push([m.index,m.index+m[0].length]);
  }
  info.rules=[];
  info.questions=[];
  Object.defineProperty(info,'source',{value:fragment=>{
    const needle=normalizeText(fragment).replace(/\u0001/g,'');
    const i=normalized.indexOf(needle);
    if(!needle||i<0)return original.trim();
    return original.slice(index[i][0],index[i+needle.length-1][1]);
  }});
}
export function evidence(info,fragment,target,value,extra={}){
  const quote=info.source?.(fragment)??fragment;
  const id=info.rules.length+1;
  info.rules.push({id,quote,target,value,...extra});
  return id;
}
export function unclear(info,fragment,selector,reason){
  const id=evidence(info,fragment,selector.kind||'local','select',{reason});
  info.questions.push({selector,reason,id});
}

// Separate the stage that the words describe from the process selected in
// the form. A later finish is evidence, but cannot set this pass's grade.
const current=/本(?:次|序|道|工序|工步|步|批)|此(?:次|序|道|工序|工步)|当前|这(?:道|次)|粗车(?:后|时|完|面)?|粗加工(?:后|时)?/g;
const future=/后(?:一道|一|面|续|道|续工|续的|道工|工)?(?:工序|工步|工位|序)|后续|后道|下一?(?:道|步|序|工步|工序|工位)|下道工序|下步|下序|另(?:行|外)(?:再)?(?:加工|做|开|钻)|另工序|以后|随后|稍后|待[^,、。;]{0,15}?(?:后|完成|再)|装配(?:时|后)?|组装(?:时|后)?|组焊后|(?:精车|精磨|精加工|精铣|研磨|磨削|磨|抛光|热处理|调质)(?:完成|完)?(?:后|时)|最终|成品(?:面|要求)?(?!图|尺寸|厚|留量)/g;
export function stepContext(s){
  const marks=[...s.matchAll(current)].map(m=>({at:m.index,stage:'current'}));
  for(const m of s.matchAll(future))marks.push({at:m.index,stage:'later'});
  return marks.sort((a,b)=>b.at-a.at)[0]?.stage;
}
export const otherPass=s=>stepContext(s)==='later';
const machine=/钻床|钻削|配钻|合钻|配铰|配镗|配攻|钳工|加工中心|机加工|机加(?:工)?(?:处理|做|开|钻|再)|镗床|铣床|线切割|另钻|后钻|待(?:钻|镗|铣|攻|铰)|钻孔|打孔|钻出|车床/;
const postpone=/留实|不(?:要|做|予|用|需|必|再)?(?:在|随|作|做|进行|参与|由|用|打|出|含|制|冲|锯|开|钻|割|切|加工|下料|做|动|激光)|本(?:次|序|工步)不|暂缓|缓切|取消|暂留|留待|留给|留作|留到|留至|后(?:做|开|加工|钻|切割|面再)|待后|推迟|留后/;
const laser=/激光|切(?:至|出|到位|割|透|成|好|完|掉|除)?|割(?:出|好|成|透|掉)?|一次(?:成形|成型)|按(?:成品)?图(?:样)?|照图|到位|随外(?:形|轮廓)|一并下料|同时下料|一起下料|本(?:序|次|工步)(?:加工|完成|做|开)/;
export function plateAction(s){
  const later=otherPass(s),byOther=machine.test(s);
  const negative=postpone.test(s);
  const now=laser.test(s);
  if(/看情况|决定|视现场|届时|视需要|有条件|按需|不一定|另议|待选|若|如果/.test(s))return 'unknown';
  if(/不(?:用|必|需要)?(?:再)?留(?:到|至|给)?后|不(?:是|用|要)?不(?:切|割|加工)/.test(s))return 'unknown';
  // A subsequent specialist operation on its own is not a request to
  // laser-cut a finished hole. Two actual operations need separate scopes.
  if((later||byOther)&&/本(?:序|次|工步)(?:先)?(?:激光)?(?:切|割|开)/.test(s)&&!negative)return 'unknown';
  if(/第[一二三四五六七八九十\d]+(?:道|序|工步)|(?:工序|工位|工步)[A-Z\d]|(?:部分|个别|选择性|酌情)/.test(s))return 'unknown';
  if(negative||later||byOther||/暂不(?:处理|考虑|实施|安排)|非激光|除外/.test(s))return 'later';
  return now||/随(?:板|料)(?:下料|割|切)|不留(?:加工)?余量|按(?:附|付)图/.test(s)?'laser':null;
}

// Exclusions bind more tightly than punctuation. An exception is only a
// selector. It can never be used as the positive subject by accident.
export function joinExceptions(s){
  return s.replace(/((?:除(?:了|去)?)[^。;]{1,60}?(?:以外|之外|外(?!圆|径|圈|园)))[,、](?=其[他它余]|剩余|均|都|所有|全部|外圆|内孔|端面|普通|通孔|一律)/g,'$1');
}
export function scopeParts(fragment){
  const match=/(?:除(?:了|去)?)(.{1,64}?)(?:以外|之外|外(?!圆|径|圈|园))/.exec(fragment);
  if(match)return {subject:fragment.replace(match[0],''),except:match[1]};
  const omit=fragment.match(/(?:但)?(?:不含|不包括|排除)(.+)$/);
  if(omit)return {subject:fragment.slice(0,omit.index),except:omit[1]};
  return {subject:fragment};
}

const coverageWords=/单边|每边|单面|径向|轴向|各自|分别|依次|对应|正常|通常|一般|常规|默认|所有|一律|统一|全部|全件|加工面|表面|各面|整体|均|各|都|每|留足|留有|保留|预留|留出|不留|留|做|车削|车|加工|余量|量|不需|保持|原始|原有|毛坯|来料|到位|按成品尺寸|粗糙度|其余|其他|其它|剩余|以外|还有|[一两二三四五六七八九十](?:处|段)|其中|仅仅|只需|仅|只|特指|指定|例外|局部|本件|此件|要求|本|此|该|所有|这|的|加|为|是|按|和|与|及|并且|并|或|取|值|约|要|需|个|每|面|段|处|圈|高|长|上|至|到|[，,、:=~()。+\-\d.]|mm/gi;
// Require a complete interpretation of the position and predicate. If we
// cannot account for a qualifier, ask about just the affected face set.
export function unusedTurnWords(sentence){
  return sentence.replace(current,'').replace(future,'')
    .replace(/(?:前后|左右|上下)(?:两[处个段]?)?(?:凸台|轴颈|止口|端面|台阶|轴段)|(?:仅|只)?(?:将|给)|改成|改为|较(?=[长短])|(?:最|较)?[长短](?:的)?(?:那)?一?段/g,'')
    .replace(/(?:有调质要求|调质(?:件|时|的零件)?|若调质|如需调质|如调质|需调质的|正常件|普通件|(?:非|无|不)调质|T\d{3})/gi,'')
    .replace(/内外[圆径]|外[圆径园圈]|内[孔径圆园]|两?端面|端头|两端|总厚度方向|回转面|直径|Φ|[XYZ]轴?/gi,'')
    .replace(/(?:前|后|左|右|上|下|中间|首|末)(?:侧|面|端)?(?:凸台|轴颈|止口|法兰|轴段|台肩|台阶|段)|(?:前|后|左|右|上|下)端|法兰|中心孔|孔口台阶|孔肩|(?:最)?[长短](?:的)?段|(?:最)?[长短]的|这段|前|后|左|右/g,'')
    .replace(/(?:深)?(?:台阶)?(?:根部)?(?:[RC]\d+(?:\.\d+)?)|不加工|不粗车|留实|不车|不做|后序/gi,'')
    .replace(coverageWords,'').trim();
}
export function plateAllowance(text){
  // The cutter handles stock thickness and feature omission. It cannot
  // manufacture an offset profile or undersize pilot from a finished edge.
  const t=normalizeText(text).replace(/(?:不留|无)(?:加工)?余量|(?:加工)?余量(?:取|为|[:=])?0(?:\.0+)?(?:mm)?(?=$|[,、。;\n])/g,'');
  const request=/(?:单边|各边|每边|每端|两侧|两边|加大|放大|放量|放余|余量|留量|磨量|毛边|偏置|外扩|扩边|缩小|加宽|加长|增大|增加|减小|预孔|先开|预切|留小|割小|放宽|放长|多留|留|预留|加(?!工)|减)[^,。;、\n]{0,10}?[\d.]+/;
  const textOnly=/(?:预留|留有|留出|有|加|放|带|留)(?:加工|精加工|切削|铣削|磨削|磨|铣|车)?(?:余量|加工量)|留磨量|偏置|外扩|加大|放量|[0-9.]mm(?:的)?(?:加工)?余量/;
  for(const term of t.split(/[,。;、\n]/)){
    const s=term.replace(/(?:板厚|厚度|调整量)(?:为|取|选用|采用|选|按|:|=)*\d+(?:\.\d+)?(?:mm)?/g,'')
      .replace(/(?:Ra|R|Φ|M|C)\d+(?:\.\d+)?(?:mm)?/gi,'');
    if(!s||/不留(?:加工)?余量|(?:单边|双边|每边)留0(?:\.0+)?(?:mm)?$/.test(s))continue;
    const edge=/(?:轮廓|外形|外廓|四周|周边|四边|四面|边界|外沿|宽度|长度|长宽|周围|两端)/.test(s);
    // Remaining lengths tied to an edge cannot be a stock thickness,
    // a hole diameter or a quantity. This worker has no offset operation.
    const measured=/\d+(?:\.\d+)?mm/i.test(s)||/(?:放|让|扩|预|退|增|大|减|正|负|[+±-])(?:出|开|宽|厚|长|高|大|小|留)?\d/.test(s);
    const intermediate=/预孔|预钻|导向孔|先导孔|底孔|毛孔|小孔后|粗孔|预割|预开|预制孔|割小|扩孔余量/.test(s)||
      /孔/.test(s)&&/(?:先|预)(?:切|割|开|打|钻|激光)/.test(s)&&[...term.matchAll(/Φ\d+(?:\.\d+)?/g)].length>1;
    if(request.test(s)||textOnly.test(s)||edge&&measured||
        intermediate&&!postpone.test(s)&&!otherPass(s))return '板材下料仅支持按成品轮廓切割或留到后序，暂不支持轮廓放量、缩孔或预孔。请用已放量的配套模型和工程图，或核实后改为按图切割';
  }
  return '';
}
