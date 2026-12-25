"""Recompute a signed chain using the final marked figures in mm.

Only explicit, independently read markings are allowed. No hidden precision
or statistical guarantee is substituted for the drawing limits.
"""
from fractions import Fraction
from process_chain import (bounds, fields, fmt, identifier, links, number, pair,
                           require, spread, sqrt_interval)
from process_chain_review import margins


def _value(row):
    fields(row,('nominal',),('deviations','symmetric','fixed'))
    center=number(row['nominal'])
    require(len(row)==2,'每一项使用上下偏差、对称偏差或固定量之一')
    if 'deviations' in row:
        a,b=bounds(row['deviations'])
        require(b>a,'尺寸偏差区间没有宽度')
    elif 'symmetric' in row:
        b=number(row['symmetric'])
        require(b>0,'对称偏差应是单边正值')
        a=-b
    else:
        require(row.get('fixed') is True,'固定量需要明确指定')
        a=b=0
    return center,(center+a,center+b)


def m_deviation(nominal,role):
    """GB/T 1804-2000, 5.1, medium grade. Caller verifies drawing scope.

    Length includes a controlled diameter and a profile radius. Corner is
    for edge roundings and chamfer heights, not every radius on a drawing.
    """
    x=number(nominal)
    require(x>=Fraction(1,2) and role in ('linear','corner'),'未识别的尺寸性质或小于 0.5 mm')
    if role=='corner':
        return '0.2' if x<=3 else '0.5' if x<=6 else '1' if x<=30 else '2'
    for end,dev in ((6,'0.1'),(30,'0.2'),(120,'0.3'),(400,'0.5'),
                    (1000,'0.8'),(2000,'1.2'),(4000,'2')):
        if x<=end:
            return dev
    raise ValueError('一般线性尺寸超出 m 级表列区间')


def _rss(spec,coeff,limits,target):
    """Give a conditional RSS estimate, never a pass in place of the extreme values."""
    keys=('independent','centered_on_limits','equal_coverage')
    fields(spec,keys)
    require(all(spec[k] is True for k in keys),'统计合成需要独立、居中和相同覆盖倍数')
    center=sum(k*sum(limits[n])/2 for n,k in coeff.items())
    square=sum((k*(limits[n][1]-limits[n][0])/2)**2 for n,k in coeff.items())
    lo,hi=sqrt_interval(square)
    result=dict(center=fmt(center),half_width_squared=fmt(square),half_width_bounds=pair((lo,hi)),
                estimate=pair((center-hi,center+hi)),guaranteed=False,assumptions=spec.copy())
    if target is not None:
        room=min(center-target[0],target[1]-center)
        result['within_target']=room>=0 and square<=room*room
    return result


def _endpoints(coeff,intervals):
    low,high={},{}
    for name,k in coeff.items():
        if k:
            a,b=intervals[name]
            low[name],high[name]=map(fmt,(a,b) if k>0 else (b,a))
    return [low,high]


def printed_chain(data):
    fields(data,('basis','markings','terms'),('rss','target','minimum','maximum'))
    basis=identifier(data['basis'])
    marks=data['markings']
    require(isinstance(marks,dict) and marks,'缺少最终图面值')
    coeff,_=links(dict(terms=data['terms'],ranges={}))
    require(set(coeff)==set(marks),'最终标注和各组成环不匹配')
    nominal={}
    limits={}
    for key,row in marks.items():
        nominal[key],limits[key]=_value(row)
    interval=spread(coeff,limits)
    result=dict(basis=basis,nominal=fmt(sum(k*nominal[n] for n,k in coeff.items())),
                coefficients={n:fmt(k) for n,k in coeff.items()},
                ranges={n:pair(v) for n,v in limits.items()},closed=pair(interval),
                component_extremes=_endpoints(coeff,limits),released=False,approved=False)
    target=None
    if 'target' in data:
        require(not {'minimum','maximum'}.intersection(data),'目标上下限重复')
        target=bounds(data['target'])
        result.update(margins(interval,target),target=pair(target))
    elif 'maximum' in data or 'minimum' in data:
        require(not ('maximum' in data and 'minimum' in data),'双向要求请给目标范围')
        low='minimum' in data
        name='minimum' if low else 'maximum'
        bound=number(data[name])
        margin=interval[0]-bound if low else bound-interval[1]
        result.update({name:fmt(bound),'margin':fmt(margin),'feasible':margin>=0})
    if 'rss' in data:
        result['rss']=_rss(data['rss'],coeff,limits,target)
    result['status']='hold' if result.get('feasible') is False else 'review_only'
    return result
