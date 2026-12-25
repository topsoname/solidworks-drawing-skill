"""Choose true axial sections through requested finite bore stages.

A through cylinder needs only a real end view. A straight cutting line can
serve multiple stations only if every selected bore axis actually lies in
its cutting plane. The main functional section has priority over economy.
"""
from itertools import combinations, product
from math import dist, hypot, isfinite

from association_guard import require
from turret_reproject import dot, dif, unit, normal
from offset_sections import covers, propose


def _line(a,b):
    v=dif(b,a)
    if hypot(*v)<.002:return
    u=unit(v)
    # Fix sign so changing enumeration order does not flip the view.
    if u[1]<-1.e-8 or (abs(u[1])<=1.e-8 and u[0]<0):u=tuple(-x for x in u)
    return tuple(a),u


def _on(point,line):
    return abs(dot(dif(point,line[0]),normal(line[1])))<=.0006


def _front_covered(n,p,path,requests):
    """A longitudinal bore can already lie along a front section's real cutting run."""
    if hypot(*n[:2])<1.e-6:
        return covers(p[:2],path)
    if abs(n[2])>1.e-6:
        return False
    holes=[h for h in requests if tuple(h['entry']['normal'])==n and tuple(h['entry']['center'])==p]
    if len(holes)!=1:return False
    h=holes[0]
    q=h.get('other',{}).get('center')
    if (not q or len(q)!=3 or not all(isfinite(x) for x in q) or dist(p,q)<.002 or
            dist(dif(p,q),[v*dist(p,q) for v in n])>.0006):
        return False
    # Never join two offset legs across the jog.
    for a,b in zip(path[::2],path[1::2]):
        t=_line(a,b)
        if (t and abs(dot(normal(t[1]),n[:2]))<1.e-7 and
                covers(p[:2],(a,b)) and covers(q[:2],(a,b))):
            return True
    return False


def _best(points,corners,reference=None,*,required=()):
    # A section through the pivot has only n directions. Otherwise, consider
    # directions through pairs and the two principal directions per station.
    points=sorted(set(tuple(p) for p in points))
    lines=[]
    seeds=points+([tuple(reference)] if reference is not None else [])
    if len(required)>1:
        t=_line(*required[:2])
        if t:lines.append(t)
    else:
        if required:
            pairs=[(required[0],b) for b in seeds]
            anchors=required
        else:
            pairs=combinations(seeds,2)
            anchors=seeds
        for a,b in pairs:
            if (line:=_line(a,b)):lines.append(line)
        for a in anchors:lines.extend([(a,(0.,1.)),(a,(1.,0.))])
    def key(line):
        a,u=line
        span=[dot(dif(c,a),u) for c in corners]
        return (-sum(_on(p,line) for p in points),
                -int(reference is not None and _on(reference,line)),
                min(abs(u[0]),abs(u[1])),max(span)-min(span),a,u)
    require(lines,'没有适合的直剖线')
    a,u=min(lines,key=key)
    span=[dot(dif(c,a),u) for c in corners]
    return [tuple(x+t*v for x,v in zip(a,u)) for t in (min(span)-10.,max(span)+10.)]


def _project(m,pt):
    return tuple(dot(pt,m[j:9:3]) for j in (0,1))


def _branch_path(branch,remaining,base,m,extent,geometry):
    """Combine complete parallel levels. Never join a partial level or
    substitute an oblique cut for a plane normal to the receiving bore.
    """
    n,p,receiver=branch
    i=next((j for j in (0,1) if abs(dot(receiver,m[1-j:9:3]))>.999999999),None)
    if i is None or geometry is None:
        return
    levels=[]
    candidates=[]
    for h in remaining:
        e=h['entry']
        if (abs(dot(e['normal'],n))<.999999999
                or abs(dot(h['intersection']['axis'],receiver))<.999999999):
            continue
        pt=_project(m,e['center'])
        candidates.append((pt[1-i],pt[i],e['face'],h))
    # Same-level ports in opposite directions share a projected station.
    # Work on this camera's complete front-side rims and retain the back
    # side separately for verification in the projected section.
    for level,_,_,h in sorted(candidates):
        if not levels or abs(level-levels[-1][0])>.0006:
            levels.append((level,[]))
        levels[-1][1].append(h)
    if not 2<=len(levels)<=12:
        return
    station=_project(m,p)[1-i]
    current=[q for q,row in levels if abs(station-q)<=.0006]
    if len(current)!=1:return
    others=[q for q,row in levels if q!=current[0]]
    for count in (2,1):
        choices=[]
        for rest in combinations(others,count):
            take=[h for q,row in levels if q in rest or q==current[0] for h in row]
            points=sorted({_project(m,h['entry']['center']) for h in take},key=lambda a:a[i])
            # Ignore a second projected point within scanner precision only
            # by declining to fold. Never discard one of the two mouths.
            if any(x[i]-y[i]<.0006 for x,y in zip(points[1:],points)):
                continue
            path=propose(points,extent,take,base,geometry,transverse=i)
            if path:
                choices.append((len(path),sum(dist(a,b) for a,b in zip(path,path[1:])),path))
        if choices:
            return min(choices)[-1]


