"""Choose a true-size view using visible edges of the confirmed feature.

Inputs are scan_views records. An edge in two views is not interchangeable.
Return local edge ids for this scan only. No drawing or CAD session is opened.
"""
from collections import defaultdict
from math import dist, isfinite, hypot

from association_guard import require
from turret_reproject import dot, dif
from drawing_rules import eligible_face

EPS = .001


def _ok(f, operation):
    # Legacy colors do not override a confirmed, case-specific selection.
    return not f.get('shop_stock') and ('shop_uses' not in f or eligible_face(f, operation))


def _unit(v):
    return len(v) == 3 and all(isfinite(a) for a in v) and abs(hypot(*v)-1.) < 1.e-6


def _camera(meta):
    m = meta.get('mat', meta.get('ar'))
    if (not m or len(m) < 13 or not all(isfinite(x) for x in m[:13]) or m[12] <= 0
            or abs(m[12]-meta.get('scale',0.)) > 1.e-7):
        return
    u, v, n = (m[j:9:3] for j in range(3))
    if not all(_unit(q) for q in (u,v,n)) or max(abs(dot(a,b)) for a,b in ((u,v),(u,n),(v,n))) > 1.e-6:
        return
    return m


def _matches(m, xyz, sheet):
    """Both paper axes AND viewing depth must refer to the same model point."""
    if not xyz or len(xyz)!=3 or not all(isfinite(x) for x in xyz):
        return False
    uvw = [1000*m[9+j] + m[12]*dot(xyz,m[j:9:3]) for j in range(3)]
    return dist(uvw,sheet) <= EPS*m[12]+2.e-6


def _views(data, only):
    for k, edges in data.G.items():
        if only is not None and k!=only:
            continue
        meta=data.views[k]
        # A cut boundary is not an opening. Detail views can clip a pair.
        if meta.get('type',7) not in (4,5,6,7,8):
            continue
        m=_camera(meta)
        if m:
            yield k, edges, m


def _straight(g,m,dim):
    if len(g)<10 or g[1]!='l':
        return False
    if not (_matches(m,g[8],(g[2],g[3],g[6])) and _matches(m,g[9],(g[4],g[5],g[7]))):
        return False
    tol=EPS*m[12]+2.e-6
    return (abs(g[2+dim]-g[4+dim]) <= tol and abs(g[6]-g[7]) <= tol
            and abs(g[3-dim]-g[5-dim]) >= .25)


def _pairs(data,k,edges,m,dim,faces,ids,carrier):
    """Each side must belong to its own wall and a front-facing land."""
    rows=defaultdict(list)
    for j,g in edges.items():
        adj=data.A[k].get(j,())
        if len(adj)!=2 or not set(ids).intersection(adj) or not _straight(g,m,dim):
            continue
        for wall,land in (adj,adj[::-1]):
            if wall not in ids or land not in faces or (carrier is not None and land!=carrier):
                continue
            f=faces[land]
            if f['code'][0]!=4001 or not _unit(f['props']) or dist(f['props'],m[2:9:3])>1.e-5:
                continue
            lo,hi=sorted((g[3-dim],g[5-dim]))
            rows[wall].append((j,g,lo,hi,land))
    for a in rows[ids[0]]:
        for b in rows[ids[1]]:
            overlap=min(a[3],b[3])-max(a[2],b[2])
            if abs(a[1][6]-b[1][6]) > EPS*m[12]+2.e-6:
                continue
            yield a,b,overlap


