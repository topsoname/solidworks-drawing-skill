"""三维实体孔口及分段加工数据。仅使用本次零件的曲面、向导及实体邻接表。

入口法向 normal 朝外，axis 指向钻进方向。深度以 entry 为基准，单位 mm。
无独立实体依据时保留向导原始深度和换算值，明确区分实体测量与工艺候选。
"""
from collections import defaultdict, Counter
from math import dist, hypot, sqrt, tan, pi

import turret_mount_holes as m

TOL = .0015


def _offset(p, q, n):
    return round(m._dot(m._delta(p,q),n),3)


def _ring_land(ff, planes, p, n):
    matches = [i for i in planes if m._on_plane(ff[i],p,n)]
    if len(matches)==1:
        return matches[0]
    # 共面环形端面可由相切圆角、径向范围和相同旋转切除特征进一步区分。
    k = max(range(3),key=lambda a:abs(n[a]))
    found = set()
    for t in ff.values():
        if t['code'][0]!=4005 or abs(m._dot(n,m._axis(t)))<.999999:
            continue
        u = t['props']
        if abs(abs(_offset(u[:3],p,n))-u[7])>TOL:
            continue
        radius = hypot(*(u[j]-p[j]for j in range(3)if j!=k))
        if radius>=u[6]-TOL:
            continue
        for j in matches:
            f = ff[j]
            b = f['code'][2]
            if f['ft']==t['ft'] and all(abs(b[a]-(u[a]-u[6]))<TOL and
                   abs(b[a+3]-(u[a]+u[6]))<TOL for a in range(3)if a!=k):
                found.add(j)
    return next(iter(found)) if len(found)==1 else None


def _groove(ff,p,n,d):
    """求钻轴和真实环槽的交点，不以截断圆柱包围盒起算。"""
    found = []
    for j,f in ff.items():
        if f['code'][0]!=4005 or not f.get('rev') or abs(m._dot(n,m._axis(f)))<.999999:
            continue
        o = f['props'][:3]
        R,r = f['props'][6:8]
        diff = m._delta(p,o)
        radial = hypot(*m._shift(diff,n,-m._dot(diff,n)))
        if abs(radial-R)>r or abs(_offset(o,p,n))>d:
            continue
        box = f['code'][2]
        for sign in (1,-1):
            dep = _offset(p,o,n)+sign*sqrt(max(0.,r*r-(radial-R)**2))
            pt = m._point(m._shift(p,n,-dep))
            if all(box[k]-TOL<=pt[k]<=box[k+3]+TOL for k in range(3)):
                found.append((j,pt))
    return found[0] if len(found)==1 else (None,None)


def _cross_end(tubes,ff,p,n,d,depth):
    if not d or not depth:
        return None
    end = m._shift(p,n,-depth)
    candidates = []
    for j,t in tubes.items():
        f = ff[j]
        a = t['normal']
        if abs(m._dot(n,a))>1e-6 or t['diameter']<d-TOL:
            continue
        box = f['code'][2]
        if not all(box[i]-TOL<=end[i]<=box[i+3]+TOL for i in range(3)):
            continue
        if _offset(t['start'],end,a)<=0 or _offset(t['stop'],end,a)>=0:
            continue
        v = m._delta(end,f['props'][:3])
        radial = m._shift(v,a,-m._dot(v,a))
        along = m._dot(radial,n)
        away = hypot(*m._shift(radial,n,-along))
        if hypot(along,away+d/2)<=t['diameter']/2+TOL:
            candidates.append(dict(face=j,diameter=t['diameter'],endpoint=m._point(end),
                                   axis_offset=round(away,3),evidence='nominal_endpoint_inside'))
    return candidates[0] if len(candidates)==1 else None


def _stage(kind, diameter, depth, source, **kwargs):
    return dict(kind=kind,diameter=diameter,depth=depth,source=source,**kwargs)


