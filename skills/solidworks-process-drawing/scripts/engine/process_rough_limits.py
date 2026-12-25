"""Dimension-only sensitivity of a rough-turned drawing at fixed registration.

The finished model stays nominal. We report where *size variation alone*
could consume stock. Do not turn these comparisons into new tolerances,
suggested setups, a process capability statement or an automatic release.
"""
from collections import defaultdict
from itertools import product
from math import dist

from process_chain import fields, fmt, number, require
from process_chamfer_check import check_chamfers
from process_deferred_cone import _relink, deferred_cone
from process_deferred_limits import root_sensitivity
from process_diameter_check import check_diameters
from process_printed_chain import m_deviation, printed_chain
from process_printed_size import printed_sizes
from process_rough_contour import trace
from process_rough_stations import readback
from process_stock_review import review, validate_policy
from process_surface_gap import (_dot, _norm, _sub, _valid, inverse_point, mapped,
                                 surface_gap)

GRADE='GB/T 1804-2000 m'


def _same_axis(face,product_face,tr):
    a,b=face['exact'],product_face['exact']
    x=mapped(a[:3],tr)
    u=mapped([q/1000 for q in a[3:6]],tr,direction=True)
    v=[q/1000 for q in b[3:6]]
    if min(dist(u,v),dist(u,[-t for t in v]))>1.e-8:
        return False
    d=_sub(x,b[:3])
    return _norm(_sub(d,[_dot(d,v)*t for t in v]))<.00001


def _partner(face,stage_face,finished,tr,axis):
    kind=stage_face['code'][0]
    if kind!=finished['code'][0]:
        return None
    if kind==4001:
        normal=mapped(stage_face['props'],tr,direction=True)
        if dist(normal,finished['props'])>.000001:
            return None
        x=inverse_point(finished['plane'][3:],tr)[axis]
        delta=(face['start'][0]-x)*face['side']
        return delta,x
    if kind==4002:
        if stage_face['rev']!=finished['rev'] or not _same_axis(stage_face,finished,tr):
            return None
        current=stage_face['exact'][6]
        prior=finished['exact'][6]
        return (current-prior)*(-1 if stage_face['rev'] else 1),2*prior
    return None


def _zones(row,stage,obs,axis):
    """All coaxial, same-material-side walls with positive axial overlap.

    A small portion of a following journal must not represent an entire
    deferred taper. A drill point on a different axis cannot compete.
    """
    from math import tan
    from process_surface_gap import extreme_points
    tr=obs['transform']
    sign=1 if row['side']=='outer' else -1
    result=[]
    for f in obs['finished']:
        kind=f['code'][0]
        if kind not in (4002,4003) or stage['rev']!=f['rev'] or not _same_axis(stage,f,tr):
            continue
        p=f['exact']
        stations=sorted(inverse_point(q,tr)[axis] for q in extreme_points(f))
        start=max(row['straight'][0],stations[0])
        stop=min(row['straight'][1],stations[1])
        if stop-start<1.e-7:
            continue
        curve=tan(p[7]/1000) if kind==4003 else 0.
        station0=inverse_point(p[:3],tr)[axis]
        u=mapped([float(i==axis) for i in range(3)],tr,direction=True)
        slope=-curve*_dot([x/1000 for x in p[3:6]],u)
        diameters=[2*(p[6]+slope*(x-station0)) for x in (start,stop)]
        gaps=[sign*(row['diameter']-d)/2 for d in diameters]
        result.append(dict(target=f['j'],kind=kind,interval_mm=[round(start,7),round(stop,7)],
                           diameters_mm=[round(d,7) for d in diameters],
                           minimum_radial_mm=round(min(gaps),7)))
    return sorted(result,key=lambda v:(v['minimum_radial_mm'],v['kind'],v['interval_mm']))


