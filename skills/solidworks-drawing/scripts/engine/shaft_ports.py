"""Cross-drills on cylindrical stock, with no circular edge at either end.

Constrain the cut to a plane through the drill axis *parallel* to the shaft.
The resulting span across a circular journal is a chord. A finite depth
requires a confirmed origin. A through chord is never a depth dimension.
"""
from functools import lru_cache
from math import cos, dist, isfinite, sqrt, tau

from solid_bores import EPS, _wall_end
from turret_patterns import _axis


_LAND_EPS=.001


def land(face):
    """Coarse candidates only, never a fit or machining decision."""
    typ,area,box=face['code']
    if typ!=4002 or face.get('rev') is not False:return
    axis=_axis(face)
    if not axis or max(map(abs,axis))<.999999999:return
    i=max(range(3),key=lambda j:abs(axis[j]))
    length=box[i+3]-box[i]
    r=face['props'][6]
    if min(length,r)<=_LAND_EPS or not all(map(isfinite,(*box,r,area))):return
    # Keep a real diameter with an interrupted surface (e.g. keyway),
    # but do not promote a cylindrical patch on an unrelated rounded corner.
    if any(abs(box[j]-face['props'][j]+r)>_LAND_EPS or abs(box[j+3]-face['props'][j]-r)>_LAND_EPS
           for j in range(3) if j!=i):
        return
    full=tau*r*length
    if area>full+max(.03,full*.00003) or area<full*.45:return
    center=list(face['props'][:3])
    center[i]=0.
    return dict(face=face['j'],diameter=round(2*r,6),axis=i,origin=center,
                interval=[box[i],box[i+3]],interrupted=abs(full-area)>max(.03,full*.00003))


def crown(face,radial,axis,sign):
    """A bearing pedestal may enclose the underside of a cylindrical boss.

    Only relax the *far* extent in the drilling direction. Require both
    transverse extremes, the near tangent and at least a half profile in
    the bounding box. The caller still proves concentricity, footprint,
    wall areas and any annular shoulder. This evidence
    is local to the port. It must not create a full journal for a fit.
    """
    from math import acos
    typ,area,box=face['code']
    if typ!=4002 or face.get('rev') is not False:return
    d=_axis(face)
    if not d or abs(d[axis])<1.-1.e-9:return
    props=face['props']
    center=props[:3]
    R=props[6]
    lo,hi=box[axis],box[axis+3]
    if not all(map(isfinite,(*props,area,*box))) or min(hi-lo,R)<=EPS:return
    transverse=3-radial-axis
    if (abs(box[transverse]-center[transverse]+R)>EPS or
            abs(box[transverse+3]-center[transverse]-R)>EPS):return
    far,near=sorted((box[k]-center[radial])*sign for k in (radial,radial+3))
    if abs(near-R)>EPS or not -R+EPS<far<=EPS:return
    full=tau*R*(hi-lo)
    available=2*R*(hi-lo)*acos(far/R)
    if not .45*full<=area<=available+max(.03,.00003*full):return
    return dict(face=face['j'],diameter=2*R,axis=axis,origin=center,
                interval=[lo,hi],interrupted=True,crown=True)


@lru_cache(maxsize=16)
def _samples(n):
    return tuple(cos(tau*k/n) for k in range(n))


def _area(R,r,offset,stop,n):
    # Integrate the real varying lengths of generators around the wall.
    half=sum(sqrt(R*R-(offset+r*c)**2) for c in _samples(n))/n
    return tau*r*(2*half if stop is None else half-stop)


def _resolve(face,t,host,cap,ff):
    i=face['j']
    _,area,box=face['code']
    r=t['diameter']/2.
    R=host['diameter']/2.
    a=max(range(3),key=lambda j:abs(t['normal'][j]))
    b=host['axis']
    if a==b or abs(t['normal'][a])<.999999999:return
    c=3-a-b
    p=list(face['props'][:3])
    origin=host['origin']
    offset=p[c]-origin[c]
    lo,hi=host['interval']
    if (not all(map(isfinite,[*p,*box,area,r,R])) or min(r,R)<=EPS
            or abs(offset)+r>=R-EPS or p[b]-r<=lo+EPS or p[b]+r>=hi-EPS):
        return
    for j in (b,c):
        if dist((box[j],box[j+3]),(p[j]-r,p[j]+r))>EPS:return
    outer=sqrt(R*R-max(0.,abs(offset)-r)**2)
    chord=sqrt(R*R-offset*offset)
    through=cap is None
    if through:
        sign=1
        stop=None
        mode='curved'
        if dist((box[a],box[a+3]),(origin[a]-outer,origin[a]+outer))>EPS:return
    else:
        # Eccentric depths need an explicit datum or other machining basis.
        if abs(offset)>EPS:return
        matches=[]
        for sign in (-1,1):
            edge=box[a+3 if sign>0 else a]
            if abs(edge-origin[a]-sign*outer)>EPS:continue
            end=box[a if sign>0 else a+3]
            finish=p.copy()
            finish[a]=end
            inward=[-sign*float(j==a) for j in range(3)]
            _,mode=_wall_end(ff,[cap],finish,inward,r)
            if mode not in ('flat','tip'):continue
            stop=sign*(end-origin[a])
            if not -outer+EPS<stop<sqrt(R*R-r*r)-EPS:continue
            matches.append((sign,stop,mode))
        if len(matches)!=1:return
        sign,stop,mode=matches[0]
    fitted=_area(R,r,offset,stop,96)
    # SOLIDWORKS reports approximate spline-trimmed surface areas. Never
    # use this check alone to infer a port or its end condition.
    if (abs(fitted-_area(R,r,offset,stop,48))>max(.0005,.00001*fitted)
            or abs(fitted-area)>max(.002,.0006*fitted)):
        return
    def endpoint(direction,x,mode,plane=None):
        pos=p.copy()
        pos[a]=origin[a]+sign*x
        return dict(face=i,normal=[direction*sign*float(j==a)for j in range(3)],
                    center=pos,mode=mode,diameter=2*r,plane=plane)
    start=endpoint(1,chord,'curved')
    other=endpoint(-1,-chord if through else stop,mode,cap)
    span=dist(start['center'],other['center'])
    layer=dict(face=i,diameter=2*r,from_mm=0.,to_mm=span,end=mode)
    return dict(faces=[i],kind='shaft_through' if through else 'shaft_blind',
                entry=start,other=other,through=through,depth_mm=None,process=None,
                carrier=host['face'],shaft_axis=b,offset_mm=offset,
                section_span=span,stages=[layer])


