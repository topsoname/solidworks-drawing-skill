"""Material side and actual reading direction of native finish symbols.

A surface finish can turn through pi while SOLIDWORKS keeps its lettering
upright. Measure the two angles separately. A free patch of paper does not
prove which side of the line is air (GB/T 131-2006, 11.2).
"""
from math import atan2, cos, dist, hypot, isfinite, sin, tau


def _unit(x,y):
    length=hypot(x,y)
    if isfinite(length) and length>1.e-7:
        return (x/length,y/length)


def outward(edge,view,face):
    """Only after the caller has identified a real edge on this exact face."""
    from turret_surfaces import _rotate,_project
    code=face['code'][0]
    props=face.get('props') or ()
    mat=view['mat']
    if code==4002 and type(face.get('rev')) is bool and len(props)>=7:
        # For a bore, air is TOWARDS the axis. FaceInSurfaceSense is already
        # accounted for in IFace2.Normal on planes, never flip that twice.
        sign=-1 if face['rev'] else 1
        if edge[1]=='c':
            return dict(center=list(edge[2:4]),radius=.5*edge[4]*view['scale'],sign=sign)
        if edge[1]!='l':return
        axis=_project(mat,props[:3])
        x,y=edge[4]-edge[2],edge[5]-edge[3]
        offset=(edge[3]-axis[1])*x-(edge[2]-axis[0])*y
        if abs(abs(offset)-hypot(x,y)*props[6]*view['scale'])>.02*hypot(x,y):return
        vector=_unit(-y*offset*sign,x*offset*sign)
    elif code==4001 and edge[1]=='l' and len(props)>=3:
        x,y,z=_rotate(mat,props)
        if abs(z)>.0001:return
        vector=_unit(x,y)
    else:return
    if vector is None:return
    tangent=_unit(edge[4]-edge[2],edge[5]-edge[3])
    if tangent and abs(sum(u*v for u,v in zip(tangent,vector)))<.0005:
        return dict(normal=list(vector))


def air(direction,point):
    if not direction:return
    if 'normal' in direction:return tuple(direction['normal'])
    center=direction['center']
    if abs(dist(center,point[:2])-direction['radius'])>.05:return
    sign=direction['sign']
    return _unit(*((point[i]-center[i])*sign for i in (0,1)))


def angle(direction,point):
    n=air(direction,point)
    if n:return atan2(-n[0],n[1])%tau


def aligned(direction,point,rotation):
    n=air(direction,point)
    return bool(n and rotation is not None and isfinite(rotation) and
                -sin(rotation)*n[0]+cos(rotation)*n[1]>.999999)


def readable(rotation):
    """Read from the bottom or right. Treat actual vertical lettering separately."""
    if rotation is None or not isfinite(rotation):return False
    c=cos(rotation)
    return c>.0001 or (abs(c)<=.0001 and sin(rotation)>0)


def issue(direction,point,rotation,text_rotation):
    if not aligned(direction,point,rotation):return 'finish_material_side'
    if not readable(text_rotation):return 'finish_lettering'
    if abs(sin(rotation-text_rotation))>.001:return 'finish_lettering'


def verify(proof,checks):
    """Use the normal from the measured face and the angle AFTER the rebuild."""
    from association_guard import require
    rows={(r['view'],r['name']):r for r in proof['records'] if r['kind']==7}
    for check in checks:
        key=check['view'],check['name']
        row=rows.get(key)
        require(row and not row.get('leaders') and len(row.get('targets',()))==1,
                '粗糙度直标缺失、引线或附着数改变 '+str(key))
        texts=row.get('placement',())
        require(len(texts)==1 and not issue(check['direction'],row['position'],
                row.get('angle'),texts[0][1]),'粗糙度方向或文字读向变化 '+str(key))