def _record(h, ff, planes):
    j = h['face']
    n = h['normal']
    p = h['entry']
    host = h['entry_face']
    mouth,diameter = j,h['diameter']
    form = 'circle'
    if h.get('counterbore'):
        mouth = h['counterbore']['face']
        diameter = h['counterbore']['diameter']
    if h.get('chamfers'):
        c = h['chamfers'][0]
        mouth = c['face']
        diameter = round(diameter+2*c['axial']*tan(c['angle']*pi/180),4)
    if p is None and h.get('profile'):
        p = h['origin']
        host = _ring_land(ff,planes,p,n)
        first = h['profile']['chamfers'][0]
        mouth = first['face']
        diameter = 2*ff[mouth]['props'][6]
    if p is None and h['kind']=='plain':
        host,p = _groove(ff,h['origin'],n,diameter)
        if host is not None:
            form,diameter = 'intersection',None
    bore = h.get('tap_drill_diameter') or h['diameter']
    row = {k:h.get(k)for k in ('face','feature','spec','thread_class','standard','fastener_type',
                             'thread_problem','wizard_size','kind','origin','nominal_bore_depth',
             'nominal_thread_depth','bore_through','tap_through','thread_depth','bore_depth',
             'thread_depth_if_original','counterbore','exit_face','wall','thread_end','bore_end')}
    row.update(entry_face=host,center=p,entry=p,normal=n,axis=[-v for v in n],diameter=bore,
               mouth_face=mouth,mouth_diameter=diameter,mouth_form=form,
               origin_offset=_offset(h['origin'],p,n) if p is not None else None,
               stages=[],segments=[],features=[],wizard_indices=[],issues=[],intersections=[])
    if p is None or host is None:
        row['issues'].append('无法唯一确定真实入口承接面')
    if form=='intersection':
        row['issues'].append('环槽曲面进刀，中心为钻轴与曲面交点，无完整圆口')
    if h.get('thread_depth_if_original') is not None:
        row['issues'].append('最终端面与向导起算面不同，保留公称牙深和几何剩余量，不能判定攻通')
    if h.get('channel'):
        row['intersections'].append(h['channel'])
    if h.get('chamfers'):
        row['chamfers'] = h['chamfers']
    if h.get('profile'):
        row['kind'] = 'stepped'
        row['profile'] = h['profile']
    if h.get('seed_face') is not None:
        row['seed_face'] = h['seed_face']
    return row


def _main_stages(row,h,tubes,ff):
    stages = row['stages']
    d = row['diameter']
    if h.get('profile'):
        profile = h['profile']
        for z in profile['segments']:
            stages.append(_stage('step',z['diameter'],z['end'],'solid' if z['full'] else 'interrupted',
                                 start=z['start'],face=z['face']))
        row['chamfers'] = profile['chamfers']
        row['issues'].append('存在后续同轴扩孔和局部倒角，按变径点分段，不能沿用原设总深')
        return
    if h.get('counterbore'):
        step = h['counterbore']
        stages.append(_stage('counterbore',step['diameter'],step['depth'],'solid',face=step['face']))
    if h['nominal_thread_depth']:
        stages.append(_stage('thread',None,None if h['tap_through'] else h['thread_depth'],
                             'wizard' if h['thread_depth'] is not None else 'shifted',
                             spec=h['spec'],through=h['tap_through'],
                             nominal=h['nominal_thread_depth'],candidate=h.get('thread_depth_if_original')))
    source = 'solid'
    depth = row['bore_depth']
    design = row['nominal_bore_depth']
    if h['bore_through'] is True:
        source,depth = 'through',None
        row['bore_depth'] = None
    elif depth is None and design and row['origin_offset'] is not None:
        candidate = round(design-row['origin_offset'],3)
        host = _cross_end(tubes,ff,h['origin'],h['normal'],d,design)
        if host:
            row['intersections'].append(host)
        if h.get('design_tip') is not None:
            depth,source = candidate,'retained_tip'
        elif (host or h.get('channel')) and row['mouth_form']=='circle':
            depth,source = candidate,'wizard_crossing'
            row['issues'].append('终点在横向油道或内腔，引用向导值，无独立整周钻尖')
        else:
            row['candidate_depth'] = candidate
            source = 'unconfirmed'
            row['issues'].append('实际钻深未独立证实，保留原向导参数及换算候选')
        row['bore_depth'] = depth
    elif h['kind']=='pipe':
        source = 'retained_tip'
        if design and abs(design-depth)>TOL:
            row['issues'].append('同径前后工序深度不同，按保留的钻尖列出实测值')
    if source=='solid' and depth is not None and design and abs(design-depth-(row['origin_offset'] or 0))>TOL:
        row['issues'].append('实体深度和向导标称深度不一致')
    stages.append(_stage('pilot' if h['nominal_thread_depth'] else 'bore',d,depth,source,
                         through=h['bore_through'],nominal=design,candidate=row.get('candidate_depth')))


