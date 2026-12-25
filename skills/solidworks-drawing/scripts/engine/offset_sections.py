"""Fit a parallel offset section through verified finite bore stacks.

All path coordinates are in the parent's unscaled view plane, in mm. Only
the long parallel legs are cutting stations. No dimension may be recovered
by flattening a bent cut or by shifting the coordinates of an attachment.
"""
from math import dist, hypot, isfinite

from association_guard import require
from feature_views import _camera, _matches
from turret_patterns import _front
from turret_reproject import dot, dif, unit

EPS=.0006


def _distance(p,a,b):
    d=dif(b,a)
    if dot(d,d)<=EPS**2:
        return dist(a,p)
    u=max(0.,min(1.,dot(d,dif(p,a))/dot(d,d)))
    return dist(p,tuple(x+u*y for x,y in zip(a,d)))


def covers(point,path):
    return any(_distance(point,p,q)<=EPS for p,q in zip(path[::2],path[1::2]))


def _conflict(a,b,g,pad):
    """Clear the entire jog and the lines between bores, not just the corners."""
    if g[0]=='circle':
        p,r=g[1:3]
        return _distance(p,a,b)<=r+pad and max(dist(a,p),dist(b,p))>=r-pad
    c,d=g[1:3]
    if min(_distance(x,y,z) for x,y,z in ((a,c,d),(b,c,d),(c,a,b),(d,a,b)))<pad:
        return True
    def side(u,v,w):
        x,y=dif(v,u)
        return x*(w[1]-u[1])-y*(w[0]-u[0])
    return side(c,d,a)*side(c,d,b)<=0 and side(a,b,c)*side(a,b,d)<=0


def _candidate(i,stations,corners,geometry,hidden,scale):
    seq=sorted((p[i],p[1-i],r)for p,r in stations)
    def uv(u,v):return (v,u)if i else (u,v)
    pad=2./scale
    extent=[p[i] for p in corners]
    path=[uv(min(extent)-10.,seq[0][1])]
    jogs=0
    for (x,y,r),(u,v,s) in zip(seq,seq[1:]):
        clear=u-s-x-r
        if clear<pad:
            return
        if abs(y-v)<=EPS:
            continue
        if clear<2*pad or abs(y-v)<2*pad or jogs>=2:
            return
        j=(x+r+u-s)/2.
        path.extend((uv(j,y),uv(j,v)))
        jogs+=1
    if not jogs:
        return
    path.append(uv(max(extent)+10.,seq[-1][1]))
    if not all(covers(p,path) for p,r in stations):
        return
    core=[uv(*seq[0][:2]),*path[1:-1],uv(*seq[-1][:2])]
    for a,b in zip(core,core[1:]):
        if any(_conflict(a,b,g,pad) for g in geometry):
            return
    # A hidden rear hole also matters, even where the terminal legs leave
    # the visible entrance face. Avoid generating an unrelated chord.
    for a,b in zip(path,path[1:]):
        if any(_distance(p,a,b)<=r+pad for p,r in hidden):
            return
    return path


