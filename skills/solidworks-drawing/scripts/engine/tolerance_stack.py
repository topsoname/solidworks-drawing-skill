"""Independent extreme limits for a signed, one-dimensional process or assembly chain.

Every term is a different physical quantity. Enter actual endpoint values in mm,
including any negative gap, never signed deviations from an omitted nominal.
Inverse design narrows the allowed range at both ends. Mere interval subtraction
answers a different question, whether some selected combination could work.
"""
from decimal import Decimal
from math import isfinite


def _number(v):
    if type(v) not in (float,int) or not isfinite(v):
        raise ValueError('各极限须为有限实数，单位为 mm')
    return Decimal(str(v))


def _span(pair):
    if not isinstance(pair,list) or len(pair)!=2:
        raise ValueError('按从小到大给出两个极限值')
    lo,hi=map(_number,pair)
    if hi<lo:raise ValueError('下极限不能大于上极限')
    return lo,hi


def _term(r,seen,unknown=False):
    keys={'id','sign','diameter_to_radius'}|({'nominal'} if unknown else {'span'})
    if not isinstance(r,dict) or set(r)-keys:raise ValueError('核对组成环字段')
    name=r.get('id')
    if not isinstance(name,str) or not name.strip() or name.strip() in seen:
        raise ValueError('同一实际环只能计入一次，须先合并重复出现的量')
    name=name.strip()
    seen.add(name)
    sign=r.get('sign')
    half=r.get('diameter_to_radius',False)
    if type(half)!=bool or type(sign)!=int or sign not in (-1,1):
        raise ValueError('从工序和测量方向确认增减环及直径换算')
    return name,Decimal(sign)/(2 if half else 1)


def _signed(low,high,k):
    return (low*k,high*k) if k>0 else (high*k,low*k)


def _values(xs):
    return [float(x) for x in xs]


def _check(actual,target):
    lo,hi=actual
    low,high=target
    return dict(result=_values(actual),guaranteed=lo>=low and hi<=high,
                possible=hi>=low and lo<=high,
                below_mm=float(max(0,low-lo)),above_mm=float(max(0,hi-high)))


def evaluate(item):
    if set(item)-{'kind','id','terms','target','unknown','compare','options'}:
        raise ValueError('不支持该尺寸链条件')
    rows=item.get('terms')
    if not isinstance(rows,list) or not rows:raise ValueError('缺少已知组成环')
    seen=set()
    low=high=Decimal(0)
    parts=[]
    for row in rows:
        name,k=_term(row,seen)
        x,y=_span(row.get('span'))
        a,b=_signed(x,y,k)
        low,high=low+a,high+b
        parts.append(dict(id=name,coefficient=float(k),width_mm=float(b-a),
                          at_min=float(a/k),at_max=float(b/k)))
    issues=[]
    out=dict(issues=issues,method='independent_extremes',units='mm',
             contributors=sorted(parts,key=lambda r:-r['width_mm']),
             known=_values((low,high)),known_width_mm=float(high-low))
    if 'target' in item:
        bot,top=goal=_span(item['target'])
        out.update(target=_values(goal),remaining_mm=float((top-bot)-(high-low)))
    if 'unknown' in item:
        if 'target' not in item:raise ValueError('反算需给出封闭环的允许范围')
        u=item['unknown']
        name,k=_term(u,seen,True)
        # Reverse the two inequalities when k is negative. Never sort an
        # infeasible pair, which would return an apparently usable tolerance.
        a,b=_signed(bot-low,top-high,1/k)
        outer=_signed(bot-high,top-low,1/k)
        out.update(unknown=name,coefficient=float(k),possible=_values(outer),
                   required_lower=float(a),required_upper=float(b),
                   guaranteed=_values((a,b)) if a<=b else None)
        if a>b:issues.append('no_interchangeable_range')
        elif a==b:issues.append('zero_tolerance_budget')
        if 'nominal' in u:
            n=_number(u['nominal'])
            if a<=b:out.update(deviations=_values((a-n,b-n)))
        if 'options' in item:
            values=item['options']
            if not isinstance(values,dict) or not values or any(
                    not isinstance(key,str) or not key.strip() for key in values):
                raise ValueError('候选项应按名称给出尺寸或范围')
            out['options']={}
            for key,v in values.items():
                x,y=_span(v) if isinstance(v,list) else (_number(v),)*2
                c,d=_signed(x,y,k)
                out['options'][key]=_check((low+c,high+d),goal)
        if 'compare' in item:
            v=item['compare']
            x,y=_span(v) if isinstance(v,list) else (_number(v),)*2
            c,d=_signed(x,y,k)
            out['comparison']=info=_check((low+c,high+d),goal)
            if not info['guaranteed']:issues.append('reference_conflict')
            else:info['widest']=(a,b)==(x,y)
    else:
        if 'options' in item:raise ValueError('比较候选尺寸时须指定待求环')
        out['result']=_values((low,high))
        if 'target' in item:
            out['compliance']=info=_check((low,high),goal)
            if not info['guaranteed']:issues.append('closure_outside_target')
        if 'compare' in item:
            other=_span(item['compare'])
            out['compare']=_values(other)
            if other!=(low,high):issues.append('reference_conflict')
    return out
