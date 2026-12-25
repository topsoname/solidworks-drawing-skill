"""Resolve a confirmed linear span on a real section without inferred edge neighbours."""
from itertools import product
from math import dist
from association_guard import require
from feature_views import _camera, _straight, _ok, _unit, EPS
from turret_reproject import dot, dif


def _shift(p,n,x):
    return [t+x*v for t,v in zip(p,n)]


def _transition(data,k,mat,pocket,dim,sign):
    """Witness every link of mouth — generator — quarter arc — floor.

    A matching radius elsewhere or the projected silhouette of an eccentric
    slice does not validate a section depth.
    """
    from feature_views import _matches
    n=pocket['outward']
    lateral=[sign*x for x in mat[1-dim:9:3]]
    R=pocket['diameter']/2
    r=pocket['fillet_radius']
    foot=pocket['floor_center']
    a=_shift(_shift(foot,n,pocket['floor_depth']),lateral,R)
    b=_shift(_shift(foot,n,r),lateral,R)
    c=_shift(foot,lateral,R-r)
    o=_shift(c,n,r)
    def opposite(x,y,start,end):
        return ((dist(start,x)<EPS and dist(end,y)<EPS)
                or (dist(start,y)<EPS and dist(end,x)<EPS))
    lines=[]
    arcs=[]
    for j,g in data.G[k].items():
        if len(g)<10:
            continue
        if g[1]=='l' and _straight(g,mat,1-dim) and opposite(a,b,*g[8:10]):
            lines.append(j)
        if (g[1]=='c' and abs(g[4]-2*r)<EPS and abs(abs(g[5])-90.)<.002
                and dist(g[9],o)<EPS and _matches(mat,o,(g[2],g[3],g[6]))
                and ((_matches(mat,b,g[7]) and _matches(mat,c,g[8]))
                     or (_matches(mat,c,g[7]) and _matches(mat,b,g[8])))):
            arcs.append(j)
    if len(lines)==len(arcs)==1:
        for j in (lines[0],arcs[0]):
            pair=data.A[k].get(j,())
            if -2 not in pair or max(pair)>=0:
                return
        return a,c


def _pocket_steps(data,scan,ff,ids,view,cache):
    from plane_controls import candidates
    from turret_physical_bores import build_holes
    links=[f['floor_links'] for f in ff.values() if f.get('floor_links')]
    if not any({t['mouth'],t['floor']}==set(ids) for t in links):
        return []
    if 'round_pockets' not in cache:
        cache['round_pockets']=build_holes(scan)['round_pockets']
    fits=[t for t in cache['round_pockets'] if {t['mouth'],t['floor']}==set(ids)]
    if len(fits)!=1:
        return []
    p,=fits
    output=[]
    for k,meta in data.views.items():
        if meta.get('type')!=2 or (view is not None and view!=k):
            continue
        m=_camera(meta)
        if not m:
            continue
        dim=next((j for j in (0,1) if abs(abs(dot(p['outward'],m[j:9:3]))-1.)<1.e-10),None)
        if dim is None:
            continue
        for sign in (-1,1):
            tips=_transition(data,k,m,p,dim,sign)
            if not tips:
                continue
            at={p['mouth']:tips[0], p['floor']:tips[1]}
            chosen=[]
            for fid in ids:
                if (k,fid) not in cache:
                    cache[k,fid]=[(i,g) for _,i,g,n,cut in candidates(data,scan,fid,k,minimum=.25)
                                  if cut and _straight(g,m,dim)]
                rows=[(i,g) for i,g in cache[k,fid] if any(dist(x,at[fid])<EPS for x in g[8:10])]
                if len(rows)==1:
                    chosen.append(rows[0])
            if len(chosen)!=2:
                continue
            positions=sorted(g[2+dim] for i,g in chosen)
            if abs(positions[1]-positions[0]-m[12]*p['floor_depth'])>EPS*m[12]+2.e-6:
                continue
            output.append(dict(view=k,edges=[i for i,g in chosen],axis='hv'[dim],
                               span=positions,value=p['floor_depth'],overlap=0.,scale=m[12],
                               endpoints=[sorted((g[3-dim],g[5-dim])) for i,g in chosen],
                               cut_faces=list(ids)))
    return output


