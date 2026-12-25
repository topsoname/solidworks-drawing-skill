"""Opt-in calculation of common linear limits per GB/T 1800.2-2020.

Coordinates and nominal values are millimetres. The small coefficient series
below use micrometres. No tolerance *selection* is inferred from a diameter.
"""
from bisect import bisect_left
from decimal import Decimal
from math import isfinite
import re

STANDARD='GB/T 1800.2-2020'
# Upper boundary is inclusive. These are ranges, never nearest sample sizes.
_STOP=(3,6,10,18,30,50,80,120,180,250,315,400,500)
_IT={
    4:(3,4,4,5,6,7,8,10,12,14,16,18,20),
    5:(4,5,6,8,9,11,13,15,18,20,23,25,27),
    6:(6,8,9,11,13,16,19,22,25,29,32,36,40),
    7:(10,12,15,18,21,25,30,35,40,46,52,57,63),
    8:(14,18,22,27,33,39,46,54,63,72,81,89,97),
    9:(25,30,36,43,52,62,74,87,100,115,130,140,155),
    10:(40,48,58,70,84,100,120,140,160,185,210,230,250),
    11:(60,75,90,110,130,160,190,220,250,290,320,360,400)
}
# Hole lower offset for clearance, shaft lower offset on the transition side.
_ZERO={
    'd':(20,30,40,50,65,80,100,120,145,170,190,210,230),
    'e':(14,20,25,32,40,50,60,72,85,100,110,125,135),
    'f':(6,10,13,16,20,25,30,36,43,50,56,62,68),
    'g':(2,4,5,6,7,9,10,12,14,15,17,18,20),
    'h':(0,)*13,
    'k':(0,1,1,1,2,2,2,3,3,4,4,4,5),
    'm':(2,4,6,7,8,9,11,13,15,17,20,21,23),
    'n':(4,8,10,12,15,17,20,23,27,31,34,37,40),
    'p':(6,12,15,18,22,26,32,37,43,50,56,62,68)
}
_J={
    'j6':(-2,-2,-2,-3,-4,-5,-7,-9,-11,-13,-16,-18,-20),
    'j7':(-4,-4,-5,-6,-8,-10,-12,-15,-18,-21,-26,-28,-32),
    'J6':(2,5,5,6,8,10,13,16,18,22,25,29,33),
    'J7':(4,6,8,10,12,14,18,22,26,30,36,39,43),
    'J8':(6,10,12,15,20,24,28,34,41,47,55,60,66)
}
# Deliberate coverage, excluding unverified or sparsely defined classes.
GRADES={
    'H':(5,11),'h':(5,11),'JS':(5,11),'js':(5,11),
    'D':(6,11),'d':(5,11),'E':(5,10),'e':(5,10),
    'F':(5,9),'f':(5,9),'G':(5,10),'g':(5,10),
    'J':(6,8),'j':(5,7),'K':(5,8),'k':(5,11),
    'M':(5,8),'m':(5,7),'N':(5,11),'n':(5,7),
    'P':(5,9),'p':(5,8)
}


# The tolerance *width* still uses _STOP. These fundamental deviations
# change inside an IT diameter step. GB/T 1800.1-2020 tables 3 and 5.
SUBGRADES={'R':(5,8),'r':(5,8),'S':(5,9),'s':(5,9),
           'T':(6,8),'t':(5,8),'U':(6,9),'u':(5,9)}
_STEPS=(3,6,10,18,30,50,65,80,100,120,140,160,180,200,225,250,280,315,355,400,450,500)
_MORE=(3,6,10,18,24,30,40,50,*_STEPS[6:])
_PRESS={
    'r':(_STEPS,(10,15,19,23,28,34,41,43,51,54,63,65,68,77,80,84,94,98,108,114,126,132)),
    's':(_STEPS,(14,19,23,28,35,43,53,59,71,79,92,100,108,122,130,140,158,170,190,208,232,252)),
    't':(_MORE[5:],(41,48,54,66,75,91,104,122,134,146,166,180,196,218,240,268,294,330,360)),
    'u':(_MORE,(18,23,28,33,41,48,60,70,87,102,124,144,170,190,210,236,258,284,315,350,390,435,490,540))
}


