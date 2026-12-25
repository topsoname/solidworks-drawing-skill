"""Measure a broken line in two registered projections of a practice sheet.

Calibration of the scan (paper mm per coordinate) and the printed scale
(paper to object) are distinct. Do not convert an unlabeled numerator to
a named unit without evidence from the question.
"""
from math import dist,fsum,sqrt
from projector_marks import registered
import re
from drawing_scale import _read
from folded_projection import _allowed,_frame,_point
from projection_intervals import number

_MM={'mm':1,'cm':10,'m':1000,'km':1000000}
_TOKEN=r'([0-9]+(?:[.][0-9]+)?)\s*(mm|cm|km|m)?'
_SCALE=re.compile(r'\s*'+_TOKEN+r'\s*[:：∶]\s*'+_TOKEN+r'\s*',re.I)


def _scales(text):
    if not isinstance(text,str)or len(text)>60:raise ValueError('比例须来自题面')
    m=_SCALE.fullmatch(text.lower())
    if not m:raise ValueError('比例为无量纲比值或同一量纲的两项长度')
    a,u,b,v=m.groups()
    factor=1/_read(a+':'+b)
    if bool(u)==bool(v):
        return [(u or '',v or '',factor*_MM.get(v,1)/_MM.get(u,1))],False
    # Two common readings only, never infer a winner from the answer key.
    missing=u or v
    trials=[(u or k,v or k)for k in dict.fromkeys((missing,'mm'))]
    return [(a,b,factor*_MM[b]/_MM[a])for a,b in trials],True


@registered
def evaluate(item):
    _allowed(item,('id','kind','points','order','axis','y_down','measure_print',
                   'paper_mm_per_unit','scale','output_unit','coordinate_error','decimals'))
    if item.get('measure_print') is not True:raise ValueError('仅限明确按图量取的练习')
    scale=number(item.get('paper_mm_per_unit'))
    unit=item.get('output_unit')
    e=number(item.get('coordinate_error'))
    digits=item.get('decimals',2)
    if (min(e,scale)<=0 or not isinstance(unit,str) or unit not in _MM or
            type(digits)!=int or not 0<=digits<=8):
        raise ValueError('核对纸面校准、读数误差、输出单位与小数位')
    scales,ambiguous=_scales(item.get('scale'))
    order=item.get('order')
    pts=item.get('points')
    if (not isinstance(order,list) or not 2<=len(order)<=256 or not isinstance(pts,dict)
            or not all(isinstance(k,str)and k and k.strip()==k for k in order) or set(pts)!=set(order)
            or any(a==b for a,b in zip(order,order[1:]))):
        raise ValueError('按路径依次给出已配准端点，不能跳过折点')
    for p in pts.values():_allowed(p,('front','plan'))
    q={k:item[k]for k in ('axis','y_down','points')if k in item}
    q.update(mm_per_unit=scale)
    # Absolute distance to a datum does not affect a broken line. Read
    # directly without assigning quadrants for points close to the fold.
    read=_frame(q,2*e*scale)
    xyz={}
    issues=[]
    for key,point in pts.items():
        loc,why=_point(point,read,2*e*scale)
        if why=='misaligned':issues.append(key+':misaligned')
        else:xyz[key]=loc['xyz_mm']
    out=dict(issues=issues,readings=[],source='measured_exercise',unit=unit)
    if issues:return out
    parts=[dist(xyz[a],xyz[b])for a,b in zip(order,order[1:])]
    allowance=2*sqrt(3)*scale*e
    if min(parts)<=allowance:
        issues.append('unresolved_station')
        return out
    total=fsum(parts)
    error=allowance*len(parts)
    out.update(paper_true_segments_mm=parts,paper_true_total_mm=total)
    for a,b,k in scales:
        f=float(k)/_MM[unit]
        length=number(total*f)
        interval=[number((total-error)*f),number((total+error)*f)]
        out['readings'].append(dict(paper_unit=a,object_unit=b,
             ratio=[k.denominator,k.numerator],length=length,range=interval))
    if ambiguous:
        issues.append('incomplete_scale_units')
    else:
        rnd=round(length,digits)
        if max(abs(t-rnd)for t in interval)<.5*10**(-digits):out['exercise_value']=rnd
        else:issues.append('print_rounding_uncertain')
    return out
