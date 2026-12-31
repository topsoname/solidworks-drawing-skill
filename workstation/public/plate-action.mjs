// A cutting instruction is resolved only when its entire operative clause
// is understood. A positive word inside a prohibition is not a second verb.
// Unrecognised conditions are returned to the existing per-face selector.
const tokenRules=[
  ['stock',/(?:下料)?板厚(?:为|取|按|用|选|:|=)*\d+(?:\.\d+)?(?:mm)?/i],
  ['target',/(?:图中|图上|图示|图纸上)(?:的)?|(?:这|该|全部|所有|图中)?(?:[一两二三四五六七八九十]|\d+)(?:个|处|只|[-×x](?=Φ)|(?=(?:圆|通)?孔))|Φ\d+(?:\.\d+)?(?:mm)?/i],
  ['target',/螺纹通孔|螺纹孔|侧向孔|侧孔|贯穿孔|贯通孔|普通孔|通孔|圆孔|光孔|孔系|孔|开口槽?|开槽|切口|缺口|通槽|U[型形]槽|倒角|倒边|外轮廓|外形|外廓|轮廓|外边|四周|周边|四边|外沿|板材|钢板|板料|板|料/i],
  ['nominal',/不留(?:加工)?余量|无(?:加工)?余量|按(?:照)?(?:成品|所附|附|付|原)?图(?:样|纸)?|照图|随图|按(?:成品|图示)尺寸|成品尺寸|切?到位|不放量|一次成[型形]/],
  ['negative',/不(?:允许|应该|需要|可以|得|许|准|可|能|要|用|予|需|必|应|宜|作)?|严禁|禁止|切勿|勿|请勿|免(?:于|予)?|无需|无须|毋须|毋需|别|避免|取消|暂缓|非(?=激光)/],
  ['this',/本(?:工序|工步|次|道|序|步|件)|当前|这(?:次|道)|此(?:次|序|工序|工步)|现在/],
  ['future',/后(?:一道|一|面|续的?|道|续工|道工|工)?(?:工序|工步|工位|序)|后续|后道|下一?(?:道工序|道工步|道工位|工步|工序|工位|道|步|序)|下步|下序|另行|另外|以后|随后|稍后|总装(?:时|后)?|装配(?:时|后)?|组装(?:时|后)?|(?:组焊|焊接|调质|热处理)(?:完成|完)?(?:后|时)?|后(?=做|开|加工|钻|切割|面再)|后面再/],
  ['later',/保留实料|暂?留实(?:料)?|缓切|暂留|留待|留给|留作|留到|留至|留(?=后)|推迟|待后|转交|移至|转到|移交|待(?=钻|镗|铣|攻|铰|组焊|装配|焊接)/],
  ['other',/钻床|钻削|配钻|合钻|配铰|配镗|配攻|配作|钳工|加工中心|机械加工|机加工|机加|镗床|铣床|线切割|钻孔|打孔|钻出|车床|镗孔|铣孔|钻|铣|镗|铰/],
  ['laser',/激光(?:下料|加工|切割)?|下(?=外形|轮廓|外轮廓|外廓)|切(?:至|出|到位|割|透|成|好|完|掉|除)?|割(?:出|好|到位|成|透|掉)?|下料/],
  ['form',/完成|打穿|开孔|开出|制孔|加工|做|打|开|动|处理|实施|安排|考虑|出/],
  ['with',/随同|随|一起|一同|一并|同时/],
  ['plain',/但(?:是)?|全件|整件|即可|就行|一般|其余|其他|其它|剩余|全部|所有|普通|一律|这些|各自|全都|均|各|每|都|全|统一|以及|和|与|及|并|只需|只要|仅需|只|仅|一起|须|需|必须|务必|要|应当|应|照常|请|暂时|暂|先|再|这|该|的|使用|采用|用|由|交给|交|转|让|给|在|进行|参加|参与|范围|列入|纳入|根据实物|完成|一次|直接|至|好|完|出|共计|共|个|[()、:]/]
].map(([type,r])=>[type,new RegExp(r.source,r.flags+'y')]);

