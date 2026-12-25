"""Group roots by what can be read together and find both real paper projections."""
from math import dist, hypot, isfinite, pi
from statistics import median

from process_chain import require
from process_radius_groups import measure
from process_rough_contour import trace, separation


def style(labels, *, shelf=1.5875, tail=4.45):
    """Measure the installed fixed-pitch font from existing horizontal dimensions."""
    samples,arrows=[],[]
    for item in labels:
        dd=item['dd']
        for a in dd['arrows']:
            if len(a)>7 and a[6]>0 and a[7]>0:
                arrows.append((1000*a[6],1000*a[7]))
        if len(dd['display'])!=1 or item.get('override') or item.get('dangling'):
            continue
        literal,h,pos,angle=dd['display'][0]
        if literal.isascii() and literal.replace('.','',1).isdecimal() and abs(angle)<.0001:
            width=2*(item['position'][0]-pos[0])/len(literal)
            if h*.35<width<h*.85:
                samples.append((h,width))
    require(samples and arrows and shelf>=0 and tail>0,'缺少本视图的字高、字宽或箭头实测')
    height=median(p[0] for p in samples)
    advance=median(p[1] for p in samples)
    require(all(abs(h-height)<.005 and abs(w-advance)<.005 for h,w in samples),
            '字号有别或尺寸已偏置，请从当前图纸标准另取原生半径标注测量')
    return dict(height=height,advance=round(advance,4),shelf=shelf,tail=tail,
                arrow=round(median(v[0] for v in arrows),4),
                arrow_width=round(median(v[1] for v in arrows),4))


def _project(m,xyz):
    return [1000*m[i+9]+m[12]*sum(x*m[3*j+i] for j,x in enumerate(xyz)) for i in (0,1)]


def projections(roots,scene,key):
    view=scene['layout'][key]
    matrix=view['mat']
    scale=view['scale']
    require(isfinite(scale) and scale>0 and abs(scale-matrix[12])<.000001,'实际视图比例不一致')
    section=view['type']==2
    geometry=scene['geometry'][key].values()
    options={}
    for root in roots:
        axis=root['axis']
        dx,dy,dz=matrix[3*axis:3*axis+3]
        require(abs(dz)<1e-6 and abs(hypot(dx,dy)-1)<1e-6 and min(abs(dx),abs(dy))<1e-6,
                '需正交的回转轴纵向视图')
        require(section or root['side']=='external','内圆角应在能看到该轮廓的剖视图标注')
        u,v=round(dx),round(dy)
        along=(u,v)
        normal=(-v,u)
        base=_project(matrix,root['origin'])
        available=[]
        for trace_sign in (1,-1):
            center=[a+trace_sign*b*root['major']*scale for a,b in zip(base,normal)]
            da=root['direction']
            dr=trace_sign*(-1 if root['wall']<root['major'] else 1)
            quadrant=[a*da+b*dr for a,b in zip(along,normal)]
            r=root['radius']*scale
            item=dict(face=root['face'],side=trace_sign,center=center,radius=r,quadrant=quadrant)
            if section:
                endpoints=sorted([[center[i]+r*da*along[i] for i in (0,1)],
                                  [center[i]+r*dr*normal[i] for i in (0,1)]])
                matches=[]
                for g in geometry:
                    if g[1]!='c' or abs(g[5]-90)>.001 or abs(g[4]-2*root['radius'])>.0001:
                        continue
                    if dist(g[2:4],center)>.001 or abs(g[9][axis]-root['cx'])>.0001:
                        continue
                    if abs(dist(g[9],root['origin'])-root['major'])>.0001:
                        continue
                    if dist(_project(matrix,g[9]),center)>.001:
                        continue
                    observed=sorted((g[7][:2],g[8][:2]))
                    if all(dist(p,q)<.001 for p,q in zip(observed,endpoints)):
                        matches.append(g)
                if len(matches)!=1:
                    continue
                item['model_center']=matches[0][9]
                item['edge']=matches[0][0]
            else:
                # This is only a proposed pick. The native silhouette and its
                # torus must still be re-read after selection.
                item['pick']=[a+b*r/2**.5 for a,b in zip(center,quadrant)]
            available.append(item)
        options[root['face']]=available
    return options