def recover(ff,tubes,bores,excluded):
    """Require both ends on one journal or one journal and a verified cap."""
    result=[]
    lands={}
    for i,t in tubes.items():
        if i in excluded:continue
        pairs=bores.get(str(i),bores.get(i,()))
        if len(pairs)<2 or any(len(p)!=2 or p.count(i)!=1 for p in pairs):continue
        adj=[j for p in pairs for j in p if j!=i]
        if any(j not in ff for j in adj):continue
        ext={j for j in adj if ff[j]['code'][0]==4002 and ff[j].get('rev') is False}
        if len(ext)!=1:continue
        j,=ext
        if j not in lands:lands[j]=land(ff[j])
        host=lands[j]
        if not host or not host['interrupted'] or abs(t['normal'][host['axis']])>1.e-6:continue
        caps=[k for k in adj if k!=j]
        if len(caps)>1 or (caps and ff[caps[0]]['code'][0] not in (4001,4003)):continue
        row=_resolve(ff[i],t,host,caps[0] if caps else None,ff)
        if row:
            result.append(row)
        elif len(adj)==2:
            result.append(dict(kind='uncertain',reason='shaft_wall',carrier=j,faces=[i],
                               through=None,depth_mm=None,process=None,stages=[]))
    return result


def tangent(p,axis,normal,faces):
    """Avoid an uncut neighbour becoming a tangent edge in a full section."""
    from turret_reproject import dot, unit
    for f in faces.values():
        if f['code'][0]!=4002 or not f.get('rev'):continue
        q=f['props']
        if len(q)<7 or max(map(abs,q[3:6]))<1.e-8:continue
        if abs(dot(unit(q[3:6]),axis))<.999999999:continue
        offset=abs(dot(q[:3],normal)-dot(p,normal))
        if abs(offset-q[6])<=EPS:
            return True
    return False


def longitudinal(group,m,corners,faces):
    """A jog in clear stock can serve eccentric bores on the same journal.

    Cylindrical entries are intersection curves. Use the actual walls,
    journal axis and the full axial envelope of neighbouring cuts. A
    projected circular rim on an end face cannot stand in for the port.
    """
    from offset_sections import _candidate
    from turret_reproject import dot, unit
    b=group[0]['shaft_axis']
    i=next((i for i in (0,1) if abs(m[b*3+i])>.999999999),None)
    if i is None or len(m)<13 or not isfinite(m[12]) or m[12]<=0.:return
    def project(p):return tuple(dot(p,m[j:9:3]) for j in (0,1))
    host=group[0]['carrier']
    points=[]
    walls={host}
    for h in group:
        e=h['entry']
        if (h['carrier']!=host or h['shaft_axis']!=b or h['kind']!='shaft_through'
                or abs(dot(e['normal'],m[2:9:3]))<.999999999):
            return
        points.append((project(e['center']),e['diameter']*.5))
        walls.add(e['face'])
    hidden=[]
    obstacles=[]
    for fid,f in faces.items():
        if fid in walls:continue
        box=f['code'][2]
        obstacles.append(sorted((m[3*b+i]*box[b],m[3*b+i]*box[b+3])))
        if f['code'][0]!=4002 or not f.get('rev'):continue
        p=f['props']
        if len(p)<7 or max(map(abs,p[3:6]))<1.e-8:return
        if abs(dot(unit(p[3:6]),m[2:9:3]))>.999999999:
            hidden.append((project(p[:3]),p[6]))
    path=_candidate(i,points,corners,[],hidden,m[12])
    if not path:return
    for a in path[1:-1:2]:
        if any(lo-2./m[12]<=a[i]<=hi+2./m[12] for lo,hi in obstacles):
            return
    return path
