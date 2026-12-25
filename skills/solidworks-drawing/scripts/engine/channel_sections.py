"""Bind stepped ports to a proven through channel without measuring its void.

For an internal socket a coaxial entrance is only a *candidate* reference.
Use it solely after confirmation of its external plane and the measured
endpoint. The receiving arc never supplies an axial depth dimension.
"""
from math import dist, sqrt, hypot
from association_guard import require
from turret_mount_holes import _shift,_dot,_delta
from solid_bores import EPS


def link(profiles):
    """Find a unique external datum for a stop opposite a bore, including steps."""
    ports={}
    for a in profiles:
        if a['kind'] in ('to_channel','stepped_to_channel'):
            ports.setdefault(tuple(sorted(a['intersection']['faces'])),[]).append(a)
    for b in profiles:
        if b['kind']!='channel_stop':continue
        b.pop('possible_reference',None)
        e,inner=b['entry'],b['intersection']
        refs=[]
        for a in ports.get(tuple(sorted(inner['faces'])),()):
            start,other=a['entry'],a['intersection']
            n=start['normal']
            radius=inner['diameter']/2
            z=_dot(_delta(start['center'],inner['center']),n)
            if (z<=radius+EPS or dist(n,e['normal'])>1.e-6
                    or dist(other['center'],inner['center'])>EPS
                    or abs(2*radius-other['diameter'])>EPS
                    or dist(_shift(inner['center'],n,z),start['center'])>EPS
                    or dist(_shift(inner['center'],n,-radius),e['center'])>EPS
                    or min(q['diameter'] for q in a['stages'])<e['diameter']-EPS):continue
            refs.append(dict(plane=start['plane'],wall=start['face'],normal=n,
                             center=start['center'],diameter=start['diameter'],station_mm=z))
        if len(refs)==1:b['possible_reference']=refs[0]


def source(h):
    stop=h['kind']=='channel_stop'
    opening=h['entry']
    start=h.get('possible_reference') if stop else opening
    require(start and start.get('plane') is not None,'通道内封底段未找到唯一的外部起算面')
    end=h['other']
    n=start['normal']
    meet=h['intersection']
    R=meet['diameter']/2
    z=_dot(_delta(start['center'],meet['center']),n)
    r=h['stages'][-1]['diameter']/2
    require(0<r<R and z>R and abs(hypot(*n)-1.)<1.e-6 and abs(hypot(*meet['axis'])-1.)<1.e-6
            and abs(_dot(n,meet['axis']))<1.e-6 and h['through'] is None and h['depth_mm'] is None
            and dist(_shift(start['center'],n,-z),meet['center'])<EPS
            and h['faces']==[s['face'] for s in h['stages']] and h['faces'][0]==opening['face']
            and abs(h['stages'][0]['diameter']-opening['diameter'])<EPS,'相交通道、入口与孔段不一致')
    sag=sqrt(R*R-r*r)
    stages=[]
    if stop:
        length=dist(start['center'],end['center'])
        first=z+sag
        require(len(h['stages'])==1 and end['mode'] in ('tip','flat')
                and end['mode']==h['stages'][0]['end'] and end['face']==opening['face']
                and opening['mode']=='channel' and dist(opening['normal'],n)<1.e-6
                and dist(_shift(meet['center'],n,-R),opening['center'])<EPS
                and abs(start['station_mm']-z)<EPS and length>z+R+EPS
                and dist(_shift(start['center'],n,-length),end['center'])<EPS,
                '内侧孔底与入口参考面轴线不符')
        stages.append(dict(face=end['face'],diameter=2*r,start=first,
                           depth=length,end_limit=length,end=end['mode']))
    else:
        require(opening['mode']=='open' and len(h['stages'])>=2 and end['mode']=='channel'
                and abs(z-meet['station_mm'])<EPS and abs(z-sag-meet['generator_mm'])<EPS,
                '台阶孔未证实连通横孔')
        prev=0.
        for s in h['stages']:
            last=s is h['stages'][-1]
            flag='channel' if last else 'shoulder'
            t=s['to_mm']
            require(s['diameter']>0 and abs(s['from_mm']-prev)<EPS and s['end']==flag and
                    ((last and t is None and z-R>prev+EPS) or
                     (not last and t is not None and prev+EPS<t<z-R-EPS)),
                    '台阶孔层次不连续或落入通道')
            stages.append(dict(face=s['face'],diameter=s['diameter'],start=prev,
                               depth=t,end_limit=z-sag if last else t,end=flag))
            prev=t
    return dict(face=opening['face'],kind='stepped',entry=start['center'],
                axis=[-x for x in n],mouth_diameter=start['diameter'],stages=stages,solid=True,
                section_normal=meet['axis'],channel_wall=True)
