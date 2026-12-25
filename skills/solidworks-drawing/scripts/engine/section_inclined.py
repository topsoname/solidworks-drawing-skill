"""Full sections normal to a principal parent, through two picked projections.

Use a proper rigid change of basis. A full projected silhouette alone
does not say which side was removed or which surfaces are cut material.
"""
from math import dist, hypot, isfinite
from projection_frame import AXES,basis,dot,_cross,_unit,register
from projection_intervals import xy,number
from section_planes import _bounds,sections


def _direction(p):
    x,y=xy(p)
    length=hypot(x,y)
    if length<1.e-9 or not isfinite(length):
        raise ValueError('斜剖方向退化')
    return x/length,y/length


def frame(parent,through,arrows,orient=None):
    """Preserve the common hinge. Reversing the picks cannot mirror a view."""
    if (not isinstance(parent,str) or parent not in AXES
            or not isinstance(through,list) or len(through)!=2
            or not isinstance(arrows,list) or len(arrows)!=2
            or orient not in (None,'horizontal','vertical')):
        raise ValueError('用母图中剖切线上的两个点及两端视向确定单一斜剖面')
    a,b=map(xy,through)
    h=_direction([x-y for x,y in zip(b,a)])
    if min(map(abs,h))<1.e-8:
        raise ValueError('与基本方向平行的全剖直接指定基本视向和位置')
    vertical=abs(h[1])>abs(h[0]) if orient is None else orient=='vertical'
    if h[int(vertical)]<0:h=tuple(-x for x in h)
    directions=list(map(_direction,arrows))
    dx,dy=h[1],-h[0]
    if dot(directions[0],(dx,dy))<0:dx,dy=-dx,-dy
    if any(dist((dx,dy),d)>1.e-7 for d in directions):
        raise ValueError('斜剖两端的投射箭头须同向并垂直于剖切线')
    pr,pu,_=basis(parent)
    def world(x,y):return tuple(x*r+y*u for r,u in zip(pr,pu))
    sight=world(dx,dy)
    eye=tuple(-q for q in sight)
    along=world(*h)
    right=_cross(along,eye) if vertical else along
    (_,up,_),rec=register('cut',dict(frame=dict(parent=parent,eye=eye,right=right)))
    at=dot((dx,dy),a)
    if not isfinite(at):raise ValueError('斜剖定位无效')
    # rec.rotation_deg is the turn *from the aligned image* to the local
    # horizontal/vertical image. In an unturned plot undo this rotation.
    return dict(parent=parent,through=[list(a),list(b)],trace_direction=h,
                sight=[dx,dy],station_mm=at,right=right,up=up,eye=eye,
                turned_to=orient,local_rotation_deg=rec['rotation_deg'],
                shown_rotation_deg=0. if orient is None else rec['rotation_deg'])


def _local(solid,frame):
    from OCP.gp import gp_Trsf
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    tr=gp_Trsf()
    tr.SetValues(*frame['right'],0.,*(-x for x in frame['eye']),0.,*frame['up'],0.)
    if tr.IsNegative() or abs(tr.ScaleFactor()-1)>1.e-10:
        raise ValueError('剖视坐标系出现镜像或缩放')
    return BRepBuilderAPI_Transform(solid,tr,True).Shape()


def _trace(local,frame):
    parent=frame['parent']
    h=frame['trace_direction']
    n=frame['sight']
    pr,pu,_=basis(parent)
    along=tuple(h[0]*x+h[1]*y for x,y in zip(pr,pu))
    # Project the body onto the actual trace. Using the original
    # axis-aligned box here can leave the arrows far from slender parts.
    index=0 if abs(dot(along,frame['right']))>.5 else 2
    limits=[p[index] for p in _bounds(local)]
    def mark(t,sign):
        return dict(at=[t*u+frame['station_mm']*v for u,v in zip(h,n)],
                    arrow=list(n),out=[sign*x for x in h])
    return dict(parent=parent,corner=None,marking='full',
                arms=[mark(min(limits),-1),mark(max(limits),1)])