# Explicit designations only. Tables 2 & 4 of part 1 distinguish an
# upper deviation for shafts from a lower deviation for holes.
_ABC=(*_STOP[:5],40,*_STEPS[5:])
_CLEAR={
    'a':(_ABC,(270,270,280,290,300,310,320,340,360,380,410,460,520,580,660,740,820,920,1050,1200,1350,1500,1650)),
    'b':(_ABC,(140,140,150,150,160,170,180,190,200,220,240,260,280,310,340,380,420,480,540,600,680,760,840)),
    'c':(_ABC,(60,70,80,95,110,120,130,140,150,170,180,200,210,230,240,260,280,300,330,360,400,440,480)),
    'cd':(_STOP[:6],(34,46,56,70,85,100)),
    'ef':(_STOP[:6],(10,14,18,23,28,35)),
    'fg':(_STOP[:6],(4,6,8,10,12,15))
}
_CLEAR_GRADES={s:(5,11) for k in _CLEAR for s in (k,k.upper())}
# Directly printed ranges of these classes in part 2, within our supported
# grades. A calculated value outside this range is never a preferred choice.
_DIRECT={'a':(9,11,500),'b':(8,11,500),'c':(8,11,500),'cd':(6,10,10),
         'ef':(5,10,10),'fg':(5,10,10),'g':(9,10,50)}


def _derived(n,code):
    key=code.rstrip('0123456789').lower()
    if key not in _DIRECT:return False
    grade=int(code[len(key):])
    if key=='g':return n>50 and grade in (9,10)
    a,b,maximum=_DIRECT[key]
    if key=='cd' and code.islower():a=5
    return n>maximum or not a<=grade<=b


def _interval(value,code):
    i=_nominal(value)
    low,high=(_STOP[i-1] if i else 1),_STOP[i]
    key=code.rstrip('0123456789').lower() if isinstance(code,str) else ''
    if key in _CLEAR:
        stops,_=_CLEAR[key]
        if value>stops[-1]:raise ValueError('该基本偏差超出标准给出的公称尺寸范围，不能外推')
        j=bisect_left(stops,value)
        low=max(low,stops[j-1] if j else 1)
        high=min(high,stops[j])
    if key in _PRESS:
        first=24 if key=='t' else 1
        if value<=first:raise ValueError('基本偏差 T/t 在此公称尺寸段未给出，不代换成其他公差带')
        stops,_=_PRESS[key]
        j=bisect_left(stops,value)
        low=max(low,stops[j-1] if j else first)
        high=min(high,stops[j])
    return low,high


def _nominal(value):
    if type(value) not in (int,float) or not isfinite(value) or not 1<value<=500:
        raise ValueError('自动取值范围为公称尺寸大于 1 至 500 mm，范围外请另查依据')
    return bisect_left(_STOP,value)


def _band(code,value):
    i=_nominal(value)
    match=re.fullmatch(r'([A-Za-z]{1,2})([1-9][0-9]?)',code if isinstance(code,str) else '')
    if not match or match[1] not in GRADES and match[1] not in SUBGRADES and match[1] not in _CLEAR_GRADES:
        raise ValueError('未收录的公差带代号，请保留大小写并核实标准')
    letter=match[1]
    key=letter.lower()
    grade=int(match[2])
    lo,hi=GRADES.get(letter) or SUBGRADES.get(letter) or _CLEAR_GRADES[letter]
    if not lo<=grade<=hi:
        raise ValueError(f'{code} 不在已核实的公差带范围，不作外推')
    w=_IT[grade][i]
    if key=='js':return (-w/2,w/2)
    if key=='j':
        q=_J['j6' if code=='j5' else code][i]
        return (q-w,q) if letter=='J' else (q,q+w)
    if key in _PRESS or key in _CLEAR:
        _interval(value,code)
        stops,offsets=_PRESS.get(key) or _CLEAR[key]
        base=offsets[bisect_left(stops,value)]
    else:base=_ZERO[key][i]
    if key in _CLEAR or key in ('d','e','f','g','h'):
        return (base,base+w) if letter.isupper() else (-base-w,-base)
    if letter.islower():
        if key=='k' and grade>=8:base=0
        return base,base+w
    upper=-base
    if i and grade<=(7 if key=='p' or key in _PRESS else 8):
        # A complementary fit uses the IT step, not a pure reflection.
        upper+=w-_IT[grade-1][i]
        if code=='M6' and _STOP[i]==315:upper=-9
    elif i and key=='n' and grade>=9:
        upper=0
    return upper-w,upper