def _wall_zones(measurements,stage,observed,axis):
    """Keep the separate stock intervals of every land under a shared dimension."""
    zones={}
    surfaces={}
    for row in measurements:
        face=row['face']
        require(face not in surfaces,'同一外圆或内孔的余量重复计算')
        spans=_zones(row,stage[face],observed,axis)
        surfaces[face]=spans
        zones.setdefault(row['name'],[]).extend(dict(v,face=face) for v in spans)
    return surfaces,zones


def _correspondence(profile,report,job):
    obs=job['observed']
    areas={f['j']:f['code'][1] for f in report['faces']}
    for item in profile['profile']:
        item['area']=areas[item['face']]
    stage=_relink(profile,obs)
    finished={f['j']:f for f in obs['finished']}
    index=defaultdict(list)
    for w in obs['results']:
        index[w['r']].append(w)
    pairs={}
    for item in profile['profile']:
        if item['kind'] not in (4001,4002):
            continue
        s=stage[item['face']]
        matches=[]
        for w in index[s['j']]:
            f=finished[w['f']]
            pair=_partner(item,s,f,obs['transform'],profile['axis'])
            if pair is None or not _valid(w,f,s,obs['transform']):
                continue
            delta,x=pair
            if delta>=-1.e-7 and abs(delta-w['d'])<.00001:
                matches.append((round(delta,7),round(x,7),f['j']))
        if matches:
            gap,x,_=min(matches)
            ids=[j for d,y,j in matches if (d,y)==(gap,x)]
            pairs[item['face']]=dict(stock_mm=gap,finished_mm=x,targets=ids)
    return pairs,stage


def _limits(x):
    return dict(nominal=x,symmetric=m_deviation(x,'linear'))


def _axial_key(row):
    if 'representative' in row:
        a,b=row['faces']
        return f'@width{a},{b}'
    return row.get('control_key',row['name'])


def _graph(rows,coords):
    edges=defaultdict(list)
    marks={}
    for r in rows:
        if r['reference']:
            continue
        a,b=r['faces']
        key=_axial_key(r)
        require(key not in marks and a in coords and b in coords and coords[a]<coords[b]
                and [coords[a],coords[b]]==r['ends'],'重复尺寸或轴向测量面无效')
        edges[a].append((b,key,1))
        edges[b].append((a,key,-1))
        marks[key]=_limits(r['printed_mm'])
    require(set(edges)==set(coords),'轴向尺寸缺少独立端面')
    return edges,marks


def _paths(edges,origin):
    """Keep signed, shared controls so that repeated variables cancel exactly."""
    known={origin:[]}
    pending=[origin]
    while pending:
        a=pending.pop()
        for b,key,direction in edges[a]:
            if b not in known:
                known[b]=known[a]+[(key,direction)]
                pending.append(b)
    require(len(known)==len(edges) and sum(map(len,edges.values()))==2*(len(edges)-1),
            '轴向尺寸未形成唯一测量路径')
    return known


def _chain(marks,links,offset):
    local={k:marks[k] for k,_ in links}
    require('$fixed' not in local,'非法尺寸标识')
    local['$fixed']=dict(nominal=fmt(offset),fixed=True)
    terms=[[k,fmt(a)] for k,a in links]+[['$fixed',1]]
    r=printed_chain(dict(markings=local,terms=terms,basis=GRADE))
    return dict(range_mm=r['closed'],nominal_mm=r['nominal'],
                coefficients={k:v for k,v in r['coefficients'].items() if k!='$fixed' and v!='0'},
                fixed_mm=fmt(offset),
                limiting_sizes_mm={k:v for k,v in r['component_extremes'][0].items() if k!='$fixed'})