def connected_roots(profile, roots):
    """Positive evidence of one compact, repeated detail, before paper scaling.

    Compare lengths along the actual contour, including the run lost to the
    root radius. The shape comparison is a layout preference, never a condition
    for machining two surfaces together. Distant or irregular cases still use
    the regular paper comparison.
    """
    by_face={f['face']:f for f in roots}
    ring=profile['profile']
    actual=[i for i,v in enumerate(ring) if v['face'] in by_face]
    pairs=list(zip(actual,actual[1:]))
    if profile['through'] and len(actual)>1:
        pairs.append((actual[-1],actual[0]+len(ring)))
    matched={}
    for first,last in pairs:
        a=by_face[ring[first]['face']]
        b=by_face[ring[last%len(ring)]['face']]
        between=(ring+ring)[first+1:last]
        path=[v['kind'] for v in between]
        label=None
        # Two roots facing out from the ends of one collar, or in from a rim.
        if path in ([4001,4002,4001],[4002,4001,4002]):
            left,web,right=[v['length'] for v in between]
            left+=a['radius']
            right+=b['radius']
            if web<=left+right and abs(left-right)<=max(web,min(left,right)):
                label='collar' if path[1]==4002 else 'rim'
            elif (path[1]==4002 and a['side']==b['side'] and
                    a['direction']==-b['direction'] and
                    abs(a['major']-b['major'])<1.e-6 and abs(left-right)<1.e-6 and
                    a['radius']==b['radius']):
                # Both shoulders share the same unbroken cylinder. Matching
                # journal radii and opposed normals make the two roots a pair
                # even if the axial span exceeds the combined step heights.
                # The actual requirement is still checked by group_roots.
                label='opposed_shoulders'
        elif path in ([4001,4002],[4002,4001]) and a['direction']==b['direction']:
            # Consecutive same-sense steps in one short run, bounded by the
            # adjoining lands. Do not step over a third unmarked transition.
            x,y=sorted((a['station'],b['station']))
            spans=[s for s in profile['segments'] if s.get('wall_face') is not None
                   and s['side']==ring[first]['side']]
            arms=[s['span'] for s in spans if s['ends'][1]==x or s['ends'][0]==y]
            if len(arms)==2 and y-x<=min(arms):
                label='steps'
        elif path==[4002]:
            # A cylindrical groove floor bounded by its two root rounds.
            planes={v['face']:v['length'] for v in ring if v['kind']==4001}
            reach=sum(planes[r['shoulder']]+r['radius'] for r in (a,b))
            if between[0]['length']+a['radius']+b['radius']<=reach:
                label='groove'
        if label:
            matched[tuple(sorted((a['face'],b['face'])))]=label
    return matched