def _passage(row,port,tubes,ff,planes,owned):
    n,p = row['normal'],row['entry']
    if p is None:
        return
    recess = port.get('recess') or port.get('partial_recess')
    if recess:
        recess = dict(recess)
        if recess.get('entry'):
            recess['entry_face'] = _ring_land(ff,planes,recess['entry'],n)
    elif row['entry_face'] is not None:
        land = ff[row['entry_face']]
        outer = [j for j in owned if j in tubes and ff[j]['ft']==land['ft'] and
                 tubes[j]['diameter']>row['mouth_diameter']+TOL]
        if len(outer)==1:
            z = outer[0]
            recess = dict(face=z,diameter=tubes[z]['diameter'],depth=None,entry=None)
    if recess:
        row['recess'] = recess
        row['stages'].insert(0,_stage('recess',recess['diameter'],recess['depth'],
            'solid' if recess['depth'] is not None else 'partial',face=recess['face'],datum='recess_outer'))
        if recess['depth'] is None:
            row['issues'].append('沉台外口非整周，不能按包围盒取沉深')
    row['drills'] = port['drills']
    registered = set()
    for z in port['levels']:
        if abs(z['diameter']-row['diameter'])<TOL:
            continue
        registered.add(z.get('face'))
        row['stages'].append(_stage('deep_drill',z['diameter'],z['depth_from_port'],
                                    'retained_tip',face=z.get('face'),tips=z.get('tips',[])))
    for drill in port['drills']:
        if drill['face'] in registered or drill.get('superseded') or abs(drill['diameter']-row['diameter'])<TOL:
            continue
        d = drill['diameter']
        dep = drill['nominal_depth']
        tip = _cross_end(tubes,ff,drill['origin'],n,d,dep)
        candidate = round(dep-drill['offset'],3)
        row['stages'].append(_stage('deep_drill',d,candidate if tip else None,
            'wizard_crossing' if tip else 'unconfirmed',candidate=candidate,
            nominal=dep,offset=drill['offset'],face=drill['face']))
        if tip:
            row['intersections'].append(tip)
        row['issues'].append('同轴长钻缺少独立钻尖，保留向导起算面和相对螺纹端面深度')
    # 旋转切除的钻尖以顶点表示。由开角和圆柱半径恢复圆锥开始处。
    if row['entry_face'] is None:
        return
    ft = ff[row['entry_face']]['ft']
    for z in owned:
        if z in registered or z not in tubes or ff[z]['ft']!=ft:
            continue
        d = tubes[z]['diameter']
        if d>=row['diameter']-TOL:
            continue
        tips = defaultdict(list)
        for t in owned:
            c = ff[t]
            if c['code'][0]!=m.CONE or c['ft']!=ft or c['props'][6]>TOL:
                continue
            angle = c['props'][7]/1000
            if 0<angle<pi/2 and m._dot(m._axis(c),n)<-.999999:
                depth = round(m._dot(m._delta(p,c['props'][:3]),n)-d/2/tan(angle),3)
                if depth>(row['bore_depth'] or 0)+TOL:
                    tips[depth].append(t)
        if len(tips)==1:
            dep,faces = next(iter(tips.items()))
            row['stages'].append(_stage('deep_drill',d,dep,'revolved_tip',face=z,tips=faces))


