"""Plan approved, non-wizard bores from current solid geometry and visible edges.

Only deliberately selected walls participate. An independent cylinder could
also be a bearing seat, casting, thread or part of a larger machining step.
"""
from collections import defaultdict
from math import dist, isfinite, tau

from association_guard import require
from feature_views import _ok, rim_options
from turret_drill_text import D
from turret_reproject import Projection, dot
from turret_sections import section_source, section, space_sections, verify_stage
from turret_engine import arrange


class Measurement(dict):
    """A binding resolved in this process. JSON cannot inject edge indices."""


def _spec(item,value,mode):
    from size_limits import specification, member_spec
    try:
        sp=member_spec(item.get('spec',{}),value,'hole')
    except ValueError as ex:
        require(False,str(ex))
    require(set(sp)<={'precision','tol','limits','fit','arrow','middle','envelope'},
            '孔径只接受已确认的精度与显示字段')
    if mode=='counterbore':
        require(not {'tol','fit','limits','envelope'}.intersection(sp),'沉孔不另加尺寸公差')
    specification(sp,6)
    sp.setdefault('precision',len(f'{value:.6f}'.rstrip('0').partition('.')[2]))
    require(type(sp['precision']) is int and 0<=sp['precision']<=8,'孔径小数位无效')
    return sp


def _measure(t, fid, role, spec, alias=None, **proof):
    return Measurement(kind='size',id=alias,spec=spec,view=t['view'],ids=t['edges'],axis=t['axis'],
                       value=t['value'],xy=t['xy'],proof=dict(face=fid,role=role,value=t['value'],**proof))


