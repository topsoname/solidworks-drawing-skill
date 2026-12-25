"""Recover interrupted cylinders from shared intersection edges and true mouths.

All positions in model millimetres. A connection into another passage is
neither a flat bottom nor evidence for breaking through the opposite wall.
"""
from collections import Counter, defaultdict
from math import dist, hypot, isfinite, sqrt, tau

from solid_bores import EPS
from turret_mount_holes import _dot, _delta, _shift, _on_plane, _coaxial


def scan_rims(edges, pairs, i, faces, call, get, vector):
    """Inspect plane edges only on cylinders actually meeting a second bore."""
    others=[j for pair in pairs if i in pair for j in pair if j!=i]
    if not any(j>=0 and j!=i and faces[j]['code'][0]==4002 and faces[j].get('rev')
               for j in others):
        return
    rims=[]
    for edge,pair in zip(edges,pairs):
        for j in pair:
            if j<0 or j==i or faces[j]['code'][0]!=4001:
                continue
            curve=get(edge,'GetCurve',call)
            c=get(curve,'CircleParams',call)
            cp=get(edge,'GetCurveParams3',call) if c else None
            if not cp or not c or len(c)!=7:
                continue
            lo,hi=get(cp,'UMinValue',call),get(cp,'UMaxValue',call)
            if lo is None or hi is None or abs(abs(hi-lo)-tau)>.00003:
                continue
            rims.append(dict(plane=j,center=vector(c[:3]),diameter=round(c[6]*2000.,5)))
    faces[i]['cross_rims']=rims


def _axis_group(ids,ff,tubes,edges):
    i=ids[0]
    f,t=ff[i],tubes[i]
    n,d=t['normal'],t['diameter']
    mouths=[]
    for j in ids:
        other=ff[j]
        if (not _coaxial(other,f['props'][:3],n) or abs(tubes[j]['diameter']-d)>EPS
                or other['ft']!=f['ft'] or (len(ids)>1 and f['ft'] in ('?',None,''))):
            return
        rims=other.get('cross_rims',[])
        lands=[x for x in edges[j] if ff[x]['code'][0]==4001]
        if (not rims or Counter(lands)!=Counter(r['plane'] for r in rims)
                or any(ff[x]['code'][0] not in (4001,4002) for x in edges[j])):
            return
        for r in rims:
            k=r['plane']
            p=r['center']
            u=ff[k]['props']
            if (len(p)!=3 or len(u)!=3 or not all(map(isfinite,[*p,*u,r['diameter']]))
                    or abs(r['diameter']-d)>EPS or abs(hypot(*u)-1)>.000001
                    or not _coaxial(other,p,u) or not _on_plane(ff[k],p,u)):
                return
            mouths.append(dict(face=j,center=p,normal=u,plane=k,mode='open',diameter=d))
    if len(mouths) not in (1,2):
        return
    mouths.sort(key=lambda e:tuple(-x for x in e['normal'][::-1]))
    a=mouths[0]
    direction=[-x for x in a['normal']]
    length=None
    if len(mouths)==2:
        b=mouths[1]
        length=round(dist(a['center'],b['center']),5)
        if (a['plane']==b['plane'] or length<=EPS or dist(direction,b['normal'])>1.e-6
                or dist(_shift(a['center'],direction,length),b['center'])>EPS):
            return
    return dict(faces=[e['face'] for e in mouths if e is a or e['face']!=a['face']],
                origin=a['center'],axis=direction,diameter=d,length=length,mouths=mouths)


def _pair(group,ff,tubes,edges):
    seed=tubes[group[0]]['normal']
    left=[j for j in group if abs(_dot(tubes[j]['normal'],seed))>.99999999]
    right=sorted(set(group)-set(left))
    if not right or len(left)>2 or len(right)>2:
        return
    for a,b in ((left,right),(right,left)):
        for j in a:
            # Each split wall must terminate against the receiver, never an
            # unobserved face, a cap, or a segment of another feature.
            adj=[i for i in edges[j] if ff[i]['code'][0]!=4001]
            if not adj or not set(adj)<=set(b):
                return
            if any(edges[i].count(j)!=adj.count(i) for i in adj):
                return
    a,b=(_axis_group(ids,ff,tubes,edges) for ids in (left,right))
    if not a or not b or abs(_dot(a['axis'],b['axis']))>1.e-6:
        return
    if a['length'] is None and b['length'] is None:
        return
    result=[]
    for x,y in ((a,b),(b,a)):
        through=x['length'] is not None
        ds=_delta(y['origin'],x['origin'])
        dx=_dot(ds,x['axis'])
        dy=-_dot(ds,y['axis'])
        px=_shift(x['origin'],x['axis'],dx)
        py=_shift(y['origin'],y['axis'],dy)
        r,R=x['diameter']/2,y['diameter']/2
        if (dist(px,py)>EPS or dx<=R+EPS or (through and x['length']-dx<=R+EPS)
                or (not through and r>R+EPS)):
            return
        # A single continuous wall cannot span a larger through channel.
        if through and y['length'] is not None and r<=R+EPS and len(x['faces'])!=2:
            return
        start=x['mouths'][0]
        joint=dict(faces=y['faces'],center=[round(v,5) for v in px],axis=y['axis'],
                   diameter=y['diameter'],station_mm=round(dx,5))
        if through:
            last=x['mouths'][1]
            key='through'
        else:
            # In a true cross-section normal to the receiver, the two
            # generators run to the circular cut, not to the axis station.
            joint['generator_mm']=round(dx-sqrt(max(0.,R*R-r*r)),5)
            last=dict(mode='channel',plane=None,face=None)
            key='to_channel'
        layer=dict(face=start['face'],diameter=x['diameter'],from_mm=0.,
                   length_mm=x['length'],to_mm=x['length'],end=last['mode'])
        result.append(dict(faces=x['faces'],kind=key,through=True if through else None,
                           entry=start,other=last,intersection=joint,stages=[layer],
                           depth_mm=None,process=None))
    return result


