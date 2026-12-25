"""Blind bores with a side opening and radial ports in a hollow member.

Validate topology, both terminal conditions and mutually removed wall areas.
A transverse opening proves communication only. A surviving tip or plane
still controls its own drill depth. Curved-to-channel spans locate generators
in a longitudinal section and are never used as depths.
"""
from math import acos,asin,cos,dist,isfinite,sin,sqrt,tau
from solid_bores import EPS, _wall_end
from turret_mount_holes import _dot, _shift, _delta, _coaxial
from shaft_ports import land,_area,crown


def _integral(test,angle,divisions=32):
    # t = angle*(2u-u²) removes the square root singularity at contact.
    def f(j):
        v=j/divisions
        return 2*angle*(1-v)*sqrt(max(0.,test(angle*v*(2.-v))))
    return (f(0)+4*sum(f(j) for j in range(1,divisions,2))
            +2*sum(f(j) for j in range(2,divisions,2)))/(3*divisions)


def _window(R,r,offset):
    return 4*r*_integral(lambda t:R*R-(offset-r*cos(t))**2,acos((offset-R)/r))


def _port(R,r):
    return 4*R*_integral(lambda t:r*r-(R*sin(t))**2,asin(r/R))


def _matches(area,target):
    return (isfinite(area) and isfinite(target) and min(area,target)>EPS
            and abs(area-target)<max(.002,.0006*target))


def _cardinal(u):
    i=max(range(3),key=lambda j:abs(u[j]))
    if abs(abs(u[i])-1.)<1.e-9:return i


def _radial(i,f,t,hub,others,ff,axes):
    """One opening on a concentric outside cylinder, one on its bore."""
    a,b,c,R,r,offset,center=axes
    if len(others)!=1 or f['cross_rims'] or offset>EPS or r>=R-EPS:return
    j,=others
    outer=land(ff[j])
    if not outer:
        direction=1 if f['code'][2][a]>center[a] else -1
        outer=crown(ff[j],a,b,direction)
    if not outer or not outer['interrupted'] or outer['axis']!=b:return
    lo,hi=outer['interval']
    H=outer['diameter']/2
    if (center[b]-r<=lo+EPS or center[b]+r>=hi-EPS or H<=R+EPS or
            any(abs(outer['origin'][n]-center[n])>EPS for n in (a,c))):return
    _,area,box=f['code']
    # An eccentric or partial wall can have a similar looking silhouette.
    for n in (b,c):
        if dist([box[n],box[n+3]],[center[n]-r,center[n]+r])>EPS:return
    inner=sqrt(R*R-r*r)
    u,v=box[a]-center[a],box[a+3]-center[a]
    s=1 if u>0 else -1
    if dist(sorted((s*u,s*v)),(inner,H))>EPS:return
    def wall(n):
        return _area(H,r,0.,0.,n)-_area(R,r,0.,0.,n)
    want=wall(96)
    if abs(want-wall(48))>max(.0005,.00001*want) or not _matches(area,want):return
    n=[s*float(d==a) for d in range(3)]
    start=dict(face=i,normal=n,center=_shift(center,n,H),plane=None,mode='curved',diameter=2*r)
    end=dict(face=i,normal=[-x for x in n],center=_shift(center,n,R),plane=None,mode='channel',diameter=2*r)
    segment=dict(face=i,diameter=2*r,from_mm=0.,to_mm=None,length_mm=None,end='channel')
    joint=dict(faces=hub['faces'],center=center,diameter=2*R,axis=hub['axis'],station_mm=H,
               outer_diameter=2*H,axis_offset=0.)
    return dict(faces=[i],kind='radial_channel',entry=start,other=end,through=None,depth_mm=None,
                stages=[segment],carrier=j,shaft_axis=b,section_span=H-R,offset_mm=0.,
                partial_carrier=outer.get('crown',False),
                intersection=joint,section_diameter=True,process=None),_port(R,r)


def _ordinary_arm(f,branch,axes):
    a,b,c,R,r,offset,center=axes
    entry=branch['entry']
    reach=branch['intersection']['station_mm']
    sign=entry['normal'][a]
    if (offset>EPS or abs(abs(sign)-1)>1.e-8 or reach<=R+EPS or
            dist(entry['center'],_shift(center,entry['normal'],reach))>EPS):return False
    _,area,box=f['code']
    for k in (b,c):
        if dist([box[k],box[k+3]],[center[k]-r,center[k]+r])>EPS:return False
    stops=sorted(sign*(box[j]-center[a]) for j in (a,a+3))
    if dist(stops,[sqrt(R*R-r*r),reach])>EPS:return False
    target=-_area(R,r,0.,reach,96)
    return (_matches(area,target) and
            abs(target+_area(R,r,0.,reach,48))<=max(.0005,.00001*target))


