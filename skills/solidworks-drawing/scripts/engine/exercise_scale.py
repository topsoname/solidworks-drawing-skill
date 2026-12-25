"""Recover scale *only* for an exercise explicitly asking to measure the print.

Model geometry, source dimensions and production rules never consume this
result. A plausible integer grid is a hypothesis, not a calibrated scale.
All intervals are inclusive. Issued drawing dimensions are NOT grid samples.
"""
from fractions import Fraction
from math import floor,ceil,isfinite


def _p(x):
    if type(x) not in (int,float) or not isfinite(x) or not 1.e-10<=x<=1.e10:
        raise ValueError('量图数据须给出有限正数及单位')
    return Fraction(str(x))


def _spans(item):
    if set(item)-{'id','kind','measure_print','observations','error_mm','round_mm',
                  'scale_band','grid_mm','links','uniform'} or item.get('measure_print') is not True:
        raise ValueError('只接受明确要求量图的练习，不能混入答案或生产数据')
    error=_p(item['error_mm'])
    rows=item['observations']
    if not isinstance(rows,list) or not 1<=len(rows)<=512:raise ValueError('量图须逐项登记')
    seen=set()
    for r in rows:
        if not isinstance(r,dict) or set(r)-{'id','paper_mm','axis','given_mm'}:
            raise ValueError('只接受同一缩放区域内的线段与题面明给校准尺寸')
        tag=r['id']
        if not isinstance(tag,str) or not tag.strip() or tag!=tag.strip() or tag in seen:
            raise ValueError('量图项目标识重复或为空')
        seen.add(tag)
        if r['axis'] not in ('x','y'):raise ValueError('须注明纸面水平或竖直方向')
        x=_p(r['paper_mm'])
        if x<=error:raise ValueError('读数不大于量取误差')
        known=_p(r['given_mm']) if 'given_mm' in r else None
        yield tag,r['axis'],x-error,x+error,known


def _common(bounds):
    if not bounds:return
    a=max(p[0] for p in bounds)
    b=min(p[1] for p in bounds)
    if a<=b:return a,b


def _unique(values,delta):
    """Conservative nearest grid. Neither endpoint may be a rounding tie."""
    a,b=values
    n=round((a+b)/(2*delta))
    if n>0 and max(abs(a-n*delta),abs(b-n*delta))*2<delta:return n*delta


def _calibrate(obs,delta,out):
    overall=[]
    for axis in ('x','y'):
        rows=[s for s in obs if s[1]==axis]
        if not rows:continue
        anchors=[(p/g,q/g) for _,_,p,q,g in rows if g]
        band=_common(anchors)
        if anchors and band is None:
            out['issues'].append('print_anchor_conflict_'+axis)
            continue
        if len({g for *_,g in rows if g})<2:
            out['issues'].append('print_anchor_missing_'+axis)
            continue
        overall.append(band)
        out['scale'][axis]=list(map(float,band))
        for tag,_,p,q,g in rows:
            if g:continue
            values=(p/band[1],q/band[0])
            result=dict(range_mm=list(map(float,values)))
            rounded=_unique(values,delta)
            if rounded is None:out['ambiguous'].append(tag)
            else:result['exercise_mm']=float(rounded)
            out['readings'][tag]=result
    if overall and not _common(overall):out['issues'].append('print_aspect_changed')
    if out['ambiguous']:out['issues'].append('print_rounding_uncertain')


def _grid(obs,item,delta,out):
    """Find *all* consistent intervals, without a fixed-resolution sweep."""
    unit=_p(item['grid_mm'])
    span=item['scale_band']
    if not isinstance(span,list) or len(span)!=2:raise ValueError('给出独立的可能缩放范围')
    a,b=map(_p,span)
    if a>=b:raise ValueError('须给出递增的比例范围')
    out['issues'].append('unverified_print_grid')
    if len({(p,q) for _,_,p,q,_ in obs})<4 or len({axis for _,axis,*_ in obs})<2:
        out['issues'].append('print_grid_too_few_spans')
        return
    if 2*_p(item['error_mm'])>=unit*a:
        out['issues'].append('print_grid_below_resolution')
        return
    ranges=[(a,b)]
    work=0
    for tag,_,p,q,_ in sorted(obs,key=lambda row:row[2]):
        reduced=[]
        for low,high in ranges:
            n0=max(1,ceil(p/(high*unit)))
            n1=floor(q/(low*unit))
            work+=max(0,n1-n0+1)
            if work>65536:
                out['issues'].append('print_grid_too_broad')
                return
            for n in range(n0,n1+1):
                candidate=_common([(low,high),(p/(n*unit),q/(n*unit))])
                if candidate:reduced.append(candidate)
        ranges=reduced
        if not ranges:break
    out['possible_scales']=len(ranges)
    if len(ranges)!=1:
        out['issues'].append('print_grid_ambiguous' if ranges else 'print_grid_inconsistent')
        return
    low,high=ranges[0]
    out['scale']['hypothesis']=[float(low),float(high)]
    for tag,_,p,q,_ in obs:
        # Use only the discrete candidate. Do not promote it to a nominal.
        n0,n1=ceil(p/(unit*high)),floor(q/(unit*low))
        if n0!=n1:raise ValueError('离散候选区间不唯一')
        v=n0*unit
        found=_unique((v,v),delta)
        if found is None:out['ambiguous'].append(tag)
        else:out['readings'][tag]=dict(candidate_mm=float(found))
    if out['ambiguous']:out['issues'].append('print_rounding_uncertain')