def _segment(i,f,t,root,host):
    if root is not None:
        role = 'drill'
    elif not f.get('rev'):
        role = 'external'
    elif host=='Fillet':
        role = 'fillet'
    elif host=='RevCut':
        role = 'structural_profile'
    else:
        role = 'independent_cylinder' if t['full'] else 'partial_profile'
    seg = dict(face=i,feature=f['ft'],role=role,opening=root['face'] if root else None,
               diameter=t['diameter'],full=t['full'],axis_point=f['props'][:3],normal=t['normal'],
               start=None,end=None,length=None)
    if t['full']:
        seg['length'] = t['length']
        seg['endpoints'] = [t['start'],t['stop']]
        if root and root['entry']:
            a,b = sorted(_offset(root['entry'],p,root['normal'])for p in seg['endpoints'])
            seg.update(start=a,end=b)
    return seg


def build_holes(scan):
    raw = scan if isinstance(scan,dict) else vars(scan)
    source = raw['faces']
    ff = {int(k):v for k,v in source.items()} if isinstance(source,dict) else {f['j']:f for f in source}
    w = raw['wizards']
    wizards = list(w.values()) if isinstance(w,dict) else list(w)
    owner = {i:k for k,a in enumerate(wizards) for i in a.get('codes',()) if i in ff and ff[i]['ft']==a['feature']}
    types = dict(raw.get('features',()))
    planes = [j for j,f in ff.items() if f['code'][0]==m.PLANE]
    tubes = {i:m._tube(f)for i,f in ff.items()if f['code'][0]==m.CYL and f['props'][6]>0}
    inner = {i:t for i,t in tubes.items() if ff[i].get('rev')}
    base = m.analyze(raw)
    tool = {h['face']:h for h in base['holes']}
    root = {j:h.get('coaxial_port',j)for j,h in tool.items()}
    holes = {j:_record(h,ff,planes)for j,h in tool.items()if root[j]==j}
    ports = {p['face']:p for p in base['passages']}
    wizard_holes = defaultdict(set)
    direct = {}
    for j,h in tool.items():
        k = root[j]
        for i in h.get('segments',[j]):
            direct[i] = k
        direct[j] = k
        if h.get('counterbore'):
            direct[h['counterbore']['face']] = k
        for box in (h.get('profile') or {}).get('segments',()):
            direct[box['face']] = k
        for c in h.get('chamfers',()):
            direct[c['face']] = k
        for c in (h.get('profile')or{}).get('chamfers',()):
            direct[c['face']] = k
        if h.get('seed_face',j) in owner:
            wizard_holes[owner[h.get('seed_face',j)]].add(k)
    for j,p in ports.items():
        for key in ('recess','partial_recess'):
            if p.get(key):
                direct[p[key]['face']] = j
    axes = defaultdict(list)
    for j,h in holes.items():
        axes[ff[j]['ft']].append(j)
        if h['entry_face'] is not None and h['kind']=='pipe':
            axes[ff[h['entry_face']]['ft']].append(j)
    for i,f in ff.items():
        if i in direct or not f.get('rev') or f['code'][0] not in (m.CYL,m.CONE):
            continue
        candidates = set(axes[f['ft']])
        if i in owner:
            candidates.update(wizard_holes[owner[i]])
        matching = [j for j in candidates if m._coaxial(f,holes[j]['origin'],holes[j]['normal'])]
        if len(matching)==1:
            direct[i] = matching[0]
    assigned = defaultdict(list)
    for i,j in direct.items():
        assigned[j].append(i)
        if i in owner:
            wizard_holes[owner[i]].add(j)
    segments,structures = [],[]
    for i,t in tubes.items():
        h = holes.get(direct.get(i))
        seg = _segment(i,ff[i],t,h,types.get(ff[i]['ft']))
        segments.append(seg)
        if h:
            h['segments'].append(seg)
        elif seg['role'] in ('independent_cylinder','structural_profile') and t['full']:
            structures.append(dict(face=i,diameter=t['diameter'],length=t['length'],
                                   centers=[t['start'],t['stop']],feature=ff[i]['ft']))
    from solid_bores import reconstruct
    from cross_bores import recover
    excluded=set(direct)|set(owner)|{row['face'] for row in structures}
    crossings=recover(ff,inner,raw.get('bores',{}),excluded)
    profiles=reconstruct(ff,inner,raw.get('bores',{}),structures,crossings)
    from radial_seats import connect as recover_seats
    profiles=recover_seats(ff,inner,raw.get('bores',{}),profiles,excluded)
    from shaft_ports import recover as cross_drills
    profiles.extend(cross_drills(ff,inner,raw.get('bores',{}),
                                 excluded|{j for p in profiles for j in p['faces']}))
    from round_pockets import separate
    partial=[s['face'] for s in segments if s['role']=='partial_profile'
             and s['face'] not in excluded]
    profiles,pockets=separate(ff,profiles,partial)
    from channel_sections import link
    link(profiles)
    pockets_at={p['wall']:p for p in pockets}
    for seg in segments:
        p=pockets_at.get(seg['face'])
        if p:
            seg.update(role='recess_wall',full=True,length=p['wall_length'])
    for s in structures:
        s['end_evidence']=s.pop('ends')
        s['ends']=[e['plane'] for e in s['end_evidence']]
    for j,h in holes.items():
        h['physical_faces'] = sorted(assigned[j])
        h['features'] = sorted(set([h['feature']]+[ff[i]['ft']for i in assigned[j]]))
        h['wizard_indices'] = sorted(k for k,v in wizard_holes.items() if j in v)
        _main_stages(h,tool[j],inner,ff)
        if j in ports:
            _passage(h,ports[j],inner,ff,planes,assigned[j])
    for pair in base['intersections']:
        for j in pair['members']:
            if j in holes:
                holes[j]['intersections'].append(pair)
                holes[j]['issues'].append('两螺纹底孔相交，钻深与牙深按各自的起算面保留')
    wout = []
    for k,wiz in enumerate(wizards):
        visible = sorted(wizard_holes[k])
        status = 'assigned' if visible else 'no_surviving_face' if not wiz.get('codes') else 'review'
        wout.append(dict(index=k,feature=wiz['feature'],openings=visible,status=status,parameters=wiz))
    families = []
    for f in base['families']:
        group = [j for j in f['members'] if j in holes]
        if not group:
            continue
        rows = [holes[j]for j in group]
        src = holes[f['target']]
        common = [s for s in src['stages'] if all(any(
                  (v['kind'],v['diameter'],v['depth'])==(s['kind'],s['diameter'],s['depth'])
                  for v in h['stages'])for h in rows)]
        families.append(dict(f,members=group,count=len(group),kind=src['kind'],stages=common,
                             bore_depth=src['bore_depth'],thread_depth=src['thread_depth'],
                             issues=sorted({q for h in rows for q in h['issues']})))
    from bore_recesses import recognize
    recesses=recognize(ff,raw.get('bores',{}))
    review = [dict(face=j,issues=h['issues'])for j,h in holes.items()if h['issues']]
    coverage = dict(faces=len(ff),cylinders=len(segments),internal_cylinders=len(inner),
                    solid_profiles=dict(Counter(p['kind'] for p in profiles)),
                    roles=dict(Counter(s['role']for s in segments)),openings=len(holes),
                    located=sum(h['entry_face'] is not None and h['entry'] is not None for h in holes.values()),
                    wizard_cylinders_unassigned=sorted(i for i in inner if i in owner and i not in direct),
                    wizards=len(wout),wizard_status=dict(Counter(w['status']for w in wout)))
    return dict(config=raw.get('config'),holes=list(holes.values()),families=families,
                patterns=base['patterns'],mounts=base['mounts'],segments=segments,
                structures=structures,solid_profiles=profiles,round_pockets=pockets,
                internal_recesses=recesses,
                wizards=wout,review=review,coverage=coverage)