def _inside_stop(i,f,t,hub,others,ff,axes):
    """Closed socket reached ONLY from the bore, never an exterior mouth."""
    a,b,c,R,r,offset,center=axes
    if len(others)!=1 or offset>EPS or r>=R-EPS:return
    j,=others
    cap=ff[j]
    if cap['code'][0] not in (4001,4003):return
    _,area,box=f['code']
    for k in (b,c):
        if dist([box[k],box[k+3]],[center[k]-r,center[k]+r])>EPS:return
    u,v=box[a]-center[a],box[a+3]-center[a]
    sign=1 if u>0 else -1
    inner,stop=sorted((sign*u,sign*v))
    if abs(inner-sqrt(R*R-r*r))>EPS or stop<=R+EPS:return
    ray=[sign*float(d==a) for d in range(3)]
    far=_shift(center,ray,stop)
    pid,mode=_wall_end(ff,others,far,ray,r)
    if pid!=j or mode not in ('tip','flat'):return
    rims=f['cross_rims']
    if mode=='flat':
        if (len(rims)!=1 or rims[0]['plane']!=pid or dist(rims[0]['center'],far)>EPS
                or abs(rims[0]['diameter']-2*r)>EPS):return
    elif rims:return
    want=-_area(R,r,0.,stop,96)
    if abs(want+_area(R,r,0.,stop,48))>max(.0005,.00001*want) or not _matches(area,want):return
    # The tangent station is a geometric limit only. There is no flat
    # entrance, so no depth is allowed from it, even with a complete cap.
    opening=dict(face=i,normal=[-x for x in ray],center=_shift(center,ray,R),plane=None,
                 mode='channel',diameter=2*r)
    bottom=dict(face=i,normal=ray,center=far,plane=j,mode=mode,diameter=2*r)
    joint=dict(faces=hub['faces'],center=center,diameter=2*R,axis=hub['axis'],
               station_mm=-R,axis_offset=0.)
    stage=dict(face=i,diameter=2*r,from_mm=None,to_mm=None,length_mm=None,end=mode)
    return dict(faces=[i],kind='channel_stop',entry=opening,other=bottom,through=None,
                depth_mm=None,stages=[stage],section_diameter=True,process=None,intersection=joint),_port(R,r)


def _spaced(arms):
    """Overlapping receiver intervals need distinct, opposite, central ports."""
    for j,(a,r,h) in enumerate(arms):
        for b,s,q in arms[:j]:
            if abs(a-b)>r+s+EPS:continue
            if (abs(a-b)>EPS or 'channel_stop' not in (h['kind'],q['kind'])
                    or any(u['kind'] not in ('channel_stop','radial_channel','to_channel') for u in (h,q))
                    or dist(h['intersection']['center'],q['intersection']['center'])>EPS):return False
            def polarity(u):
                sign=-1 if u['kind']=='channel_stop' else 1
                return [sign*x for x in u['entry']['normal']]
            if dist(polarity(h),[-x for x in polarity(q)])>1.e-6:return False
    return True


