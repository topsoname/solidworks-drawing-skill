"""Check supplied fit alternatives, without prescribing a manufacturing fit."""
from decimal import Decimal
from math import isfinite
from fit_standard import STANDARD, assess


def _zone(nominal,given):
    if isinstance(given,str):
        r=assess(nominal,given)
        if 'relation' not in r:raise ValueError('需给出孔和轴两者的代号')
        return dict(designation=given,**{k:r[k] for k in ('relation','clearance','basis',
                    'fit_tolerance','hole','shaft','over','through')})
    if (not isinstance(given,list) or len(given)!=2 or
        any(type(x) not in (int,float) or not isfinite(x) for x in given) or given[0]>=given[1]):
        raise ValueError('按孔减轴，给出从小到大的带符号极限值')
    a,b=map(lambda x:Decimal(str(x)),given)
    return dict(clearance=list(given),fit_tolerance=float(b-a),
                relation='间隙' if a>=0 else '过盈' if b<=0 else '过渡')


def evaluate(item):
    if set(item)-{'id','kind','nominal','criterion','options','target','compare'}:
        raise ValueError('请核对配合比较条件')
    nominal=item.get('nominal')
    if type(nominal) not in (int,float) or not isfinite(nominal) or not 1<nominal<=500:
        raise ValueError('公称尺寸须大于 1 且不大于 500 mm')
    mode=item.get('criterion')
    if mode not in ('relation','equal','within'):raise ValueError('明确是同类、两端相等或满足范围')
    options=item.get('options')
    if not isinstance(options,dict) or not options or any(
            type(k)!=str or not k or k.strip()!=k for k in options):
        raise ValueError('按选项名给出配合候选')
    target=_zone(nominal,item['target']) if 'target' in item else None
    results={}
    accepted=[]
    issues=[]
    unresolved=[]
    out=dict(nominal=nominal,units='mm',standard=STANDARD,criterion=mode,issues=issues,
             matches=accepted,unresolved=unresolved,options=results)
    if target:out['target']=target
    for key,opt in options.items():
        if target:
            pair=[opt]
        else:
            if not isinstance(opt,list) or len(opt)!=2:raise ValueError('没有共用目标时每项给出两个配合代号')
            pair=opt
        if not all(isinstance(v,str) and v for v in pair):
            raise ValueError('按孔/轴给出候选配合代号')
        try:
            ref=target or _zone(nominal,pair[0])
            cand=_zone(nominal,pair[-1])
        except ValueError as ex:
            results[key]=dict(reason=str(ex),input=opt)
            unresolved.append(key)
            continue
        a,b=ref['clearance']
        x,y=cand['clearance']
        checks=dict(equal=(a,b)==(x,y),relation=ref['relation']==cand['relation'],
                    within=a<=x and y<=b,same_width=ref['fit_tolerance']==cand['fit_tolerance'])
        row=results[key]=dict(candidate=cand,checks=checks)
        if not target:row['target']=ref
        if checks[mode]:accepted.append(key)
    if unresolved:issues.append('unresolved_fits')
    elif not accepted:issues.append('no_fit_matches')
    if 'compare' in item:
        expected=item['compare']
        if (not isinstance(expected,list) or not all(type(k)==str and k in options for k in expected)
                or len(set(expected))!=len(expected)):
            raise ValueError('比对答案须由不重复的候选标识组成')
        extra=[k for k in expected if k not in accepted and k not in unresolved]
        missing=[k for k in accepted if k not in expected]
        out.update(reference_only=extra,missing_from_reference=missing)
        if extra or missing:issues.append('reference_conflict')
    return out
