"""Unsectioned external C dimensions. Check the cone generator and its true rim."""
from math import dist,isclose,isfinite,pi,sqrt

from process_chain import require
from process_rough_stations import _project

_TOL=.0002


def outlined(record):
    return any(r[0]=='silhouette' for r in record['targets'])


def _values(v,n):
    return (isinstance(v,(list,tuple)) and len(v)==n and
            all(type(k) in (int,float) and isfinite(k) for k in v))


def _near(p,q):
    return _values(p,len(q)) and dist(p,q)<_TOL


def _axis(vector):
    require(_values(vector,3),'缺少圆边真实轴线')
    i=max(range(3),key=lambda j:abs(vector[j]))
    require(abs(abs(vector[i])-1)<1.e-7 and all(abs(x)<1.e-7 for j,x in enumerate(vector)if j!=i),
            '需要与主轴同向的圆边')
    return i


def projected(record,mat):
    """Verify a complete circle on the small end and a real, unforeshortened generatrix."""
    require(mat and len(mat)>=13 and _values(mat[:13],13) and mat[12]>0,
            '外形倒角缺少原生视图变换')
    refs=record['targets']
    require(len(refs)==2,'外形倒角须有实际斜母线及相连圆边')
    rim,=[q for q in refs if q[0]=='edge']
    line,=[q for q in refs if q[0]=='silhouette']
    require(line[:2]==['silhouette',3001] and len(line)==6 and
            rim[1][0]=='circle' and len(rim[2])==2 and len(rim[1])==5,
            '外圆倒角须量取真实的圆锥轮廓和完整交线')
    _,center,normal,rad,sweep=rim[1]
    axis=_axis(normal)
    require(_values(center,3) and _values([rad,sweep],2) and rad>0 and
            abs(sweep-2*pi)<.00001 and abs(mat[3*axis+2])<1.e-7,
            '倒角所在的整圆未在纵向视图正投影')
    plane,=[q for q in rim[2] if q[:2]==['face',4001]]
    cone,=[q for q in rim[2] if q[:2]==['face',4003]]
    require(line[5]==cone and len(plane)==len(cone)==5 and _values(cone[4],8) and
            _axis(plane[4])==_axis(cone[4][3:6])==axis,
            '相邻平面、圆边和母线未指向同一圆锥面')
    require(all(_values(p,3) for p in line[2:4]),'倒角轮廓端点不完整')
    end,root=sorted(line[2:4],key=lambda p:abs(p[axis]-center[axis]))
    dx=end[axis]-root[axis]
    leg=abs(dx)
    unit=[(x-y)/rad for x,y in zip(end,center)]
    origin=center[:]
    origin[axis]=root[axis]
    expected=[x+(rad+leg)*u for x,u in zip(origin,unit)]
    require(leg>_TOL and abs(end[axis]-center[axis])<_TOL and
            abs(dist(end,center)-rad)<_TOL and _near(root,expected) and
            dx*plane[4][axis]>0 and abs(dist(root,end)-leg*sqrt(2))<_TOL,
            '外圆倒角起止点、端面方向或两直角边与实际轮廓不符')
    a,b=[[_project(p,i,mat)for i in (0,1)] for p in (root,end)]
    require(abs(dist(a,b)-mat[12]*leg*sqrt(2))<.001 and
            abs(_project(root,2,mat)-_project(end,2,mat))<.0002 and
            abs(_project(end,2,mat)-_project(center,2,mat))<.0002,
            '轮廓母线未位于本纵向视图的中心投影深度')
    def box(r,x,y):
        return [t if i==axis else p+sgn*r for t,sgn in ((min(x,y),-1),(max(x,y),1))
                for i,p in enumerate(center)]
    require(_near(plane[3],box(rad,end[axis],end[axis])) and
            _near(cone[3],box(rad+leg,root[axis],end[axis])) and
            _values([cone[2],plane[2]],2) and 0<plane[2]<=pi*rad*rad+.002 and
            isclose(cone[2],pi*(2*rad+leg)*leg*sqrt(2),rel_tol=.000004,abs_tol=.003),
            '圆锥面或相邻端面边界不完整')
    params=cone[4]
    require(abs(abs(params[7])-pi/4)<.000001 and
            all(abs(.001*x-y)<.0000002 for i,(x,y) in enumerate(zip(center,params)) if i!=axis)
            and abs(1000*params[6]-(rad+(end[axis]-1000*params[axis])*(1 if dx>0 else -1)))<.0002,
            '支承锥面的轴线、锥角或定位半径错误')
    return dict(axis=axis,center=center,edge=line,ring=rim,rad=rad,leg=leg,root=root,end=end,
                a=a,b=b,plane=plane,cone=cone)


def size(record,display,mat):
    """SW may return the included or supplementary angle as the primary value."""
    q=projected(record,mat)
    dim=record['dimension']
    leg=q['leg']
    ok,value,angle=display['chamfer']
    require(ok is True and _values([value,angle],2) and abs(value*1000-leg)<.00001
            and abs(angle-pi/4)<1.e-7,'原生倒角的实测直角边或角度与轮廓不符')
    require(min(abs(dim['value']-a)for a in (pi/4,3*pi/4))<1.e-8 and
            dim['secondary']['tolerance']=={'type':0} and
            abs(1000*dim['secondary']['value']-sqrt(2)*leg)<.00011,
            '外圆倒角的原生角度或斜边实长不符')
    return leg
