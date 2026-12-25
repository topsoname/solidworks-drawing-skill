"""Screen ordinary metric threads without choosing a fit or rewriting a size.

The local subset is a positive list. An unlisted fine pitch needs evidence,
not a guessed replacement. Compare only mating members supplied as a pair.
"""
from fractions import Fraction
import re

SERIES='GB/T 193-2003'
MARKING='GB/T 197-2018'
# GB/T 193-2003, table 1, selected workshop sizes (mm). None = no coarse pitch.
_COARSE={3:.5,3.5:.6,4:.7,4.5:.75,5:.8,5.5:None,6:1,7:1,8:1.25,9:1.25,10:1.5,
         11:1.5,12:1.75,14:2,15:None,16:2,17:None,18:2.5,20:2.5,22:2.5,24:3,
         25:None,26:None,27:3,28:None,30:3.5,32:None,33:3.5,35:None,36:4,
         38:None,39:4,40:None,42:4.5}
_FINE={3:(.35,),3.5:(.35,),4:(.5,),4.5:(.5,),5:(.5,),5.5:(.5,),6:(.75,),7:(.75,),
       8:(1,.75),9:(1,.75),10:(1.25,1,.75),11:(1,.75),12:(1.5,1.25,1),
       14:(1.5,1.25,1),15:(1.5,1),16:(1.5,1),17:(1.5,1),
       **{d:(2,1.5,1) for d in (18,20,22,24,25,27,28)},
       26:(1.5,),30:(3,2,1.5,1),32:(2,1.5),33:(3,2,1.5),35:(1.5,),
       36:(3,2,1.5),38:(1.5,),39:(3,2,1.5),40:(3,2,1.5),42:(4,3,2,1.5)}
_NUM=r'[0-9]{1,5}(?:\.[0-9]{1,9})?'
_GRADE=r'(?:[1-9]\d?[A-Za-z]){1,2}'
_MARK=re.compile(rf'M(?P<d>{_NUM})(?:[xX×](?:Ph(?P<lead>{_NUM})P)?(?P<p>{_NUM}))?'
                 rf'(?:-(?P<grade>{_GRADE}(?:/{_GRADE})?))?(?:-(?P<group>[SL]))?(?:-(?P<hand>LH))?')
_DASHES=str.maketrans('—－–','---')


def _compact(s):
    return re.sub(r'\s+','',str(s)).translate(_DASHES)


def _series(ref):
    return _compact(ref) in (_compact(SERIES),'GBT193-2003')


def _pitch(d,p):
    """Return status, effective pitch and any action needed for this series."""
    if d not in _COARSE:
        return 'unverified',p,'公称直径在已核表范围外，请查适用系列'
    c=_COARSE[d]
    coarse=Fraction(str(c)) if c else None
    if p is None:
        if coarse is None:return 'missing',None,'此公称直径无粗牙项，需核实螺距'
        return 'implicit_coarse',coarse,None
    if p==coarse:return 'explicit_coarse',p,None
    if p in (Fraction(str(x)) for x in _FINE[d]):
        if (d,p) in ((14,1.25),(35,1.5)):
            return 'specific_use',p,'特定用途螺距，核实用途及产品标准'
        return 'listed_fine',p,None
    if coarse and p>coarse:
        return 'above_coarse',p,'螺距大于该直径的粗牙螺距，核实制式、导程或专用要求'
    return 'unverified',p,'未在已核组合中找到螺距，请查完整系列或专用要求'


def wizard_issue(diameter,pitch):
    """Escalate an impossible coarse default or oversize pitch in a GB wizard.

    An abridged fine table must never invalidate a wizard configuration.
    """
    d=Fraction(diameter)
    p=Fraction(pitch) if pitch else None
    status,_,issue=_pitch(d,p)
    if status in ('above_coarse','missing'):return SERIES+' 初筛，'+issue


_SERIES_UNSET='适用的直径与螺距系列未确认，保留原标记'


def screen(mark,member=None,standard=None):
    result=dict(source=mark,member=member,standard=standard,issues=[])
    issues=result['issues']
    if member not in (None,'hole','shaft','pair'):
        raise ValueError('普通螺纹须注明内螺纹、外螺纹或螺纹副')
    m=_MARK.fullmatch(_compact(mark))
    if not m:
        issues.append('未完整识别普通螺纹，核实制式、尺寸、导程、公差带、旋合长度组及旋向')
        return result
    d=Fraction(m['d'])
    p=Fraction(m['p']) if m['p'] else None
    lead=Fraction(m['lead']) if m['lead'] else None
    result.update(diameter=float(d),hand=m['hand'] or 'RH',engagement=m['group'],
                  explicit_pitch=p is not None)
    if d<=0 or p is not None and not 0<p<d:
        issues.append('核实公称直径与实际螺距，勿将紧固件长度当成螺距')
        return result
    if _series(standard):
        status,p,msg=_pitch(d,p)
        result.update(status=status,coarse=_COARSE.get(d))
        if msg:issues.append(msg)
    else:
        issues.append(_SERIES_UNSET)
    if p:result.update(pitch=float(p))
    if lead is not None:
        result.update(lead=float(lead))
        if lead<=p or (lead/p).denominator!=1:
            issues.append('多线螺纹的导程须为螺距的整数倍，线数应大于一')
        else:result.update(starts=int(lead/p))
    else:result.update(starts=1,lead=float(p) if p else None)
    classes=(m['grade'] or '').split('/') if m['grade'] else []
    if classes:
        result['classes']=classes
        if len(classes)==2 and member in ('shaft','hole'):
            issues.append('单件不应套用整副公差带')
        for i,grade in enumerate(classes):
            who=('hole','shaft')[i] if len(classes)==2 else member
            if who=='hole' and not grade.isupper() or who=='shaft' and not grade.islower():
                issues.append('核实内外螺纹公差带的大小写及先后顺序')
            elif not (grade.islower() or grade.isupper()):
                issues.append('单件公差带混用大小写')
    return result