def _repeated_roots(profile,index,signature):
    """Compare both readings of an alternating section before pairing locally.

    The same two flanges bound a groove. Starting with the groove alone
    loses the two outer fillets. Conversely the high rings *between* three
    grooves omit the two outer groove ends. Count complete ordered pairs
    of actual shoulders. Keep the reading covering most physical roots, then
    the one requiring fewest labels. A difference at either end splits a run.
    """
    from bisect import bisect_left
    from itertools import groupby
    from process_diameter_groups import collar_runs,groove_runs
    attached={(r['cylinder'],r['shoulder']):i for i,r in index.items()}
    require(len(attached)==len(index),'同一轴肩与母线上有重复的圆角面')
    result=[]
    for side in ('outer','inner'):
        order=1 if side=='outer' else -1
        candidates=[]

        def pack(pairs,feature):
            def key(pair):
                return tuple(None if f is None else signature(f) for f in pair[1])
            for template,rows in groupby(pairs,key=key):
                members=list(rows)
                if len(members)<2 or not any(template):
                    continue
                walls=[w for w,_ in members]
                grouped=[]
                for sig in dict.fromkeys(t for t in template if t is not None):
                    ids=[f for _,pair in members for f in pair if f is not None and signature(f)==sig]
                    data=dict(feature=feature,side=side,faces=ids)
                    if feature=='repeated_groove':
                        data.update(floors=walls,count_per_floor=template.count(sig))
                    else:
                        data.update(collars=walls,count_per_collar=template.count(sig))
                    grouped.append(data)
                stations=[index[f]['station'] for g in grouped for f in g['faces']]
                candidates.append((min(stations),max(stations),len(stations),grouped))

        for _,bases in groove_runs(profile,side):
            pairs=[]
            for b in bases:
                wall=b['wall_face']
                ends=[attached.get((wall,s)) for s in b['planes'][::order]]
                pairs.append((wall,ends))
            pack(pairs,'repeated_groove')
        for feet,rings in collar_runs(profile,side):
            pairs=[]
            for a,b,c in zip(feet,rings,feet[1:]):
                p,q=b['planes'][::order]
                ends=(attached.get((a['wall_face'],p)),attached.get((c['wall_face'],q)))
                pairs.append((b['wall_face'],ends))
            pack(pairs,'repeated_collar')

        # End stations are ordered within each directed meridian. Select
        # disjoint complete runs. One surface may never occur in two labels.
        candidates.sort(key=lambda q:(q[1],q[0]))
        stops=[q[1] for q in candidates]
        best=[(0,0,[])]
        for start,stop,count,labels in candidates:
            used,score,prior=best[bisect_left(stops,start)]
            with_run=(used+count,score-len(labels),prior+labels)
            best.append(max(best[-1],with_run,key=lambda r:r[:2]))
        result.extend(best[-1][2])
    return result


def group_roots(profile,roots,scale,metrics,*,specs=None):
    """Minimise annotation extent plus travel to find the other physical members.

    Distances here are paper-layout costs, not a shop restriction on which
    cutting actions can share a callout. Opposite approaches are eligible.
    """
    specs={} if specs is None else specs
    require(isinstance(specs,dict) and all(type(k) is int and isinstance(v,str) and v==v.strip()
            for k,v in specs.items()),'请按实面给出圆角尺寸需表达的附加要求')
    require(type(scale) in (float,int) and isfinite(scale) and scale>0,'比例错误')
    index={r['face']:r for r in roots}
    require(len(index)==len(roots) and set(specs)<=set(index),'未识别的圆角要求')
    links=connected_roots(profile,roots)
    def signature(k):
        return (index[k]['radius'],specs.get(k,''))
    def text(keys):
        prefix=str(len(keys))+'-' if len(keys)>1 else ''
        number=format(index[keys[0]]['radius'],'.10f').rstrip('0').rstrip('.')
        require(float(number)==index[keys[0]]['radius'],'需要核实半径显示精度')
        return prefix+'R'+number
    def expense(keys):
        # Compare the paper occupied by the leader, shelf, text and the
        # blank area needed to keep neighbouring text independently readable.
        return (metrics['advance']*len(text(keys))+metrics['shelf']+
                metrics['arrow']+4*metrics['height'])
    def travel(x,y):
        p,q=index[x],index[y]
        direct=hypot(p['cx']-q['cx'],p['major']-q['major'])*scale
        contour=separation(profile,x,y)*scale
        return (direct+contour)/2
    def evaluate(keys):
        paths=[(sum(travel(i,j) for j in keys if j!=i),i) for i in keys]
        cost=min(paths)[0]
        return expense(keys)+cost,paths
    repeated=_repeated_roots(profile,index,signature)
    owner={f:item for item in repeated for f in item['faces']}
    require(len(owner)==sum(len(t['faces']) for t in repeated),'同一圆角重复计入不同结构')
    groups=[t['faces'][:] for t in repeated]
    groups.extend([v['face']] for v in roots if v['face'] not in owner)
    def structure(keys):
        if keys[0] in owner:
            return [owner[keys[0]]]
        return [dict(faces=[a,b],feature=label) for (a,b),label in links.items()
                if a in keys and b in keys]
    # Recognise a complete local feature before the page scale can split it or
    # collapse it into a remote, independently identifiable group.
    structured=[]
    for pair,label in links.items():
        i,j=pair
        if i not in owner and j not in owner and signature(i)==signature(j):
            stations=sorted((index[k]['station'],index[k]['major']) for k in pair)
            structured.append((0 if label!='steps' else 1,travel(i,j),stations,pair))
    for _,_,_,(x,y) in sorted(structured):
        first=next(g for g in groups if x in g)
        second=next(g for g in groups if y in g)
        if first is second:
            continue
        if (len(first)+len(second)>2 and
                any(t['feature']!='steps' for t in structure(first+second))):
            continue
        first.extend(second)
        groups.remove(second)
        first.sort(key=lambda k:(index[k]['station'],index[k]['major']))
    groups.sort(key=lambda g:(index[g[0]]['station'],index[g[0]]['major']))
    while True:
        proposals=[]
        for i,first in enumerate(groups):
            for j in range(i+1,len(groups)):
                second=groups[j]
                if signature(first[0])!=signature(second[0]):
                    continue
                if structure(first) or structure(second):
                    continue
                improvement=(evaluate(first)[0]+evaluate(second)[0]-evaluate(first+second)[0])
                if improvement>0:
                    proposals.append((-improvement,i,j))
        if not proposals:
            break
        _,i,j=min(proposals)
        groups[i].extend(groups.pop(j))
    output=[]
    for keys in groups:
        cost,paths=evaluate(keys)
        output.append(dict(faces=keys,display=text(keys),count=len(keys),
                           radius=index[keys[0]]['radius'],cost=round(cost,4),
                           distances={i:round(v,4) for v,i in paths},
                           structure=structure(keys),requirement=signature(keys[0])[1]))
    require(sorted(k for q in output for k in q['faces'])==sorted(index),'圆角漏项')
    return output


