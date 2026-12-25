"""装配中先核约束实体，再核三维真实接触。所有坐标换算到箱体模型的毫米系。"""
from math import dist,sqrt,cos,pi
from itertools import product
from collections import defaultdict
def dot(u,v):return sum(a*b for a,b in zip(u,v))
def add(u,v):return tuple(a+b for a,b in zip(u,v))
def sub(u,v):return tuple(a-b for a,b in zip(u,v))
def scaled(u,k):return tuple(a*k for a in u)
def norm(u):return sqrt(dot(u,u))
def unit(u):
    length=norm(u)
    if length<1.e-9:raise ValueError('零方向')
    return scaled(u,1./length)
def project(x,d):return sub(x,scaled(d,dot(x,d)))
def _move(ubic,frame):
    a,b=ubic,frame
    if abs(a[12]-1)>1.e-6 or abs(b[12]-1)>1.e-6:raise ValueError('非单位装配比例')
    def rotate(x):return tuple(sum(x[k]*a[3*k+j]for k in range(3))for j in range(3))
    def unrotate(v):return tuple(dot(v,b[j:j+3])for j in range(0,9,3))
    delta=scaled(sub(a[9:12],b[9:12]),1000)
    return lambda xyz:unrotate(add(rotate(xyz),delta)),lambda d:unrotate(rotate(d))
def _ends(b,fn,direction):
    vals=[dot(fn(x),direction)for x in product(*(t for t in zip(b[:3],b[3:])))]
    return (min(vals),max(vals))
def match(mates,faces,part,eps=.01):
    """用模型局部几何核对配合的实际父面，拒绝只按名称或装配树序号归属。"""
    links=[]
    for row in mates:
        entities=row.get('entities',())
        chosen=[v for v in entities if v.get('file')==part and v.get('ref')is not None]
        if len(chosen)!=1:continue
        entity=chosen[0]
        ids=[i for i,f in enumerate(faces) if f['code'][0]==entity.get('kind') and
             max(abs(a-b)for a,b in zip(f['code'][2],entity['ref']))<=eps and
             (entity.get('area')is None or abs(f['code'][1]-entity['area'])<.05)]
        if len(ids)!=1:continue
        for other in entities:
            if other is entity:continue
            links.append(dict(face=ids[0],mate=row['kind'],link=other['name'],component=other['file']))
    return links
def cylinders(faces,frame,pairs,tolerance=.15,*,exterior=False):
    """Opposite senses and a real common length, in the local component frame."""
    from bisect import bisect_left,bisect_right
    bores=[]
    for i,f in enumerate(faces):
        if f['code'][0]!=4002 or bool(f['rev'])==exterior:continue
        p=f['props'];d=unit(p[3:6])
        if max(map(abs,d))<.999999:continue
        lo,hi=_ends(f['code'][2],lambda x:x,d)
        if d[max(range(3),key=lambda j:abs(d[j]))]<0:
            d=scaled(d,-1.)
            lo,hi=-hi,-lo
        bores.append((i,d,project(p[:3],d),2*p[6],lo,hi))
    if not bores:return []
    by_size=sorted(bores,key=lambda row:row[3])
    diameters=[row[3] for row in by_size]
    links=[]
    for component in pairs['leaves']:
        part=pairs['parts'][component['key']]
        if component['key'].partition('@')[2]!=part['active']:continue
        trans,rotate=_move(component['xf'],frame)
        for j,face in enumerate(part['faces']):
            if face['typ']!=4002 or bool(face['inside'])!=exterior:continue
            p=face['p']
            first=bisect_left(diameters,2*p[6]-tolerance-1.e-9)
            last=bisect_right(diameters,2*p[6]+tolerance+1.e-9)
            if first>=last:continue
            u=unit(rotate(p[3:6]));center=trans(p[:3])
            for i,d,c,diam,lo,hi in by_size[first:last]:
                if abs(dot(d,u))<.999999 or abs(2*p[6]-diam)>tolerance:continue
                # 局部轴与包围盒平行时，轴向两边界可由各自端面精确取得。
                if max(map(abs,unit(p[3:6])))<.999999:continue
                s,e=_ends(face['box'],trans,d)
                left,right=max(s,lo),min(e,hi)
                length=right-left
                if length<.02:continue
                # A short angular error can place the near end on the bore
                # and the far end outside it. Check both in the same frame.
                position=dot(center,d)
                offsets=[dist(project(add(center,scaled(u,(z-position)/dot(u,d))),d),c)
                         for z in (left,right)]
                if max(offsets)>.02:continue
                a,b,da,db=(s,e,p[6]*2,diam) if exterior else (lo,hi,diam,p[6]*2)
                u0,u1=(lo,hi) if exterior else (s,e)
                links.append(dict(face=i,name=component['name'],part=part['part'],entity=j,
                      part_name=part['props'].get('名称'),diameter=da,shaft=db,
                      delta=round(max(offsets),5),length=round(length,4),axis=d,center=c,
                      start=a,stop=b,shaft_span=[round(u0,5),round(u1,5)],
                      engagement=[round(left,5),round(right,5)]))
    return links