def limits(nominal,code):
    """Signed lower, upper deviations in mm. Never round a half micrometre."""
    return [x/1000 for x in _band(code,nominal)]


def pair_result(hole,shaft):
    """All values in mm. A zero limit gap remains a clearance fit."""
    from size_limits import fit_interval
    for vs in (hole,shaft):
        if (not isinstance(vs,(list,tuple)) or len(vs)!=2 or
                any(type(x) not in (int,float) or not isfinite(x) for x in vs)):
            raise ValueError('孔轴偏差须分别给出毫米制下、上偏差')
    low,high=fit_interval(hole,shaft)
    return dict(clearance=[float(low),float(high)],fit_tolerance=float(high-low),
                relation='间隙' if low>=0 else '过盈' if high<=0 else '过渡')


def assess(nominal,designation):
    """Return independently resolved bands and the signed clearance envelope."""
    from size_limits import fit_fields
    i=_nominal(nominal)
    members=designation.split('/') if isinstance(designation,str) else []
    if len(members) not in (1,2):raise ValueError('请给出一个公差带或孔/轴配合代号')
    result=dict(standard=STANDARD,nominal=nominal,units='mm',
                over=_STOP[i-1] if i else 1,through=_STOP[i])
    for j,code in enumerate(members):
        hole,_=fit_fields(code)
        if len(members)==2 and bool(hole)!=(j==0):
            raise ValueError('配合副应先孔后轴，保留公差带大小写')
        deviation=limits(nominal,code)
        low,high=_interval(nominal,code)
        result.update(over=max(result['over'],low),through=min(result['through'],high))
        actual=[float(Decimal(str(nominal))+Decimal(str(x))) for x in deviation]
        band=dict(fit=code,limits=deviation,sizes=actual)
        if _derived(nominal,code):
            # Separate a part 1 calculation from a printed part 2 entry.
            band['calculated_from']='GB/T 1800.1-2020'
        result['hole' if hole else 'shaft']=band
    if len(members)==2:
        basis=[]
        if members[0].startswith('H'):basis.append('基孔制')
        if members[1].startswith('h'):basis.append('基轴制')
        result.update(basis=basis,**pair_result(result['hole']['limits'],result['shaft']['limits']))
    return result


def scale_error(actual,expected):
    """Exact powers of ten only, measured from nominal, never size ratios."""
    if not isinstance(actual,(tuple,list)) or len(actual)!=2:return {}
    if any(type(x) not in (int,float) or not isfinite(x) for x in actual):return {}
    low,high=(Decimal(str(x)) for x in actual)
    a,b=(Decimal(str(x)) for x in expected)
    if not low<high or not a<b:return {}
    for exp in (-3,-2,-1,1,2,3):
        q=Decimal(10)**exp
        if high-low==q*(b-a):
            evidence=dict(width_factor=float(q))
            if low==a*q and high==b*q:evidence['deviation_factor']=float(q)
            return evidence
    return {}


