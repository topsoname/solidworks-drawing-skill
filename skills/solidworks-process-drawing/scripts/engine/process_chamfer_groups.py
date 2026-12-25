"""Read repeated C dimensions in contour order on one operation view."""
from math import dist,isfinite,sqrt
from process_chain import require


def _mid(c):
    return [(x+y)/2. for x,y in zip(c['end'],c['root'])]


def _step(profile,a,b,between):
    """A repeated shoulder between two longer lands stays together at enlargement."""
    if a['direction']!=b['direction'] or sorted(between)!=[4001,4002]:
        return False
    x,y=sorted((a['end'][0],b['end'][0]))
    spans=[s['span'] for s in profile['segments'] if s.get('wall_face') is not None
           and s['side']==a['side'] and (s['ends'][1]==x or s['ends'][0]==y)]
    return len(spans)==2 and 0<y-x<=min(spans)


def _detail(profile,a,b,between):
    """Recognise the two outer lips of a local recess or collar before scaling.

    Compare the axial span with both actual radial shoulders including the
    chamfered portions. This helps keep one compact feature intact in an
    enlarged view. More distant cases still compete on paper.
    """
    path=[v['kind'] for v in between]
    if _step(profile,a,b,path):
        return 'steps'
    if a['side']!=b['side'] or a['direction']==b['direction']:
        return None
    x,y=sorted((a['end'][0],b['end'][0]))
    if path==[4001,4002,4001]:
        left,base,right=between
        if (left['face']!=a['plane'] or right['face']!=b['plane']
                or base['side']!=a['side'] or a['root'][1]!=b['root'][1]):
            return None
        name='groove'
    elif path==[4002] and a['cylinder']==b['cylinder']:
        # End faces of a full shaft are not the sides of a local collar.
        if any(s in profile['axial_limits'] for s in (x,y)):
            return None
        faces={v['face']:v for v in profile['profile']}
        left,right=faces[a['plane']],faces[b['plane']]
        name='collar'
    else:
        return None
    extent=left['length']+right['length']+a['leg_mm']+b['leg_mm']
    return name if 0<y-x<=extent+.0000001 else None


def callouts(profile,inventory,scale,height,mode='auto'):
    """Find local repeated details without skipping a distinct intervening C.

    A new leader uses one inclined rise and a text band with breathing room.
    Compare that cost with locating the next member both by sight and by
    following the actual contour. This is a paper preference, not a tolerance.
    """
    require(mode in ('auto','individual') and all(type(x) in (float,int)
            and isfinite(x) and x>0 for x in (scale,height)),'倒角合标范围或纸面参数无效')
    ring=profile['profile']
    corners={c['face']:c for c in inventory['corners']}
    indices=[i for i,q in enumerate(ring) if q['face']in corners]
    require(len(indices)==len(corners)==len(inventory['corners']),'本序倒角实面无法唯一定位')
    nodes=[ring[i]['face']for i in indices]
    groups={f:[f] for f in nodes}
    links=[]
    if mode=='auto' and len(indices)>1:
        stops=indices[1:]+([indices[0]+len(ring)]if profile['through']else [])
        for i,j in zip(indices,stops):
            r,s=ring[i],ring[j%len(ring)]
            u,v=r['face'],s['face']
            a,b=corners[u],corners[v]
            if a['leg_mm']!=b['leg_mm'] or a['leg_mm']==inventory['general_mm']:
                continue
            length=s['at']-r['at']+(profile['contour_length']if j>=len(ring)else 0.)
            travel=scale*(dist(_mid(a),_mid(b))+length)/2.
            structured=_detail(profile,a,b,(ring+ring)[i+1:j])
            saved=height*(1.5*sqrt(2)+3.)
            if not structured and travel>saved:
                continue
            if structured:
                label=structured
            elif a['plane']==b['plane']:
                label='rim'
            elif a['cylinder']==b['cylinder']:
                label='land'
            else:
                label='neighbours'
            links.append(dict(faces=[u,v],feature=label,travel_mm=round(travel,5)))
            if groups[u] is not groups[v]:
                merged=groups[u]+groups[v]
                for f in merged:
                    groups[f]=merged
    out=[]
    seen=set()
    for f in nodes:
        if f in seen or corners[f]['leg_mm']==inventory['general_mm']:
            continue
        faces=[i for i in nodes if i in groups[f]]
        seen.update(faces)
        out.append(dict(faces=faces,leg_mm=corners[f]['leg_mm'],
                        connections=[q for q in links if all(i in faces for i in q['faces'])]))
    return out


def quantity_prefix(n):
    require(type(n) is int and n>0,'倒角数量无效')
    return str(n)+'-' if n>1 else ''
