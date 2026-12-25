"""Recover axial sections of unwizarded holes from solid topology alone.

Cylindrical walls are observed surfaces. They do not establish a thread,
tolerance, cutting direction or stock allowance. Keep those decisions separate.
"""
from collections import defaultdict
from math import dist, pi

from turret_mount_holes import _dot, _ends, _shift, _delta, _on_plane, _complete_tip

EPS = .0015


def _area_is(face, area):
    return abs(face['code'][1] - area) <= max(.0015, area * .00001)


def _disk_envelope(face, p, n, r):
    # Equal area alone cannot tell a bottom disk from an unrelated island.
    box = face['code'][2]
    for i,u in enumerate(n):
        d = r * max(0.,1-u*u)**.5
        if abs(box[i]-(p[i]-d))>EPS or abs(box[i+3]-(p[i]+d))>EPS:
            return False
    return True


def _wall_end(ff, ends, p, outward, r):
    """An internal boundary in a plane and a disk closing a bore face opposite ways."""
    choices = []
    for i in ends:
        f = ff[i]
        if f['code'][0] == 4001:
            if _on_plane(f,p,outward):
                choices.append((i,'open'))
            elif _on_plane(f,p,outward,-1):
                kind = 'flat' if _area_is(f,pi*r*r) and _disk_envelope(f,p,outward,r) else 'transition'
                choices.append((i,kind))
        elif f['code'][0] == 4003 and _complete_tip(f,p,[-v for v in outward],2*r):
            choices.append((i,'tip'))
    return choices[0] if len(choices)==1 else (None,'uncertain')


def _candidates(rows, ff, tubes, bores):
    stations = defaultdict(list)
    for seg in rows:
        i = seg['face']
        t = tubes[i]
        n = t['normal']
        ends = _ends(i,bores,ff)
        seg.update(ends=[],through=None,process=None)
        for side, normal, center in [(0,n,t['start']), (1,[-a for a in n],t['stop'])]:
            j,mode = _wall_end(ff,ends,center,normal,t['diameter']/2)
            end = dict(face=i,side=side,center=list(center),normal=list(normal),
                       plane=j,mode=mode,diameter=t['diameter'])
            seg['ends'].append(end)
            if j is not None:
                stations[j].append(end)
        if len({e['plane'] for e in seg['ends']})<2:
            for end in seg['ends']:
                end['mode']='uncertain'
    return stations


def _join(stations, ff, tubes):
    """Join only opposing ends with the same centre AND the same annular face."""
    links = {}
    for pid, ports in stations.items():
        plane = ff[pid]
        if plane['code'][0]!=4001:
            continue
        for a in ports:
            if a['mode']!='transition':
                continue
            candidates = [b for b in ports if b['mode']=='open' and b['face']!=a['face']
                          and _dot(a['normal'],b['normal']) < -.999999
                          and dist(a['center'],b['center']) <= EPS
                          and b['diameter'] < a['diameter']-EPS
                          and _area_is(plane, pi/4*(a['diameter']**2-b['diameter']**2))
                          and _disk_envelope(plane,a['center'],a['normal'],a['diameter']/2)]
            if len(candidates)==1:
                b,=candidates
                a['mode']=b['mode']='shoulder'
                links[a['face'],a['side']]=b
                links[b['face'],b['side']]=a
        # An incomplete rim or a non-concentric counterbore can leave an
        # apparent through segment under a pocket. Do not release it by itself.
        for end in ports:
            if end['mode']!='open':
                continue
            for wall, t in tubes.items():
                if wall==end['face'] or t['diameter']<=end['diameter']+EPS:
                    continue
                other = ff[wall]
                if abs(_dot(t['normal'],end['normal']))<.999999:
                    continue
                p = _delta(end['center'],other['props'][:3])
                distance = _dot(p,t['normal'])
                if dist(p,[distance*x for x in t['normal']]) > (t['diameter']-end['diameter'])/2+EPS:
                    continue
                # A concentric aperture on the same outer face does not
                # obstruct an opening if its wall runs back into the part.
                reach = max(_dot(_delta(q,end['center']),end['normal']) for q in (t['start'],t['stop']))
                near = min(_dot(_delta(q,end['center']),end['normal']) for q in (t['start'],t['stop']))
                if near<=EPS and reach>EPS:
                    end['mode']='uncertain'
                    break
    return links


def _trace(start, walls, links):
    stages, ids = [], set()
    end = start
    while end is not None and end['face'] not in ids:
        i = end['face']
        ids.add(i)
        far = walls[i]['ends'][1-end['side']]
        if far['mode']=='channel':
            a=round(_dot(_delta(start['center'],end['center']),start['normal']),4)
            if (not stages or abs(a-stages[-1]['to_mm'])>EPS or
                    dist(_shift(start['center'],start['normal'],-a),end['center'])>EPS):return [],None
            stages.append(dict(face=i,diameter=end['diameter'],from_mm=a,to_mm=None,
                               length_mm=None,end='channel'))
            return stages,far
        a,b = [round(_dot(_delta(start['center'],e['center']),start['normal']),4)
               for e in (end,far)]
        if (abs(a-(stages[-1]['to_mm'] if stages else 0.))>EPS or b<=a or
                dist(_shift(start['center'],start['normal'],-b),far['center'])>EPS):
            return [], None
        stages.append(dict(face=i,diameter=end['diameter'],from_mm=a,to_mm=b,
                           length_mm=round(b-a,4),end=far['mode']))
        if far['mode']!='shoulder':
            return stages, far
        end=links.get((i,far['side']))
    return [], None


