"""Spur pinion and straight rack in mesh. Unwrapped angle, mm and degrees.

Positive rotation follows the right hand rule. The rack's positive travel
and the pinion-to-contact radius must be chosen independently of any answer.
This is a rolling constraint, not a check of working clearances or torque.
"""
from math import pi, sin, cos, isclose, radians
from projection_intervals import number
from section_scope import direction, product
from fixture_constraints import cross


def _positive(v):
    if number(v)<=0:raise ValueError('长度和最小显示单位应为正')
    return number(v)


def _sense(item):
    keys={'axis','radial','travel_dir'}
    if not keys.intersection(item):
        if 'lever' in item or 'limits' in item:raise ValueError('带方向的装配须确定三轴')
        return None
    if not keys<=set(item):raise ValueError('同时提供轴、指向啮合侧的半径及行程正向')
    axis,r,d=(direction(item[k]) for k in ('axis','radial','travel_dir'))
    sense=product(cross(axis,r),d)
    if abs(sense)<1.-1.e-10:raise ValueError('轴线、半径及直齿条的移动方向须正交')
    return 1 if sense>0 else -1


def _drive(item,out,sense):
    gain=(sense or 1)*out['per_turn_mm']/360
    lever=item.get('lever')
    delta=None
    if 'lever' in item:
        if (not isinstance(lever,dict) or set(lever)!={'change_deg','clamp'}
                or lever['clamp'] not in ('locked','reset','unknown')):
            raise ValueError('给出手柄累计转角和锁紧状态')
        delta=number(lever['change_deg'])
    angle=number(item['rotation_deg']) if 'rotation_deg' in item else None
    travel=number(item['travel_mm']) if 'travel_mm' in item else None
    if sense is None and any(x is not None and x<0 for x in (travel,angle)):
        raise ValueError('未给三方向时仅可计算非负行程及转角大小')
    if angle is None and travel is not None:angle=number(travel/gain)
    if delta is not None:
        if lever['clamp']=='locked':
            if angle is None:angle=delta
            elif not isclose(angle,delta,abs_tol=1.e-8):
                out['issues'].append('locked_lever_conflict')
        elif lever['clamp']=='unknown':
            out['issues'].append('clamp_state_unknown')
        elif angle is not None:
            out['lever_reindex_deg']=number(delta-angle)
    if angle is not None:
        dx=number(gain*angle)
        out.update(rotation_deg=angle,turns=angle/360,travel_mm=dx)
        if travel is not None and not isclose(dx,travel,abs_tol=1.e-9):
            out['issues'].append('rolling_motion_conflict')
    elif delta is not None:
        out['issues'].append('rack_travel_not_determined')
    if 'limits' in item:
        limits=item['limits']
        if not isinstance(limits,dict) or set(limits)!={'start_mm','low_mm','high_mm'}:
            raise ValueError('给出同一测量基准下的起点和两端行程界限')
        x,lo,hi=(number(limits[k]) for k in ('start_mm','low_mm','high_mm'))
        if lo>hi:raise ValueError('行程下限大于上限')
        ends=sorted(number((p-x)/gain) for p in (lo,hi))
        out['available_rotation_deg']=ends
        if not lo<=x<=hi:out['issues'].append('rack_start_outside')
        if angle is not None:
            end=out['end_mm']=number(x+dx)
            if not lo-1.e-9<=end<=hi+1.e-9:out['issues'].append('rack_end_outside')


def _span(item,out):
    g=item['spacing']
    if not isinstance(g,dict) or not {'intervals'}<=set(g)<={'intervals','pitch_mm',
            'span_mm','display_step_mm','centers'}:
        raise ValueError('按节距的实际间隔数核对标注')
    n=g['intervals']
    if type(n)!=int or n<1:raise ValueError('节距间隔数须为正整数')
    if 'centers' in g:
        if type(g['centers'])!=int or g['centers']<2:raise ValueError('需有至少两处同相位中心')
        if g['centers']!=n+1:out['issues'].append('rack_interval_count')
    step=_positive(g['display_step_mm']) if 'display_step_mm' in g else 0.
    pitch=out['circular_pitch_mm']
    length=out['span_mm']=number(n*pitch)
    if 'pitch_mm' in g:
        written=_positive(g['pitch_mm'])
        if abs(pitch-written)>step/2+1.e-10:out['issues'].append('rack_pitch_mismatch')
    if 'span_mm' in g:
        marked=_positive(g['span_mm'])
        out['span_delta_mm']=marked-length
        if abs(marked-length)>step/2+1.e-10:
            repeated=('pitch_mm' in g and
                      isclose(written*n,marked,rel_tol=1.e-12,abs_tol=1.e-10) and
                      abs(pitch-written)<=step/2+1.e-10)
            out['issues'].append('repeated_rounded_pitch' if repeated else 'rack_span_mismatch')


def evaluate(item):
    allowed={'id','kind','profile','module_mm','tip_diameter_mm','teeth','axis','radial',
             'travel_dir','height_to_pitch_mm','spacing','lever','travel_mm','rotation_deg',
             'limits','rpm'}
    if set(item)-allowed:raise ValueError('核对齿轮与齿条传动的输入项')
    if item.get('profile')!='standard_spur_rack_20':
        return dict(issues=['rack_profile_unconfirmed'])
    z=item['teeth']
    if type(z)!=int or z<3:raise ValueError('齿数须为整数并有正的名义齿根直径')
    if 'module_mm' in item:
        m=_positive(item['module_mm'])
    elif 'tip_diameter_mm' in item:
        m=_positive(_positive(item['tip_diameter_mm'])/(z+2))
    else:raise ValueError('给出标准齿轮的模数或已确认的齿顶圆直径')
    d=_positive(z*m)
    sense=_sense(item)
    out=dict(issues=[],teeth=z,module_mm=m,direction_known=sense is not None,
             pitch_diameter_mm=d,tip_diameter_mm=number((z+2)*m),
             root_diameter_mm=(z-2.5)*m,base_diameter_mm=d*cos(pi/9),
             circular_pitch_mm=number(pi*m),per_turn_mm=_positive(pi*d),one_pitch_deg=360/z)
    if sense is not None:out['direction_sign']=sense
    if 'tip_diameter_mm' in item and not isclose(_positive(item['tip_diameter_mm']),
            out['tip_diameter_mm'],rel_tol=1.e-12):
        out['issues'].append('rack_tip_conflict')
    if z*sin(pi/9)**2<2:out['issues'].append('gear_review_undercut')
    if 'height_to_pitch_mm' in item:
        out['center_height_mm']=number(number(item['height_to_pitch_mm'])+d/2)
    if 'rpm' in item:
        rpm=number(item['rpm'])
        if sense is None and rpm<0:raise ValueError('负转速须指定方向')
        out['speed_mm_min']=number(rpm*(sense or 1)*out['per_turn_mm'])
    if 'spacing' in item:_span(item,out)
    _drive(item,out,sense)
    return out