def propose(points,corners,profiles,base,geometry,reference=None,*,transverse=None):
    """Return a single safe offset path or leave straight sections in charge.

    geometry(base) supplies a live scan of just this parent and the face map.
    Unseen openings, incomplete curve scans and oblique carriers fall back.
    """
    two=transverse is not None or any(h.get('series') for h in profiles)
    if geometry is None or len(set(points))<(2 if two else 3):
        return
    data,faces=geometry(base)
    meta=data.views[base]
    m=_camera(meta)
    if m is None or meta.get('type') not in (4,5,6,7,8):
        return
    edges,adj=data.G[base],data.A[base]
    if edges.keys()!=adj.keys():
        return
    def project(p):return tuple(dot(p,m[j:9:3])for j in (0,1))
    stations=[]
    members=set()
    receivers=set()
    carrier=None
    for p in points:
        options=[h for h in profiles if dist(h['entry']['normal'],m[2:9:3])<1.e-6
                 and dist(p,project(h['entry']['center']))<EPS]
        if len(options)!=1:
            return
        h=options[0]
        e=h['entry']
        if e.get('plane') is None:
            return
        if carrier is not None and e['plane']!=carrier:
            return
        carrier=e['plane']
        f=faces.get(carrier)
        if (not f or f['code'][0]!=4001 or dist(f['props'],m[2:9:3])>1.e-6
                or not h.get('stages') or members.intersection(h['faces'])
                or abs(h['stages'][0]['diameter']-e['diameter'])>EPS):
            return
        hits=[g for j,g in edges.items() if set(adj[j])=={e['face'],carrier}
              and _front(g,m[12]) and abs(g[5]-360.)<.002 and abs(g[4]-e['diameter'])<.001
              and dist(g[9],e['center'])<EPS and _matches(m,g[9],(g[2],g[3],g[6]))]
        if (len(hits)!=1 or any(not isfinite(t['diameter']) or t['diameter']<=0
                                for t in h['stages'])):
            return
        r=max(t['diameter'] for t in h['stages'])/2.
        if transverse is not None:
            # A transverse cut is valid only if the entire receiving arc
            # stays on one cutting leg, including the larger opposite port.
            joint=h['intersection']
            if (len(joint['faces'])!=1 or abs(dot(joint['axis'],m[1-transverse:9:3]))<.999999999
                    or dist(project(joint['center']),p)>EPS):
                return
            hub,=joint['faces']
            wall=faces.get(hub)
            if (not wall or not wall.get('rev') or wall['code'][0]!=4002
                    or len(wall.get('cross_rims',[]))!=2 or len(wall.get('props',()))<7
                    or abs(2*wall['props'][6]-joint['diameter'])>EPS):
                return
            r=max(r,joint['diameter']/2.)
            receivers.add(hub)
            others=[t for t in profiles if t is not h and dist(p,project(t['entry']['center']))<EPS]
            if len(others)>1:
                return
            for other in others:
                mate=other['entry']
                if (dist(mate['normal'],[-x for x in e['normal']])>1.e-6
                        or other['intersection']['faces']!=joint['faces']
                        or dist(other['intersection']['center'],joint['center'])>EPS
                        or abs(mate['diameter']-e['diameter'])<EPS):
                    return
                members.update(other['faces'])
        stations.append((p,r))
        members.update(h['faces'])
    contours=[]
    for j,g in edges.items():
        if members.intersection(adj[j]):
            continue
        if len(g)<10:
            return
        if g[1]=='l':
            contours.append(('line',project(g[8]),project(g[9])))
        elif g[1]=='c' and _front(g,m[12]) and abs(g[5]-360.)<.002:
            contours.append(('circle',project(g[9]),g[4]/2.))
        else:
            return
    hidden=[]
    for fid,f in faces.items():
        if fid in members or fid in receivers or not f.get('rev') or f['code'][0]!=4002:
            continue
        p=f['props']
        if len(p)<7 or hypot(*p[3:6])<EPS or abs(dot(unit(p[3:6]),m[2:9:3]))<.999999999:
            return
        hidden.append((project(p[:3]),p[6]))
    def cost(path):
        return len(path),sum(dist(a,b) for a,b in zip(path,path[1:])),path
    directions=(0,1) if transverse is None else (transverse,)
    paths=[_candidate(i,stations,corners,contours,hidden,m[12])for i in directions]
    return min((p for p in paths if p and (reference is None or covers(reference,p))),
               key=cost,default=None)


def verify_native(parent,child,local,call):
    """Read the native sketch in parent-local metres and reject an unfolded cut."""
    found=[s for s in call(parent.GetSectionLines) or ()
           if call(s.GetSectionView).GetName2==child.GetName2]
    require(len(found)==1,'阶梯剖切线没有唯一的子视图')
    line=found[0]
    require(not call(line.GetPartialSection) and not call(line.IsAligned),
            '阶梯剖被改成了局部或旋转剖')
    expected=[(x,y,0.)for a,b in zip(local,local[1:])for x,y in (a,b)]
    raw=call(line.GetLineInfo) or ()
    if len(expected)==2 and len(raw)==12:
        # GB straight sections can have a short stroke at either end, both
        # pointing inward. These are drawing strokes, not an offset joint.
        a,b,c,d=[[1000*v for v in raw[k:k+3]] for k in (0,3,6,9)]
        require(dist(a,c)>EPS,'直剖两端重合')
        direction=unit(dif(c,a))
        spans=[dot(dif(t,a),direction) for t in (b,d)]
        require(0.<spans[0]<spans[1]<dist(a,c) and
                all(dist(t,[x+h*z for x,z in zip(a,direction)])<EPS for t,h in zip((b,d),spans)),
                '直剖两端的短线不共线或朝向有误')
        raw=[*raw[:3],*raw[6:9]]
    require(len(raw)==3*len(expected),'原生阶梯剖的分段数量有变')
    for j,p in enumerate(expected):
        q=[1000*v for v in raw[3*j:3*j+3]]
        if j in (0,len(expected)-1):
            # SW may trim an outer arrow tail along its own line. We create
            # at least 10 mm overhang, so keep at least half of it. No joint
            # or transverse shift is allowed even for a matching diameter.
            u=unit(dif(expected[1 if j==0 else -2],p))
            t=dot(dif(q,p),u)
            require(abs(t)<=5.,'阶梯剖起止处未保留足够余量')
            p=tuple(x+t*y for x,y in zip(p,u))
        require(dist(p,q)<EPS,'实际剖切线与贯穿孔轴的分段路径不同')
