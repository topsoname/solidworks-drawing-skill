"""Verify a longitudinal diameter back to its own rim or two opposing section edges."""
from math import dist, pi

from process_chain import require
from process_rough_stations import _basis, _eq, _match, _project, _trace


def _cylinder(target,axis,center,radius):
    require(target[0]=='edge','直径必须关联模型边')
    supports=[item[4] for item in target[2] if item[:2]==['face',4002]]
    require(len(supports)==1,'直径所指的圆柱面不唯一')
    p=supports[0]
    require(_eq(1000*p[6],radius) and abs(abs(p[3+axis])-1)<.000001 and
            all(_eq(1000*p[i],center[i]) and abs(p[i+3])<.000001
                for i in range(3) if i!=axis),'相邻圆柱面的直径或轴线不符')
    return target[1]


def _reference(targets,axis,origin,radius,mat,k):
    edges=[_cylinder(e,axis,origin,radius) for e in targets]
    if len(edges)==1:
        a=edges[0]
        require(a[0]=='circle' and _eq(a[4],2*pi) and _eq(a[3],radius) and
                abs(abs(a[2][axis])-1)<.000001 and
                all(_eq(a[1][i],origin[i]) and abs(a[2][i])<.000001
                    for i in range(3) if i!=axis),'直径关联的圆边不同轴、不完整或半径不符')
        return [a[1][axis]]
    require(len(edges)==2 and all(e[0]=='line' for e in edges),'剖面直径要求两条相对母线')
    ends=[]
    vectors=[]
    for _,a,b in edges:
        uv=[a[i]-origin[i] for i in range(3) if i!=axis]
        require(abs(a[axis]-b[axis])>.0001 and all(_eq(a[i],b[i]) for i in range(3) if i!=axis)
                and _eq(dist([0.,0.],uv),radius),'剖面线没有沿真实母线')
        require(_eq(abs(_project(a,1-k,mat)-_project(origin,1-k,mat)),radius*mat[12]),
                '母线不在过轴剖面上')
        ends.append(sorted([a[axis],b[axis]]))
        vectors.append(uv)
    require(all(_eq(a,b) for a,b in zip(*ends)) and all(_eq(u,-v) for u,v in zip(*vectors)),
            '剖面两条母线并非同一轴段的对边')
    return ends[0]


def _same(ends,straight):
    if len(ends)==1:
        return any(_eq(x,ends[0]) for x in straight)
    return all(_eq(a,b) for a,b in zip(ends,straight))


def _one(record,d,profile,mat,size):
    axis=profile['axis']
    origin=profile['origin']
    k,base,scale=_basis(mat,axis)
    dim=record['dimension']
    require(dim.get('axis')=='hv'[1-k] and not size['reference'],'直径方向不符或仅为参考尺寸')
    diameter=float(size['printed_mm'])
    radius=diameter/2
    ends=_reference(record['targets'],axis,origin,radius,mat,k)
    found=[s for s in profile['segments'] if 'wall_face' in s and
           _eq(s['diameter'],diameter) and _same(ends,s['straight'])]
    require(len(found)==1,'实测圆柱面的端界与标注不同或不唯一')
    seg=found[0]
    center=_project(origin,1-k,mat)
    tips=sorted(([a[0]*1000,a[1]*1000] for a in d['dd']['arrows']),key=lambda xy:xy[1-k])
    require(len(tips)==2 and _match(tips[0][k],tips[1][k]),'直径箭头不齐或缺失')
    origins=[base+s*scale for s in ends]
    shifts=[_trace(record['lines'],center+sign*radius*abs(scale),tip,1-k,origins)
            for sign,tip in zip((-1,1),tips)]
    require(_match(*shifts),'两条直径界线的折弯偏移不同')
    return dict(name=record['name'],view=record['view'],key=size['key'],face=seg['wall_face'],
                side=seg['side'],diameter=diameter,printed_mm=size['printed_mm'],
                edges=ends,straight=seg['straight'],ends=seg['ends'],
                function=seg.get('function'),paper_shift=shifts)


def _group_support(record,row,axis):
    """A single circular edge fixes one end. Also verify its *other* limit.

    Only unsectioned full cylinders can drive a shared external diameter.
    The selected face carries its own area and axial box in native readback.
    A changed width or blend can leave the chosen edge exactly in place.
    """
    edge,=record['targets']
    support,=[item for item in edge[2] if item[:2]==['face',4002]]
    area,box=support[2:4]
    limits=[box[axis],box[axis+3]]
    expected=pi*row['diameter']*abs(row['straight'][1]-row['straight'][0])
    require(all(abs(a-b)<.0011 for a,b in zip(limits,row['straight'])) and
            abs(area-expected)<max(.0011,expected*.0000001),
            '合标直径所指圆柱的轴向范围或实测表面积与模型不符')


def check_diameters(profile,proof,display,view,sizes,*,mode='individual'):
    from process_diameter_groups import groups,verify
    assigned={f:g for g in groups(profile,mode) for f in g['faces']}
    mat=proof['views'][view]['transform']
    needed={v['face'] for v in profile['profile'] if v['kind']==4002}
    records={(r['view'],r['name']):r for r in proof['records'] if r['kind']==4}
    rows=[]
    checks=[]
    seen={}
    for size in sizes:
        if size['view']!=view or size['kind']!='diameter':
            continue
        name=size['name']
        try:
            record=records[view,name]
            live=display[size['key']]
            row=_one(record,live,profile,mat,size)
            group=assigned.get(row['face'])
            quantity=size.get('quantity',1)
            require(type(quantity) is int and quantity>=1,'直径数量无效')
            if group:
                _group_support(record,row,profile['axis'])
                k,base,scale=_basis(mat,profile['axis'])
                tips=[[h[0]*1000,h[1]*1000] for h in live['dd']['arrows']]
                batch=verify(profile,group,row,quantity,record['lines'],tips,k,base,scale)
            else:
                require(quantity==1,'重复数字没有对应的相同槽组')
                batch=[row]
        except (KeyError,TypeError,ValueError,IndexError,OverflowError) as e:
            checks.append(dict(kind='diameter_association',name=name,detail=str(e)))
            continue
        for entry in batch:
            if entry['face'] in seen:
                checks.append(dict(kind='diameter_repeated',names=[seen[entry['face']],name]))
            seen[entry['face']]=name
            rows.append(entry)
    for face in sorted(needed-seen.keys()):
        checks.append(dict(kind='diameter_missing',face=face))
    return dict(measurements=rows,checkpoints=checks,complete=not checks)