def _step(data,k,edges,m,dim,faces,a,b,normal):
    """A step needs a side wall between the same two 3D corners, in this view.

    A second opposite wall can enclose a clear recess for the dimension.
    A shoulder with just one wall is still measurable, but has no such bay.
    """
    if a[4]!=b[4]:
        return
    cap,floor=sorted((a,b),key=lambda e:dot(e[1][8],normal),reverse=True)
    tol=EPS*m[12]+2.e-6
    # A real shoulder shares one station, without transverse overlap.
    if abs(cap[3]-floor[2])<=tol:
        direction=1
    elif abs(cap[2]-floor[3])<=tol:
        direction=-1
    else:
        return
    def ends(edge):
        return sorted(edge[1][8:10],key=lambda x:direction*dot(x,m[1-dim:9:3]))
    p,q,r=ends(cap)[1],*ends(floor)
    s=[x+y-z for x,y,z in zip(p,r,q)]
    side=[direction*x for x in m[1-dim:9:3]]
    def members(x,y,n):
        for j,g in edges.items():
            adj=data.A[k].get(j,())
            if (len(adj)!=2 or cap[4] not in adj or not _straight(g,m,1-dim)
                    or not any(dist(g[8],u)<EPS and dist(g[9],v)<EPS for u,v in ((x,y),(y,x)))):
                continue
            wall=faces.get(next((z for z in adj if z!=cap[4]),None))
            if wall and wall['code'][0]==4001 and _unit(wall['props']) and dist(wall['props'],n)<1.e-5:
                yield j
    if len(list(members(p,q,side)))!=1:
        return
    width=floor[3]-floor[2]
    hint=dict(inside=None,overlap=min(width,cap[3]-cap[2]))
    if (width>=12. and len(list(members(r,s,[-x for x in side])))==1
            and data.A[k].keys()<=edges.keys()):
        # Check all intervening silhouettes, including projected arcs.
        mid=(floor[2]+floor[3])/2
        lo,hi=sorted((cap[1][2+dim],floor[1][2+dim]))
        from turret_chains import _overlap
        band=_rect(dim,lo+.1,mid-5.,hi-.1,mid+5.)
        if hi-lo>=10. and not any(_overlap(_box(g,m[12]),band) for g in edges.values()):
            hint['inside']=mid
    return hint


def _rect(dim,a,b,c,d):
    return (b,a,d,c) if dim else (a,b,c,d)


def _box(g,scale):
    if g[1]=='c':
        x,y,r=g[2],g[3],g[4]*scale/2
        return (x-r,y-r,x+r,y+r)
    if g[1]=='l':
        x,y,p,q=g[2:6]
        return min(x,p),min(y,q),max(x,p),max(y,q)
    return (-float('inf'),)*2+(float('inf'),)*2


def _interior(c,bounds,other_views,occupied,precision):
    from turret_chains import _width, _overlap
    i='hv'.index(c['axis'])
    lo,hi=c['span']
    t=(lo+hi)/2
    lane=c['inside']
    w=_width(dict(c,precision=precision))
    # Two native arrows plus room for each witness, measured in paper mm.
    if hi-lo < w+8.:
        return
    label=_rect(i,t-w/2,lane-4,t+w/2,lane+4)
    line=_rect(i,lo,lane-1,hi,lane+1)
    if any(r[d]<bounds[d] or r[d+2]>bounds[d+2] for r in (label,line) for d in (0,1)):
        return
    for box in other_views:
        if _overlap(label,box,2.) or _overlap(line,box,2.):
            return
    for pair in occupied:
        if any(_overlap(label,r,1.) or _overlap(line,r,.5) for r in pair):
            return
    xy=[t,lane] if not i else [lane,t]
    return dict(c,xy=[round(z,5) for z in xy]),(label,line)


def _inclined(data,k,edges,m,dim,faces,ids,carrier,run=False):
    """Rectangular sloping land with two actual border rails.

    Width is a true translation in the view plane. A specified projection
    uses the cross edges at different depths. It never measures slope length.
    """
    found=defaultdict(list)
    along,across,eye=(m[j:9:3] for j in (dim,1-dim,2))
    for i,g in edges.items():
        adj=data.A[k].get(i,())
        if (len(adj)!=2 or len(g)<10 or g[1]!='l' or g[10:11]==['section_only'] or
                abs(g[2+dim]-g[4+dim])>EPS*m[12] or abs(g[3-dim]-g[5-dim])<.25 or
                not (_matches(m,g[8],(g[2],g[3],g[6])) and _matches(m,g[9],(g[4],g[5],g[7])))):
            continue
        for wall,land in (adj,adj[::-1]):
            if wall not in ids or land not in faces or land in ids or carrier not in (None,land):continue
            f=faces[land]
            normal=f.get('props',())
            if not (f['code'][0]==4001 and _unit(normal) and _ok(f,'location')
                    and 1.e-5<dot(normal,eye)<1.-1.e-7):continue
            # A width rail must be perpendicular to the measured side.
            # A run starts and ends at full-width, constant-depth edges.
            if abs(dot(normal,across if run else along))>1.e-6:continue
            if run:
                if abs(g[6]-g[7])>EPS*m[12]:continue
            elif abs(abs(dot(faces[wall]['props'],along))-1.)>1.e-8:continue
            if any(not all(lo-EPS<=x<=hi+EPS for x,lo,hi in zip(p,box,box[3:]))
                   for p in g[8:10] for box in (f['code'][2],faces[wall]['code'][2])):continue
            if abs(dot(dif(g[8],g[9]),faces[wall]['props']))>EPS:continue
            ends=sorted(g[8:10],key=lambda p:dot(p,across))
            if abs(dot(dif(*ends),normal))>EPS:continue
            found[wall,land].append((i,g,ends))
    for wall,land in found:
        if wall!=ids[0]:continue
        first=found[wall,land]
        second=found.get((ids[1],land),[])
        if len(first)!=1 or len(second)!=1:continue
        i,g,(p,q)=first[0]
        j,h,(r,s)=second[0]
        u,v=dif(q,p),dif(r,p)
        length=abs(dot(v,along))
        if (length<EPS or dist(dif(s,q),v)>EPS or abs(dot(v,across))>EPS
                or abs(dot(v,faces[land]['props']))>EPS or
                abs(dot(u,v))>EPS*min(hypot(*u),hypot(*v))):continue
        if run:
            if abs(dot(v,eye))<EPS:continue
        elif abs(dot(v,eye))>EPS or dot(v,faces[wall]['props'])>=0:continue
        # A diagonal fragment of an unrelated oblique face cannot define
        # either dimension, even if its projected endpoints happen to align.
        area=hypot(*u)*hypot(*v)
        if abs(area-faces[land]['code'][1])>max(.0002,area*1.e-7):continue
        limits=sorted((g[3-dim],g[5-dim]))
        span=sorted((g[2+dim],h[2+dim]))
        if abs(span[1]-span[0]-length*m[12])>.001*m[12]+.000005:continue
        yield dict(view=k,edges=[i,j],axis='hv'[dim],value=round(length,6),span=span,
                   scale=m[12],overlap=limits[1]-limits[0],lands=(land,land),
                   endpoints=(tuple(limits),tuple(limits)),inclined='run' if run else 'width')


