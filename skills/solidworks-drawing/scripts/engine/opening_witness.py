"""Separate linear locators from sizes at a round hole or a straight round-ended slot.

Coordinates attach strokes only. The two directions are independent projected
axes in the opening plane. A projected radius is never a nominal dimension.
"""
from fractions import Fraction
from itertools import combinations

from dimension_coverage import _Basis, _add, _key, _boolean, _value, _need
from projection_intervals import number
from witness_dimensions import _ends, _point, _two, _unit

_NAMES=('along','across')
_LOW='rim_min'
_HIGH='rim_max'
_CENTRE='centre'
_HALF=Fraction(1,2)


def _gap(a,b):
    row=dict(b)
    _add(row,a,-1)
    return row


def _frame(item,eps):
    points=item['centres']
    _need(isinstance(points,list) and len(points) in (1,2),'圆孔给一个中心，长圆槽给两端圆心')
    c=list(map(_point,points))
    slot=len(c)==2
    if 'along' not in item and not slot:
        raise ValueError('圆孔须给一个中心定位方向')
    a=_unit(_point(item['along']) if 'along' in item else c[1]-c[0])
    b=_unit(_point(item['across'])) if 'across' in item else 1j*a
    sine=(a.conjugate()*b).imag
    _need(abs(sine)>=.1,'两投影方向过于接近，改取正视图')
    q=1 if sine>0 else -1
    vectors=(q*1j*b.conjugate(),-q*1j*a.conjugate())
    def coord(i,p):
        return ((p-c[0])*vectors[i]).real
    if slot:
        _need(coord(0,c[1])>2*eps and abs(coord(1,c[1]))<=eps,
              '沿槽长的方向须由首端指向次端，并与两端圆心对齐')
    rims=item.get('rims',{})
    extra=item.get('stations',{})
    for group in rims,extra:
        _need(isinstance(group,dict) and not set(group)-set(_NAMES),'须按槽长和槽宽两个方向分别提供实测站位')
    diameter='width' if slot else 'diameter'
    sizes={diameter:{diameter:1},'radius':{diameter:_HALF}}
    if slot:
        sizes.update(arc_pitch={'arc_pitch':1},overall={'arc_pitch':1,'width':1})
    frames=[]
    for i,axis in enumerate(_NAMES):
        along=slot and i==0
        length=coord(0,c[1]) if along else 0
        end={'arc_pitch':1} if along else {}
        center={'arc_pitch':_HALF} if along else {}
        at={_CENTRE:(length/2,center)}
        if along:at.update(first=(0,{}),last=(length,end))
        if axis in rims:
            lo,hi=sorted(coord(i,_point(p)) for p in _two(rims[axis]))
            _need(lo<-2*eps and hi>length+2*eps and abs(lo+hi-length)<=4*eps,
                  '两侧边界未与圆心或圆端对称，核实槽形、投影方向和读数误差')
            at[_LOW]=(lo,{diameter:-_HALF})
            at[_HIGH]=(hi,{diameter:_HALF,**end})
        st=extra.get(axis,{})
        _need(isinstance(st,dict),'端面站位应为名称与坐标')
        for k,p in st.items():
            _need(_key(k) not in at and k not in ('first','last',_LOW,_HIGH),'端面站位重名')
            at[k]=(coord(i,_point(p)),{axis+'.'+k:1})
        frames.append(at)
    return frames,sizes,coord


def _purpose(pair,formula,sizes):
    for name,f in sizes.items():
        if f==formula:return name
    if set(pair)&{'first','last',_CENTRE}:return 'centre_location'
    if set(pair)&{_LOW,_HIGH}:return 'edge_location'
    return 'external'


def _attach(link,frames,sizes,coord,eps):
    points=_ends(link['tips'])
    candidates=[]
    for i,at in enumerate(frames):
        direction=[coord(1-i,p) for p in points]
        if abs(direction[0]-direction[1])>2*eps:continue
        x,y=sorted(coord(i,p) for p in points)
        if y-x<=2*eps:continue
        options=[[k for k,(t,_) in at.items() if abs(t-v)<=eps] for v in (x,y)]
        candidates.append(dict(axis=_NAMES[i],matches=options))
    report=dict(candidates=candidates,tips=[[z.real,z.imag] for z in points])
    if len(candidates)!=1:return report,None,'ambiguous_axis' if candidates else 'off_axis_tips'
    matches=candidates[0]['matches']
    if not all(matches):return report,None,'unsupported_tip'
    if max(map(len,matches))>1:return report,None,'ambiguous_tip'
    a,b=(s[0] for s in matches)
    i=_NAMES.index(candidates[0]['axis'])
    at=frames[i]
    if at[b][0]-at[a][0]<=2*eps:return report,None,'indistinct_stations'
    formula=_gap(at[a][1],at[b][1])
    report.update(axis=_NAMES[i],stations=[a,b],purpose=_purpose((a,b),formula,sizes))
    return report,formula,None


