"""Radial stack of a straight parallel key, in mm.

Separate axis-to-face distances, direct slot depths and dimensions from
the opposite generator. Bounds are independent, inclusive size limits.
Do not interpret a corner radius as an axial or radial slot depth.
"""
from axial_stack import _q, _value


def _interval(x):
    if not isinstance(x,list):x=[x,x]
    if len(x)!=2:raise ValueError('实际尺寸或一对上下限')
    low,high=map(_q,x)
    if not 0<low<=high:raise ValueError('须给有序正尺寸')
    return low,high


def _minus(a,b):
    return a[0]-b[1],a[1]-b[0]


def _plus(a,b):
    return a[0]+b[0],a[1]+b[1]


def _mm(a):
    return list(map(_value,a))


def _seat(record,shaft):
    if not isinstance(record,dict) or 'diameter' not in record:
        raise ValueError('分别给出工作段轴径和孔径')
    if set(record)-{'diameter','depth','over','radial','corner_radius'}:
        raise ValueError('未识别的槽尺寸')
    dia=_interval(record['diameter'])
    radius=tuple(x/2 for x in dia)
    if 'corner_radius' in record:_interval(record['corner_radius'])
    which=set(record)&{'depth','over','radial'}
    if len(which)>1:raise ValueError('仅输入实际控制槽深的一个尺寸，派生尺寸单独复算')
    if not which:return radius,None,None
    name=which.pop()
    a=_interval(record[name])
    if name=='depth':
        depth=a
        radial=_minus(radius,a) if shaft else _plus(radius,a)
    elif name=='over':
        # D - t1 or D + t2. D is the *same* dimension on both sides
        # of the equation. Eliminate it symbolically before bounding.
        radial=_minus(a,radius)
        depth=_minus(dia,a) if shaft else _minus(a,dia)
    else:
        radial=a
        depth=_minus(radius,a) if shaft else _minus(a,radius)
    if radial[0]<=0 or depth[0]<=0:raise ValueError('槽底与直径或基准方向矛盾，核对深度起点')
    return radius,radial,depth


def evaluate(item):
    if set(item)-{'id','kind','height','shaft','hub','coaxial','on_floor','clearance'}:
        raise ValueError('普通平键复算字段无效')
    for field in ('coaxial','on_floor'):
        if field in item and type(item[field]) is not bool:raise ValueError('位置条件须为布尔值')
    h=_interval(item['height'])
    s,f,t1=_seat(item['shaft'],True)
    b,r,t2=_seat(item['hub'],False)
    target=_interval(item['clearance']) if 'clearance' in item else None
    issues=[]
    out=dict(issues=issues)
    if f:
        out.update(floor_radius_mm=_mm(f),shaft_depth_mm=_mm(t1))
    else:issues.append('confirm_shaft_depth')
    if r:
        out.update(roof_radius_mm=_mm(r),hub_depth_mm=_mm(t2))
    else:issues.append('confirm_hub_depth')
    if not item.get('coaxial'):issues.append('confirm_concentricity')
    if not item.get('on_floor'):issues.append('confirm_key_seating')
    if not item.get('coaxial') or not item.get('on_floor'):return out
    if not f:
        if r:
            # A strict lower bound only. It is not a design value.
            out['shaft_depth_must_exceed_mm']=_value(s[1]+h[1]-r[0])
        return out
    top=_plus(f,h)
    out.update(key_top_mm=_mm(top))
    if _minus(top,b)[0]<=0 or _minus(h,t1)[0]<=0:
        issues.append('confirm_radial_engagement')
    if not r:
        out['hub_depth_must_exceed_mm']=_value(top[1]-b[0])
        return out
    gap=_minus(r,top)
    out['top_gap_mm']=_mm(gap)
    if gap[1]<0:issues.append('key_interference')
    elif gap[1]==0:issues.append('key_no_clearance')
    elif gap[0]<=0:issues.append('key_possible_contact')
    if target and (gap[0]<target[0] or gap[1]>target[1]):
        issues.append('key_gap_outside_limits')
    return out