def _linked(obs,item,out):
    """Question the same physical span in different projections before rounding.

    With unknown scan stretch there can be only one X/Y ratio on a region.
    Repeated lengths constrain that ratio, but never calibrate absolute size.
    """
    if 'links' not in item and 'uniform' not in item:return
    groups=item.get('links',[])
    uniform=item.get('uniform',False)
    if not isinstance(groups,list) or not groups or type(uniform)!=bool:
        raise ValueError('同段比较需要成组编号，并明确是否同向等比')
    indexed={t:(axis,p,q,g) for t,axis,p,q,g in obs}
    used=set()
    conflict=[]
    choice={}
    intervals=[]
    if uniform or 'grid_mm' in item:intervals.append((Fraction(1),Fraction(1)))
    for axis in ('x','y'):
        f=_common([(p/g,q/g) for _,k,p,q,g in obs if axis==k and g])
        if f:choice[axis]=f
    if len(choice)==2:
        (p,q),(r,s)=choice['x'],choice['y']
        intervals.append((p/s,q/r))
    crossed=[]
    for ids in groups:
        if (not isinstance(ids,list) or len(ids)<2 or
                any(not isinstance(i,str) or i not in indexed or i in used for i in ids)
                or len(set(ids))!=len(ids)):
            raise ValueError('每个读数只能属于一组，组内至少两个不同的已登记读数')
        used.update(ids)
        known={indexed[i][3] for i in ids if indexed[i][3]}
        bounds={}
        nominal=[]
        if known:nominal.extend((g,g) for g in known)
        for k in ('x','y'):
            same=[(p,q)for axis,p,q,g in map(indexed.get,ids) if axis==k]
            if not same:continue
            f=_common(same)
            if not f:
                conflict.append(ids)
                break
            bounds[k]=f
            if k in choice:nominal.append((f[0]/choice[k][1],f[1]/choice[k][0]))
        else:
            if nominal and not _common(nominal):
                conflict.append(ids)
            elif len(bounds)==2:
                (p,q),(r,s)=bounds['x'],bounds['y']
                ratio=(p/s,q/r)
                if intervals and not _common(intervals+[ratio]):
                    conflict.append(ids)
                else:crossed.append((ids,ratio))
    if crossed:
        all_ratios=intervals+[r for _,r in crossed]
        band=_common(all_ratios)
        if band is None:
            out['issues'].append('print_ratio_conflict')
            conflict.extend(ids for ids,_ in crossed)
        else:
            out['horizontal_over_vertical']=list(map(float,band))
            if not band[0]<=1<=band[1] and 'print_aspect_changed' not in out['issues']:
                out['issues'].append('print_aspect_changed')
    if uniform and 'print_aspect_changed' in out['issues']:
        out['readings'].clear()
    if conflict:
        out['issues'].append('print_span_conflict')
        out['recheck']=conflict
        for ids in conflict:
            for tag in ids:out['readings'].pop(tag,None)


def evaluate(item):
    obs=list(_spans(item))
    delta=_p(item['round_mm'])
    out=dict(issues=[],scope='exercise_only',scale={},readings={},ambiguous=[])
    if 'grid_mm' in item or 'scale_band' in item:
        if any(g for *_,g in obs) or not {'grid_mm','scale_band'}<=set(item):
            raise ValueError('有已知尺寸时先按两个方向单独校准，禁止强行整格拟合')
        _grid(obs,item,delta,out)
    else:_calibrate(obs,delta,out)
    _linked(obs,item,out)
    return out


def diagnose(item,graded):
    """Post-grading explanation. Never callable as a dimension-evidence route."""
    obs=list(_spans(item))
    half=_p(item['round_mm'])/2
    spans={tag:(p,q,g) for tag,_,p,q,g in obs}
    if not isinstance(graded,dict) or set(graded)!={k for k,(_,_,g) in spans.items() if not g}:
        raise ValueError('须逐项比对本次全部读数')
    bounds={}
    for k,(p,q,g) in spans.items():
        if g:bounds[k]=(p/g,q/g)
        else:
            n=_p(graded[k])
            if n%(2*half):raise ValueError('讲评数值不满足题目取整要求')
            bounds[k]=(p/(n+half),q/(n-half))
    fit=_common(list(bounds.values()))
    if fit:
        reason='compatible_at_unity' if fit[0]<=1<=fit[1] else 'possible_common_rescale'
        if len(set(bounds.values()))<3:reason='insufficient_spans'
        return dict(result=reason,interval=list(map(float,fit)))
    # The two binding limits already constitute an inconsistent subset.
    return dict(result='no_common_scale',
                recheck=[max(bounds,key=lambda k:bounds[k][0]),min(bounds,key=lambda k:bounds[k][1])])