def choices(data,scan,ff,ids,mode,view=None,carrier=None,cache=None):
    """Only a pair of parallel planes cut at the same depth can stand in for the sides."""
    if mode not in ('outside','gap','step') or carrier is not None:return []
    from plane_controls import candidates
    a,b=[ff[i] for i in ids]
    if any(f['code'][0]!=4001 or not _unit(f['props']) or not _ok(f,'location') for f in (a,b)):
        return []
    cache={} if cache is None else cache
    if mode=='step':
        if dist(a['props'],b['props'])>1.e-6:return []
        return _pocket_steps(data,scan,ff,ids,view,cache)
    if dist(a['props'],[-x for x in b['props']])>1.e-6:return []
    found=[]
    for k,meta in data.views.items():
        if view is not None and k!=view or meta.get('type')!=2:continue
        m=_camera(meta)
        if not m:continue
        s=m[12]
        dim=next((j for j in (0,1) if abs(abs(dot(a['props'],m[j:9:3]))-1)<1.e-9),None)
        if dim is None:continue
        def cuts(fid):
            if (k,fid) not in cache:
                cache[k,fid]=[(i,g) for _,i,g,n,cut in candidates(data,scan,fid,k,minimum=.25)
                              if cut and _straight(g,m,dim)]
            return cache[k,fid]
        def interval(g):return sorted((g[3-dim],g[5-dim]))
        for (i,g),(j,h) in product(*map(cuts,ids)):
            if i==j or abs(g[6]-h[6])>EPS*s+2.e-6:continue
            ends=[interval(z) for z in (g,h)]
            common=min(e[1] for e in ends)-max(e[0] for e in ends)
            if common<.25-1.e-6:continue
            actual=dot(dif(h[8],g[8]),a['props'])
            if (actual>0)!=(mode=='gap') or abs(actual)<EPS:continue
            span=sorted((g[2+dim],h[2+dim]))
            if abs(span[1]-span[0]-abs(actual)*s)>EPS*s+2.e-6:continue
            found.append(dict(view=k,edges=[i,j],axis='hv'[dim],span=span,endpoints=ends,
                              scale=s,value=round(abs(actual),6),overlap=common,
                              cut_faces=list(ids)))
    return sorted(found,key=lambda c:(-c['overlap'],-c['scale'],c['view'],c['endpoints']))


def measure(data,hit,spec,alias):
    from bore_actions import Measurement
    k=hit['view']
    edges=hit['edges']
    return Measurement(kind='size',view=k,axis=hit['axis'],ids=edges,value=hit['value'],
                       spec=spec,xy=hit['xy'],id=alias,
                       proof=dict(role='section_span',value=hit['value'],faces=hit['cut_faces'],axis=hit['axis'],
                                  ends=[[list(p) for p in data.G[k][i][8:10]] for i in edges]))


def stations(data,lookup,item):
    """Put a cut span in the same closure graph as an ordinary plane-to-plane dimension."""
    from shop_actions import _projection_station
    proof=item['proof']
    k=item['view']
    require(data.views[k].get('type')==2 and len(proof['faces'])==len(item['ids'])==2,
            '剖面量取的实面或剖视图已改变')
    for fid,i,ends in zip(proof['faces'],item['ids'],proof['ends']):
        edge=data.G[k][i]
        st=_projection_station(data,lookup,k,i,item['axis'])
        require(st and [list(p) for p in edge[8:10]]==ends and fid in lookup,'剖面端点或测量方向已改变')
        j,x,_=st
        f=lookup[fid]
        require(f['code'][0]==4001 and abs(f['props'][j])>.999999 and
                abs(f['code'][2][j]-x)<.001,'剖面界线未落在原量取平面')
        yield j,x,('plane',fid)


def readback(record,proof):
    """A coincident projected line on another step is not the original witness."""
    dim=record['dimension']
    require(record['kind']==4 and dim['type']==2 and dim['axis']==proof['axis'] and not dim['hole']
            and abs(abs(dim['value'])*1000-proof['value'])<.001
            and len(record['targets'])==2,'剖面跨距或投影边数改变')
    pending=list(proof['ends'])
    for target in record['targets']:
        require(target[0]=='edge' and target[1][0]=='line','剖面线性尺寸不再引用真实直边')
        p,q=target[1][1:3]
        matches=[pair for pair in pending if
                 min(max(dist(a,p),dist(b,q)) for a,b in (pair,pair[::-1]))<.0015]
        require(len(matches)==1,'剖面量取改挂到邻近台阶或同投影异深度的边')
        pending.remove(matches[0])
    require(not pending,'剖面尺寸丢失界线')