def sections(shape,requests,cameras,slots,*,preserve=False,geometry=None,faces=None):
    """Inputs are in model mm and each camera is a ModelToViewTransform matrix.

    Prefer a straight cut. Use an offset only when it replaces multiple projection views. Do not introduce a dedicated
    machining page or guess a cutting direction for a skew bore.
    """
    fixed=shape.get('section')
    original=dict(base='F',line=fixed,axis=(0,0,-1),label='A',slot='main')
    if not requests:return [original] if fixed else []
    rows=[]
    branches=[]
    shafts=[]
    corners=list(product(*shape['bounds']))
    for h in requests:
        n=h['entry']['normal']
        p=h['entry']['center']
        require(len(n)==3 and abs(hypot(*n)-1)<1.e-6 and len(p)==3 and all(map(isfinite,p)),
                '孔口坐标或法向无效')
        if h.get('kind')=='through' and not h.get('section_diameter'):continue
        if h.get('kind') in ('shaft_through','shaft_blind','radial_channel'):
            b=h['shaft_axis']
            require(b in (0,1,2) and abs(n[b])<1.e-6,'外圆轴与横孔轴未证实垂直')
            shafts.append((tuple(n),tuple(p),b,h['carrier']))
            continue
        if h.get('kind') in ('to_channel','stepped_to_channel','channel_stop') or h.get('intersection',{}).get('side_window'):
            receiver=tuple(h['intersection']['axis'])
            require(abs(dot(n,receiver))<1.e-6 and abs(hypot(*receiver)-1.)<1.e-6,
                    '相交通道未证实垂直')
            branches.append((tuple(n),tuple(p),receiver))
            continue
        rows.append((tuple(n),tuple(p)))
    def choose(pts,extent,base,ref=None):
        line=_best(pts,extent,ref)
        if all(covers(p,line) for p in pts):
            # A diagonal through two selected stations can graze another
            # member of the array. Prefer a checked parallel jog in that
            # case, keeping a clear straight or cardinal section unchanged.
            if len(pts)<2 or not any(h.get('series') for h in requests):
                return line
            m=cameras.get(base)
            if m is None:return line
            axis=_line(*line)
            peers=[v for h in requests for v in h.get('series',()) if h['faces']!=v['faces']]
            def grazes(v):
                p=_project(m,v['entry']['center'])
                off=abs(dot(dif(p,axis[0]),normal(axis[1])))
                return .0006<off<.5*v['entry']['diameter']+2./m[12]
            if not any(grazes(v) for v in peers):return line
            jog=propose(pts,extent,requests,base,geometry,ref)
            if jog:return jog
            # Never cut a tangency to a sibling just to save one drawing view.
            require(not any(abs(abs(dot(dif(_project(m,v['entry']['center']),axis[0]),
                                     normal(axis[1])))-.5*v['entry']['diameter'])<.0015 for v in peers),
                    '剖面与同组孔相切，需换代表孔或局部剖视')
            return line
        return propose(pts,extent,requests,base,geometry,ref) or line
    result=[]
    # A default oblique cut may duplicate two required orthogonal cuts.
    # Only drop it if every inferred station lies on a mandatory straight run.
    inferred=[v for v in (shape.get('a'),shape.get('b')) if v is not None]
    if fixed and not preserve and inferred and not rows:
        runs=[]
        if len(shafts)==1:
            n,p,b,_=shafts[0]
            if abs(n[2])>.999999999:
                runs.append((p[:2],(float(b==0),float(b==1))))
        if len(branches)==1:
            n,p,u=branches[0]
            if abs(n[2])>.999999999:
                runs.append((p[:2],normal(u[:2])))
        if all(any(_on(v,run) for run in runs) for v in inferred):
            fixed=None
    if fixed:
        use=[p[:2] for n,p in rows if hypot(*n[:2])<1.e-6]
        if not preserve and use:
            original['line']=choose(use,[x[:2] for x in corners],'F',shape.get('a'))
        result.append(original)
        path=original['line']
        require(len(path)>=2 and _line(*path[:2]),'主剖切线无效')
        rows=[(n,p)for n,p in rows if not _front_covered(n,p,path,requests)]
    # A single transverse cut can serve many co-planar branches. It
    # must be normal to the receiving bore so the remaining wall is clear.
    def already_cut(n,p,receiver):
        def in_route(route):
            m=cameras[route['base']]
            if abs(dot(receiver,m[2:9:3]))>1.e-6 or abs(dot(n,m[2:9:3]))<.999999999:
                return False
            a=_project(m,p)
            for u,v in zip(route['line'][::2],route['line'][1::2]):
                t=_line(u,v)
                if t and abs(dot(_project(m,receiver),t[1]))<1.e-6 and covers(a,[u,v]):
                    return True
            return False
        return any(in_route(route) for route in result)
    for n,p,b,host in sorted(shafts):
        # Only a section parallel to the journal and through the drill axis
        # exposes true generators along the full measured chord.
        along=tuple(float(i==b) for i in range(3))
        cross=tuple(n[(i+1)%3]*along[(i+2)%3]-n[(i+2)%3]*along[(i+1)%3]for i in range(3))
        if already_cut(n,p,cross):continue
        require(len(result)<1+len(slots) and len(result)<4,'横孔需另分一组轴向剖视')
        bases=[k for k,m in cameras.items() if abs(dot(n,m[2:9:3]))>.999999999]
        require(bases,'横孔缺少正投影，需指定辅助视图')
        base=min(bases,key=lambda k:(-dot(n,cameras[k][2:9:3]),str(k)))
        m=cameras[base]
        a=_project(m,p)
        end=tuple(x+v for x,v in zip(a,_project(m,along)))
        path=None
        extent=[_project(m,x)for x in corners]
        if faces is not None or geometry is not None:
            from shaft_ports import longitudinal,tangent
            ff=faces if faces is not None else geometry(base)[1]
            group=[h for h in requests if h.get('carrier')==host and h.get('shaft_axis')==b
                   and abs(dot(n,h['entry']['normal']))>.999999999]
            if (len({h['offset_mm'] for h in group})>1
                    and not any(already_cut(h['entry']['normal'],h['entry']['center'],cross) for h in group)):
                path=longitudinal(group,m,extent,ff)
            require(path or not tangent(p,n,cross,ff),'轴向剖面与相邻横孔相切，需调整剖切范围或局部剖视')
        if not path:
            path=_best([a],extent,required=[a,end])
        j=len(result)
        result.append(dict(base=base,line=path,axis=along,label='ABCE'[j],slot=slots[j-1] if j else 'main'))
        rows=[(q,x)for q,x in rows if abs(dot(q,n))<.999999999 or not covers(_project(m,x),path)]
    for n,p,receiver in sorted(branches):
        if already_cut(n,p,receiver):
            continue
        require(len(result)<1+len(slots) and len(result)<4,'需为相交孔补充剖视或分张')
        bases=[k for k,m in cameras.items() if abs(dot(n,m[2:9:3]))>.999999999]
        require(bases,'横孔无轴向正投影，需指定辅助视图')
        base=min(bases,key=lambda k:(-dot(n,cameras[k][2:9:3]),str(k)))
        m=cameras[base]
        a=_project(m,p)
        u=normal(_project(m,receiver))
        end=tuple(x+w for x,w in zip(a,u))
        extent=[_project(m,x)for x in corners]
        line=None
        if geometry is not None and len(branches)>1:
            remaining=[h for h in requests
                       if (h.get('kind') in ('to_channel','stepped_to_channel','channel_stop') or h.get('intersection',{}).get('side_window'))
                       and not already_cut(h['entry']['normal'],h['entry']['center'],h['intersection']['axis'])]
            line=_branch_path((n,p,receiver),remaining,base,m,extent,geometry)
        if not line:
            line=_best([a],extent,required=[a,end])
        j=len(result)
        result.append(dict(base=base,line=line,axis=[-x for x in n],label='ABCE'[j],
                           slot=slots[j-1] if j else 'main'))
        rows=[(q,x)for q,x in rows if abs(dot(q,n))<.999999999 or not covers(_project(m,x),line)]
    while rows:
        require(len(result)<1+len(slots) and len(result)<4,'剖面空间不足，应调整视图或分张')
        # Pick the direction covering most parallel bores. An available
        # opposite camera is valid for the cutting plane, never for the mouth.
        n,p=min(rows,key=lambda pair:(-sum(abs(dot(pair[0],u))>.999999999 for u,_ in rows),pair))
        v=[k for k,m in cameras.items() if len(m)>=9 and
           min(dist(n,m[2:9:3]),dist([-x for x in n],m[2:9:3]))<=1.e-6]
        require(v,'所需台肩轴线没有对应正投影，需先指定辅助视图')
        base=min(v,key=lambda k:(-dot(n,cameras[k][2:9:3]),str(k)))
        m=cameras[base]
        def parallel(q):
            return min(dist(q,n),dist(q,[-x for x in n]))<=1.e-6
        pts=[_project(m,x)for q,x in rows if parallel(q)]
        if len(pts)==1 and max(map(abs,n))<.9999999:
            # An axial cut across a complete row on an auxiliary can display
            # all members. Do not trade additional views for a rectangular grid.
            family=next((h for h in requests if tuple(h['entry']['center'])==p and
                         parallel(h['entry']['normal']) and h.get('series')),None)
            if family:
                row=[_project(m,x['entry']['center']) for x in family['series']]
                if any(max(t[j] for t in row)-min(t[j] for t in row)<.0006 for j in (0,1)):
                    pts=row
        endpoints=choose(pts,[_project(m,x)for x in corners],base)
        next_rows=[(q,x)for q,x in rows if not parallel(q) or not covers(_project(m,x),endpoints)]
        require(len(next_rows)<len(rows),'直剖线不能穿过目标孔轴')
        j=len(result)
        result.append(dict(base=base,line=endpoints,axis=[-x for x in n],
                           label='ABCE'[j],slot=slots[j-1] if j else 'main'))
        rows=next_rows
    return result
