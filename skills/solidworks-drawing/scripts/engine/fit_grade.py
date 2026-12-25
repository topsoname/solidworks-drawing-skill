"""Verify a linear tolerance width separately from an optional zone position."""
from bisect import bisect_left
from decimal import Decimal
from math import isfinite
import re
from fit_standard import _IT, _STOP, assess, STANDARD, scale_error

# GB/T 1800.2-2020 table 1. All widths converted to micrometres.
_SMALL={
    '01':(.3,.4,.4,.5,.6,.6,.8,1,1.2,2,2.5,3,4),
    '0':(.5,.6,.6,.8,1,1,1.2,1.5,2,3,4,5,6),
    '1':(.8,1,1,1.2,1.5,1.5,2,2.5,3.5,4.5,6,7,8),
    '2':(1.2,1.5,1.5,2,2.5,2.5,3,4,5,7,8,9,10),
    '3':(2,2.5,2.5,3,4,4,5,6,8,10,12,13,15),
    **{str(k):v for k,v in _IT.items()},
    '12':(100,120,150,180,210,250,300,350,400,460,520,570,630),
    '13':(140,180,220,270,330,390,460,540,630,720,810,890,970),
    '14':(250,300,360,430,520,620,740,870,1000,1150,1300,1400,1550),
    '15':(400,480,580,700,840,1000,1200,1400,1600,1850,2100,2300,2500),
    '16':(600,750,900,1100,1300,1600,1900,2200,2500,2900,3200,3600,4000),
    '17':(1000,1200,1500,1800,2100,2500,3000,3500,4000,4600,5200,5700,6300),
    '18':(1400,1800,2200,2700,3300,3900,4600,5400,6300,7200,8100,8900,9700)
}
_BIG=(630,800,1000,1250,1600,2000,2500,3150)
_LARGE=(
    (9,11,16,22,32,44,70,110,175,280,440,700,1100,1750,2800,4400,7000,11000),
    (10,13,18,25,36,50,80,125,200,320,500,800,1250,2000,3200,5000,8000,12500),
    (11,15,21,28,40,56,90,140,230,360,560,900,1400,2300,3600,5600,9000,14000),
    (13,18,24,33,47,66,105,165,260,420,660,1050,1650,2600,4200,6600,10500,16500),
    (15,21,29,39,55,78,125,195,310,500,780,1250,1950,3100,5000,7800,12500,19500),
    (18,25,35,46,65,92,150,230,370,600,920,1500,2300,3700,6000,9200,15000,23000),
    (22,30,41,55,78,110,175,280,440,700,1100,1750,2800,4400,7000,11000,17500,28000),
    (26,36,50,68,96,135,210,330,540,860,1350,2100,3300,5400,8600,13500,21000,33000)
)


def _number(x):
    if type(x) not in (int,float) or not isfinite(x):
        raise ValueError('线性尺寸和偏差均用毫米数值')
    return Decimal(str(x))


def _range(n):
    if not 0<_number(n)<=3150:raise ValueError('核对 IT 等级需要大于 0 且不超过 3150 mm 的公称尺寸')
    if n<=500:
        j=bisect_left(_STOP,n)
        return (_STOP[j-1] if j else 0),_STOP[j],{'IT'+k:v[j] for k,v in _SMALL.items()}
    j=bisect_left(_BIG,n)
    return (_BIG[j-1] if j else 500),_BIG[j],{'IT'+str(k):v for k,v in enumerate(_LARGE[j],1)}


def _options(item,out):
    alts=item['alternatives']
    if ('limits' in item or 'sizes' in item or not isinstance(alts,dict)
            or not 2<=len(alts)<=64 or not ('designation' in item or 'grade' in item)):
        raise ValueError('给一项等级或公差带依据，另列二到六十四组待比较数据')
    results={}
    header={k:item[k] for k in ('nominal','grade','designation') if k in item}
    for key,r in alts.items():
        if (not isinstance(key,str) or not key.strip() or key!=key.strip()
                or not isinstance(r,dict) or set(r) not in ({'limits'},{'sizes'})):
            raise ValueError('各组选项分别给毫米制偏差或极限尺寸，按下、上限排列')
        data=evaluate(dict(header,**r))
        results[key]={k:data[k] for k in ('limits','width_um','width_grade','width_factor',
                      'deviation_factor','issues') if k in data}
    matches=[k for k,r in results.items() if not r['issues']]
    out.update(alternatives=results,matches=matches,
               compared='zone' if 'designation' in item else 'width')
    factors={v.get('width_factor') for v in results.values()}
    if len(factors)==1 and None not in factors:out['common_width_factor']=factors.pop()
    if not matches:out['issues'].append('no_matching_limits')
    elif len(matches)>1:out['issues'].append('multiple_matching_limits')


