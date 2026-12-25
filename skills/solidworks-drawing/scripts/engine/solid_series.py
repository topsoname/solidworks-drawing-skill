"""Co-planar rows and complete rectangular grids of approved solid bores.

Suggestions in the inspection report never authorize merging by themselves.
Actual actions name all real entry walls. Only native, visible opening edges
can carry a shared callout or a connected center mark.
"""
from collections import defaultdict
from math import dist
from bore_pitch import _geometry as _shape
from turret_reproject import dot

from association_guard import require, AssociationError
from feature_views import rim_options, _ok
from turret_drill_text import D

EPS=.001


def _geometry(h):
    return _shape(h,oblique_row=True)


def _grid(points):
    axes=[]
    for i in (0,1):
        vals=sorted(p[i] for p in points)
        levels=[]
        for v in vals:
            if not levels or v-levels[-1]>EPS:
                levels.append(v)
        axes.append(levels)
    xs,ys=axes
    if len(xs)*len(ys)!=len(points):return
    cells={}
    for j,p in enumerate(points):
        a=min(range(len(xs)),key=lambda i:abs(xs[i]-p[0]))
        b=min(range(len(ys)),key=lambda i:abs(ys[i]-p[1]))
        if (a,b) in cells:return
        cells[a,b]=j
    return [[cells[x,y] for x in range(len(xs))] for y in range(len(ys))]


def validate(group):
    require(len(group)>1,'合标至少需要两个实际孔口')
    g=_geometry(group[0])
    require(g and all(_geometry(h)==g for h in group),'孔口面、方向、各层直径、深度或终止条件不一致')
    n=group[0]['entry']['normal']
    b=max(range(3),key=lambda i:abs(n[i]))
    pts=[h['entry']['center'] for h in group]
    stations=[dot(n,p) for p in pts]
    require(max(stations)-min(stations)<EPS,'合标孔口不共面')
    if abs(abs(n[b])-1.)>1.e-7:
        # Native auxiliary right = model Z. Up = outward normal cross Z.
        # Dropping a model coordinate can shorten or even fold a sloped row.
        grid=_grid([(z,n[1]*x-n[0]*y) for x,y,z in pts])
    else:
        grid=_grid([tuple(x for j,x in enumerate(p) if j!=b) for p in pts])
    require(grid,'只对完整的直列或矩形孔组自动合标，错列及分布圆需另核实')
    return grid


def _check_tips(group,faces):
    if group[0]['other'].get('mode')!='tip':return
    angles=[]
    for h in group:
        cone=faces.get(h['other']['plane'])
        require(cone and cone['code'][0]==4003 and len(cone['props'])>=8,'钻尖锥面不完整')
        angles.append(cone['props'][7])
    require(max(angles)-min(angles)<.001,'同深孔的钻尖角不同，分开表达')


def _clear(runs,ids,shapes,scale):
    # A concentric projected shoulder does not count as another opening.
    # An interposed circular opening would read as part of this same row.
    centers=[shapes[i][2:4] for i in ids]
    for j,g in shapes.items():
        if j in ids or len(g)<10 or g[1]!='c' or g[5]<359.98:continue
        if abs(g[6]-g[7][2])>.001 or any(dist(p,g[2:4])<.002 for p in centers):continue
        for r in runs:
            x,y,u,v=r['line']
            length=dist((x,y),(u,v))
            if length<.001:return False
            dx,dy=g[2]-x,g[3]-y
            t=(dx*(u-x)+dy*(v-y))/length
            side=abs(dx*(v-y)-dy*(u-x))/length
            if 0.<t<length and side<.5*g[4]*scale+.05 and g[4]*scale<length:
                return False
    return True


def suggestions(profiles,faces,keys):
    """Keep different cuts apart. The caller still checks process and purpose."""
    buckets=defaultdict(list)
    for h in profiles:
        shape=_geometry(h)
        if not shape:continue
        parent=tuple(faces[i].get('ft') for i in h['faces'])
        if any(name in (None,'','?') for name in parent):continue
        buckets[shape,parent].append(h)
    rows=[]
    for group in buckets.values():
        if len(group)<2:continue
        try:
            grid=validate(group)
            _check_tips(group,faces)
        except AssociationError:continue
        h=group[0]
        walls=[keys[group[i]['entry']['face']] for row in grid for i in row]
        if len(set(walls))!=len(walls):continue
        rows.append(dict(candidate_only=True,faces=walls,carrier=keys[h['entry']['plane']],
                         kind=h['kind'],grid=[len(grid),len(grid[0])],diameter=h['entry']['diameter']))
    return rows


def choose(group,all_groups):
    """Prefer an already useful cardinal section. Tie-break by model coordinates."""
    def key(h):
        a=h['entry']
        n=a['normal']
        axis=max(range(3),key=lambda j:abs(n[j]))
        score=[0,0,0]
        for other in all_groups:
            if other is group or other[0]['kind']=='through':continue
            for j in range(3):
                if j!=axis and any(dist(x['entry']['normal'],n)<EPS and
                    abs(x['entry']['center'][j]-a['center'][j])<EPS for x in other):
                    score[j]+=1
        return (-max(score),tuple(a['center']))
    return min(group,key=key)