def stack(faces,frame,pairs,items,normal,eps=.015):
    """穿过中间垫片逐层找匹配的反向平面。保留零件路径用于消除包围盒近接误判。"""
    n=unit(normal)
    if max(map(abs,n))<.999999:return []
    axes=[i for i in range(3)if abs(n[i])<1.e-6]
    def pt(box,j):return (box[j]+box[j+3])*.5
    linked=[]
    for leaf in pairs['leaves']:
        row=pairs['parts'][leaf['key']]
        if leaf['key'].partition('@')[2]!=row['active']:continue
        move,rot=_move(leaf['xf'],frame)
        planes=[]
        for j,f in enumerate(row['faces']):
            if f['typ']!=4001 or abs(dot(rot(f['p']),n))<.999999:continue
            vertices=[move(x)for x in product(*zip(f['box'][:3],f['box'][3:]))]
            v1,v2=min(dot(z,n)for z in vertices),max(dot(z,n)for z in vertices)
            if v2-v1>eps:continue
            box=[min(z[k]for z in vertices)for k in range(3)]+[max(z[k]for z in vertices)for k in range(3)]
            planes.append([j,round(v1,4),dot(rot(f['p']),n),box])
        for k,x,s,box in planes:
            if s>0:continue
            def overlap(a,b):return min(min(a[h+3],b[h+3])-max(a[h],b[h])for h in axes)
            hits=[i for i in items if abs(dot(faces[i]['code'][2][:3],n)-x)<eps and
                  overlap(faces[i]['code'][2],box)>.1 and dot(faces[i]['props'][:3],n)>.99999]
            if not hits:continue
            exitplanes=[(j,t,box2)for j,t,y,box2 in planes if y>0 and t>x and overlap(box,box2)>.1]
            linked.append(dict(faces=hits,component=leaf['name'],id=leaf['key'],distance=x,
                               box=box,opposite=exitplanes))
    return linked

def match_stack(faces,frame,pairs,pads,links):
    """两级接触。安装台—薄垫—导轨，侧肩—定位垫—同一滑块。用关系链找主侧。"""
    if not pads:return {}
    n=unit(faces[pads[0]]['props'])
    def trace(ids,normal):
        groups=stack(faces,frame,pairs,ids,normal)
        found=[]
        for d in groups:
            # 逐层比较两张反向平面，排除只靠包围盒相邻的同向面。
            for j,z,box in d['opposite']:
                if z-d['distance']>min(half for half in [norm(sub(box[:3],box[3:]))/2,100]):continue
                virtual=[{'props':normal,'code':[4001,None,box]}]
                for hit in stack(virtual,frame,pairs,[0],normal):
                    if hit['component']==d['component']:continue
                    found.append(dict(faces=d['faces'],intermediate=d['component'],carrier=hit['component'],
                         thickness=round(z-d['distance'],4),offset=d['distance']))
        return found
    first=trace(pads,n)
    if not first:return {}
    counts=defaultdict(set)
    keys={leaf['name']:leaf['key'] for leaf in pairs['leaves']}
    for hit in first:counts[keys[hit['carrier']]].update(hit['faces'])
    active=[k for k,ids in counts.items() if ids==set(pads)]
    if len(active)!=1:return dict(uncertain=first)
    seats={p['carrier']:p for p in first if keys[p['carrier']]==active[0]}
    if len(seats)!=len(pads):return dict(uncertain=first)
    def full(key):
        if key in keys:return key
        found=[k for k in keys if key and k.endswith('/'+key)]
        return found[0] if len(found)==1 else None
    origins={t['intermediate']for t in seats.values()}
    evidence={full(t['link'])for t in links if t['face']in pads and t['mate']in (0,5)}
    if len(origins & evidence)<2:return dict(uncertain=first)
    shoulders=defaultdict(list)
    for i,f in enumerate(faces):
        if f['code'][0]!=4001 or abs(dot(f['props'],n))>.0001:continue
        if max(map(abs,f['props']))<.999999:continue
        touching=any(t['face']==i and t['mate']==0 for t in links)
        if not touching:continue
        normal=tuple(round(a,5)for a in f['props'])
        shoulders[normal,round(dot(normal,f['code'][2][:3]),4)].append(i)
    candidates=[]
    for (normal,x),ids in shoulders.items():
        hits=[t for t in trace(ids,normal)if t['carrier']in seats and
              any(full(k['link'])==t['intermediate']and k['mate']==0 and k['face']in t['faces'] for k in links)]
        ab={j for h in hits for j in seats[h['carrier']]['faces']}
        b={j for h in hits for j in h['faces']}
        if len(ab)>=2 and len(b)>=1 and ab!=set(pads):
            candidates.append(dict(A1=sorted(ab),A2=sorted(set(pads)-ab),B=sorted(b),normal=normal,contacts=hits))
    answer=dict(supports=list(seats.values()),A=sorted(pads))
    if len(candidates)==1:answer.update(candidates[0])
    else:answer['candidates']=candidates
    return answer

def fit_axes(faces,frame,pairs,contacts,*,exterior=False):
    groups=defaultdict(list)
    for row in cylinders(faces,frame,pairs,exterior=exterior):
        d=row['axis']
        if d[max(range(3),key=lambda i:abs(d[i]))]<0:d=scaled(d,-1.)
        k=tuple(round(t,3)for t in (*d,*row['center']))
        groups[k].append(row)
    result=[]
    for key,rows in groups.items():
        ids=sorted({row['face']for row in rows})
        mates={rec['face'] for rec in contacts if rec['mate']==1 and rec['face']in ids}
        result.append(dict(direction=key[:3],center=key[3:],bores=ids,
                       mates=sorted(mates),components=len({row['name'] for row in rows}),
                       members=rows))
    result.sort(key=lambda g:(len(g['mates']),g['components'],len(g['bores'])),reverse=True)
    if exterior:
        for block in result:block['journals']=block.pop('bores')
    return result