def compare(hole,shaft,standard=None):
    """A body with opposite-hand ends needs two separate comparisons."""
    a,b=screen(hole,'hole',standard),screen(shaft,'shaft',standard)
    issues=[label+msg for label,t in (('内螺纹 ',a),('外螺纹 ',b)) for msg in t['issues']]
    for key,label in (('diameter','公称直径'),('pitch','螺距'),('hand','旋向'),('starts','线数')):
        if a.get(key)!=b.get(key) and None not in (a.get(key),b.get(key)):
            issues.append('配对件'+label+'不一致')
    if a.get('engagement') and b.get('engagement') and a['engagement']!=b['engagement']:
        issues.append('两件旋合长度组不同，核实共同旋合区间及公差选择')
    return dict(hole=a,shaft=b,issues=issues)


def match_sources(pair):
    """Compare nominal thread identities, independently of series validation.

    A specification in a parts table must be a *thread*, never a bolt
    diameter-by-length field. Only the actual two members establish the
    target. A published solution cannot override either member.
    """
    if set(pair)-{'id','kind','hole','shaft','sources','standard'} or not {'hole','shaft'}<=set(pair):
        raise ValueError('先按位置确定同一螺纹副的实际内外螺纹')
    extra=pair.get('sources')
    if not isinstance(extra,dict) or not extra or set(extra)-{'parts_list','draft','reference'}:
        raise ValueError('分别指明原明细、练习稿和参考解中的螺纹标记')
    if any(not isinstance(s,str) or not s.strip() for s in extra.values()):
        raise ValueError('明细只取螺纹标记，不含紧固件长度')
    standard=pair.get('standard')
    out=compare(pair['hole'],pair['shaft'],standard)
    keys=('diameter','pitch','hand','starts')
    def identity(data):
        if (None in (data.get(k) for k in keys)
                or not _series(standard) and not data.get('explicit_pitch')
                or any(m!=_SERIES_UNSET for m in data['issues'])):
            return
        return tuple(data[k] for k in keys)
    ref=identity(out['hole'])
    out.update(sources={},nominal_pair_agrees=False,series_checked=_series(standard))
    if ref is None or ref!=identity(out['shaft']):
        out['issues'].append('先解决两配对件的实际标记，明细或答案不能替代缺失依据')
        return out
    out['nominal_pair_agrees']=True
    out['nominal']=dict(zip(keys,ref))
    for field,mark in extra.items():
        data=screen(mark,standard=standard)
        actual=identity(data)
        if actual is None:
            out['sources'][field]=dict(mark=mark,status='unresolved',issues=data['issues'])
            out['issues'].append(field+':thread_identity_open')
        elif actual!=ref:
            diff=[k for k,x,y in zip(keys,ref,actual) if x!=y]
            out['sources'][field]=dict(mark=mark,status='conflict',different=diff)
            out['issues'].append(field+':thread_identity_conflict')
        else:
            out['sources'][field]=dict(mark=mark,status='agrees')
    rows=out['sources']
    if (rows.get('draft',{}).get('status')=='conflict'
            and rows.get('parts_list',{}).get('status')=='agrees'
            and not any(k in out[who] and out[who][k] for who in ('hole','shaft') for k in ('engagement','classes'))
            and not any(_MARK.fullmatch(_compact(extra[src]))[k] for src in ('parts_list','draft') for k in ('grade','group'))):
        out['proposal']=dict(field='draft',thread=extra['parts_list'],scope='nominal_only')
    return out


def review(data):
    seen=set()
    for field,member in (('holes','hole'),('callouts','hole'),('thread_checks',None)):
        for i,row in enumerate(data.get(field,()),1):
            item=row if field=='thread_checks' else row.get('thread') or {}
            size=item.get('size')
            if not str(size).strip().upper().startswith('M'):continue
            ref=item.get('standard',data.get('thread_standard'))
            if field!='thread_checks' and ref is None:continue
            who=member or item.get('member')
            key=(size,who,ref)
            if key in seen:continue
            seen.add(key)
            result=screen(size,who,ref)
            if result['issues']:yield ['metric_thread',field,row.get('id',i),result]
    for i,pair in enumerate(data.get('thread_pairs',()),1):
        result=compare(pair['hole'],pair['shaft'],pair.get('standard',data.get('thread_standard')))
        if result['issues']:yield ['metric_pair','thread_pairs',pair.get('id',i),result]