def _receivers(stations,crossings):
    """An apparent mouth on a pierced cylinder may be the inner edge of a shoulder.

    The intersection solver has already proved both complete circular rims.
    Reuse them without pretending the cut cylinder has its original full area.
    """
    pending={}
    others=[]
    for h in crossings:
        branch=h.get('kind')=='to_channel' and h['other']['mode']=='channel'
        if not branch and (h.get('through') is not True or h.get('kind')!='through'):
            others.append(h)
            continue
        ends=[dict(h['entry'],side=0),dict(h['other'],side=1)]
        shared=[]
        for e in ends:
            if e.get('mode')!='open':continue
            touching=[p for p in stations.get(e['plane'],())
                      if p['mode'] in ('transition','flat') and p['diameter']>e['diameter']+EPS
                      and dist(e['center'],p['center'])<=(p['diameter']-e['diameter'])/2+EPS]
            if touching:
                shared.append(e)
                for p in touching:
                    if p['mode']=='flat':
                        # A cap cannot coexist with a verified inner aperture.
                        p['mode']='uncertain'
        if not shared:
            others.append(h)
            continue
        if (len(shared)!=1 or len(h['faces'])!=1 or
                any(e.get('mode')!='open' or e['face']!=h['faces'][0] for e in (ends[:1] if branch else ends))
                or h.get('intersection',{}).get('side_window')):
            others.append(dict(kind='uncertain',reason='partial_shoulder',faces=list(h['faces']),
                               through=None,depth_mm=None,stages=[],process=None))
            continue
        for e in ends:
            if e.get('mode')=='open':stations[e['plane']].append(e)
        pending[h['faces'][0]]=dict(ends=ends,shared=shared[0],crossing=h)
    return pending,others


def _carry_intersections(profile,wall):
    """All distances are relative to the final external mouth, including reversed bores."""
    ref=profile['entry']
    n=ref['normal']
    def adjust(joint):
        s=_dot(_delta(ref['center'],joint['center']),n)
        out=dict(joint,station_mm=round(s,5))
        if 'generator_mm' in joint:
            offset=_dot(_delta(ref['center'],wall['entry']['center']),n)
            out['generator_mm']=round(joint['generator_mm']+offset,5)
        return out
    if 'intersection' in wall:profile['intersection']=adjust(wall['intersection'])
    if 'intersections' in wall:
        profile['intersections']=sorted((adjust(j) for j in wall['intersections']),
                                        key=lambda j:j['station_mm'])


def reconstruct(ff, tubes, bores, rows, crossings=()):
    """Flat/pointed blind, through and stepped profiles. One result per physical stack."""
    stations=_candidates(rows,ff,tubes,bores)
    pending,others=_receivers(stations,crossings)
    links=_join(stations,ff,tubes)
    walls={s['face']:s for s in rows}
    for i,w in pending.items():
        # Neither the small aperture nor the recess is safe to release if
        # coaxiality, opposed normals, annular area or envelope did not agree.
        if w['shared']['mode']!='shoulder':
            w['shared']['mode']='uncertain'
        walls[i]=w
    starts=sorted((end for w in walls.values() for end in w['ends'] if end['mode']=='open'),
                  key=lambda e:(-e['diameter'],tuple(-x for x in e['normal'][::-1]),e['center']))
    seen=set()
    result=[]
    for start in starts:
        if start['face'] in seen:
            continue
        stages,last=_trace(start,walls,links)
        if not stages or last['mode'] not in ('open','flat','tip','channel'):
            continue
        faces=[t['face'] for t in stages]
        if seen.intersection(faces):
            continue
        seen.update(faces)
        through=None if last['mode']=='channel' else last['mode']=='open'
        key={'open':'through','flat':'flat_blind','tip':'point_blind','channel':'to_channel'}[last['mode']]
        if len(stages)>1:
            key='stepped_'+key
        result.append(dict(faces=faces,kind=key,entry=start,other=last,stages=stages,
                           through=through,depth_mm=None if through else stages[-1]['to_mm'],
                           process=None))
        if key=='stepped_to_channel' or (key=='through' and ff[start['face']].get('section_diameter')):
            result[-1]['section_diameter']=True
        for i in faces:
            if i in pending:_carry_intersections(result[-1],pending[i]['crossing'])
            walls[i]['through']=through if len(faces)==1 else None
    for i in sorted(set(walls)-seen):
        result.append(dict(faces=[i],kind='uncertain',through=None,depth_mm=None,
                           stages=[],process=None))
    return result+others
