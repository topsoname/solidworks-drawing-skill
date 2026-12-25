"""Transfer points from radial legs to a principal aligned view.

Input is in the end view, right and up positive, in unscaled model mm.
Only the named radial structure follows the rotation. Longitudinal ribs
are a lining exception. Background geometry needs a visibility check.
"""
from math import atan2, degrees, hypot
from projection_intervals import xy, number
from projection_frame import AXES
from axial_stack import _name


def _dot(u,v):return u[0]*v[0]+u[1]*v[1]
def _cross(u,v):return u[0]*v[1]-u[1]*v[0]
def _unit(p):
    d=hypot(*p)
    if d<1.e-10:raise ValueError('折转方向、箭头或半径为零')
    return p[0]/d,p[1]/d


def _project_axis(source,target):
    return tuple(int(a==target)-int(a==-target) for a in source[:2])


def _mapping(u,v):
    a=_dot(u,v)
    b=_cross(u,v)
    return degrees(atan2(b,a)),lambda p:(a*p[0]-b*p[1],b*p[0]+a*p[1])


def evaluate(item):
    if set(item)-{'id','kind','parent','view','centre','legs','features','resolution','section'}:
        raise ValueError('请核对转正视图参数')
    p,q=item['parent'],item['view']
    if p not in AXES or q not in AXES or abs(AXES[p][2])==abs(AXES[q][2]):
        raise ValueError('母图和目标视图须互相垂直')
    section=item['section']
    if type(section)!=bool:raise ValueError('需确认是旋转剖还是转正外观')
    origin=xy(item['centre'])
    eps=number(item.get('resolution',1.e-5))
    if eps<=0:raise ValueError('长度分辨率须为正')
    view_axis=_project_axis(AXES[p],-AXES[q][2])
    idx=0 if abs(AXES[q][1])==abs(AXES[p][2]) else 1
    shared=_project_axis(AXES[p],AXES[q][idx])
    def rel(pt):return tuple(x-y for x,y in zip(xy(pt),origin))
    legs=item['legs']
    if not isinstance(legs,dict) or (len(legs)!=2 if section else len(legs)<1):
        raise ValueError('旋转剖给两条半径及各自箭头，外观转正给需转动的支臂')
    r=dict(axis='xy'[idx],issues=[],legs={},features={})
    turns={}
    seen=set()
    for name,leg in legs.items():
        _name(name)
        if not isinstance(leg,dict) or set(leg)!=({'point','arrow'} if section else {'point'}):
            raise ValueError('须按题图逐段给射线上的点，剖切另给观察箭头方向')
        v=rel(leg['point'])
        if hypot(*v)<=2*eps:raise ValueError('切线或臂的方向无法分清')
        u=_unit(v)
        if section:
            arrow=_unit(xy(leg['arrow']))
            residual=abs(_dot(v,arrow))
            if residual>eps:r['issues'].append('arrow_not_normal:'+name)
            sign=1 if _cross(u,arrow)*_cross(shared,view_axis)>0 else -1
        else:
            if abs(_dot(v,shared))<=eps:
                r['issues'].append('select_turn_side:'+name)
                continue
            sign=1 if _dot(v,shared)>0 else -1
        a,turn=_mapping(u,tuple(sign*x for x in shared))
        if abs(_dot(v,shared))<=eps:r['issues'].append('right_angle_turn:'+name)
        if sign*_dot(v,shared)<-eps:r['issues'].append('check_arrow_sense:'+name)
        if section and sign in seen:r['issues'].append('legs_on_same_half')
        seen.add(sign)
        turns[name]=(u,turn)
        r['legs'][name]=dict(rotation_deg=a,side=sign)
    features=item['features']
    if not isinstance(features,dict) or not features:raise ValueError('需给出实际特征的站位')
    for name,t in features.items():
        _name(name)
        if not isinstance(t,dict) or set(t)-{'leg','point','shown_mm','role','hatched'}:
            raise ValueError('特征只给点位、所属半径和读回值')
        pt=rel(t['point'])
        kind=t.get('role','point')
        if kind not in ('point','bore','longitudinal_spoke','longitudinal_rib','web'):
            raise ValueError('仅明确的纵剖肋或辐条才可按相应约定核对')
        row=r['features'][name]=dict(projected_mm=_dot(pt,shared))
        if 'leg' in t:
            leg=_name(t['leg'])
            if leg not in legs:raise ValueError('引用未登记的半径')
            if leg not in turns:continue
            u,turn=turns[leg]
            if _dot(pt,u)<-eps or (kind!='point' and
                    (abs(_cross(u,pt))>eps or _dot(pt,u)<=eps)):
                r['issues'].append('feature_off_leg:'+name)
                continue
            station=_dot(turn(pt),shared)
            if section and kind!='point':
                row['hatched']=kind=='web'
        else:
            station=row['projected_mm']
            row['background']=True
        row['station_mm']=station
        if 'hatched' in t:
            if type(t['hatched'])!=bool or 'hatched' not in row:
                raise ValueError('仅核对已查明的剖切区域')
            if t['hatched']!=row['hatched']:r['issues'].append('lining:'+name)
        if 'shown_mm' in t and abs(number(t['shown_mm'])-station)>eps:
            r['issues'].append('station:'+name)
    r['usable']=not r['issues']
    return r