function tokens(s){
  const result=[];
  for(let i=0;i<s.length;){
    let best;
    for(const [type,re] of tokenRules){
      re.lastIndex=i;
      const m=re.exec(s);
      if(m&&(!best||m[0].length>best.word.length))best={type,word:m[0]};
    }
    if(!best)return {rest:s.slice(i)};
    result.push(best);i+=best.word.length;
  }
  return {result};
}

// These follow-up actions do not make, size or remove a hole. Keep them in
// the original quote, outside the operation that decides the cutting model.
// A second material-removal verb is deliberately NOT stripped here.
const purpose=/(?:以免|以防|避免|防止|以避免)(?:引起|产生|造成)?(?:热影响|热变形|变形|烧伤|烧损|受热|过热|应力)(?:区)?$/;
const care=/(?:再|完|完成)?(?:后|以后|随后|然后|并|再|同时|留给|交给|交|转)?(?:本序|后序|下道(?:工序)?|后续)?(?:由|给|交给|交|安排)?(?:钳工|人工|手工|检验员|质检员|质检|下工序|装配工)?(?:再|负责|进行|做|手工|统一|负责进行)?(?:去(?:除)?毛刺|清理毛刺|清毛刺|打毛刺|修毛刺|打磨毛刺|去锐边|锐边倒钝|检验|复检|检查|检测|验收|测量|复测|清洗|清理|防锈|喷漆)(?:孔径|尺寸|孔位|外观|大小|毛刺)?(?:(?:和|及|并|再|后)(?:清洗|检查|检验|清理|测量|防锈|去毛刺)(?:孔径|尺寸|孔位|外观)?)*$/;
export function splitCare(s){
  const m=care.exec(s)||purpose.exec(s);
  if(!m)return {main:s};
  const main=s.slice(0,m.index);
  return {main,after:m[0]};
}

const undecided=why=>({mode:'unknown',why});
export function plateOperation(fragment){
  const {main,after}=splitCare(fragment);
  if(!main&&after)return {mode:null,after};
  const {result,rest}=tokens(main);
  if(rest)return undecided('未确定“'+rest.slice(0,18)+'”对本序切割的限制');
  const of=type=>result.filter(v=>v.type===type);
  const has=type=>result.some(v=>v.type===type);
  const negatives=of('negative');
  const verb=has('other')||has('laser')||has('form')||has('nominal')||has('with');
  const deny=negatives.length>0;
  if(negatives.length>1)return undecided('存在多处否定，请确定本序动作');
  let deferred=has('later')||has('future')||has('other');
  if(!verb&&!deferred)return {mode:null,after};
  if(deny){
    // Bind a prohibition to its own predicate. A later instruction that
    // agrees with that prohibition cannot invert it ("不割留实").
    const n=result.indexOf(negatives[0]);
    const prior=result.slice(0,n),next=result.slice(n+1).find(t=>['laser','form','with','later','future','nominal','other'].includes(t.type));
    if(!next||next.type==='future'||next.type==='nominal'||
       next.type==='other'&&!/^(?:打孔|钻孔|铣孔|镗孔|钻|镗|铣|铰)$/.test(next.word))
      return undecided('否定对象不明确');
    if(prior.some(t=>t.type==='laser'&&!['激光','下料','激光下料'].includes(t.word)||t.type==='future')||
       next.word.endsWith('到位')&&!/激光切割/.test(main))
      return undecided('请确定本次是否完全切透并切到图示尺寸');
    deferred=next.type==='later';
  }else if(has('other')&&has('laser')||has('this')&&has('future')&&!has('later')||
           has('later')&&has('laser')&&!has('future'))
    return undecided('同处包含不同工序的加工动作');
  // Resolve the action, its polarity and its stage independently. Reject
  // unknown goals upstream. Only a full edge or a solid blank is supported.
  const mode=deferred!==deny?'later':'laser';
  const operation={stage:'current',action:deferred?'defer':'cut',negated:deny,
    goal:mode==='laser'?'finished-profile':'solid'};
  if(after)operation.after=after;
  return {mode,operation,nominalOnly:has('nominal')&&!has('laser')&&!has('form')&&!deferred&&!deny};
}