def match_profiles(profiles, actions, resolve):
    """Select each stack once by its real entry wall, not by radius or screen order."""
    by=defaultdict(list)
    for h in profiles:
        for i in h['faces']:by[i].append(h)
    seen=set()
    requests=[]
    for ix,item in enumerate(actions):
        if item['kind']!='solid_bore':
            continue
        require(set(item)<={'kind','id','view','face','faces','value','xy','mode','carrier','spec','depth_origin','pitch_circle','locate','local_section','section_view'},
                '实体孔操作的字段有误')
        require(('faces' in item)!=('face' in item),'单孔给 face，已确认的孔组给完整 faces')
        names=item.get('faces',[item.get('face')])
        require(isinstance(names,list) and len(names)>=(2 if 'faces' in item else 1),'孔组须给全体入口孔壁')
        group=[]
        for name in names:
            fid=resolve(name)
            require(len(by[fid])==1 and by[fid][0]['kind']!='uncertain','未能由实体闭合孔的全部层次')
            h=by[fid][0]
            require(h['entry']['face']==fid,'阶梯孔须以入口第一层圆柱面为起点')
            require(not seen.intersection(h['faces']),'重复或反向重复指定同一实体孔')
            seen.update(h['faces'])
            group.append(h)
        if 'pitch_circle' in item:
            ref=item['pitch_circle']
            require(isinstance(ref,dict) and set(ref) in ({'axis'},{'axis','diameter'}) and
                    isinstance(ref['axis'],str) and 'xy' not in item,'分布圆须给出定心柱面，孔标注和直径由程序一起排版')
            require(len(group)>=3,'分布圆需三个以上完整孔口')
        elif len(group)>1:
            from solid_series import validate
            validate(group)
        if 'section_view' in item:
            from bore_reveal import validate as validate_reveal
            validate_reveal(item,group)
        if 'locate' in item:
            from row_location import references
            references(item,resolve)
        requests.append((ix,item,group))
    for ix,item,group in requests:
        h=group[0]
        if len(group)>1:
            from solid_series import choose
            h=dict(choose(group,[row[2] for row in requests]),series=group)
            if 'pitch_circle' in item:
                from bore_pitch import validate as ring_geometry
                ref=item['pitch_circle']
                h['pitch_circle']=dict(ring_geometry(group,profiles,ref.get('diameter')),
                                       axis_face=resolve(ref['axis']))
        mode=item.get('mode')
        radial_step=h['kind']=='radial_channel' and 'shoulder' in h
        if h['kind']=='channel_stop':
            ref=h.get('possible_reference')
            require(mode=='channel' and len(group)==1 and item.get('depth_origin')=='entry'
                    and ref and 'carrier' in item and resolve(item['carrier'])==ref['plane'],
                    '内侧封底孔须明确选定对侧同轴入口的真实起算平面，不从通道曲面量深')
            h=dict(h,carrier=ref['plane'])
        elif h['kind']=='stepped_to_channel':
            require(mode=='channel' and len(group)==1 and item.get('depth_origin') in ('entry','shoulder'),
                    '台阶通入横孔，须确认量到环肩的起算面')
        elif radial_step:
            require(mode=='channel' and item.get('depth_origin')=='outside',
                    '径向台阶孔需确认从外圆最高母线量至环肩，通入内腔的孔段不标深')
        elif h['kind'] in ('to_channel','radial_channel'):
            require(mode=='channel' and 'depth_origin' not in item,'横孔仅通到相交通道，须确认用途并剖开表达')
        else:
            require(mode in ('plain','seat','counterbore'),'需明确光孔、配合止口或沉孔的实际用途')
        if mode=='counterbore':
            from bore_recesses import nested
            require(len(h['stages'])>=2,'单一直径不是沉孔')
            require(not nested(h['stages']),'两肩之间的扩径段须保留内环槽，不能作为普通沉孔')
        if radial_step:
            mode='counterbore'
        elif h['kind']=='shaft_blind':
            require(item.get('depth_origin')=='outside','轴上盲孔须确认从外圆母线量至实体孔底')
        elif h['kind']=='shaft_through':
            require('depth_origin' not in item,'轴上横通孔不标弦长或深度')
        elif len(h['stages'])-int(bool(h['through']))>1 or 'depth_origin' in item:
            require(item.get('depth_origin') in ('entry','shoulder'),'多段深度须按工艺选择起算面')
        if 'local_section' in item:
            require(item['local_section'] is True and len(group)==1 and
                    h['kind']=='shaft_through' and abs(h.get('offset_mm',1.))<.0001 and
                    item.get('view') in (None,'F','U','L','R','D','B'),
                    '原生局部剖仅适用于单个经轴心的轴颈横通孔')
            h=dict(h,local_section=True,local_view=item.get('view'))
        diameter=h['entry']['diameter']
        value=item.get('value',diameter)
        require(type(value) in (int,float) and isfinite(value) and abs(value-diameter)<.001,
                '孔径与本件不符')
        sp=_spec(item,diameter,mode)
        if 'envelope' in sp:
            require(len(group)==1 and mode in ('plain','seat'),'包容要求须逐个核实独立光孔或止口')
        yield ix,h,sp


def channel_section(h,sections,*,pair=None):
    """Require both generators to end at the actual receiving arc."""
    from turret_sections import width_pair, _world
    from association_guard import AssociationError
    a=h['entry']
    meet=h['intersection']
    cfg=dict(entry=a['center'],axis=[-x for x in a['normal']])
    length=meet['generator_mm']
    for key,q in sections.items():
        m=q.a
        if abs(dot(m[2:9:3],meet['axis']))<.999999999:
            continue
        lines=[]
        for i,g in q.edges.items():
            if g[1]!='l' or len(g)<10:continue
            lo,hi=sorted(_world(pt,cfg)[0] for pt in g[8:10])
            if abs(lo)<.003 and abs(hi-length)<.003:
                lines.append((i,*g[8:10]))
        try:
            edges,_=width_pair(lines,cfg,a['diameter'],0.,length,q)
        except AssociationError:
            continue
        if pair is not None:pair.extend(edges)
        return key
    require(False,'剖面未能显示横孔两壁终止于相交通道，需复核视图')


