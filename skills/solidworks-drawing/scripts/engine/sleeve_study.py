"""Dimension a keyed sleeve from a named exercise, or keep candidate rules apart.

No design sizes, loads or fits are inferred. A course may prescribe an
additive outside diameter while another uses a dimensionless multiple.
The mating form has to be identified before picking a table.
"""
from math import isclose
from projection_intervals import number


def _positive(x):
    if not 0<number(x)<=100000:raise ValueError('练习图尺寸须为正毫米数')
    return number(x)


def _layout(profile,d):
    lapped=profile=='half_lap'
    if profile=='length_3_5':
        od,length=2*d+13,3.5*d
    else:
        od,length=2.5*d,(3.5 if lapped else 3)*d
    out=dict(style=profile,key='saddle' if lapped else 'sunk',od_mm=od,length_mm=length,
             bore_mm=(1.4 if lapped else 1)*d,shaft_mm=d,
             wall_mm=(od-(1.4 if lapped else 1)*d)/2,
             engagement_mm=(length-d)/2 if lapped else length/2)
    if lapped:out.update(overlap_mm=d,enlarged_length_mm=4.2*d)
    if profile!='length_3_5':out.update(taper_per_length=.01)
    return out


def evaluate(item):
    if set(item)-{'kind','id','exercise','joint','shaft_mm','style','key_run_mm',
                  'key_width_mm','key_height_mm','compare'}:
        raise ValueError('检查套筒联轴器练习字段')
    if item.get('exercise') is not True:return dict(issues=['study_only'])
    d=_positive(item['shaft_mm'])
    joint=item['joint']
    if joint not in ('butt','half_lap'):raise ValueError('按轴端是否相互搭接确认接头')
    allowed=('length_3','length_3_5') if joint=='butt' else ('half_lap',)
    if 'style' not in item and len(allowed)>1:
        return dict(issues=['sleeve_proportion_basis'],study_only=True,
                    options=[_layout(profile,d) for profile in allowed])
    profile=item.get('style',allowed[0])
    if profile not in allowed:return dict(issues=['sleeve_joint_profile'])
    result=_layout(profile,d)
    issues=[]
    result.update(issues=issues,study_only=True)
    if 'key_run_mm' in item:
        length=_positive(item['key_run_mm'])
        if 'taper_per_length' in result:
            result['key_rise_mm']=length*result['taper_per_length']
        else:issues.append('key_slope_not_given')
    if 'key_width_mm' in item:
        width=_positive(item['key_width_mm'])
        if width>=result['bore_mm']:issues.append('key_width_outside_bore')
    if 'key_height_mm' in item:
        h=_positive(item['key_height_mm'])
        if h<=result.get('key_rise_mm',0):issues.append('key_taper_exceeds_height')
        if result['key']=='saddle' and h>=result['wall_mm']:
            issues.append('saddle_key_exceeds_wall')
    if 'compare' in item:
        data=item['compare']
        fields={k for k in result if k.endswith('_mm')}|{'key'}
        if not isinstance(data,dict) or not data or set(data)-fields:
            raise ValueError('只核对已独立确定的轴端、轮毂与键尺寸')
        for k,v in data.items():
            if k=='key':
                if v not in ('sunk','saddle'):raise ValueError('应判明嵌入轴槽还是骑在轴面')
                if v!=result[k]:issues.append('wrong_key_seat')
            elif not isclose(number(v),result[k],abs_tol=1.e-8,rel_tol=1.e-12):
                issues.append('sleeve_mismatch:'+k)
    return result