def complete(spec,value):
    """Resolve explicit standard choices only. Conflicts never overwrite an answer."""
    item=dict(spec)
    reference=item.pop('standard')
    if not isinstance(reference,str) or reference.replace('—','-')!=STANDARD:
        raise ValueError('未确认的公差标准或版本，不能替换为 '+STANDARD)
    def fill(row,x):
        code=row.get('fit')
        expected=limits(x,code)
        if _interval(x,code)!=_interval(value,code):
            raise ValueError('实测尺寸与指定公称尺寸跨越基本偏差分段')
        if 'limits' in row:
            given=row['limits']
            if (not isinstance(given,(tuple,list)) or len(given)!=2 or any(
                    type(v) not in (int,float) or not isfinite(v) or abs(v-q)>1e-10
                    for v,q in zip(given,expected))):
                hint=scale_error(given,expected)
                reason=''
                if hint:
                    part='两端偏差' if 'deviation_factor' in hint else '公差宽度'
                    reason=f"，{part}为标准的 {hint['width_factor']:g} 倍，请核对小数点和单位"
                raise ValueError(f'{x:g} {code} 给定偏差与{STANDARD}不符，应复核 {expected} mm'+reason)
        return dict(row,limits=expected)
    if 'pair' not in item:return fill(item,value)
    pair=item['pair']
    if not isinstance(pair,dict) or set(pair)!={'nominal','hole','shaft'}:
        raise ValueError('成对配合需有共同尺寸和两侧代号')
    size=pair['nominal']
    _nominal(size)
    if abs(size-value)>.00021 or _nominal(value)!=_nominal(size):
        raise ValueError('实测尺寸与指定公称段不符')
    resolved=dict(pair)
    for side in ('hole','shaft'):
        if not isinstance(pair[side],dict):
            raise ValueError('配合两侧需分别给公差带')
        resolved[side]=fill(pair[side],size)
    return dict(item,pair=resolved)

def review_items(actions,faces,keys,seats=()):
    """Identify disagreements before annotation. Do not rewrite local rules."""
    from collections import defaultdict
    from size_limits import member_spec
    reverse=defaultdict(list)
    for j,key in keys.items():reverse[key].append(j)
    def wall(key):
        ids=reverse.get(key,())
        return faces[ids[0]] if len(ids)==1 else None
    def measurement(item,field):
        kind=item.get('kind')
        if kind=='keyway':
            seat=[r for r in seats if r['floor']==item.get('floor') and r['carrier']==item.get('carrier')]
            if len(seat)==1 and field in ('width_spec','diameter_spec'):
                row=seat[0]
                return row[field[:-5]],'shaft' if field=='diameter_spec' and row['kind']=='shaft' else 'hole'
        if kind=='span' and len(item.get('faces',()))==2:
            a,b=map(wall,item['faces'])
            if a and b and a['code'][0]==b['code'][0]==4001:
                axis=next((j for j,u in enumerate(a['props']) if abs(u)>.999999),None)
                if axis is not None and abs(b['props'][axis])>.999999:
                    return abs(a['code'][2][axis]-b['code'][2][axis]),{'gap':'hole','outside':'shaft'}.get(item.get('mode'))
        if kind in ('journal','solid_bore','section_diameter'):
            ids=[item['face']] if 'face' in item else item.get('faces',[])
            w=wall(ids[0]) if ids else None
            if w and w['code'][0]==4002 and type(w.get('rev')) is bool:
                return 2*w['props'][6],'hole' if w['rev'] else 'shaft'
        return item.get('value'),None
    for ix,item in enumerate(actions):
        if not isinstance(item,dict):continue
        for name in ('spec','diameter_spec','width_spec'):
            spec=item.get(name)
            if not isinstance(spec,dict) or 'standard' not in spec:continue
            value,side=measurement(item,name)
            pair=spec.get('pair')
            if value is None and isinstance(pair,dict):value=pair.get('nominal')
            if value is None:continue
            suggestion=None
            try:
                _nominal(value)
                if spec['standard'] in (STANDARD,STANDARD.replace('-','—')):
                    if pair is not None:
                        labels=[pair[k]['fit'] for k in ('hole','shaft')]
                        suggestion=assess(value,'/'.join(labels))
                    else:suggestion=assess(value,spec['fit'])
                if side is None:side='hole' if pair or spec.get('fit','').isupper() else 'shaft'
                member_spec(spec,value,side)
            except (AttributeError,KeyError,ValueError,TypeError) as exc:
                refs=[item[k] for k in ('face','floor','carrier') if k in item]+list(item.get('faces',()))
                yield ['配合偏差',dict(operation=ix,id=item.get('id'),field=name,view=item.get('view'),
                    faces=[j for q in refs if isinstance(q,str) for j in reverse.get(q,())],
                    nominal=value,requested=spec,recomputed=suggestion,reason=str(exc))]
