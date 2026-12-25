"""Extreme transverse locating errors for a translational cylinder cross-section.

A diameter that sets the support and the measurement is sampled just once.
The fixture is rigid. Values concern position, not bending, roll, axis tilt
or form error. All limits are sizes in mm unless explicitly marked otherwise.
"""
from itertools import product as corners
from math import fsum,hypot,sin
from fit_standard import assess
from projection_intervals import number,xy
from section_scope import direction,product
from fixture_constraints import cross
from v_seat import _angle

EPS=1.e-9


def _nonnegative(x):
    if number(x)<0:raise ValueError('定位误差或分配量不能为负')
    return x


def _size(row,member,key,issues):
    if not isinstance(row,dict) or set(row)-{'nominal','fit','limits_mm'}:
        raise ValueError('给实际极限直径或公称直径和配合代号')
    explicit=xy(row['limits_mm']) if 'limits_mm' in row else None
    standard=None
    if 'fit' in row or 'nominal' in row:
        v=assess(row['nominal'],row['fit'])
        if member not in v or ('hole' in v and 'shaft' in v):
            raise ValueError('孔和轴需分开给出代号，注意大小写')
        standard=tuple(v[member]['sizes'])
    limits=explicit or standard
    if not limits or not 0<limits[0]<=limits[1]:raise ValueError('从小到大给实际正直径')
    if explicit and standard and any(abs(x-y)>EPS for x,y in zip(explicit,standard)):
        issues.append('fit_limits_conflict:'+key)
    return limits


def _transverse(v,axis):
    u=direction(v)
    if abs(product(u,axis))>EPS:raise ValueError('测量和位移应垂直轴线，轴向另按端面定位核算')
    return u


def _lift(item,axis,measure,issues):
    """Projection of centre displacement per unit radius above the virtual vertex."""
    if 'normals' in item:
        if 'up' in item or 'angle_deg' in item:raise ValueError('不可重复指定斜面')
        normals=item['normals']
        if not isinstance(normals,list) or len(normals) not in (1,2):raise ValueError('给一面或两面实际支承法向')
        first=_transverse(normals[0],axis)
        if len(normals)==1:
            if hypot(*cross(first,measure))>EPS:
                issues.append('direction_not_supported')
                return None
            return product(first,measure)
        second=_transverse(normals[1],axis)
        if hypot(*cross(first,second))<1.e-6:raise ValueError('两个支承方向应独立')
        # n1.u == n2.u == r.  Avoid cancellation for narrow openings.
        bisector=direction([a+b for a,b in zip(first,second)])
        return product(bisector,measure)/product(bisector,first)
    return product(_transverse(item['up'],axis),measure)/sin(_angle(item['angle_deg']))


def _project(item,axis,measure,bore,issues,out):
    spindle=_size(item['pin'],'shaft','pin',issues)
    lo,hi=bore[0]-spindle[1],bore[1]-spindle[0]
    out.update(clearance_mm=[lo,hi],pin_mm=spindle)
    if lo<-EPS:
        issues.append('not_a_clearance_fit')
        return None,None
    state=item.get('contact','unknown')
    if state in ('unknown','free'):
        if 'shift_direction' in item:raise ValueError('证实单向落座时需明确是否总是贴紧')
        if state=='unknown':issues.append('contact_unknown')
        factors=(-1.,1.)
    elif state in ('seated','one_side_bound'):
        k=product(_transverse(item['shift_direction'],axis),measure)
        factors=(k,) if state=='seated' else (0.,k)
    else:raise ValueError('确认心轴接触状态或标为 unknown')
    out.update(contact=state,radial_clearance_mm=[lo/2,hi/2])
    return spindle,factors


def _snapshot(d,p,k,w,s,e):
    # d and p vary together only through the radial gap. If w is omitted the
    # referenced radius and the locating radius are physically identical.
    c=(d-p)*k/2
    b=d if w is None else w
    return dict(support_mm=d,pin_mm=p,other_mm=w,projection=k,axis_mm=c,
                eccentricity_mm=e,value_mm=fsum([c,s*b/2,e]))


def _band(points,field):
    values=[p[field] for p in points]
    return [min(values),max(values)]


def evaluate(item):
    """Bound a datum position along one specified direction at the measured station."""
    keys={'id','kind','axis','measure','support','reference','other','coax_diameter_mm',
          'allowance_mm','comparison_mm','comparison_step_mm'}
    mandrel='pin' in item
    keys.update({'pin','contact','shift_direction'} if mandrel else {'up','angle_deg','normals'})
    if set(item)-keys:raise ValueError('请核对定位方式、实际直径极限和被测方向')
    axis=direction(item['axis'])
    measure=_transverse(item['measure'],axis)
    label=item['reference']
    if label not in ('center','positive','negative'):
        raise ValueError('请确定量到轴心还是测量正向或负向的母线')
    s={'center':0.,'positive':1.,'negative':-1.}[label]
    issues=[]
    ds=_size(item['support'],'hole' if mandrel else 'shaft','support',issues)
    out=dict(issues=issues,reference=label,support_mm=ds,axis=axis,measure=measure,
             allowance_met=None,units='mm')
    if mandrel:
        pins,factors=_project(item,axis,measure,ds,issues,out)
        if factors is None:return out
    else:
        k=_lift(item,axis,measure,issues)
        if k is None:return out
        pins,factors=(0.,),(k,)
    other=(None,)
    if 'other' in item:
        if s==0:raise ValueError('另一轴心只需给定同轴度直径范围，无需另一外径')
        other=_size(item['other'],'shaft','other',issues)
        out['other_mm']=other
        if 'coax_diameter_mm' not in item:issues.append('axis_relation_unknown')
    elif s and 'coax_diameter_mm' in item:
        raise ValueError('同一柱面的母线与本身轴线共用直径。若为另一外圆，须给 other')
    radial=_nonnegative(item.get('coax_diameter_mm',0.))/2
    pts=[_snapshot(d,p,f,w,s,e)
         for d,p,f,w,e in corners(ds,pins,factors,other,(-radial,radial))]
    lo=min(pts,key=lambda x:x['value_mm'])
    hi=max(pts,key=lambda x:x['value_mm'])
    limits=_band(pts,'value_mm')
    spread=number(limits[1]-limits[0])
    if spread<1.e-12:spread=0.
    low,high=_band(pts,'axis_mm')
    if not mandrel:
        for p in (lo,hi):p.pop('pin_mm',None)
    out.update(position_mm=limits,variation_mm=spread,at_min=lo,at_max=hi,
               center_position_mm=[low,high],center_variation_mm=high-low)
    if mandrel:out['max_projected_center_shift_mm']=max(abs(low),abs(high))
    if 'allowance_mm' in item:
        allowance=_nonnegative(item['allowance_mm'])
        out['allowance_mm']=allowance
        if not issues:
            out['allowance_met']=spread<=allowance+EPS
            if not out['allowance_met']:issues.append('locating_allowance_exceeded')
    if 'comparison_step_mm' in item and 'comparison_mm' not in item:
        raise ValueError('给出需要比对的定位极差')
    if 'comparison_mm' in item:
        given=_nonnegative(item['comparison_mm'])
        step=_nonnegative(item.get('comparison_step_mm',0.))
        if abs(spread-given)>EPS+step/2:issues.append('variation_conflict')
    if issues:out['allowance_met']=None if 'locating_allowance_exceeded' not in issues else False
    return out