def _axial(stations,pairs):
    coords={s['face']:s['coordinate'] for s in stations['stations']}
    require(len(coords)==len(stations['stations']),'轴向工序面不唯一')
    edges,marks=_graph(stations['measurements'],coords)
    tools=[]
    pending=[]
    for row in stations['stations']:
        p=pairs.get(row['face'])
        if p is None:
            pending.append(dict(kind='unmatched_plane',face=row['face'],station_mm=row['coordinate']))
        else:
            tools.append(dict(**p,x=row['coordinate'],normal=row['normal'],face=row['face']))
    comparisons=[]
    for face in sorted(edges,key=lambda f:(coords[f],f)):
        origin=coords[face]
        paths=_paths(edges,face)
        results=[]
        for row in tools:
            n=row['normal']
            offset=n*(number(origin)-number(row['finished_mm']))
            r=_chain(marks,[(k,n*t) for k,t in paths[row['face']]],offset)
            require(abs(number(r['nominal_mm'])-number(row['stock_mm']))<number('.00001'),
                    '图上尺寸链与同向端面量测不一致')
            results.append(dict(**r,face=row['face'],station_mm=row['x'],normal=n,
                                product_station_mm=row['finished_mm']))
        floor=min((number(q['range_mm'][0]) for q in results),default=None)
        comparisons.append(dict(anchor_mm=origin,anchor_face=face,minimum_mm=fmt(floor) if floor is not None else None,
                                planes=results))
    return comparisons,_opposing(tools,edges,marks),pending


def _opposing(tools,edges,marks):
    """Each pair bounds what a single free axial shift could share between faces.

    Translating a nominal finished part moves the two opposing stock values by
    equal and opposite amounts. Their sum is independent of translation. Min
    over all pairs, then over all drawing limits, keeping shared terms intact.
    """
    positives=[q for q in tools if q['normal']==1]
    negatives=[q for q in tools if q['normal']==-1]
    trials=[]
    for a,b in product(positives,negatives):
        links=_paths(edges,b['face'])[a['face']]
        offset=number(b['finished_mm'])-number(a['finished_mm'])
        result=_chain(marks,links,offset)
        bound=number(result['range_mm'][0])/2
        trials.append(dict(positive_mm=a['x'],negative_mm=b['x'],sum=result,
                           positive_face=a['face'],negative_face=b['face'],
                           best_shared_upper_bound_mm=fmt(bound)))
    if not trials:
        return None
    trials.sort(key=lambda a:(number(a['best_shared_upper_bound_mm']),a['positive_mm'],
                              a['negative_mm'],a['positive_face'],a['negative_face']))
    first=trials[0]
    ties=[q for q in trials[1:] if q['best_shared_upper_bound_mm']==first['best_shared_upper_bound_mm']]
    return dict(first,tied=ties) if ties else first


def _diameter(row,pair):
    name=row['name']
    sign=1 if row['side']=='outer' else -1
    r=_chain({name:_limits(row['printed_mm'])},[(name,number(sign)/2)],
             -sign*number(pair['finished_mm'])/2)
    require(abs(number(r['nominal_mm'])-number(pair['stock_mm']))<number('.00001'),
            '直径留量与同轴实体的径向距离不符')
    return dict(**r,diameter_mm=row['printed_mm'],finished_diameter_mm=pair['finished_mm'],
                side=row['side'],face=row['face'],name=name)


def _radius_evidence(drawing, source):
    """Keep per-face requirements, style and the original plan on every reopen."""
    from process_rough_radii import evaluate
    fields(source, ('scene','view'), ('specs','metrics','expected'))
    job=dict(source,report=drawing['profile'],stage=drawing['stage'],units=drawing['units'],
             proof=drawing['proof'],display=drawing['display'])
    result=evaluate(job)
    require(result['view']==drawing['view'],'圆角复核的纵向视图与直径、轴向检查不同')
    return result