def _opposed_pair(opts,group,shapes,ff,data):
    """Two matching ears separated solely by a larger coaxial recess.

    Keep the approved quantity but never connect across the unrelated centre.
    Both the outer land and spatial midpoint must be proved in this view.
    """
    if len(opts)!=2 or group[0]['kind']!='through':
        return
    from feature_views import _matches,_camera
    from turret_patterns import _front,_axis,_coaxial
    k=opts[0]['view']
    m=_camera(data.views[k])
    a,b=(h['entry'] for h in group)
    mid=[(x+y)*.5 for x,y in zip(a['center'],b['center'])]
    normal=a['normal']
    p,q=[shapes[z['edges'][0]][2:4] for z in opts]
    length=dist(p,q)
    if not m or length<.001:return
    plane=a['plane']
    land=None
    nested=[]
    for j,g in shapes.items():
        if j in (opts[0]['edges'][0],opts[1]['edges'][0]) or g[1]!='c' or g[5]<359.98:
            continue
        dx,dy=g[2]-p[0],g[3]-p[1]
        u,v=q[0]-p[0],q[1]-p[1]
        if not 0.<dx*u+dy*v<length**2:continue
        if abs(dx*v-dy*u)/length>g[4]*m[12]/2+.05:continue
        if not _front(g,m[12]):continue
        if (g[4]<=a['diameter']+EPS or (g[4]+a['diameter'])*m[12]>=length-EPS or
                not _matches(m,g[9],(g[2],g[3],g[6])) or g[10:11]==['section_only']):
            return
        off=sum(n*(x-y) for n,x,y in zip(normal,g[9],mid))
        if off>EPS or dist(g[9],[x+n*off for x,n in zip(mid,normal)])>EPS:return
        adj=data.A[k].get(j,())
        if len(adj)!=2:return
        walls=[ff[i] for i in adj if i in ff and ff[i]['code'][0]==4002 and ff[i].get('rev')]
        if len(walls)!=1:return
        wall=walls[0]
        if (abs(sum(x*y for x,y in zip(_axis(wall),normal)))<.99999999 or
                not _coaxial(wall,g[9]) or abs(2*wall['props'][6]-g[4])>EPS):
            return
        if abs(off)<=EPS:
            if plane not in adj or land is not None:return
            land=g[4]
        else:nested.append(g[4])
    if land is None or any(d>=land-EPS for d in nested):return
    return [rim_mark(data,t) for t in opts]


def openings(group,ff,data,view=None,ring=None):
    """Do not connect partially occluded rows, a rear rim or an unrelated hole."""
    from turret_sw_centers import center_plan
    grid=None if ring else validate(group)
    _check_tips(group,ff)
    by=defaultdict(list)
    for h in group:
        require(all(_ok(ff[i],'holes') for i in h['faces']),'合标组中有孔壁不在加工范围内')
        for o in rim_options(data,ff,h,view=view,carrier=h['entry']['plane'],entry_only=True):
            by[o['view']].append(dict(o,member=h['entry']['face']))
    k=next((k for k in by if len(by[k])==len(group)),None)
    require(k is not None,'没有同时完整显示全部指定孔口的正视图')
    opts=by[k]
    ids=[o['edges'][0] for o in opts]
    shapes=data.G[k]
    if ring:
        from pitch_native import plan
        return opts,plan(data,k,ids,ring,ff)
    def run(ix):
        e=[ids[i] for i in ix]
        return dict(members=e,line=[*shapes[e[0]][2:4],*shapes[e[-1]][2:4]])
    runs=[run(ix) for ix in [*grid,*zip(*grid)] if len(ix)>1]
    if not _clear(runs,ids,shapes,opts[0]['scale']):
        separate=_opposed_pair(opts,group,shapes,ff,data)
        require(separate,'成组孔心之间另有孔口，需分组或换视图')
        return opts,separate
    rows=center_plan(k,shapes,runs,[])
    require(len(rows)==1 and rows[0]['kind']==3 and set(rows[0]['ix'])==set(ids),
            '无法建立一个连通且唯一的中心符号组')
    return opts,rows[0]


def cut_mates(q,group,representative):
    """Recover cut generators of the other members without copying dimensions.

    A circular mark above a section does not establish that the section cut
    this bore. A chord, hidden wall, or an offset projected at another depth
    cannot pass the opposed 3D radius and section-plane tests.
    """
    from turret_sections import section_source, width_pair
    lines=[(i,g[8],g[9]) for i,g in q.edges.items() if g[1]=='l' and len(g)>=10]
    for h in group:
        e=h['entry']
        if e['face']==representative:continue
        if abs(dot(e['normal'],q.a[2:9:3]))>1.e-6:continue
        cfg=section_source(h)
        for t in cfg['stages']:
            d=t['diameter']
            try:
                edges,_=width_pair(lines,cfg,d,t['start'],t['end_limit'],q)
            except AssociationError:
                continue
            yield dict(kind='diameter',edges=edges,value=d)