def span_options(data,faces,ids,mode,*,view=None,carrier=None):
    """Identify a gap, shoulder depth or outside width without inventing a dimension relation."""
    require(mode in ('gap','outside','step','projected'), '请选择槽宽、台阶深度、外宽或斜面投影距')
    require(len(ids)==2 and len(set(ids))==2 and all(i in faces for i in ids),
            '需要两个互异的实际平面')
    walls=[faces[i] for i in ids]
    require(all(f['code'][0]==4001 and _unit(f['props']) and _ok(f,'location') for f in walls),
            '宽度须由两实际适用平面确定')
    u,v=[f['props'] for f in walls]
    if mode=='projected':
        require(carrier in faces and carrier not in ids and view in data.views,
                '投影距须指定斜面和实测视图')
        options=[q for k,edges,m in _views(data,view) for dim in (0,1)
                 for q in _inclined(data,k,edges,m,dim,faces,ids,carrier,run=True)]
        require(len(options)<=1,'斜面存在多个投影距，请核实方向')
        return options
    if mode=='step':
        require(dist(u,v)<=1.e-6,'台阶须由同向平面确定')
    else:
        require(hypot(*(a+b for a,b in zip(u,v))) <= 1.e-6,'两壁法向不相反')
    choices=[]
    for k,edges,m in _views(data,view):
        dim=next((i for i in (0,1) if abs(abs(dot(u,m[i:9:3]))-1.)<1.e-9
                  and abs(dot(u,m[2:9:3]))<1.e-6 and abs(dot(u,m[1-i:9:3]))<1.e-6),None)
        if dim is None:
            continue
        for a,b,overlap in _pairs(data,k,edges,m,dim,faces,ids,carrier):
            g,h=a[1],b[1]
            signed=dot(dif(h[8],g[8]),u)
            actual=abs(signed)
            if actual<=EPS:
                continue
            if mode=='step':
                geometry=_step(data,k,edges,m,dim,faces,a,b,u)
                if not geometry:
                    continue
            elif overlap>=.25 and (signed>0)==(mode=='gap'):
                geometry=dict(overlap=overlap)
            else:
                continue
            span=sorted((g[2+dim],h[2+dim]))
            if abs((span[1]-span[0])-m[12]*actual)>EPS*m[12]+2.e-6:
                continue
            choices.append(dict(view=k,edges=[a[0],b[0]],axis='hv'[dim],
                                value=round(actual,6),span=span,scale=m[12],**geometry,
                                lands=(a[4],b[4]),endpoints=((a[2],a[3]),(b[2],b[3]))))
    if not choices and mode=='outside':
        choices=[q for k,edges,m in _views(data,view) for dim in (0,1)
                 for q in _inclined(data,k,edges,m,dim,faces,ids,carrier)]
    # Long, exposed walls are more legible than a narrow projected remnant.
    # Stable geometric ordering avoids reliance on the COM enumeration order.
    return sorted(choices,key=lambda c:(-c['overlap'], -c['scale'], _rank(c['view']),c['endpoints'],c['span']))


