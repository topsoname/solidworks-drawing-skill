// Incoming stock is separate from what to cut. All results are in mm. Only
// a definite, single incoming envelope can rule out a proposed cut.
const clean=t=>String(t??'').normalize('NFKC').replace(/\s+/g,'').replace(/毫米/gu,'mm')
  .replace(/[∅Øøφ⌀]/gu,'Φ').replace(/([Dd])(?=\d)/gu,'Φ').replace(/[xX*]/gu,'×');
const amount='(\\d{1,5}(?:\\.\\d{1,4})?)';
const prefix='(?:(?:毛坯|来料|原料|下料|规格|尺寸)[:为]?)*(?:(?:连铸料|连铸棒|铸件|锻件|锻料|毛坯|钢管|管料|管坯|无缝钢管|实心圆料|实心棒料|实心圆钢|实心|圆料|棒料|圆钢|圆棒|圆坯|圆柱料|圆饼|钢棒|圆管|环料|环坯)[:为]?)?(?:规格|尺寸)?[:为]?';
const solidSize=new RegExp('^'+prefix+'Φ'+amount+'(?:mm)?×(?:L|长|厚)?'+amount+'(?:mm)?$','i');
const openSize=new RegExp('^'+prefix+'Φ'+amount+'(?:mm)?×Φ'+amount+'(?:mm)?×(?:L|长|厚)?'+amount+'(?:mm)?$','i');
const diameterOnly=new RegExp('^'+prefix+'Φ'+amount+'(?:mm)?$','i');
const explicitOD=new RegExp('^(?:来料|毛坯)?(?:外径|外圆直径)[:为]?Φ?'+amount+'(?:mm)?$','i');
const explicitID=new RegExp('^(?:来料|毛坯)?(?:内径|(?:中心|同轴)?通孔(?:直径)?|中心孔径)[:为]?Φ?'+amount+'(?:mm)?$','i');
const explicitLength=new RegExp('^(?:来料|毛坯)?(?:总长|总厚|厚度|长|长度)[:为]?'+amount+'(?:mm)?$','i');
const retained=new RegExp('^(?:来料|毛坯)?(?:Φ'+amount+')?(外圆|内孔)(?:Φ'+amount+')?(?:已(?:经)?(?:加工|车|磨|精车|精磨|精加工)?到位|已按成品加工|已达成品尺寸)(?:不再加工)?$');
const stockName=t=>/连铸料|连铸棒/.test(t)?'continuous':/钢管|管料|管坯|圆管/.test(t)?'tube':
  /环料|环坯/.test(t)?'ring':/锻件|锻坯|锻料/.test(t)?'forging':/铸件|铸坯|铸孔/.test(t)?'casting':
  /圆钢|钢棒/.test(t)?'bar':/棒料|圆料|圆棒|圆坯|圆柱料|圆饼/.test(t)?'round':'';