def rim_mark(data,t):
    """Only pass a selected rim from rim_options. The circle must be true size."""
    from turret_sw_centers import center_plan
    from turret_patterns import _front
    k=t['view']
    i,=t['edges']
    shapes=data.G[k]
    row,=center_plan(k,shapes,[dict(members=[i])],[])
    m=row['members'][0]
    scale=t['scale']
    require(row['kind']==2 and scale>0. and abs(m['d']-t['value'])<EPS,
            '中心符号与量取的正视孔口不匹配')
    r=scale*m['d']/2
    extra=2.
    # Limit a plain cross to the material available before the next rim.
    # Edge-on circles and concentric boss edges are not neighbouring holes.
    for j,g in shapes.items():
        if j==i or g[1]!='c' or g[5]<359.98 or not _front(g,scale):
            continue
        d=dist(m['p'],g[2:4])
        if d<=r+EPS:continue
        gap=d-r-scale*g[4]/2
        if gap>=-EPS:
            # Reserve room for a second mark even if its feature is processed later.
            extra=min(extra,gap*.40)
    extend=extra>=.65 and r>=4.
    reach=r+extra if extra>=.65 else min(2.,max(min(.45,r*.7),r-.6))
    size=extra if extend else reach
    row['cross']=dict(size=size/scale,reach=reach,extend=extend)
    from feature_views import _camera
    row['normal']=list(_camera(data.views[k])[2:9:3])
    return row


def _on_axis(row,prior):
    """The base cross of a circular set counts only on the same measured model axis."""
    if prior.get('kind')!=4 or not prior['connect']&8 or prior['k']!=row['k']:
        return False
    member=row['members'][0]
    if dist(prior['center'],member['p'])>.002:return False
    n=row['normal']
    require(len(prior['members'])>=3,'分布圆的中心标记缺少实测孔口')
    for p in prior['members']:
        v=[a-b for a,b in zip(p['xyz'],member['xyz'])]
        z=sum(x*u for x,u in zip(v,n))
        r=sum((x-z*u)**2 for x,u in zip(v,n))**.5
        require(abs(r-prior['diameter']/2)<.002,'分布圆中心与通孔投影重合但轴线不一致')
    return True


def _same_mark(row,old):
    """Do not coalesce an end-on overlap or a different edge at the same depth."""
    if row['kind'] in (3,4):
        if old['kind']!=row['kind'] or set(row['ix'])!=set(old['ix']):return False
        if row['kind']==4 and (not old.get('dimension') or
                abs(row['diameter']-old['diameter'])>.001 or dist(row['center'],old['center'])>.002):
            return False
    elif not set(row['ix']).issubset(old['ix']):
        return False
    for i,p in zip(row['ix'],row['members']):
        q=old['members'][old['ix'].index(i)]
        if (dist(p['xyz'],q['xyz'])>.001 or dist(p['p'],q['p'])>.002 or
                abs(p['d']-q['d'])>.001 or abs(p['z']-q['z'])>.002):
            return False
    return True


def center_sets(batch,items,plans,angles=None,standard=None):
    """Mark every physical opening once, preserving earlier unrelated marks."""
    from turret_sw_centers import create_group
    b=batch.b
    marks=[]
    pending=[]
    for item in items:
        plan=item.get('native_group')
        if plan:marks.extend(plan if isinstance(plan,list) else [plan])
    # Establish the outer pitch sketch before any smaller ring or centre
    # cross, including when the caller lists the central bore first.
    marks.sort(key=lambda r:-r['diameter'] if r['kind']==4 else 0.)
    for row in marks:
        k=row['k']
        ids=set(row['ix'])
        def intersects(other):
            return (other['k']==k and other.get('kind') in (2,3,4) and
                    (ids.intersection(other['ix']) or any(
                        dist(a['p'],p['p'])<.002 for a in other['members'] for p in row['members'])))
        prior=[r for r in plans if intersects(r)]
        if prior:
            require(len(prior)==1 and _same_mark(row,prior[0]),'同一孔口已有冲突的中心组')
            continue
        if row['kind']==2 and any(_on_axis(row,p) for p in plans):
            continue
        for i in ids:batch.verify_edge(k,i)
        cm=create_group(b,k,row)
        if row['kind']==4:
            from pitch_native import write
            write(batch,row,cm)
            if row['clocking']:pending.append(row)
        plans.append(row)
    for row in pending:
        from pitch_native import clock
        clock(batch,row,angles,standard)


def check(record,receipt,by):
    faces=receipt.get('series')
    if not faces:return
    require(receipt['face'] in faces and len(faces)==len(set(faces)) and all(i in by for i in faces),
            '孔组合标成员缺失或重复')
    if receipt.get('pitch_circle'):
        from pitch_native import verify
        verify(receipt,by,record)
    else:
        validate([by[i] for i in faces])
    if receipt['role']=='depth':return
    parts=''.join(t[0] for t in record['text']).replace(' ','')
    require(parts.startswith(str(len(faces))+'-'+D) or parts.startswith(str(len(faces))+'-Ø'),
            '孔数或直径前缀在重建后发生变化')