def elliptic_rim(curve,view,a,b):
    """Signed parameters follow the wire, including the reverse side of holes."""
    from math import atan2,tau
    from projected_ellipse import canonical,point
    from section_planes import _uv,Unclear
    arc=curve.Ellipse()
    major,minor=arc.MajorRadius(),arc.MinorRadius()
    normal=dot(arc.Axis().Direction().Coord(),basis(view)[2])
    if (minor<=1.e-5 or major<=minor or abs(normal)<1.-1.e-9 or
            not 0<abs(b-a)<=tau+1.e-7):
        raise Unclear('截面椭圆方向或范围不确定')
    sign=1 if normal>0 else -1
    dx,dy=_uv(arc.XAxis().Direction().Coord(),view)
    phi,start=canonical(atan2(dy,dx),sign*a)
    edge=dict(center=_uv(arc.Location().Coord(),view),semi_major=major,semi_minor=minor,
              rotation_rad=phi,start_rad=start,sweep_rad=sign*(b-a))
    for t in (0,.25,.5,.75,1):
        actual=_uv(curve.Value(a+t*(b-a)).Coord(),view)
        if dist(point(edge,start+t*edge['sweep_rad']),actual)>1.e-6:
            raise Unclear('截面椭圆重投影不一致')
    return edge


def _ribs(rows,f):
    if not isinstance(rows,list) or not rows:raise ValueError('斜剖肋板清单有误')
    for row in rows:
        if not isinstance(row,dict) or set(row)!={'id','point','thickness_axis'}:
            raise ValueError('在原模型给出肋板代号、剖切面内部点和厚度方向')
        p=row['point']
        if (not isinstance(p,(tuple,list)) or len(p)!=3
                or abs(dot(tuple(map(number,p)),f['eye'])+f['station_mm'])>1.e-6):
            raise ValueError('肋板选点不在本次斜剖面内')
        n=_unit(row['thickness_axis'])
        if hypot(dot(n,f['right']),dot(n,f['up']))>1.e-8:
            raise ValueError('只有沿肋板纵向剖切才能省略该肋的剖面线')
        yield dict(id=row['id'],axis='Y',xy=[dot(p,f[k]) for k in ('right','up')])


def inspect(solid,request):
    """Return the cut frame, local body and ordinary, recheckable cut result."""
    must={'id','kind','parent','through','arrows'}
    if (not isinstance(request,dict) or not must<=set(request) or
            set(request)-must-{'turn_to','ribs','linework'} or request['kind']!='inclined'):
        raise ValueError('斜剖须指定代号、母图、两点和一对投射方向')
    f=frame(request['parent'],request['through'],request['arrows'],request.get('turn_to'))
    local=_local(solid,f)
    plan=dict(id=request['id'],kind='full',parent='U',at=f['station_mm'],
              linework=request.get('linework',{}))
    if 'ribs' in request:plan['ribs']=list(_ribs(request['ribs'],f))
    result,=sections(local,'F',[plan],ellipse_rims=True)
    result.update(kind='inclined',trace=_trace(local,f),frame=f)
    return local,result


def rotated_label(mid,y,key,rotation):
    """The letter sits next to the arrowhead. Arc height equals the cap height."""
    from section_sheet import _text
    sign=1 if rotation>0 else -1
    loc=mid+sign*7.5
    yield _text(mid-sign*4.2,y,key+'—'+key)
    yield (f'<g transform="translate({loc:.7f} {y+1.5:.7f}) scale({sign} 1)">'
           '<path d="M3 0A3 3 0 0 0 -2.83 -1" stroke-width=".3"/>'
           '<path d="M-3 0L-3.24 -1.75L-2.43 -1.55Z" stroke="none" fill="#142131"/></g>')