def _rank(k):
    return ('FULRDB'.index(k) if k in tuple('FULRDB') else 6, str(k))


def place_span(choices,views,limits,occupied,*,xy=None,spec=None):
    """Prefer an exposed long pair unless clearance requires another direction.

    Boxes are sheet mm. An explicit position belongs to its own view.
    """
    from turret_chains import _place
    outlines={k:v['outline'] for k,v in views.items() if v.get('outline')}
    boxes=list(outlines.values())
    candidates=[]
    for c in choices:
        k,axis=c['view'],c['axis']
        if k not in outlines:
            continue
        box=outlines[k]
        i='hv'.index(axis)
        # Even if the label fits, its full measurement and both endpoints
        # must lie inside the permitted sheet area.
        if not limits[i]+.2 <= c['span'][0] < c['span'][1] <= limits[i+2]-.2:
            continue
        val=c['value']
        precision=len(f'{val:.6f}'.rstrip('0').partition('.')[2])
        if xy is not None:
            require(all(limits[d]<xy[d]<limits[d+2] for d in (0,1)), '指定尺寸位置越界')
            return dict(c,xy=list(xy))
        if c.get('inside') is not None and not set(spec or {}).difference({'precision'}):
            other=(r for z,r in outlines.items() if z!=k)
            prec=(spec or {}).get('precision',precision)
            if type(prec) is int and 0<=prec<=8:
                interior=_interior(c,limits,other,occupied,max(precision,prec))
                if interior:
                    item,space=interior
                    candidates.append(((-150.-c['scale'],_rank(k),0.,0),item,space))
                    continue
        for side in (-1,1):
            r=_place(dict(c,side=side,precision=precision),dict(box=box),limits,boxes,occupied,{})
            if not r:
                continue
            level,space,item=r
            near=[abs(item['xy'][1-i]-p[int(side>0)]) for p in c['endpoints']]
            # Cost on paper rather than model size. A long witness can
            # outweigh a marginally longer wall in a crowded projection.
            penalty=.25*sum(near)+3*level-min(c['overlap'],100.)
            candidates.append(((penalty, _rank(k), min(near),side),item,space))
    require(candidates,'未找到能清晰量取两面的视图和位置')
    _,result,space=min(candidates,key=lambda row:row[0])
    occupied.append(space)
    return result


def rim_options(data, faces, profile, *,view=None,carrier=None,entry_only=False):
    """Return full external rims only. A branch also needs its real section."""
    from turret_patterns import _axis, _coaxial, _front
    branch=profile.get('kind')=='to_channel' and 'intersection' in profile
    require(entry_only or ((branch or (profile.get('kind')=='through' and profile.get('through') is True))
            and len(profile.get('stages',()))==1), '仅适用于直通孔或通入相交孔的横孔')
    candidates=[]
    mouths=[profile['entry']] if branch or entry_only else [profile['entry'],profile['other']]
    for mouth in mouths:
        wall=mouth.get('face')
        require(mouth.get('mode')=='open' and wall in profile['faces'],'通孔端部不完整')
        f=faces[wall]
        require(f['code'][0]==4002 and f.get('rev') and _ok(f,'holes'), '孔壁未确认或不是内圆柱')
        axis=_axis(f)
        pid=mouth['plane']
        if carrier is not None and pid!=carrier:
            continue
        land=faces[pid]
        n=mouth['normal']
        diameter=mouth['diameter']
        if (not _unit(n) or not _unit(axis) or abs(dot(n,axis))<.999999999
                or land['code'][0]!=4001 or not _ok(land,'holes')
                or dist(n,land['props'])>1.e-5 or abs(diameter-2*f['props'][6])>EPS):
            continue
        for k,edges,m in _views(data,view):
            if dist(n,m[2:9:3])>1.e-5:
                continue
            hits=[]
            for j,g in edges.items():
                if (len(g)<10 or g[1]!='c' or g[10:11]==['section_only'] or abs(g[5]-360.)>.002 or not _front(g,m[12])
                        or set(data.A[k].get(j,()))!={wall,pid} or abs(g[4]-diameter)>EPS
                        or not _coaxial(f,g[9]) or dist(mouth['center'],g[9])>EPS
                        or not _matches(m,g[9],(g[2],g[3],g[6]))):
                    continue
                hits.append(dict(view=k,edges=[j],axis='d',value=diameter,
                                 center=g[2:4],scale=m[12],plane=pid))
            if len(hits)==1:
                candidates.extend(hits)
    return sorted(candidates,key=lambda z:(-z['scale'],_rank(z['view'])))