def rough_limits(data):
    """Check the caller-verified scope. No default grade, datum or model paths."""
    fields(data,('basis','drawing','gap'),
           ('deferred','radius_scene','bevel_rule','route','reserve_policy','diameter_cards'))
    if 'reserve_policy' in data:
        validate_policy(data['reserve_policy'])
    require(data['basis']==GRADE,'需要核实当前图框的一般线性尺寸公差标准、版次与等级')
    drawing,job=data['drawing'],data['gap']
    report=drawing['profile']
    require(report['model_digest']==job['stage_digest'] and report['config']==job['stage_config'],
            '工程图与实面间隙检查来源不符')
    summary=surface_gap(job)
    sizes=printed_sizes({k:drawing[k] for k in ('stage','units','display','proof')})
    stations=readback(drawing)
    profile=trace(report)
    view=drawing['view']
    diam=check_diameters(profile,drawing['proof'],drawing['display'],view,sizes['sizes'],
                         mode=drawing.get('station_rule',{}).get('diameter_groups','auto'))
    bevels=check_chamfers(profile,drawing['proof'],drawing['display'],view,sizes['sizes'],
                           rule=data.get('bevel_rule'))
    issues=[dict(check=label,**item) for label,section in (
            ('nominal',summary),('display',sizes),('axial',stations),
            ('diameter',diam),('chamfer',bevels)) for item in section['checkpoints']]
    inventory=dict(printed=sizes['sizes'],axial=stations['measurements'],
                   diameter=diam['measurements'],chamfer=bevels['measurements'])
    out=dict(released=False,approved=False,guaranteed=False,basis=GRADE,
             scope='rough_size_only_nominal_product',checkpoints=issues,
             nominal_body_minimum_mm=summary['minimum_gap_mm'],status='hold',
             required_mm=summary['required_mm'],nominal_meets=summary['meets'],
             stock_status='not_evaluated')
    out.update(view=view,controls=inventory,model_digest=report['model_digest'],config=report['config'],
               pair_count=summary['total'],bounded_pairs=summary['excluded_by_bound'])
    radius=None
    if 'radius_scene' in data:
        radius=_radius_evidence(drawing,data['radius_scene'])
        out['radius_groups']=[dict(faces=g['faces'],display=g['display'],requirement=g['requirement'])
                              for g in radius['groups']]
        issues.extend(dict(check='radius',**q) for q in radius['checkpoints'])
        out['radius_count']=dict(physical=radius['physical_count'],labels=radius['label_count'])
        inventory['radius']=radius['verified']
    elif any(v['kind']==4005 for v in profile['profile']):
        issues.append(dict(check='radius',kind='missing_radius_scene'))
    if not issues:
        classified={(q.get('view',view),q['name']) for k,v in inventory.items() if k!='printed' for q in v}
        for v in inventory['printed']:
            if (v['view'],v['name']) not in classified:
                issues.append(dict(check='display',kind='unassigned_control',name=v['name'],view=v['view']))
    if issues:
        return _locate(out,drawing,profile)
    pairs,stage=_correspondence(profile,report,job)
    if 'route' in data:
        from process_turning_scope import inspect
        route=inspect(profile,data['route'],job)
        out['route']=route
        issues.extend(dict(q,check='route') for q in route['checkpoints'])
    values,opposing,open_items=_axial(stations,pairs)
    issues.extend(open_items)
    radial=[]
    cones=[]
    used=set()
    for spec in data.get('deferred',[]):
        item=deferred_cone(dict(profile=report,gap=job,deferred=spec))
        issues.extend(item['checkpoints'])
        rows=[t for t in diam['measurements'] if t['side']==item['side'] and
              t['ends']==item['station_interval_mm'] and t['diameter']==item['stage_diameter_mm']]
        require(len(rows)==1,'推迟加工的直径没有对应到图纸尺寸')
        row=rows[0]
        require(row['face'] not in used,'同一推迟加工的轴段重复')
        used.add(row['face'])
        t=number(m_deviation(row['printed_mm'],'linear'))/2
        seg,=[s for s in profile['segments'] if s.get('wall_face')==row['face']]
        selected=set(seg['members'])
        gap=number(item['radial_minimum_mm'])
        limits=[min(number(v['radial_mm'])+(dx if v['face'] in selected else 0)
                    for v in item['samples']) for dx in (-t,t)]
        cone=dict(name=row['name'],face=row['face'],diameter_mm=row['printed_mm'],nominal_mm=fmt(gap),
                  fixed_shoulders_and_radius_mm=list(map(fmt,limits)),
                  limiting_station_mm=item['station_mm'])
        if radius is not None and item['limiting_kind']==4005:
            try:
                cone['root']=root_sensitivity(profile,item,row,diam['measurements'],
                                              radius,sizes['sizes'],values)
            except ValueError as exc:
                issues.append(dict(kind='root_sensitivity',name=row['name'],detail=str(exc)))
        cones.append(cone)
    surfaces,zones=_wall_zones(diam['measurements'],stage,job['observed'],profile['axis'])
    for row in diam['measurements']:
        face=row['face']
        spans=surfaces[face]
        if face in used:
            continue
        if spans and spans[0]['kind']==4003:
            issues.append(dict(kind='limiting_cone',name=row['name'],face=face,overlap=spans[0]))
        elif face in pairs and spans and abs(spans[0]['minimum_radial_mm']-pairs[face]['stock_mm'])<.00001:
            radial.append(_diameter(row,pairs[face]))
        else:
            issues.append(dict(kind='unmatched_diameter',name=row['name'],face=face,diameter_mm=row['printed_mm']))
    from process_stock_schedule import wall_regions
    route=out.get('route',{})
    out['wall_regions']=wall_regions(diam['measurements'],zones,pairs,used,route)
    out.update(axial=values,opposing=opposing,radial=radial,deferred=cones,zones=zones,
               status='hold' if issues else 'review_only')
    if not issues:
        keys={_axial_key(r):r for r in inventory['axial'] if not r['reference']}
        scan=review(out,keys,out['required_mm'],data.get('reserve_policy'))
        out['stock_review']=scan
        out['stock_status']='review_sizes' if scan['attention'] else 'no_size_alert'
        if 'reserve_policy' in data and scan['attention']:
            issues.extend(scan['attention'])
        if 'diameter_cards' in data:
            from process_stock_schedule import check_cards
            cards=check_cards(data['diameter_cards'],out['wall_regions'],route,job,GRADE)
            out['diameter_cards']=cards
            issues.extend(dict(v,check='diameter_cards') for v in cards['checkpoints'])
        if issues:
            out['status']='hold'
    return _locate(out,drawing,profile)


