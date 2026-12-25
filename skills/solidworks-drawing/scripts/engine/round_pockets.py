"""A full internal cylinder ending in a tangent round and a real floor.

A floor may itself contain apertures. These keep their own axial evidence.
A wall-to-floor transition never provides an instruction to drill or tap.
"""
from collections import Counter
from math import dist, hypot, isfinite, pi, tau

EPS=.0015


def _adjacent(i,pairs):
    ids=[]
    for pair in pairs or ():
        if len(pair)!=2 or i not in pair or min(pair)<0:
            return []
        if pair[0]==pair[1]:
            # A parametric seam. The remaining edges and areas are required.
            continue
        ids.append(pair[1] if pair[0]==i else pair[0])
    return ids


def torus_seam(i,face,e,match,call,get):
    """Recognise a periodic edge by both topological sides and its meridian.

    Imported tori can return [i, -1] for a seam in GetTwoAdjacentFaces2.
    A missing face alone is never a reason to drop a trimming edge.
    """
    p=face.get('props')
    if face['code'][0]!=4005 or not p or len(p)!=8:
        return False
    peers=get(e,'GetCoEdges',call)
    if not peers or len(peers)!=2:
        return False
    for co in peers:
        loop=get(co,'GetLoop',call)
        if loop is None or match(get(loop,'GetFace',call))!=i:
            return False
    cp=get(e,'GetCurveParams3',call)
    if not cp:
        return False
    a,b=call(cp.StartPoint),call(cp.EndPoint)
    size=hypot(*p[3:6])
    R,r=p[6:8]
    if not a or not b or not size or not R>r>EPS:
        return False
    n=[x/size for x in p[3:6]]
    ends=[]
    for q in (a,b):
        v=[s*1000-t for s,t in zip(q,p[:3])]
        h=sum(x*y for x,y in zip(v,n))
        u=[x-h*y for x,y in zip(v,n)]
        d=hypot(*u)
        if not d>EPS:
            return False
        ends.append((abs(h),d,[t/d for t in u]))
    (h0,d0,u0),(h1,d1,u1)=sorted(ends)
    return (dist((h0,d0,h1,d1),(0.,R+r,r,R))<EPS and dist(u0,u1)*(R+r)<EPS)


def collect(faces,bores,read):
    """Only query two extra neighbours for a possible filleted bottom.

    read(i) returns actual pairs of faces along each edge of i.
    Add evidence to the wall so that the cached, read-only scan is sufficient.
    """
    ff=faces if isinstance(faces,dict) else {f['j']:f for f in faces}
    for f in ff.values():
        f.pop('floor_links',None)
    for k,pairs in bores.items():
        i=int(k)
        adj=_adjacent(i,pairs)
        if i not in ff or len(adj)!=2 or any(j not in ff for j in adj):
            continue
        base,blend=sorted(adj,key=lambda j:ff[j]['code'][0])
        if (ff[base]['code'][0]!=4001 or ff[blend]['code'][0]!=4005 or
                not ff[blend].get('rev') or not ff[i].get('rev')):
            continue
        sides=_adjacent(blend,read(blend))
        if len(sides)!=2 or sides.count(i)!=1:
            continue
        floor=next(x for x in sides if x!=i)
        if floor==base or floor not in ff or ff[floor]['code'][0]!=4001:
            continue
        links=_adjacent(floor,read(floor))
        if links.count(blend)!=1 or len(set(links))!=len(links):
            continue
        others=sorted(j for j in links if j!=blend)
        if all(j in ff and ff[j]['code'][0]==4002 and ff[j].get('rev') and
               floor in _adjacent(j,bores.get(str(j),bores.get(j))) for j in others):
            ff[i]['floor_links']=dict(mouth=base,blend=blend,floor=floor,ports=others)


def _aligned(p,d):
    return abs(p[d])>.0 and abs(p[d])/hypot(*p)>1.-1.e-12


def _bounds(center,dim,lo,hi,r):
    box=[x+sign*r for sign in (-1,1) for x in center]
    box[dim],box[dim+3]=min(lo,hi),max(lo,hi)
    return box


def _area(v,want,rel=.0001):
    # Real analytic bounds and all neighbouring holes must independently match.
    return want>EPS and abs(v-want)<max(.0015,rel*want)