def plan(data,ff,actions,profiles,resolve,limits,blocked):
    """Use complete stage sets. Never turn the exit thickness into a blind depth."""
    result={}
    section_views={k:Projection(v,data.G[k],data.A[k])
                   for k,v in data.views.items() if v.get('type')==2}
    sections={}
    pending=[]
    alternatives={}
    series={}
    rings={}
    singles={}
    locate={}
    for ix,h,sp in match_profiles(profiles,actions,resolve):
        item=actions[ix]
        fid=h['entry']['face']
        if 'locate' in item:
            locate[ix]=h.get('series',[h])
        require(all(_ok(ff[j],'holes') for j in h['faces']),'本件加工范围不含指定实体孔')
        carrier=resolve(item['carrier']) if 'carrier'in item else None
        view=item.get('view')
        if 'series' in h:
            from solid_series import openings
            require(carrier is None or h['entry']['plane']==carrier,'合标起算面与孔组不同')
            if 'pitch_circle' in h:
                from bore_pitch import verify_anchor
                rings[ix]=ring=h['pitch_circle']
                verify_anchor(ring,ff[ring['axis_face']])
            candidates,mark=openings(h['series'],ff,data,view if h['kind']=='through' else None,rings.get(ix))
            series[ix]=([v['entry']['face'] for v in h['series']],mark)
        if h['kind'] in ('through','to_channel') and not h.get('section_diameter'):
            pair=[]
            cut=channel_section(h,section_views,pair=pair) if h['kind']=='to_channel' else None
            options=candidates if ix in series else rim_options(data,ff,h,view=view,carrier=carrier,entry_only=ix in locate)
            require(options,'未找到与该入口同轴、同深、两邻面一致的正视完整圆')
            take=options[0]
            if cut is not None:take.update(channel=cut,channel_pair=pair)
            if 'xy' in item:
                xy=item['xy']
                require(view is not None and len(xy)==2 and all(type(x) in (int,float)
                        and limits[j]<x<limits[j+2] for j,x in enumerate(xy)),
                        '指定通径位置须同时核实视图和图幅')
                take['xy']=xy
            if len(options)>1 and 'xy' not in item and h['kind']=='through':
                # Both mouths must already have passed the full 3D rim tests.
                alternatives[id(take)]=[x for x in options[1:] if x['scale']==take['scale']]
            pending.append((ix,take,sp,fid))
            continue
        require('xy' not in item,'孔剖面多项尺寸的层次由实际终止面确定')
        support=h.get('carrier',h['entry']['plane'])
        require(carrier is None or carrier==support,'入口面与实体剖面不一致')
        require(_ok(ff[support],'holes'),'起算面不在本件加工范围内')
        if ix not in series and h['entry'].get('mode')=='open':
            rims=rim_options(data,ff,h,entry_only=True)
            if rims:singles[ix]=rims[0]
        cfg=section_source(h)
        cfg['common_origin']=item.get('depth_origin')=='entry'
        qs={k:v for k,v in section_views.items() if view is None or k==view}
        if h.get('local_section'):
            cfg['local_section']=True
            qs={k:Projection(v,data.G[k],data.A[k]) for k,v in data.views.items()
                if v.get('broken_out') and view in (None,k)}
        sec=section(qs,cfg,limits)
        if cfg.get('radial_step'):
            # Full generators are visible on this cut. SW sometimes returns a
            # null reference for a centreline made from the curved entry face.
            # Drive each segment with the very walls used for its diameter.
            from slot_features import _project
            sec['station']=_project(data.views[sec['view']]['mat'],h['shoulder']['center'])[:2]
        if h.get('intersection',{}).get('side_window'):
            from bore_axes import request
            sec['interrupted']=request(data,sec['view'],h)
        elif h.get('kind')=='stepped_through':
            from bore_axes import stack_requests
            sec['axis_parts']=stack_requests(data,sec['view'],h,ff)
        if ix in series:
            from solid_series import cut_mates
            sec['other_axes']=list(cut_mates(qs[sec['view']],h['series'],fid))
            for t in sec['tasks']:
                if t['kind']=='diameter':
                    t['prefix']=str(len(series[ix][0]))+'-'+D
        from control_space import anticipate
        anticipate(sec,sp,actions[ix],actions)
        sections[ix]=(sec,sp)
    space_sections([s for s,_ in sections.values()],data,limits,blocked=blocked)
    keep=list(blocked)
    for ix,(sec,sp) in sections.items():
        tasks=[]
        for t in sec['tasks']:
            tag=t['wall']==sec['source'] if t['kind']=='diameter' else False
            spec=sp if tag else _spec({},t['value'],None)
            if t['kind']=='depth' and 'arrow' in t:
                spec.setdefault('arrow',t['arrow'])
            tasks.append(_measure(t,sec['source'],t['kind'],spec,actions[ix].get('id') if tag else None,
                                  lo=t['lo'],hi=t['hi']))
            from control_space import keepout
            if tag and 'interrupted' in sec:tasks[-1].interrupted=sec['interrupted']
            if t['kind']=='diameter' and 'station' in sec:
                tasks[-1].axis_joint=sec['station']
            if t['kind']=='diameter' and sec.get('axis_parts'):
                tasks[-1].interrupted=sec['axis_parts'][t['wall']]
            tasks[-1].keepout=keepout(t)
            tasks[-1].paper_lines=t.get('paper_lines',())
            keep.append(tasks[-1].keepout)
        if sec.get('other_axes'):
            tasks[0].other_axes=sec['other_axes']
        result[ix]=tasks
    automatic=[]
    for ix,t,sp,fid in pending:
        if 'xy' not in t:
            prefix=str(len(series[ix][0]))+'-' if ix in series else ''
            t['rows']=[prefix+'Ø'+str(t['value'])+sp.get('fit','')+(' 均布' if ix in rings else '')]
            automatic.append(t)
        else:
            x,y=t['xy']
            keep.append((x-8,y-4,x+8,y+4))
    if rings:
        from pitch_native import combine
        from pitch_space import reserve,spots
        batches=combine(series,rings,data)
        keep.extend(reserve(batches,data,limits,keep))
        automatic.extend(spots(batches,data))
    if automatic:
        arrange(automatic,data.views,data.G,[],limits,blocked_boxes=keep,alternatives=alternatives)
    for ix,t,sp,fid in pending:
        require(t.get('xy'),'通径尺寸在本图幅内无法排入')
        role='to_channel' if 'channel'in t else 'through'
        result[ix]=[_measure(t,t.get('member',fid),role,sp,actions[ix].get('id'),plane=t['plane'],
                             section=t.get('channel'))]
        if 'channel_pair' in t:result[ix][0].channel_pair=t['channel_pair']
        if ix not in series:singles[ix]=t
    if singles:
        from solid_series import rim_mark
        for ix,t in singles.items():result[ix][0]['native_group']=rim_mark(data,t)
    for ix,(ids,mark) in series.items():
        for n,t in enumerate(result[ix]):
            t['proof']['series']=ids
            if ix in rings:
                require(mark is None or mark['pattern'].get('xy'),'分布圆直径无可读位置')
                t['proof'].update(pitch_circle=rings[ix],uniform_tag=n==0)
        if mark:result[ix][0]['native_group']=mark
    if locate:
        from row_location import plan as locate_group
        obstacles=[(r,r) for r in keep]
        for row in automatic:
            if row.get('xy'):
                x,y=row['xy']
                rect=(x-8,y-4,x+8,y+4)
                obstacles.append((rect,rect))
        for ix,group in locate.items():
            result[ix].extend(locate_group(data,ff,actions[ix],group,result[ix][0],resolve,limits,obstacles))
    return result


