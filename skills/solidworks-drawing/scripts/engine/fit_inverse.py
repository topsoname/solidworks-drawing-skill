"""Search the verified fit ranges. Never assign a fit or infer a coating.

Use signed differences throughout. All deviations are from a *common* nominal,
in mm. For member-wise requirements the coating must leave each component in
its own final band for every combination of independent extreme layer sizes.
"""
from decimal import Decimal
from functools import lru_cache
from itertools import product
import re
from fit_standard import STANDARD,GRADES,SUBGRADES,assess,limits
from tolerance_stack import _span,_number

MEMBERS=('hole','shaft')


def _mm(pair):
    return tuple(Decimal(str(x)) for x in pair)


def _pair(pair):
    return [float(x) for x in pair]


def _inside(pair,goal):
    return goal[0]<=pair[0] and pair[1]<=goal[1]


def _gap(h,s):
    return h[0]-s[1],h[1]-s[0]


def _width(pair):
    return pair[1]-pair[0]


@lru_cache(maxsize=128)
def _zones(n):
    tables={True:[],False:[]}
    for letter,(a,b) in {**GRADES,**SUBGRADES}.items():
        for i in range(a,b+1):
            code=letter+str(i)
            # No extrapolation outside explicit rows of the part 2 tables.
            if n>50 and code.lower() in ('g9','g10'):continue
            try:dev=_mm(limits(n,code))
            except ValueError:continue
            tables[letter.isupper()].append((code,i,dev))
    return tuple(tables[True]),tuple(tables[False])


def _options(spec):
    allowed=spec.get('grade_difference')
    if allowed is not None and (not isinstance(allowed,list) or not allowed or
        any(type(d)!=int or not -6<=d<=6 for d in allowed) or len(set(allowed))!=len(allowed)):
        raise ValueError('给出可接受的孔级减轴级整数差')
    basis=spec.get('basis')
    if basis not in ('hole','shaft','either',None):raise ValueError('请选择基孔制、基轴制或两者均可')
    return basis,allowed


def _process(h,s,delta,rule,rows):
    basis,allowed=rule
    ch,gh,hh=h
    cs,gs,ss=s
    ht,st=delta
    final_h=(hh[0]+ht[0],hh[1]+ht[1])
    final_s=(ss[0]+st[0],ss[1]+st[1])
    gap=_gap(final_h,final_s)
    bad=[]
    if basis and not ((basis!='shaft' and ch.startswith('H')) or (basis!='hole' and cs.startswith('h'))):
        bad.append('basis')
    if allowed is not None and gh-gs not in allowed:bad.append('grade_difference')
    if 'hole' in rows:
        for k,v in zip(MEMBERS,(final_h,final_s)):
            if not _inside(v,rows[k]):bad.append(k)
    if not _inside(gap,rows['gap']):bad.append('gap')
    return dict(designation=ch+'/'+cs,grade_difference=gh-gs,
                hole_before=_pair(hh),shaft_before=_pair(ss),
                hole_after=_pair(final_h),shaft_after=_pair(final_s),clearance=_pair(gap),
                original_width_mm=float(_width(hh)+_width(ss)),failed=bad)


def _layer(data,out):
    if not isinstance(data,dict) or set(data)-set(MEMBERS):
        raise ValueError('分别给孔和轴的单面有效增厚范围，不处理的一侧填两个零')
    result=[]
    for k in MEMBERS:
        if k not in data:
            out['issues'].append('layer_unknown:'+k)
            continue
        a,b=_span(data[k])
        if a<0:raise ValueError('镀层厚度不能为负，范围从小到大')
        result.append((-2*b,-2*a) if k=='hole' else (2*a,2*b))
    return result


def _source(n,c):
    p=assess(n,c)
    if 'relation' not in p:raise ValueError('输入一对孔和轴的配合代号')
    for k in MEMBERS:
        code=p[k]['fit']
        yield code,int(re.search(r'[0-9]+$',code)[0]),_mm(p[k]['limits'])


def evaluate(item):
    """Return candidates within the verified catalogue and any requested cross-check."""
    if set(item)-{'id','kind','nominal','target','radial_layers_mm','basis','grade_difference','compare'}:
        raise ValueError('检查目标配合、镀层、基准制和等级条件')
    n=item['nominal']
    if not 1<_number(n)<=500:raise ValueError('自动检索的公称尺寸应大于 1 且不大于 500 mm')
    basis,allowed=rule=_options(item)
    target=item['target']
    if isinstance(target,str):
        h,s=_source(n,target)
        rows=dict(hole=h[2],shaft=s[2],gap=_gap(h[2],s[2]))
    else:
        if not basis:raise ValueError('只按有符号间隙反算时，需指定 hole、shaft 或 either')
        rows=dict(gap=_span(target))
    issues=[]
    out=dict(issues=issues,nominal=n,standard=STANDARD,units='mm',
             target={k:_pair(v) for k,v in rows.items()},candidates=[],search='verified_bands_only')
    if 'radial_layers_mm' in item:
        delta=_layer(item['radial_layers_mm'],out)
        if issues:return out
    else:delta=[(Decimal(0),Decimal(0))]*2
    out['diameter_change']={k:_pair(d) for k,d in zip(MEMBERS,delta)}
    required={}
    for key,change in [('hole',delta[0]),('shaft',delta[1]),('gap',_gap(*delta))]:
        if key not in rows:continue
        lo,hi=rows[key]
        band=(lo-change[0],hi-change[1])
        required[key]=band
        if band[0]>band[1]:issues.append('impossible_range:'+key)
        elif band[0]==band[1]:issues.append('no_width_left:'+key)
    out['required_before']={k:(_pair(v) if v[1]>=v[0] else None) for k,v in required.items()}
    if 'compare' in item:
        a,b=_source(n,item['compare'])
        record=_process(a,b,delta,rule,rows)
        out['comparison']=record
        if record['failed']:issues.append('proposal_outside_limits')
    if any(v[0]>=v[1] for v in required.values()):return out
    candidates=out['candidates']
    holes,shafts=_zones(n)
    if 'hole' in required:
        holes=[h for h in holes if _inside(h[2],required['hole'])]
        shafts=[s for s in shafts if _inside(s[2],required['shaft'])]
    if basis=='hole':holes=[h for h in holes if h[0].startswith('H')]
    if basis=='shaft':shafts=[s for s in shafts if s[0].startswith('h')]
    for h,s in product(holes,shafts):
        if allowed is not None and h[1]-s[1] not in allowed:continue
        if basis=='either' and not (h[0].startswith('H') or s[0].startswith('h')):continue
        if _inside(_gap(h[2],s[2]),required['gap']):
            r=_process(h,s,delta,rule,rows)
            if not r['failed']:candidates.append(r)
    candidates.sort(key=lambda r:(-r['original_width_mm'],r['designation']))
    if not candidates:issues.append('no_catalogue_candidate')
    return out