def _locate(out,drawing,profile):
    """Keep a short, localizable list. No bitmap or confidential drawing is embedded."""
    view=drawing['view']
    records={(r['view'],r['name']):r for r in drawing['proof']['records'] if r['kind']==4}
    walls={v['face']:v for v in profile['profile']}
    rows={_axial_key(r):r for r in out['controls']['axial'] if not r['reference']}
    for point in out.get('stock_review',{}).get('attention',[]):
        point['locations']=[]
        controls=set()
        if point['kind']=='opposing_stock':
            controls={t['key'] for w in [point['witness'],*point['tied']] for t in w['terms']}
        elif point['kind']=='fixed_stock':
            controls=set(point['witness']['coefficients'])
        targets=({(rows[k].get('view',view),rows[k]['name']) for k in controls}
                 if controls else {(view,name) for name in point['names']})
        for owner,name in sorted(targets):
            r=records.get((owner,name))
            if r:
                point['locations'].append(dict(view=owner,name=name,position_mm=r.get('position'),
                    printed=''.join(str(s[0]) for s in r.get('text',[]) if s)))
        point['surfaces']=[dict(face=f,start=walls[f]['start'],stop=walls[f]['stop'])
                           for f in point.get('faces',[point.get('face')]) if f in walls]
    for point in out['checkpoints']:
        d=drawing['display'].get(point.get('key'),{})
        name=point.get('name',d.get('name'))
        scope=point.get('view',d.get('view',view))
        if name:
            point.update(name=name,view=scope)
            record=records.get((scope,name))
            if record:
                point.update(position_mm=record.get('position'),
                             printed=''.join(str(s[0]) for s in record.get('text',[]) if s),
                             selected_edges=[x[1] for x in record.get('targets',[]) if len(x)>1 and x[0]=='edge'])
        if 'face' in point and point['face'] in walls:
            surface=walls[point['face']]
            point.update(view=scope,start=surface['start'],stop=surface['stop'])
    out['complete']=not out['checkpoints']
    return out