def _recover(ff,i,terminals):
    f=ff[i]
    links=f.get('floor_links')
    if not links:
        return
    base,roll,cap=[ff[links[k]] for k in ('mouth','blend','floor')]
    for g,typ,L in ((f,4002,7),(base,4001,3),(roll,4005,8),(cap,4001,3)):
        kind,area,box=g['code']
        v=g.get('props') or ()
        if (kind!=typ or len(v)!=L or len(box)!=6 or area<=0 or
                not all(map(isfinite,(*box,*v,area)))):
            return
    n=base['props']
    dim=max(range(3),key=lambda k:abs(n[k]))
    s=1 if n[dim]>0 else -1
    if (not f.get('rev') or not roll.get('rev') or abs(hypot(*n)-1.)>1.e-6 or
            not _aligned(n,dim) or dist(n,cap['props'])>1.e-6):
        return
    tube,t=f['props'],roll['props']
    if not _aligned(tube[3:6],dim) or not _aligned(t[3:6],dim):
        return
    R=tube[6]
    a,r=t[6:8]
    start=base['code'][2][dim]
    z=t[dim]
    depth=s*(start-z)
    bottom=z-s*r
    if (min(r,a,depth)<=EPS or r>=a-EPS or abs(a+r-R)>EPS or
            abs(base['code'][2][3+dim]-start)>EPS or
            any(abs(tube[k]-t[k])>EPS for k in range(3) if k!=dim)):
        return
    for g,lo,hi,radius in ((f,start,z,R),(roll,z,bottom,R),(cap,bottom,bottom,a)):
        if dist(g['code'][2],_bounds(t[:3],dim,lo,hi,radius))>EPS:
            return
    if not _area(f['code'][1],tau*R*depth) or not _area(roll['code'][1],tau*r*(a*pi/2+r)):
        return
    center=list(t[:3])
    center[dim]=bottom
    disks=[]
    for port in links['ports']:
        ends=terminals.get((port,cap['j']),[])
        if len(ends)!=1:
            return
        e,=ends
        p,d=e['center'],e['diameter']/2
        if (d<=EPS or not all(map(isfinite,(*p,d))) or abs(p[dim]-bottom)>EPS or
                dist(e['normal'],n)>1.e-6 or dist(p,center)+d>=a-EPS or
                any(dist(p,other)<=d+q+EPS for other,q in disks)):
            return
        disks.append((p,d))
    if not _area(cap['code'][1],pi*(a*a-sum(q*q for _,q in disks)),.001):
        return
    return dict(wall=i,**links,diameter=round(2*R,5),fillet_radius=round(r,5),
                wall_length=round(depth,5),floor_depth=round(depth+r,5),floor_center=center,
                outward=n,process=None)


def separate(ff,profiles,partial=()):
    """Transfer only fully proved geometry out of the ambiguous-drill list."""
    terminals={}
    for h in profiles:
        if h.get('kind')=='uncertain':
            continue
        for e in (h.get('entry'),h.get('other')):
            if e and e.get('mode')=='open':
                terminals.setdefault((e['face'],e.get('plane')),[]).append(e)
    remaining,pockets=[],[]
    for h in profiles:
        found=None
        if h.get('kind')=='uncertain' and not h.get('reason') and len(h['faces'])==1:
            found=_recover(ff,h['faces'][0],terminals)
        if found:
            pockets.append(found)
        else:
            remaining.append(h)
    # A nominally complete cylinder can have a small integration discrepancy
    # in its CAD area. Only try it when the wall has exactly the two required
    # neighbours and no bore or port has claimed it. Keep the ordinary hole
    # solver's stricter test unchanged.
    assigned={j for h in profiles for j in h['faces']}
    for i in partial:
        if i not in assigned and ff[i].get('floor_links'):
            found=_recover(ff,i,terminals)
            if found:
                pockets.append(found)
    return remaining,pockets


def suggestions(pockets,keys):
    """Measure the axial step between two planes, never to the tangent circle."""
    counts=Counter(keys.values())
    out=[]
    for t in pockets:
        item=dict(t,ports=[keys[j] for j in t['ports']])
        for name in ('wall','mouth','floor','blend'):
            item[name]=keys[t[name]]
        if all(counts[item[k]]==1 for k in ('mouth','floor')):
            item['proposed_step']=dict(kind='span',mode='step',faces=[item['mouth'],item['floor']],
                                       value=t['floor_depth'])
        out.append(item)
    return out