const distinct=a=>[...new Set(a)];
export function blankFacts(info,rows=[]){
  const t=clean(info);
  if(!t)return {};
  const groups=t.split(/[。,;、]/u).filter(Boolean);
  const kinds=distinct(groups.filter(s=>!/(?:非|不是|不用|改为|或)/.test(s)).map(stockName).filter(Boolean));
  const result=kinds.length===1?{kind:kinds[0]}:{};
  // Uncertain units, alternatives, offset or profiled stock require a local
  // geometric reading. Preserve the note, without guessing a cylinder.
  if(/英寸|公分|分米|cm|inch|[″"±~→]|改用|或者|或|偏心|偏置|异形|多段|阶梯|约|大概|成品图号/i.test(t)||kinds.length>1)return {};
  const values={outerMm:[],throughMm:[],lengthMm:[]},done=new Set();
  const add=(k,x)=>{if(+x>0)values[k].push(+x);};
  const solid=/实心|无孔|无预孔|无底孔/.test(t);
  for(const s of groups){
    let m;
    if(m=s.match(openSize)){
      add('outerMm',m[1]);add('throughMm',m[2]);add('lengthMm',m[3]);
    }else if(m=s.match(solidSize)){
      // A two-number tube can mean diameter × wall thickness. No speculation.
      if(result.kind!=='tube'&&result.kind!=='ring'){
        add('outerMm',m[1]);add('lengthMm',m[2]);
      }
    }else if((m=s.match(diameterOnly))||(m=s.match(explicitOD)))add('outerMm',m[1]);
    else if((m=s.match(explicitID))&&(/(?:中心|同轴)通孔/.test(s)||['tube','ring'].includes(result.kind)))add('throughMm',m[1]);
    else if(m=s.match(explicitLength))add('lengthMm',m[1]);
    else if(m=s.match(retained)){
      const dia=m[1]||m[3],kind=m[2]==='内孔'?'inner':'outer';
      const matches=rows.filter(r=>r.kind===kind&&!r.partial&&(!dia||Math.abs(r.diameter-Number(dia))<.0001));
      if(matches.length===1&&(!m[1]||!m[3]))done.add(matches[0].id);
    }
  }
  for(const [key,list] of Object.entries(values))if(distinct(list).length===1)result[key]=list[0];
  if(result.throughMm&&solid)result.conflict='毛坯同时写有实心和贯穿内孔，请核对来料。';
  if(result.throughMm&&result.outerMm&&result.throughMm>=result.outerMm)
    result.conflict='来料内径须小于外径，请核对毛坯规格。';
  if(done.size)result.finishedIds=[...done];
  return result;
}
// The default round bar has no preformed bore or shoulder. A real preturned
// blank can be described separately. Never silently change a saved face choice.
export function unsupportedRetainedFace(part,plan){
  const f=part.blankFacts;
  if(part.request?.blankMode!=='default'||f?.kind!=='bar'||f.throughMm)return;
  return part.rows.find(r=>plan.picks?.[r.id]?.mode==='cast'&&
    (r.kind==='inner'||r.kind==='end'&&r.boundary===false)&&
    !f.finishedIds?.includes(r.id)&&part.request.surfaces?.includes(r.kind)&&
    part.faceRules?.[r.id]!=='skip');
}
export function stockIssue(part,plan,target){
  const f=part.blankFacts;
  if(!f)return '';
  if(f.conflict)return f.conflict;
  const retained=unsupportedRetainedFace(part,plan);
  if(retained)return '面 '+(retained.id+1)+'（'+retained.title+'）选了保留毛坯，默认圆钢未指定已有该面。请核对加工方式，或自填预加工来料尺寸。';
  const outside=[],inside=[],left=[],right=[];
  for(const row of part.rows){
    const pick=plan.picks[row.id];
    if(!pick||!pick.mode)continue;
    const v=target(row,pick);
    if(!Number.isFinite(v))continue;
    if(f.finishedIds?.includes(row.id)&&['rough','straight'].includes(pick.mode))
      return row.title+' 已注明来料到位，无法再增加余量。请核对毛坯或本序加工面。';
    if(row.kind==='end'&&row.boundary)(row.sign>0?right:left).push(v);
    if(row.kind==='outer'&&(!row.partial||plan.outline==='round')||row.kind==='taper'&&!row.inside)outside.push(v);
    if(row.kind==='inner'&&!row.partial||row.kind==='taper'&&row.inside)inside.push(v);
  }
  const need=Math.max(...outside),bore=Math.min(...inside);
  const length=left.length&&right.length?Math.round((Math.max(...right)-Math.min(...left))*10000)/10000:0;
  if(f.outerMm&&need>f.outerMm+.0001)return '来料外径 Φ'+f.outerMm+' 小于本序所需 Φ'+need+'，请核对毛坯或外圆留量。';
  if(f.lengthMm&&length>f.lengthMm+.0001)return '来料长度 '+f.lengthMm+' mm 小于本序所需 '+length+' mm，请核对毛坯或端面留量。';
  if(f.throughMm&&bore<f.throughMm-.0001)return '来料通孔 Φ'+f.throughMm+' 已大于本序内孔 Φ'+bore+'，请核对毛坯或内孔留量。';
  return '';
}