def paper_contour(profile,view,geometry=()):
    """Project the generating contour even when the CAD edge list omits silhouettes.

    The actual quadrant is approximated with <0.004 mm sagitta on paper. The
    subsequent arrow test adds a larger lateral allowance than this bound.
    """
    from math import ceil,cos,sin,sqrt
    axis=profile['axis']
    scale=view['scale']
    m=view['mat']
    u,v=[round(a) for a in m[3*axis:3*axis+2]]
    origin=profile['origin'][:]
    origin[axis]=0.
    ox,oy=_project(m,origin)
    result=[]
    for sign in (-1,1):
        def project(p):
            x,r=p
            return (ox+scale*(x*u-sign*r*v),oy+scale*(x*v+sign*r*u))
        for q in profile['profile']:
            start,stop=project(q['start']),project(q['stop'])
            if q['center'] is None:
                result.append((start,stop))
                continue
            center=project(q['center'])
            r=dist(center,start)
            require(isfinite(r) and r>0,'投影圆角无效')
            count=max(3,ceil(pi/2*sqrt(r/(8*.004))))
            a=start
            for j in range(1,count+1):
                angle=j*pi/(2*count)
                b=tuple(c+(s-c)*cos(angle)+(t-c)*sin(angle)
                        for s,t,c in zip(start,stop,center))
                result.append((a,b))
                a=b
    # Behind the section, a visible semi-rim projects as a straight edge.
    # Its extent comes from the true visible trim, not the whole cylinder.
    from projection_rims import segments
    for g in geometry:
        if g[1]=='l':
            result.append((tuple(g[2:4]),tuple(g[4:6])))
        elif g[1]=='c' and g[10:11]==['projected']:
            for s in segments(g[2:4],scale*g[4]/2,g[11]):
                result.append((s[:2],s[2:]))
    return list(dict.fromkeys(result))


def candidates(report,scene,key,*,specs=None,metrics=None):
    profile=trace(report)
    roots=measure(report['faces'],axis=profile['axis'])
    require(not roots['checkpoints'],'圆角不是完整的回转台阶根部')
    require({p['face']for p in profile['profile']if p['center']}==
            {q['face']for q in roots['roots']},'圆角实体和轮廓不一致')
    view=scene['layout'][key]
    if metrics is None:
        metrics=style(scene['annotations'][key])
    groups=group_roots(profile,roots['roots'],view['scale'],metrics,specs=specs)
    projected=projections(roots['roots'],scene,key)
    return dict(groups=groups,metrics=metrics,roots=roots['roots'],options=projected,
                section=view['type']==2,scale=view['scale'],
                contour=paper_contour(profile,view,scene['geometry'][key].values()))
