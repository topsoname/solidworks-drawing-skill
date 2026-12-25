"""Annular ledges under a transverse cut on a cylindrical outside.

A small bore starting on an annulus can be the second operation in a
single radial port. Confirm both intersection curves and the entire step.
The varying generator length of either wall is never a prescribed depth.
"""
from collections import defaultdict
from math import dist, isfinite, pi, sqrt

from interrupted_bores import _cardinal, _matches
from shaft_ports import land, _area, crown
from solid_bores import EPS, _area_is, _disk_envelope
from turret_mount_holes import _shift, _on_plane, _coaxial


def _wall(f,center,a,lo,hi,r):
    box=f['code'][2]
    for j in range(3):
        ends=(lo,hi) if j==a else (-r,r)
        values=sorted([box[j]-center[j],box[j+3]-center[j]])
        if dist(values,sorted(ends))>EPS:return False
    return True


def _join(h,j,i,ff):
    e,meet=h['entry'],h['intersection']
    shoulder=ff[e['plane']]
    p,n=e['center'],e['normal']
    host=land(ff[j])
    a,b=_cardinal(n),_cardinal(meet['axis'])
    if a is None or b is None or a==b:return
    if not host:host=crown(ff[j],a,b,n[a])
    if not host or host['axis']!=b or not host['interrupted']:return
    r=e['diameter']*.5
    R=meet['diameter']*.5
    H=host['diameter']*.5
    w=ff[i]['props'][6]
    c=meet['center']
    foot=meet['station_mm']
    if (not all(map(isfinite,(*p,*c,r,w,R,H,foot))) or min(r,foot-R,H-foot,w-r,R-r,H-w)<EPS
            or sqrt(H*H-w*w)<=foot+EPS or dist(p,_shift(c,n,foot))>EPS):return
    lo,hi=host['interval']
    if (not lo+EPS+w<c[b]<hi-w-EPS or
            any(abs(host['origin'][k]-c[k])>EPS for k in range(3) if k!=b)):
        return
    if (not _on_plane(shoulder,p,n) or not _area_is(shoulder,pi*(w*w-r*r))
            or not _disk_envelope(shoulder,p,n,w)):return
    s=n[a]
    pilot=ff[e['face']]
    if not (_wall(ff[i],c,a,s*foot,s*H,w) and _wall(pilot,c,a,s*sqrt(R*R-r*r),s*foot,r)):return
    for wall,radius,tool,sign in ((ff[i],H,w,1),(pilot,R,r,-1)):
        area=wall['code'][1]
        est=sign*_area(radius,tool,0.,foot,96)
        if (not _matches(area,est) or
                abs(est-sign*_area(radius,tool,0.,foot,48))>max(.0005,.00001*est)):return
    depth=round(H-foot,6)
    start=dict(face=i,normal=n,center=_shift(c,n,H),plane=None,mode='curved',diameter=2*w)
    stop=dict(face=e['face'],normal=[-d for d in n],center=_shift(c,n,R),plane=None,mode='channel',diameter=2*r)
    outer=dict(face=i,diameter=2*w,from_mm=0.,to_mm=depth,length_mm=None,end='shoulder')
    inner=dict(face=e['face'],diameter=2*r,from_mm=depth,to_mm=None,length_mm=None,end='channel')
    joint=dict(faces=meet['faces'],center=c,diameter=2*R,axis=meet['axis'],station_mm=H,
               outer_diameter=2*H,axis_offset=0.)
    return dict(faces=[i,e['face']],kind='radial_channel',through=None,depth_mm=None,
                entry=start,other=stop,section_span=H-R,section_diameter=True,carrier=j,
                partial_carrier=host.get('crown',False),
                stages=[outer,inner],offset_mm=0.,shaft_axis=b,intersection=joint,
                shoulder=dict(plane=e['plane'],center=p,from_tangent_mm=depth),process=None)


def connect(ff,tubes,bores,profiles,excluded):
    """Keep ordinary planar entries unchanged. Flag ambiguous curved faces together."""
    seats=defaultdict(list)
    used=set(excluded)|{i for h in profiles for i in h['faces']}
    for i in tubes:
        if i in used:continue
        pairs=bores.get(i,bores.get(str(i),()))
        if not pairs or any(len(e)!=2 or e.count(i)!=1 or any(j not in ff for j in e) for e in pairs):
            continue
        adj=[j for e in pairs for j in e if j!=i]
        planes=[j for j in adj if ff[j]['code'][0]==4001]
        outside={j for j in adj if ff[j]['code'][0]==4002 and ff[j].get('rev') is False}
        if len(set(planes))!=1 or len(outside)!=1 or set(adj)!=set(planes)|outside:continue
        seats[planes[0]].append((i,next(iter(outside))))
    result=[]
    for h in profiles:
        if h['kind']!='to_channel' or len(h['faces'])!=1 or 'intersection' not in h:
            result.append(h)
            continue
        e=h['entry']
        found=[(i,j) for i,j in seats[e['plane']] if _coaxial(ff[i],e['center'],e['normal'])
               and 2*ff[i]['props'][6]>e['diameter']+EPS]
        if not found:
            result.append(h)
            continue
        fixed=None
        if len(found)==1:
            i,j=found[0]
            fixed=_join(h,j,i,ff)
        result.append(fixed or dict(kind='uncertain',reason='radial_step',
                   faces=[i for i,_ in found]+h['faces'],through=None,depth_mm=None,stages=[],process=None))
    return result


def section_layers(profile):
    """Prove the depth of the annular ledge. Bound the smaller diameter only."""
    from association_guard import require
    a,b=profile['entry'],profile['other']
    shoulder=profile['shoulder']
    span=profile['section_span']
    z=shoulder['from_tangent_mm']
    require(0.<z<span and len(profile['stages'])==2 and
            a['diameter']>b['diameter']>0. and
            dist(_shift(a['center'],a['normal'],-z),shoulder['center'])<EPS,
            '径向孔的环肩深度或直径不成立')
    x,y=profile['stages']
    require([x['face'],y['face']]==profile['faces']==[a['face'],b['face']] and
            (x['diameter'],x['end'],x['from_mm'],x['to_mm'])==(a['diameter'],'shoulder',0.,z)
            and (y['diameter'],y['end'],y['from_mm'],y['to_mm'])==(b['diameter'],'channel',z,None),
            '径向孔分层起点或通道终点不一致')
    return [dict(face=a['face'],diameter=x['diameter'],start=0.,depth=z,end_limit=z,end='shoulder'),
            dict(face=b['face'],diameter=y['diameter'],start=z,depth=None,end_limit=span,end='channel')]