def _manifold(ids,ff,tubes,edges):
    """One open receiver with distinct transverse stations or unequal ports.

    Require a star of reciprocal cylinder edges. At any one station the two
    directions may only be antiparallel. Keep the two sides separate unless
    diameter, originating cut and both rim planes prove a single crossing.
    """
    hubs=[j for j in ids if len(ff[j]['cross_rims'])==2]
    if len(hubs)!=1 or len(ids)<3:
        return
    hub=hubs[0]
    arms=ids-{hub}
    lands=[i for i in edges[hub] if ff[i]['code'][0]==4001]
    links=Counter(i for i in edges[hub] if ff[i]['code'][0]!=4001)
    if links.keys()!=arms or any(len(ff[i]['cross_rims'])!=1 for i in arms):
        return
    def subgraph(group):
        sub={i:edges[i] for i in group}
        sub[hub]=lands+[i for i in group for _ in range(links[i])]
        return _pair([hub,*group],ff,tubes,sub)
    # Each candidate must still satisfy every condition of an isolated
    # crossing, including the exact start depth and the full rim of the port.
    stations=[]
    for i in sorted(arms):
        pair=subgraph([i])
        if not pair:
            return
        root,arm=pair
        joint=root['intersection']
        stations.append((joint['station_mm'],i,joint,arm))
    stations.sort()
    groups=[]
    for item in stations:
        if not groups or item[0]-groups[-1][0][0]>EPS:
            groups.append([])
        groups[-1].append(item)
    root.pop('intersection')
    root['intersections']=[]
    result=[root]
    end=None
    for group in groups:
        lo=min(p[0]-p[2]['diameter']/2 for p in group)
        if len(group)>2 or (end is not None and lo<=end+EPS):
            return
        end=max(p[0]+p[2]['diameter']/2 for p in group)
        if len(group)==2:
            (_,a,u,_),(_,b,v,_)=group
            if dist(u['center'],v['center'])>EPS or dist(u['axis'],[-x for x in v['axis']])>1.e-6:
                return
            if abs(u['diameter']-v['diameter'])<=EPS:
                pair=subgraph([a,b])
                if not pair or pair[1]['kind']!='through':
                    return
                root['intersections'].append(pair[0]['intersection'])
                result.append(pair[1])
                continue
        for _,_,joint,arm in group:
            root['intersections'].append(joint)
            result.append(arm)
    return result


def recover(ff,tubes,bores,excluded):
    """Reciprocal crossings and multi-port receivers, no wizard/known stacks."""
    edges={}
    graph=defaultdict(set)
    invalid=set()
    for j in tubes:
        f=ff[j]
        if 'cross_rims' not in f:
            continue
        edges[j]=[]
        for e in bores.get(str(j),bores.get(j,())):
            if len(e)!=2 or e.count(j)!=1 or any(q not in ff for q in e):
                invalid.add(j)
                continue
            i=e[0] if e[1]==j else e[1]
            edges[j].append(i)
            if i in tubes:
                graph[j].add(i)
                graph[i].add(j)
    result=[]
    seen=set()
    for j in sorted(graph):
        if j in seen:
            continue
        ids=set()
        todo=[j]
        while todo:
            i=todo.pop()
            if i in ids:continue
            ids.add(i)
            todo.extend(graph[i]-ids)
        seen.update(ids)
        if ids.intersection(excluded):
            continue
        pair=None
        if not ids.intersection(invalid) and ids<=edges.keys():
            if len(ids)<=4:
                pair=_pair(sorted(ids),ff,tubes,edges)
            if not pair:
                pair=_manifold(ids,ff,tubes,edges)
            if not pair:
                from interrupted_bores import resolve
                pair=resolve(ids,ff,tubes,edges)
        if pair:
            result.extend(pair)
        elif (sum(bool(ff[i].get('cross_rims')) for i in ids)>=2 or
              any(len(ff[i].get('cross_rims',()))==2 for i in ids)):
            result.append(dict(kind='uncertain',reason='crossing',faces=sorted(ids),
                               through=None,depth_mm=None,stages=[],process=None))
    return result