def axes_for(data,actions):
    """Reuse the measured wall pair, never two nearby projected strokes."""
    from turret_sw_centers import section_axes
    tasks=defaultdict(list)
    long={}
    joints={}
    for row in actions:
        if not isinstance(row,Measurement):continue
        role=row['proof']['role']
        if role=='through' and hasattr(row,'reveal_pair'):
            k,edges=row.reveal_pair
        elif role=='diameter':
            k,edges=row['view'],row['ids']
        elif role=='to_channel' and hasattr(row,'channel_pair'):
            k,edges=row['proof']['section'],row.channel_pair
        else:continue
        require((data.views[k].get('type')==2 or data.views[k].get('broken_out'))
                and len(set(edges))==2,'孔轴线需要同一剖视的两条实壁')
        if hasattr(row,'interrupted'):long[k,tuple(sorted(edges))]=row.interrupted
        if hasattr(row,'axis_joint'):joints[k,tuple(sorted(edges))]=row.axis_joint
        tasks[k].append(dict(kind='diameter',edges=edges,value=row['value']))
        tasks[k].extend(getattr(row,'other_axes',()))
    for k,rows in tasks.items():
        found=list(section_axes(k,data.G[k],[dict(tasks=rows)],data.views[k]['scale']))
        require(len(found)==len({tuple(sorted(r['edges'])) for r in rows}),
                '孔轴线的孔壁间距、方向或交叠不再成立')
        for spec in found:
            where=(k,tuple(sorted(spec['ix'])))
            if where in joints:
                require(min(dist(p,joints[where]) for p in spec['axis'])<.004,
                        '剖面两段中心线未在真实环肩接续')
                spec['axis_joint']=joints[where]
            job=long.get(where)
            if job:
                from turret_sw_centers import axis_covers
                require(axis_covers(spec['axis'],job['axis']),'剖面台阶与实测孔壁不共轴')
                spec.update(interrupted=job,axis=job['axis'])
            yield spec


