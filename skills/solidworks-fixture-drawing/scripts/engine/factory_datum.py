"""One physical origin per reference direction, even in reversed and displaced views."""
from collections import defaultdict
from math import dist
from fixture_sheet import require
from factory_job import dimension_envelope

def point(e,ref,axis):
    if not isinstance(ref,int):return e[2+axis+2*ref[1]]
    if e[1]=='l':require(abs(e[2+axis]-e[4+axis])<.002,'基准投影方向不对应')
    return e[2+axis]

def member(g,ref):
    return g[str(ref if isinstance(ref,int) else ref[0])]

def project(extent,matrix,d):
    # The support face, not its body box. Coordinates in part mm to paper mm.
    vi=matrix[d:9:3];s=matrix[12];ofs=matrix[9+d]*1000
    a=[sorted((q*x,q*y))for q,x,y in zip(vi,extent[:3],extent[3:])]
    return [ofs+s*sum(p[j]for p in a)for j in range(2)]

def plane(scene,view,d,ref):
    """Canonical unit normal and offset in the part, independent of paper position, scale and handedness."""
    m=scene['ex'][view]['mat'];scale=m[12]
    require(scale>0,'未获得有效视图比例')
    axis=m[d:9:3]
    require(abs(sum(x*x for x in axis)-1)<.00002,'投影矩阵不是单位方向')
    sign=next(1 if x>0 else -1 for x in axis if abs(x)>.00001)
    direction=tuple(round(sign*x,6)for x in axis)
    edge=member(scene['G'][view],ref)
    pos=point(edge,ref,d)
    return direction,round((pos-m[9+d]*1000)*sign/scale,4)

def shared_origins(scene,jobs,chosen=()):
    """Resolve each start back to the same plane. Source refs are part-specific, never sample coordinates."""
    known={}
    def add(view,d,ref):
        u,z=plane(scene,view,d,ref)
        if u in known:
            old=known[u]
            require(abs(old['offset']-z)<.003,f"{view} {'XY'[d]}向起算与{old['view']}不一致，模型坐标 {z} / {old['offset']}")
        else:known[u]=dict(view=view,axis=d,origin=ref,normal=list(u),offset=z)
    for v,d,r in chosen:add(v,d,r)
    for job in jobs:
        for d,ref in enumerate(job['origin']):add(job['view'],d,ref)
    return list(known.values())

def transfer(scene,origin,view,axis,*,prefer=None):
    """Find a genuine projected line on a reference plane. The back view may start at the right."""
    direction,z=plane(scene,*origin)
    matches=[]
    for name,e in scene['G'][view].items():
        if e[1]!='l' or abs(e[2+axis]-e[4+axis])>.001:continue
        v=int(name)
        u,y=plane(scene,view,axis,v)
        if u==direction and abs(y-z)<.003:
            length=abs(e[5-axis]-e[3-axis])
            matches.append((length,v))
    require(matches,f'{view} 未投出已确认基准面，需核实等效端点')
    if prefer is not None:
        require(any(j==prefer for _,j in matches),'指定起点与整图基准冲突')
        return prefer
    options=sorted(matches,reverse=True)
    if len(options)>1 and abs(options[0][0]-options[1][0])<.002:
        raise ValueError(f'{view} 同基准有多条等长投影，须按实际基准边确认')
    return options[0][1]

def stations(scene,view,ids,axis,datum,face=None,*,limits=None):
    """An entrance identifies a drilling operation. It does not set a new coordinate system."""
    g=scene['G'][view];m=scene['ex'][view]['mat'];s=m[12]
    edge=member(g,datum);start=point(edge,datum,axis)
    by={}
    for ref in ids:
        e=member(g,ref)
        require(e[1]=='c' and abs(e[5]-360)<.003 and 'projected' not in e,'孔位须量至正视孔心')
        loc=point(e,ref,axis)
        if face is not None:
            lo,hi=project(face,m,axis)
            require(lo-.005<=loc<=hi+.005,'孔心不在所认定加工面范围内')
        t=(loc-start)/s
        if abs(t)<.002:continue
        by.setdefault(round(t,3),ref)
    require(not by or min(by)*max(by)>0,'中心基准两侧分支须从同一基准分别起算')
    return [datum,*[by[z] for z in sorted(by,key=abs)]]

def connect(scene,view,items,axis):
    g=scene['G'][view];s=scene['ex'][view]['mat'][12]
    arcs=defaultdict(set);ledger={}
    for item in items:
        if item['k']!=view or item['kind']!='hv'[axis] or item.get('opt',{}).get('reference'):continue
        u,v=item['ref']
        p,q=[point(member(g,r),r,axis)for r in (u,v)]
        require(abs(abs(p-q)/s-item['mm'])<.002,'链段没有量到选定端点')
        p,q=round(p,5),round(q,5)
        arcs[p].add(q);arcs[q].add(p)
        ledger[tuple(sorted([p,q]))]=item['n']
    return arcs,ledger

def walk(scene,items,job):
    view=job['view'];g=scene['G'][view];m=scene['ex'][view]['mat'];s=m[12]
    ids=job['ids'];stop=job['origin'];result=[]
    require(len(set(ids))==len(ids)and ids,'孔组不明确')
    for d in (0,1):
        base=stop[d]
        limits=job.get('sharp_limits')
        if limits is not None:require(job.get('sharp_reason'),'虚交点缺少工艺依据')
        sequence=stations(scene,view,ids,d,base,job['face'],limits=limits)
        coords=[round(point(member(g,r),r,d),5)for r in sequence]
        first=coords[0]
        if job.get('table'):
            result.append({'datum':first,'source':'table','count':len(ids)})
            continue
        arcs,ledger=connect(scene,view,items,d)
        # Permit only an outward path from the approved root, through declared stations.
        allowed=set(coords)
        for r in (job.get('steps') or ((),()))[d]:allowed.add(round(point(member(g,r),r,d),5))
        known={first:[]};queue=[first]
        while queue:
            u=queue.pop(0)
            for v in sorted(arcs[u]&allowed):
                if v in known or abs(v-first)+.001<abs(u-first):continue
                known[v]=known[u]+[ledger[tuple(sorted([u,v]))]];queue.append(v)
        missed=[q for q in coords[1:]if q not in known]
        require(not missed,f'{view} {"XY"[d]} 向孔位未从整件同向基准接入 {missed}')
        result.append({'datum':first,'stations':[round(abs(q-first)/s,3) for q in coords[1:]],'chains':[known[q]for q in coords[1:]]})
    return result

def verify(scene,items,jobs,span,expect):
    whole=dimension_envelope(items,scene,span)
    require(not whole['missing'],'长宽高缺直接外形尺寸 '+str(whole['missing']))
    roots=shared_origins(scene,jobs,[c for j in jobs for c in j.get('basis',())])
    seen=set();plans=[]
    for j in jobs:
        k=j['view'];ids=j['ids'];keys={(k,u)for u in ids}
        require(not seen&keys,'同一个孔位多次交代')
        seen.update(keys)
        plans.append([k,walk(scene,items,j)])
    require(seen=={(k,i)for k,v in expect.items()for i in v},'实体清单和孔位定位不一致')
    return {'overall':whole,'local':plans,'origins':roots}
