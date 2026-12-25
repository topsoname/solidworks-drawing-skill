"""Ideal centered crank pin in a straight radial slot. Distances in mm.

The pivot-to-crank-center line defines the lever's central attitude. The
roller's axial coordinate has a separate positive sense, chosen by the
caller. All end distances are to physical limits, not semicircle centers.
"""
from fractions import Fraction
from cmath import phase, rect
from math import asin, degrees, pi, radians, sqrt
from projection_intervals import number, xy


def _positive(a):
    x=number(a)
    if x<=0:raise ValueError('长度须为正')
    return x


def _fraction(x):
    return Fraction(str(x))


def _interval(p):
    if not isinstance(p,list) or len(p)!=2:raise ValueError('按同一轴向列出两端')
    for x in p:number(x)
    a,b=map(_fraction,p)
    if a>=b:raise ValueError('端面须按轴向正序给出')
    return a,b


def _roller(q,slot,diameter):
    """Find positions consistent with both stops and full slot engagement."""
    keys={'stops_mm','plate_mm','length_mm','lip_mm','lip_diameter_mm'}
    if not isinstance(q,dict) or not keys<=set(q)<=keys|{'min_float_mm','flange'}:
        raise ValueError('按滚套轴向检查两止挡、槽板及凸缘')
    a,b=_interval(q['stops_mm'])
    c,d=_interval(q['plate_mm'])
    names=('length_mm','lip_mm','lip_diameter_mm')
    for name in names:_positive(q[name])
    length,lip,outer=(_fraction(q[k]) for k in names)
    if not (a<=c<d<=b and length>lip and outer>_fraction(diameter)):
        raise ValueError('检查滚套端面、凸缘及槽板与两止挡的相对位置')
    if outer<=_fraction(slot):
        return dict(issues=['flange_fits_slot_check_stop'])
    claim=q.get('flange')
    if 'flange' in q and claim not in ('low','high'):
        raise ValueError('按轴向由小到大区分凸缘侧')
    minimum=None
    if 'min_float_mm' in q:
        if number(q['min_float_mm'])<0:raise ValueError('活动量下限须非负')
        minimum=Fraction(str(q['min_float_mm']))
    rows={}
    for side,u,v in [('low',lip,length),('high',0,length-lip)]:
        # Running surface [x+u,x+v] has to cover [c,d]. Neither flange
        # nor bare end may extend through an axial stop.
        lo=max(a,d-v)
        hi=min(b-length,c-u)
        if lo>hi:
            rows[side]=dict(status='shortfall',shortfall_mm=float(lo-hi))
            continue
        fits=minimum is None or hi-lo>=minimum
        rows[side]=dict(status='fits' if fits else 'too_little_float',
                        origin_range_mm=[float(lo),float(hi)],float_mm=float(hi-lo),
                        low_stop_seated=lo==a,high_stop_seated=hi==b-length,
                        nominally_trapped=hi==lo)
    allowed=[k for k in rows if rows[k]['status']=='fits']
    result=dict(issues=[],alternatives=rows,possible=allowed)
    if not allowed:result['issues'].append('roller_no_orientation')
    elif len(allowed)>1:result['issues'].append('roller_orientation_open')
    else:result['flange']=allowed[0]
    if minimum is None and any(rows[k]['nominally_trapped'] for k in allowed):
        result['issues'].append('roller_float_requirement_missing')
    if claim and claim not in allowed:result['issues'].append('roller_side_conflict')
    return result


def _slot(q,lo,hi):
    keys={'ends_mm','width_mm','diameter_mm'}
    if not isinstance(q,dict) or not keys<=set(q)<=keys|{'roller'}:
        raise ValueError('给出直槽内净端点、槽宽和销或滚套工作直径')
    start,end=_interval(q['ends_mm'])
    width=_positive(q['width_mm'])
    diameter=_positive(q['diameter_mm'])
    if start<0:raise ValueError('直槽按从摆杆支点向外的距离给出')
    a,b=lo-diameter/2-float(start),float(end)-hi-diameter/2
    eps=1.e-10
    out=dict(issues=[],end_gaps_mm=[a,b],diametral_gap_mm=width-diameter)
    if a<-eps:out['issues'].append('slot_near_end_interference')
    if b<-eps:out['issues'].append('slot_far_end_interference')
    if abs(a)<=eps or abs(b)<=eps:out['issues'].append('slot_end_touch')
    if width<diameter:out['issues'].append('slot_too_narrow')
    elif width>diameter:out['ideal_centered_path']=True
    if 'roller' in q:
        rec=out['roller']=_roller(q['roller'],width,diameter)
        out['issues']+=rec['issues']
    return out