def section_centers(batch,data,actions,plans,scan=None):
    """One native centreline for each confirmed portion of a sectioned bore."""
    from turret_sw_centers import insert_axis,axis_covers
    from slot_features import _annotations,_trim
    b=batch.b
    existing={(p['k'],tuple(sorted(p['ix']))):p for p in plans
              if p.get('kind')==15 and ('walls' in p or 'interrupted' in p)}
    groups=defaultdict(list)
    for spec in axes_for(data,actions):
        k=spec['k']
        prev=existing.get((k,tuple(sorted(spec['ix']))))
        if prev:
            line=prev['line']
            require(axis_covers(spec['axis'],(line[:2],line[2:])),'已有中心线不再覆盖对应孔壁')
            continue
        for i in spec['ix']:batch.verify_edge(k,i)
        groups[k].append(spec)
    for k,specs in groups.items():
        v=b.V[k]
        keep=set(_annotations(v,15))
        try:
            stacks=defaultdict(list)
            for spec in specs:
                ids=spec.get('interrupted',{}).get('stack')
                if ids:stacks[tuple(ids)].append(spec)
            for ids,portions in stacks.items():
                import bore_axes
                require({x['interrupted']['source'] for x in portions}==set(ids),'共轴孔段缺少实际孔壁')
                bore_axes.insert_set(batch,scan,portions)
                for spec in portions:
                    require(spec['name'] not in keep,'原生孔轴线重名')
                    keep.add(spec['name'])
                    plans.append(spec)
            for spec in specs:
                if spec.get('interrupted',{}).get('stack'):continue
                if 'interrupted' in spec:
                    import bore_axes
                    bore_axes.insert(batch,scan,spec)
                else:insert_axis(b,k,spec)
                require(spec['name'] not in keep,'原生孔轴线重名')
                keep.add(spec['name'])
                plans.append(spec)
        finally:
            _trim(batch,v,15,keep)


def requested_sections(scan,physical,case,*,include_rims=False):
    """Resolve approved profiles. Through rims may need an auxiliary but no cut."""
    actions=(case or {}).get('targets',{}).get('actions',())
    if not any(x['kind']=='solid_bore' for x in actions):
        return []
    require(case.get('config')==scan.config,'确认时的配置已变化')
    from shop_rules import face_key
    names=defaultdict(list)
    for f in scan.faces:
        names[face_key(f)].append(f['j'])
    def resolve(k):
        require(len(names[k])==1,'实体孔面键已改变或不唯一')
        return names[k][0]
    return [h for ix,h,_ in match_profiles(physical['solid_profiles'],actions,resolve)
            if include_rims or h['kind']!='through' or h.get('section_diameter')]