def _side(i,f,t,hub,others,ff,axes):
    """Allow a partial overlap only when the actual cap is beyond the window."""
    a,b,c,R,r,s,center=axes
    if not (abs(R-r)+EPS<s<R+r-EPS) or len(others)!=2:return
    if any(ff[j]['code'][0] not in (4001,4003) for j in others):return
    _,area,box=f['code']
    for n in (b,c):
        x=f['props'][n]
        if dist([box[n],box[n+3]],[x-r,x+r])>EPS:return
    end_info=[]
    for n,p in [(t['normal'],t['start']),([-x for x in t['normal']],t['stop'])]:
        j,mode=_wall_end(ff,others,p,n,r)
        if mode not in ('open','flat','tip'):return
        if mode!='tip':
            rings=[x for x in f['cross_rims'] if x['plane']==j]
            if (len(rings)!=1 or dist(rings[0]['center'],p)>EPS or
                    abs(rings[0]['diameter']-r*2)>EPS or not _coaxial(f,p,n)):return
        end_info.append(dict(face=i,normal=n,center=p,plane=j,mode=mode,diameter=2*r))
    if {e['plane'] for e in end_info}!=others:return
    if not any(e['mode']=='open' for e in end_info):return
    start,end=sorted(end_info,key=lambda u:(u['mode']!='open',-u['normal'][a]))
    length=dist(start['center'],end['center'])
    station=_dot(_delta(start['center'],center),start['normal'])
    window=sqrt(R*R-max(0.,s-r)**2)
    if min(station,length-station)<=window+EPS:return
    if not _matches(area,tau*r*length-_window(R,r,s)):return
    kind={'open':'through','flat':'flat_blind','tip':'point_blind'}[end['mode']]
    through=kind=='through'
    joint=dict(faces=hub['faces'],center=center,axis=hub['axis'],diameter=2*R,
               station_mm=round(station,5),axis_offset=round(s,5),side_window=True)
    stage=dict(face=i,diameter=2*r,from_mm=0.,to_mm=length,length_mm=length,end=end['mode'])
    return dict(faces=[i],kind=kind,entry=start,other=end,through=through,stages=[stage],
                depth_mm=None if through else length,process=None,intersection=joint,
                section_diameter=bool(f.get('section_diameter') and through)),_window(r,R,s)


def _group(j,ids,ff,tubes,edges):
    from cross_bores import _axis_group,_pair
    hub=_axis_group([j],ff,tubes,edges)
    if not hub or hub['length'] is None:return
    axis=hub['axis']
    R=hub['diameter']/2
    b=_cardinal(axis)
    if b is None:return
    arms=ids-{j}
    lands=[i for i in edges[j] if ff[i]['code'][0]==4001]
    if len(lands)!=2 or set(edges[j])-set(lands)!=arms:return
    first,last=hub['mouths']
    total=hub['length']
    main=dict(faces=[j],kind='through',entry=first,other=last,through=True,depth_mm=None,process=None,
              stages=[dict(face=j,diameter=2*R,from_mm=0.,to_mm=total,length_mm=total,end='open')],
              intersections=[],section_diameter=bool(ff[j].get('section_diameter')))
    intervals=[]
    result=[main]
    area=tau*R*total
    for i in sorted(arms):
        f,t=ff[i],tubes[i]
        r=t['diameter']/2
        a=_cardinal(t['normal'])
        if (a is None or a==b or edges[i].count(j)!=edges[j].count(i)
                or set(edges[i]).intersection(ids)!={j}):return
        c=3-a-b
        pt=f['props'][:3]
        station=_dot(_delta(pt,hub['origin']),axis)
        center=_shift(hub['origin'],axis,station)
        s=abs(center[c]-pt[c])
        if min(station,total-station)<=r+EPS:return
        others=set(edges[i])-{j}
        axes=(a,b,c,R,r,s,center)
        row=_radial(i,f,t,hub,others,ff,axes) if not f['cross_rims'] else _side(i,f,t,hub,others,ff,axes)
        if not row:
            row=_inside_stop(i,f,t,hub,others,ff,axes)
        if row:
            profile,lost=row
        else:
            # An ordinary, centred branch may share this receiver.
            if s>EPS or r>=R-EPS:return
            pair=_pair([j,i],ff,tubes,{i:edges[i],j:lands+[j2 for j2 in edges[j] if j2==i]})
            if not pair or pair[1]['kind']!='to_channel':return
            profile=pair[1]
            if not _ordinary_arm(f,profile,axes):return
            lost=_port(R,r)
        area-=lost
        joint=profile['intersection']
        intervals.append((station,r,profile))
        inward=profile['entry']['normal']
        if profile['kind']!='channel_stop':inward=[-v for v in inward]
        main['intersections'].append(dict(faces=[i],diameter=2*r,center=center,
            station_mm=round(station,5),axis=inward,
            axis_offset=round(s,5),side_window=joint.get('side_window',False)))
        result.append(profile)
    if not _spaced(intervals):return
    if _matches(ff[j]['code'][1],area):return result


def resolve(ids,ff,tubes,edges):
    """One unsplit through receiver. Do not reconstruct a feature from projections."""
    for i in ids:
        f=ff[i]
        if (f.get('rev') is not True or not all(map(isfinite,(*f['props'],*f['code'][2],f['code'][1])))
                or f['props'][-1]<=EPS):return
    candidates=[j for j in ids if len(ff[j]['cross_rims'])==2 and ids-{j}<=set(edges[j])]
    for j in sorted(candidates):
        result=_group(j,ids,ff,tubes,edges)
        if result:return result