def _readings(values,n,out):
    """Classify recorded numbers, without making a release decision."""
    if not isinstance(values,list) or not 1<=len(values)<=512:
        raise ValueError('待判读数应为非空的毫米数列')
    numbers=list(map(_number,values))
    if any(x<=0 for x in numbers):raise ValueError('读数应为正尺寸')
    if 'limits' not in out and 'zone' not in out:
        raise ValueError('只有等级不能判断读数，须给位置或极限尺寸')
    if out['issues']:
        out['readings_held']=True
        return
    limits=out.get('limits') if 'limits' in out else out['zone']['limits']
    a,b=(_number(n)+_number(x) for x in limits)
    out['readings']=[dict(value=v,offset_mm=float(t-min(max(t,a),b)),
                     relation='below' if t<a else 'above' if t>b else 'inside',
                     boundary=t==a or t==b) for v,t in zip(values,numbers)]


def evaluate(item):
    if set(item)-{'id','kind','grade','limits','sizes','nominal','designation','alternatives','readings'}:
        raise ValueError('请分别提供公称尺寸、IT 等级、公差带或下上偏差')
    n=item['nominal']
    lo,hi,series=_range(n)
    issues=[]
    out=dict(standard=STANDARD,nominal=n,over=lo,through=hi,issues=issues)
    if 'limits' in item and 'sizes' in item:raise ValueError('不要混用极限尺寸和极限偏差')
    if 'grade' not in item and 'limits' not in item and 'sizes' not in item and 'designation' not in item:
        raise ValueError('缺少要核对的公差依据')
    if 'grade' in item:
        grade=item['grade']
        if not isinstance(grade,str) or grade not in series:raise ValueError('公称尺寸段内未定义此 IT 等级')
        out.update(grade=grade,expected_width_um=series[grade])
    if 'designation' in item:
        code=item['designation']
        result=assess(n,code)
        if 'relation' in result:raise ValueError('每次核对一个孔或轴的公差带')
        band=result.get('hole') or result['shaft']
        zone='IT'+re.search(r'[0-9]+$',code)[0]
        out.update(zone=band,zone_grade=zone)
        if 'grade' in item and zone!=grade:issues.append('grade_designation_conflict')
    if 'limits' in item or 'sizes' in item:
        pair=item.get('limits',item.get('sizes'))
        if not isinstance(pair,(list,tuple)) or len(pair)!=2:raise ValueError('请给下、上限两个数')
        d=_number(n) if 'sizes' in item else Decimal(0)
        a,b=(_number(v)-d for v in pair)
        if b<=a or _number(n)+a<=0:raise ValueError('极限尺寸须为正且下限小于上限')
        width=1000*(b-a)
        matched=next((k for k,v in series.items() if width==Decimal(str(v))),None)
        out.update(width_um=float(width),width_grade=matched,limits=[float(a),float(b)])
        if 'grade' in item and matched!=grade:issues.append('width_mismatch')
        if 'designation' in item:
            x,y=map(_number,band['limits'])
            if b-a!=y-x and 'width_mismatch' not in issues:issues.append('width_mismatch')
            if (x,y)!=(a,b):
                issues.append('limits_mismatch')
                out.update(scale_error(out['limits'],band['limits']))
        elif 'grade' in item:
            compare=scale_error([0,float(width)],[0,series[grade]])
            if compare:out['width_factor']=compare['width_factor']
    if 'alternatives' in item:_options(item,out)
    if 'readings' in item:_readings(item['readings'],n,out)
    return out