def verify_channel_views(views,receipts,profiles,call,vector):
    """Reread only sections proving internal terminations, once per section."""
    from turret_scan import _geometry, _projector
    by={h['entry']['face']:h for h in profiles if h.get('kind')=='to_channel'}
    cache={}
    for item in receipts:
        if item.get('role')!='to_channel':continue
        key=item.get('section')
        require(key in views and item['face'] in by,'横孔剖面或目标孔已缺失')
        if key not in cache:
            v=views[key]
            parts=call(v.GetVisibleComponents)
            require(int(call(v.Type))==2 and parts and len(parts)==1,'横孔剖面不再是单件剖视')
            mat=list(call(call(v.ModelToViewTransform).ArrayData))
            project=_projector(mat)
            lines={}
            for i,edge in enumerate(v.GetVisibleEntities2(parts[0],1) or ()):
                g=_geometry(i,edge,project,call,vector)
                if g and g[1]=='l':lines[i]=g
            cache[key]=Projection(dict(mat=mat),lines,{})
        channel_section(by[item['face']],{key:cache[key]})


def readback(records,receipts,profiles):
    """Audit the actual cylinder and both endpoints of every measured depth."""
    from row_location import verify_groups
    verify_groups(receipts,profiles)
    from arc_location import pairs as arc_pairs
    origins=arc_pairs(receipts)
    by={h['entry']['face']:h for h in profiles if h.get('entry')}
    seen=set()
    for item in receipts:
        key=tuple(item['binding'])
        require(key in records and key not in seen,'孔径或深度丢失、重复引用')
        seen.add(key)
        r=records[key]
        if 'envelope' in item:
            from size_envelope import verify as check_size
            check_size(r,item['envelope'])
        if item['role']=='arc_location':
            from arc_location import readback as verify_arc_origin
            verify_arc_origin(r,item,origins)
            continue
        if item['role']=='radius':
            from arc_sizes import readback as verify_arc
            verify_arc(r,item)
            continue
        if item['role'] in ('cone_diameter','cone_angle'):
            from cone_dimensions import readback as check_cone
            check_cone(r,item)
            continue
        if item['role']=='obround':
            from slot_sizes import readback as verify_slot
            verify_slot(r,item)
            continue
        if item['role']=='center_location':
            from row_location import readback as verify_location
            verify_location(r,item)
            continue
        if item['role']=='axis_pitch':
            from axis_pitch import readback as verify_pitch
            verify_pitch(r,item)
            continue
        if item['role'] in ('section_span','section_diameter'):
            if item['role']=='section_diameter':
                require(r['dimension']['fields'][0].strip()==D,'过轴直径符号缺失或有多余文字')
            from section_spans import readback as verify_span
            verify_span(r,item)
            continue
        if item['role']=='shaft_offset':
            from shaft_eccentric import readback as verify_offset
            verify_offset(r,item)
            continue
        if item['role']=='shaft_flat':
            from shaft_flats import readback as verify_flat
            verify_flat(r,item)
            continue
        if item['role']=='keyway':
            from keyways import readback as verify_key
            verify_key(r,item)
            continue
        if item['role']=='journal':
            from turning import readback as verify_journal
            verify_journal(r,item)
            continue
        h=by[item['face']]
        if item.get('series'):
            from solid_series import check
            check(r,item,by)
        if item['role'] not in ('through','to_channel'):
            verify_stage(r,section_source(h),item['role'],item['lo'],item['hi'],item['value'])
            continue
        require(h['kind']==item['role'] and r['kind']==4 and r['dimension']['type']==6 and
                len(r['targets'])==1 and r['targets'][0][0]=='edge','通孔未保留真实孔径')
        g=r['targets'][0][1]
        matching=[e for e in (h['entry'],h['other']) if e.get('mode')=='open' and e['plane']==item['plane']]
        require(len(matching)==1 and g[0]=='circle' and abs(g[4]-tau)<1.e-5
                and abs(dot(g[2],matching[0]['normal']))>.999999 and dist(g[1],matching[0]['center'])<.0015
                and abs(g[3]*2-matching[0]['diameter'])<.001 and
                abs(r['dimension']['value']*1000-matching[0]['diameter'])<.001,
                '通径尺寸换面、换轴或实测值变化')