def evaluate(item):
    _need(not set(item)-{'kind','id','centres','along','across','epsilon','rims','stations',
                         'links','need','compare'},'未知的孔口复算字段')
    eps=number(item['epsilon'])
    _need(eps>0,'须给题图的读数误差')
    frames,sizes,coord=_frame(item,eps)
    needs=item.get('need',['width','arc_pitch'] if 'width' in sizes else ['diameter'])
    compare=item.get('compare',{})
    _need(isinstance(needs,list) and needs and all(k in sizes for k in needs) and
          isinstance(compare,dict) and all(k in sizes and _value(v)>0 for k,v in compare.items()),
          '只核对本开口的尺寸')
    links=item.get('links',[])
    _need(isinstance(links,list),'原题线性尺寸应逐条给出')
    values={}
    basis=_Basis()
    issues=[]
    checks=[]
    out=dict(attachments={},issues=issues,units='mm',checks=checks)
    def solve(formula):
        why=basis.express(formula)
        if why is None:return None,None
        value=sum(values[k]*factor for (k,_),factor in why.items())
        return value,{k:float(f) for (k,_),f in sorted(why.items())}
    def control(link):
        _need(isinstance(link,dict) and not set(link)-{'key','value','tips','known','reference'}
              and ('tips' in link)!=('known' in link),'每段只给箭尖或独立确认的直径、半径')
        key=_key(link['key'])
        _need(key not in values,'尺寸代号重复')
        val=values[key]=_value(link['value'])
        _need(val>0,'注值须为正')
        if 'known' in link:
            what=link['known']
            _need(what in ('diameter','radius','width') and what in sizes,'只接受已分辨的真实直径、半径或宽度')
            fact=dict(known=what,purpose=what)
            formula=sizes[what]
        else:
            fact,formula,reason=_attach(link,frames,sizes,coord,eps)
            if reason:
                fact['issue']=reason
                issues.append(reason)
        out['attachments'][key]=fact
        if formula is None:return
        expected,paths=solve(formula)
        if expected is not None:
            status='consistent' if val==expected else 'source_conflict'
            checks.append(dict(key=key,status=status,expected=float(expected),via=paths))
            if status!='consistent':issues.append(status)
        elif _boolean(link,'reference'):
            checks.append(dict(key=key,status='uncontrolled_reference'))
        else:basis.push(formula,key)
    for record in links:
        _need(isinstance(record,dict),'每段须给尺寸编号和注值')
        _boolean(record,'reference')
    for record in sorted(links,key=lambda t:t.get('reference',False)):control(record)
    # Reject a contradictory order even when the algebra alone has a solution.
    for axis,st in zip(_NAMES,frames):
        for a,b in combinations(sorted(st,key=lambda k:st[k][0]),2):
            if st[b][0]-st[a][0]<=2*eps:continue
            value,path=solve(_gap(st[a][1],st[b][1]))
            if value is not None and value<=0:
                issues.append('contradictory_order')
                checks.append(dict(axis=axis,stations=[a,b],via=path,status='contradictory_order'))
    answers={}
    via={}
    for name,formula in sizes.items():
        value,path=solve(formula)
        if value is None:continue
        if value<=0:issues.append('invalid_opening')
        else:
            answers[name]=float(value)
            via[name]=path
            if name in compare and _value(compare[name])!=value:issues.append('reference_conflict')
    out.update(via=via,missing=list(dict.fromkeys(k for k in [*needs,*compare] if k not in answers)))
    if out['missing']:issues.append('missing_control')
    out['issues']=list(dict.fromkeys(issues))
    if compare:out['compare']=compare
    if answers:
        if set(issues)-{'missing_control','reference_conflict'}:out['tentative']=answers
        else:out['expected']=answers
    return out