def _c(p):
    return complex(*xy(p))


def _point(x):
    return [number(x.real),number(x.imag)]


def _pose(q,out,pivot,drive,radius,offset):
    if not isinstance(q,dict) or not {'crank_deg','rpm'}<=set(q)<={'crank_deg','rpm','slider'}:
        raise ValueError('瞬时位形给出相对正横轴的有向曲柄角和有向恒转速')
    arm=rect(radius,radians(number(q['crank_deg'])%360))
    omega=number(q['rpm'])*pi/30
    b=drive-pivot+arm
    w=1j*omega*arm/b
    speed=w.imag
    dw=-omega*omega*arm/b-w*w
    accel=dw.imag
    data=out['pose']=dict(pin_mm=_point(pivot+b),lever_deg=degrees(phase(b)),
        lever_rad_s=number(speed),lever_rad_s2=number(accel),
        sliding_mm_s=number(w.real*abs(b)),station_mm=abs(b),
        sliding_mm_s2=number((dw.real+w.real**2)*abs(b)))
    if offset is None:
        if 'slider' in q:raise ValueError('计算滑枕前指定与摆杆相连的点')
        return
    x=b/abs(b)*offset
    v=1j*speed*x
    a=(1j*accel-speed**2)*x
    data.update(tip_mm=_point(pivot+x),tip_mm_s=_point(v),tip_mm_s2=_point(a))
    if 'slider' not in q:return
    info=q['slider']
    if not isinstance(info,dict) or set(info)!={'guide','branch','rod_mm'}:
        raise ValueError('给出滑枕轴线、实际装配分支和连杆长度')
    sign=info['branch']
    guide=info['guide']
    if type(sign)!=int or sign not in (-1,1) or not isinstance(guide,list) or len(guide)!=2:
        raise ValueError('按已知装配确定沿导轨两点方向的正负支')
    origin,end=map(_c,guide)
    if origin==end:raise ValueError('导向线须有两个不同点')
    direction=(end-origin)/abs(end-origin)
    u=(pivot+x-origin)/direction
    v/=direction
    a/=direction
    rod=_positive(info['rod_mm'])
    if abs(u.imag)>=rod-1.e-10:
        out['issues'].append('slider_unreachable' if abs(u.imag)>rod+1.e-10 else 'slider_toggle')
        return
    dx=sign*sqrt((rod-u.imag)*(rod+u.imag))
    t=u.real+dx
    vt=v.real-u.imag*v.imag/dx
    at=a.real-(v.imag*v.imag+u.imag*a.imag)/dx-(u.imag*v.imag)**2/dx**3
    data.update(slider_mm=_point(origin+direction*t),slider_mm_s=number(vt),
                slider_mm_s2=number(at),rod_rad_s=number(-v.imag/dx))


def evaluate(item):
    required={'pivot','drive','radius_mm'}
    if not required<=set(item)<=required|{'kind','id','tip_mm','slot','pose'}:
        raise ValueError('须给出槽杆支点、驱动中心及曲柄半径')
    pivot,drive=_c(item['pivot']),_c(item['drive'])
    d=_positive(abs(drive-pivot))
    r=_positive(item['radius_mm'])
    offset=None
    if 'tip_mm' in item:
        offset=number(item['tip_mm'])
        if offset==0:raise ValueError('摆杆端点不得与支点重合')
    lo,hi=abs(d-r),number(d+r)
    out=dict(issues=[],spacing_mm=d,pin_stations_mm=[lo,hi])
    if 'slot' in item:
        out['slot']=_slot(item['slot'],lo,hi)
        out['issues'].extend(out['slot']['issues'])
    if lo<=1.e-11*hi:
        out.update(mode='singular')
        out['issues'].append('pin_at_pivot')
        return out
    if d>r:
        theta=asin(r/d)
        phi=phase(drive-pivot)
        out.update(mode='rocking',half_swing_deg=degrees(theta),
                   limits_deg=[degrees(phi-theta),degrees(phi+theta)],
                   drive_arcs_deg=[180+2*degrees(theta),180-2*degrees(theta)],
                   constant_speed_time_ratio=(pi+2*theta)/(pi-2*theta))
        if offset is not None:
            out.update(tip_chord_mm=number(2*abs(offset)*(r/d)),
                       limit_tips_mm=[_point(pivot+rect(offset,angle)) for angle in (phi-theta,phi+theta)])
    else:out.update(mode='rotating')
    if 'pose' in item:_pose(item['pose'],out,pivot,drive,r,offset)
    return out
