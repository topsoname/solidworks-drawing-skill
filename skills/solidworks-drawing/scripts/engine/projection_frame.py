"""Register an auxiliary projection in the original 3D model frame.

A normal alone fixes the viewing direction, not the roll of the drawing.
For a primary auxiliary view the true hinge in the parent fixes that roll.
"""
from math import atan2, degrees, hypot, isfinite, remainder
from projection_intervals import number

# Model directions for right, up and toward the observer, signed 1-based.
AXES={'F':(1,3,-2),'B':(-1,3,2),'R':(2,3,1),'L':(-2,3,-1),
      'U':(1,2,3),'D':(1,-2,-3)}


def _basis(axis):
    return tuple(1. if axis==k else -1. if axis==-k else 0. for k in (1,2,3))


_STANDARD={v:tuple(map(_basis,a)) for v,a in AXES.items()}


def basis(value):
    """Internal camera is a basic-view key or a validated orthonormal triple."""
    return _STANDARD[value] if isinstance(value,str) else value


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def _unit(v):
    if not isinstance(v,(tuple,list)) or len(v)!=3:raise ValueError('方向需要三个分量')
    v=tuple(map(number,v))
    n=hypot(*v)
    if n<1.e-12 or not isfinite(n):raise ValueError('方向无效')
    return tuple(x/n for x in v)


def _cross(a,b):
    return _unit([a[i-2]*b[i-1]-a[i-1]*b[i-2] for i in range(3)])


def _angle(p,x,y):
    return atan2(dot(p,y),dot(p,x))


def aligned_basis(parent,eye):
    """Rotate about the actual common hinge. Parent may itself be auxiliary."""
    eye=_unit(eye)
    pr,pu,pn=basis(parent)
    if abs(dot(eye,pn))>1.e-8:raise ValueError('投影箭头未落在指定母视图平面内')
    h=_cross(eye,pn)
    k=_cross(eye,h)
    x,y=dot(h,pr),dot(h,pu)
    right=_unit([x*a-y*b for a,b in zip(h,k)])
    up=_cross(eye,right)
    return (_cross(up,eye),up,eye),h


def register(name,options):
    """Return a camera and a printable record. Never silently replace a principal view."""
    if not isinstance(options,dict):raise ValueError('视图核对参数有误')
    if name in AXES:
        if 'frame' in options:raise ValueError('基本视图不能另指定方向')
        return name,None
    f=options.get('frame')
    if (not isinstance(name,str) or not name.strip() or name!=name.strip() or
            not isinstance(f,dict) or 'eye' not in f or
            set(f)-{'eye','right','parent','shown_rotation_deg','rotation_decimals'}):
        raise ValueError('视图应为 U、F、R、L、B、D 或具备 frame 的另名辅助视图')
    if set(options)&{'layers','sections','facets'}:
        raise ValueError('辅助视图只核对轮廓、线型和指定视线，体积分层和剖切需另给基本视图')
    decimals=f.get('rotation_decimals')
    if 'rotation_decimals' in f and (type(decimals)!=int or not 0<=decimals<=6 or 'shown_rotation_deg' not in f):
        raise ValueError('给已标转角及其实际显示的小数位数，允许整数至六位小数')
    eye=_unit(f['eye'])
    record={}
    if 'parent' in f:
        p=f['parent']
        if not isinstance(p,str) or p not in AXES:raise ValueError('辅助视图的母图须为基本视图')
        pr,pu,pn=basis(p)
        (aligned,_,_),h=aligned_basis(p,eye)
        record.update(parent=p,arrow_in_parent=[-dot(eye,pr),-dot(eye,pu)])
    elif 'right' not in f or 'shown_rotation_deg' in f:
        raise ValueError('无母图时须给右向，且无法比较相对母图的转角')
    right=_unit(f['right']) if 'right' in f else aligned
    if abs(dot(right,eye))>1.e-8:raise ValueError('辅助视图右向不垂直于观察方向')
    up=_cross(eye,right)
    right=_cross(up,eye)
    if 'parent' in f:
        roll=remainder(degrees(_angle(h,right,up)-_angle(h,pr,pu)),360.)
        if abs(roll)<1.e-8:roll=0.
        record.update(rotation_deg=roll,rotation_mark=bool(roll))
        if 'shown_rotation_deg' in f:
            shown=number(f['shown_rotation_deg'])
            err=1.e-6
            if decimals is not None:
                if abs(shown-round(shown,decimals))>1.e-8:raise ValueError('转角与显示位数不符')
                err=.5*10**-decimals+1.e-9
                record['rotation_decimals']=decimals
            same_mark=bool(roll)==bool(remainder(shown,360.))
            ok=same_mark and abs(remainder(shown-roll,360.))<=err
            record.update(shown_rotation_deg=shown,status='agrees' if ok else 'disagrees')
    record.update(right=right,up=up,eye=eye)
    return (right,up,eye),record
