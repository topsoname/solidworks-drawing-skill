"""从本件三维实际入口编制本轮写入计划，覆盖项仅在实际创建并读回后入账。"""
from collections import defaultdict
from math import atan2,degrees,dist,tan,radians
import re
from time import perf_counter
from turret_scene import raw
from turret_physical_bores import build_holes
from turret_coverage import analyze
from turret_hole_intent import families, profile, entrance, hole_text, ring_intent, uniform_on_ring, verify_inventory
from turret_drill_text import Z,D,number,pipe
from turret_sections import section
from turret_reproject import Projection,dot
from turret_engine import circle_place,CANVAS
from association_guard import require,AssociationError

def feature_work(scan):
    """孔向导种子及复制件与成品曲面分别清点。结构缺失时拒绝把部分集合当作全部。"""
    src=raw(scan)
    ph=build_holes(src);ledger=analyze(src)
    faces={f['j']:f for f in src['faces']}
    for h in ph['holes']:
        # 原生简单孔没有向导变量。仅对实体两端均已验证的完整直通孔改用智能直径。
        sources=[src['wizards'][i] for i in h.get('wizard_indices',())]
        if (h['kind']=='plain' and h['bore_through'] is True and h.get('exit_face') is not None
                and h.get('entry_face') is not None and not h.get('chamfers') and not h.get('recess')
                and not h.get('entry_cone') and h.get('wall') and not h.get('issues')
                and sources and all(w.get('type')=='SketchHole' for w in sources)):
            h['simple_native']=True
        if h['kind']=='pipe':_recess(h,src['wizards'],faces)
    a=ph['coverage']
    stages=ledger['summary']
    issues=[]
    issues.extend(('螺纹制式',[h['face']],h['thread_problem']) for h in ph['holes'] if h.get('thread_problem'))
    if stages['stations']!=len(ph['holes']):
        issues.append(('孔口数量与同轴分层统计不一致',stages['stations'],len(ph['holes'])))
    for name in ('wizard_cylinders_unassigned',):
        if a[name]:issues.append(('向导圆柱未归属',a[name]))
    for x in ledger['unresolved']:issues.append(('无法判定保留状态',x))
    # 分层识别器与孔向导独立展开的轴线必须能逐一归属。
    known={i for h in ph['holes'] for i in h['physical_faces']+[h['face']]}
    for row in ledger['holes']:
        if not known.intersection(row['codes']):issues.append(('三维向导入口无实体归属',row['id']))
    return ph,ledger,issues

def _countersink(h):
    """倒角两端分别从实体圆锥求角度和沉头直径，防止把口径当作通径。"""
    cs=h.get('chamfers',())
    if not cs:return None
    if h['kind'] not in ('plain','clearance'):return None
    require(len(cs)==2 and h['bore_through'] is True and h.get('wall')
            and {s['plane']for s in cs}=={h['entry_face'],h['exit_face']},
            '埋头端面不对称，需分别量取')
    require(abs(dist(cs[0]['position'],cs[1]['position'])-h['wall'])<.003,
            '倒角间距与实际壁厚不符')
    for s in cs:
        require(0.<s['angle']<90. and s['axial']>0,'锥面角度或深度无效')
        d=h['diameter']+2*s['axial']*tan(radians(s['angle']))
        require(abs(d-h['mouth_diameter'])<.003 and abs(s['angle']-cs[0]['angle'])<.002,
                '两端埋头不一致')
    return '两端<HOLE-SINK>'+D+number(h['mouth_diameter'])+'×'+number(2*cs[0]['angle'])+'<MOD-DEG>'

def _intersection(h):
    """环槽切去圆口时，只接受原始钻孔起点和终点均能由模型独立复核的相交油孔。"""
    if h['kind']!='plain' or h['mouth_form']!='intersection' or h.get('bore_end')!=0:return False
    n=h.get('nominal_bore_depth')
    ends=h.get('intersections',())
    if not n or len(ends)!=1 or ends[0]['evidence']!='nominal_endpoint_inside':return False
    end=[a+b*n for a,b in zip(h['origin'],h['axis'])]
    return (dist(ends[0]['endpoint'],end)<.002 and h['exit_face'] is None and
            0<=h['origin_offset']<n and ends[0]['diameter']>=h['diameter'])

def _curved_edge(q,h,faces):
    # 真实交线不一定是圆弧。可见边与两侧面的身份均在 A 中，不能只查圆线投影 G。
    choices=[]
    base=faces[h['entry_face']]
    if base['code'][0]!=4005:return None
    for i,adj in q.adj.items():
        if h['face'] not in adj:continue
        for f in adj:
            if f<0 or f==h['face']:continue
            other=faces[f]
            if other['code'][0]!=4005:continue
            a,b=base['props'],other['props']
            if abs(dot(b[3:6],h['axis']))<999.99:continue
            u=[x-y for x,y in zip(a[:3],b[:3])]
            if dist(u,[v*dot(u,h['axis'])for v in h['axis']])>.003:continue
            if abs(dot(u,h['axis']))>a[7]+b[7] or abs(a[6]-b[6])>h['diameter']/2+b[7]:continue
            choices.append((b[6],i))
    return min(choices)[1] if choices else None

def _throat(q,h):
    cs=[t for t in h['chamfers'] if t['plane']==h['entry_face']]
    if len(cs)!=1:return None
    p=[a+b*cs[0]['axial']for a,b in zip(h['entry'],h['axis'])]
    cand=[i for i in q.ids([h['face']]) if cs[0]['face'] in q.adj[i]
          and q.edges[i][1]=='c' and abs(q.edges[i][4]-h['diameter'])<.002
          and dist(q.edges[i][9],p)<.003]
    return cand[0] if len(cand)==1 else None

def _locations(qs,h,back=False,faces=None):
    found=[]
    for k,q in qs.items():
        if q.meta.get('type') in (2,3) or (-1 if back else 1)*dot(q.a[2:9:3],h['normal'])<.99999:continue
        if not back and _intersection(h) and faces is not None:
            ix=_curved_edge(q,h,faces)
        elif not back and h.get('chamfers') and (h['kind'] in ('plain','clearance') or h.get('entry_cone') is not None):
            ix=_throat(q,h)
        else:
            ix=entrance(q,h,back=back)
            if ix is None:continue
            if back and (h['bore_through'] is not True or h.get('exit_face') not in q.adj[ix]):continue
            if not back and h.get('entry_face') is not None and h['entry_face'] not in q.adj[ix]:continue
        if ix is not None:found.append((k,ix))
    return found

def _recess(h,wizards,faces):
    """非整圆沉台无法从包围盒量深，必须由相同端面的向导记录提供深度。"""
    z=h.get('recess')
    if not z or z.get('depth') is not None:return
    candidates=[]
    for index in h['wizard_indices']:
        w=wizards[index]
        if z['face'] not in w['codes'] or h['entry_face'] not in w['codes']:continue
        if (w.get('CounterBoreDiameter')or 0)>0:
            if abs(w['CounterBoreDiameter']-z['diameter'])>.002:continue
            deep=w.get('CounterBoreDepth') or 0.
            if deep>0:candidates.append(deep)
        elif w.get('Type')==10 and w.get('HoleDepth') and h.get('bore_depth'):
            # 较早版本的特征快照不含沉孔字段。只允许轴点、向导总深和真实孔底三者同时闭合。
            f=faces[z['face']]
            if f['code'][0]!=4002 or f['ft']!=w['feature']:continue
            p=f['props']
            delta=[a-b for a,b in zip(p,h['entry'])]
            axial=dot(delta,h['normal'])
            deep=round(w['HoleDepth']-h['bore_depth'],4)
            if (deep>0 and abs(axial-deep)<.002 and abs(2*p[6]-z['diameter'])<.002 and
                dot(p[3:6],h['normal'])>999.99 and dist(delta,[x*deep for x in h['normal']])<.002):
                candidates.append(deep)
    if len(candidates)!=1:return
    stage=next(s for s in h['stages']if s['kind']=='recess')
    z['depth']=candidates[0]
    stage.update(depth=candidates[0],source='wizard_recess')
    h['issues']=[e for e in h['issues']if not e.startswith('沉台外口非整周')]

def _projected_circle(r,locations,qs,limits):
    planes=[{k:i for k,i in locations[f]} for f in r['members']]
    common=set.intersection(*(set(p)for p in planes))
    if not common:raise ValueError('没有能同时看清全部分布孔口的正投影')
    anchors={}
    if len(planes)==2:
        # Only edges incident to the bore proved in 3D may locate the sketch.
        for view in common:
            g=qs[view]
            xy=g.paper(g.project(r['center'])[:2])
            found=[i for i in g.ids(r.get('support',())) if g.edges[i][1]=='c' and
                   g.edges[i][5]>=359.98 and dist(g.edges[i][2:4],xy)<.002]
            if found:anchors[view]=found
        common.intersection_update(anchors)
        require(common,'两孔分布圆缺少可见的同轴内孔边')
    k=max(sorted(common),key=lambda k:qs[k].scale);q=qs[k]
    center=q.project(r['center'])[:2];radius=r['diameter']/2
    members=[p[k] for p in planes]
    require(len(members)==len(set(members)),'分布圆上有重复投影')
    angles=[]
    for i in members:
        c=q.elements[i][0]
        require(abs(dist(center,c)-radius)<.002,'分布圆与真实孔心不符')
        angles.append(degrees(atan2(c[1]-center[1],c[0]-center[0]))%360)
    row=dict(view=k,center=q.paper(center),diameter=r['diameter'],angles=angles,
             members=members,even=r['even'],ring=r)
    if anchors:row['bore_edges']=anchors[k]
    if len(members)==2:row['xy']=circle_place(row,q.scale,limits)
    return row

def _stages(h):
    return {s['kind']:s for s in h['stages']}

def _lead_in(h):
    a=h['chamfers'][0]
    return '<HOLE-SINK>'+D+number(h['mouth_diameter'])+'×'+number(round(2*a['angle'],3))+'<MOD-DEG>'

def _fields(rows,even,reverse):
    h=rows[0]
    if all(r.get('opposing_bore') is not None for r in rows):
        return '',(str(len(rows))+'-' if len(rows)>1 else '')+h['spec']
    if all(r.get('entry_cone') is not None for r in rows):
        head,base=hole_text(rows,uniform=even)
        return head,base+'\r\n'+_lead_in(h)
    if h['kind']=='stepped':raise ValueError('同轴阶梯结构需按剖面独立量取')
    if h.get('chamfers'):
        sinks={_countersink(r) for r in rows}
        if len(sinks)==1 and None not in sinks:return hole_text(rows,special=sinks.pop())
    if all(_intersection(r)for r in rows):return hole_text(rows)
    if h['kind']!='pipe' and h['mouth_diameter'] and h['mouth_diameter']>h['diameter']+.003 and h['kind']!='counterbore':
        raise ValueError('孔口带实际锥口或台阶，必须单独量取')
    if h['kind']=='pipe' and 'recess'in _stages(h) and _stages(h)['recess']['depth'] is None:
        raise ValueError('不完整沉台需按剖切轮廓确定')
    if h.get('bore_through') is None and h.get('bore_depth') is None:
        raise ValueError('无整周孔口，需由真实相交边选择入口')
    if h['kind']=='pipe':
        exact=h['bore_depth']
        require(exact and not h['bore_through'],'缺少管螺纹独立攻底参数')
        updated=exact!=h['nominal_bore_depth']
        live=_stages(h).get('recess',{}).get('source')=='wizard_recess'
        return hole_text(rows,recess='dynamic' if live else 'include',
                         special=(h['diameter'],exact) if updated or live else None)
    return hole_text(rows,uniform=even,detail='reverse' if reverse else None)

def _rows(schema,h):
    cb=h.get('counterbore') or h.get('recess') or {}
    fields={'threaddesc':h['spec'],'fstsze':h.get('wizard_size'),'tapdrldia':h['diameter'],'diam':h['diameter'],
            'tapdrldepth':h.get('bore_depth'),'depth':h.get('bore_depth')or h.get('nominal_bore_depth'),'threaddepth':h.get('nominal_thread_depth'),
            'cbdia':cb.get('diameter'),'cbdepth':cb.get('depth')}
    def field(match):
        value=fields.get(match[1])
        return value if isinstance(value,str) else number(value)
    return [re.sub(r'<hw-([a-z]+)>',field,z)
            for s in schema for z in s.splitlines() if z]

def _normalize_clusters(ph,hs,groups,extra_rings=()):
    """仅在同向、同起算高度、同规格、相同切削层且落在同一工作面时跨特征合并。"""
    # 实体分布圆有时由多个独立的普通钻孔组成。仅在唯一、完整、同工序时合并。
    extra_rings=list(extra_rings)
    rings={f for r in list(ph['patterns'])+extra_rings for f in r['members']}
    verified={}
    for i,r in enumerate(extra_rings):
        ids=r['members']
        if (not set(ids)<=set(hs) or not all(hs[j].get('simple_native') for j in ids)
            or ('vacant_angle' not in r and not uniform_on_ring(ids,hs,extra_rings))):continue
        if len({profile(hs[j]) for j in ids})!=1:continue
        if len({hs[j]['entry_face'] for j in ids})!=1 or hs[ids[0]]['entry_face'] is None:continue
        if any(dot(hs[j]['normal'],hs[ids[0]]['normal'])<.99999 for j in ids):continue
        if any(set(g).intersection(ids) and not set(g)<=set(ids) for g in groups):continue
        for j in ids:verified[j]=i
    clusters=defaultdict(list)
    for ix,g in enumerate(groups):
        h=hs[g[0]]
        faces=frozenset(hs[f]['entry_face'] for f in g)
        if all(j in verified for j in g) and len({verified[j] for j in g})==1:
            key=('ring',verified[g[0]])
        elif (any(f in rings for f in g) or h['kind'] not in ('thread','clearance','plain')
            or None in faces or profile(h)[5] is None):
            key=('keep',ix)
        else:
            key=(profile(h),faces,tuple(h['normal']),round(dot(h['entry'],h['normal']),3))
        clusters[key].extend(g)
    # 不同台面的孤立孔只有在同一正视图、同排或同列且互为唯一同规格候选时才共用引线。
    valid=[g[0] for key,g in clusters.items() if key[0]!='keep' and len(g)==1]
    related=defaultdict(list)
    for i in valid:
        a=hs[i]
        for j in valid:
            if i==j:continue
            b=hs[j]
            if profile(a)!=profile(b) or dot(a['normal'],b['normal'])<.99999:continue
            indices=[k for k in range(3)if abs(a['normal'][k])<1.e-6]
            if len(indices)!=2:continue
            distances=[abs(a['entry'][k]-b['entry'][k])for k in indices]
            if min(distances)<.003 and max(distances)>a['mouth_diameter']:related[i].append(j)
    pairs={i:r[0]for i,r in related.items()if len(r)==1 and related.get(r[0])==[i]}
    return [g+[pairs[g[0]]] if len(g)==1 and g[0]in pairs else g for g in clusters.values()
            if len(g)!=1 or g[0]not in pairs or g[0]<pairs[g[0]]]

def generate(scan,data,work,*,inventory=None,limits=CANVAS,blocked=()):
    t=perf_counter()
    ph,ledger,issues=inventory or feature_work(scan)
    issues=list(issues)
    # Retain location failures from the geometry pass when rebuilding the physical inventory.
    for issue in work.get('review',()):
        if issue not in issues:issues.append(issue)
    hs={h['face']:h for h in ph['holes']}
    qs={k:Projection(v,data.G[k],data.A[k])for k,v in data.views.items()}
    faces={f['j']:f for f in raw(scan)['faces']}
    from turret_inlets import recover_entrances
    recover_entrances(ph['holes'],qs,faces)
    locations={i:_locations(qs,h,faces=faces) for i,h in hs.items()}
    patterns=[];groups=[];projected=[]
    for r in ring_intent(ledger):
        try:
            patterns.append(_projected_circle(r,locations,qs,limits))
            projected.append(r)
        except Exception as e:issues.append(('分布圆',r['members'],str(e)))
    def row(members,locations,schema,role):
        from thread_specs import field_schema
        schema=field_schema(schema,hs[members[0]])
        # 先挑正视、整周且有外部留白的代表孔，选择时保留三维面身份。
        opts=[]
        for f in members:
            for k,i in locations[f]:
                q=qs[k];h=hs[f];l,b,r,u=q.meta['outline']
                if _intersection(h):
                    x,y=q.paper(q.project(h['entry'])[:2])
                    value=h['diameter']/2
                    partial=True
                else:
                    edge=q.edges[i]
                    x,y=edge[2:4];value=edge[4]
                    partial=edge[5]<359.99
                opts.append((partial,-q.scale,min(x-l,r-x,y-b,u-y),k,i,f,x,y,value))
        if not opts:raise ValueError('缺少可核实的实际入口')
        opts.sort()
        def candidate(z):
            _,_,_,k,i,f,x,y,value=z
            q=qs[k];h=hs[f]
            label=q.signature(i) if i in q.elements else dict(t='intersection',faces=q.adj[i])
            return dict(view=k,edge=i,source=f,center=[x,y],value=value,feature=h['feature'],
                        signature=label,expected=h)
        rep=candidate(opts[0])
        # 只允许同一组、同一视图且三维已识别的另一个孔作为替代附着。
        usable=[]
        taken={rep['source']}
        for z in opts[1:]:
            if z[3]!=rep['view'] or z[5] in taken or z[0] or abs(z[8]-rep['value'])>.0001:
                continue
            other=candidate(z)
            if _rows(schema,other['expected'])!=_rows(schema,rep['expected']):continue
            usable.append(other)
            taken.add(z[5])
        return dict(rep,members=members,schema=schema,rows=_rows(schema,rep['expected']),
                    role=role,alternate=usable[0] if usable else None,_origins=usable[1:])
    sections=[]
    ports=defaultdict(list)
    for members in _normalize_clusters(ph,hs,families(ph),ring_intent(ledger)):
        rows=[hs[i] for i in members];h=rows[0]
        if any(r.get('thread_problem') for r in rows):continue
        try:
            if h['kind']=='stepped':
                sections.extend(section(qs,r,limits) for r in rows)
                continue
            if h['kind']=='pipe' and h.get('recess') and h['recess']['depth'] is None:
                for r in rows:
                    try:
                        sec=section(qs,r,limits)
                    except (ValueError,AssociationError):
                        # 半圆沉台在垂直视图有明确台底时，可单独定出台底坐标。
                        hits=[(k,i)for k,q in qs.items() if q.meta.get('type') not in (2,3)
                              and abs(dot(q.a[2:9:3],r['normal']))<.00001
                              for i in q.ids([r['entry_face']])if q.edges[i][1]=='l'
                              and all(abs(dot(p,r['normal'])-dot(r['entry'],r['normal']))<.002 for p in q.edges[i][8:10])]
                        if not (hits and locations[r['face']] and r.get('bore_depth')):raise
                        job=row([r['face']],locations,hole_text([r]),'hole')
                        job['seat_edges']=hits
                        groups.append(job)
                        issues.append(('沉台定位',r['face'],hits))
                        continue
                    # 同一螺纹可以共标。不同轴向深钻在各自真实断面上分别控制。
                    key=(r['feature'],r['spec'],r['diameter'],r['bore_depth'],r['recess']['diameter'],
                         tuple(r['normal']),round(dot(r['entry'],r['normal']),3),sec['view'])
                    ports[key].append((r,sec))
                continue
            rev=all(r['bore_through'] is True and r['kind']=='counterbore' for r in rows)
            back={i:_locations(qs,hs[i],True)for i in members} if rev else {}
            rev=rev and all(back.values()) and any(locations[i]for i in members)
            absent=[i for i in members if not locations[i] and not (rev and back[i])]
            if absent:raise ValueError('需补充投影或按截面定位 '+str(absent))
            if any(t.get('simple_native') for t in rows):
                require(all(t.get('simple_native') for t in rows) and not rev,'简单孔与复合工序须分开')
                suffix=' 均布' if uniform_on_ring(members,hs,projected) else ''
                schema=('',(str(len(rows))+'-' if len(rows)>1 else '')+D+'<hw-diam>'+suffix)
            else:
                schema=_fields(rows,uniform_on_ring(members,hs,projected),rev)
            planned=[row(members,locations,schema,'spot' if rev else 'hole')]
            if rev:
                prefix=(str(len(rows))+'-'if len(rows)>1 else '')+D
                planned.append(row(members,back,('',prefix+number(h['diameter'])),'reverse'))
            groups.extend(planned)
        except Exception as e:
            issues.append(('入口',members,str(e)))
    for items in ports.values():
        members=[h['face']for h,s in items]
        h,sec=items[0]
        try:
            common=all(len(z['tasks'])==3 for _,z in items)
            spot=None if common else (h['recess']['diameter'],None)
            changed=(h['diameter'],h['bore_depth'])if h['bore_depth']!=h['nominal_bore_depth'] else None
            schema=pipe(h['spec'],len(items),each_group=True,recess=spot,changed_pilot=changed)
            options={r['face']:locations[r['face']] or [(z['view'],z['mouth'])]for r,z in items}
            label=row(members,options,schema,'hole')
            if qs[label['view']].meta['type']==2:
                # 剖后的孔口为半圆。原生管螺纹标注的实测参数为底孔直径。
                label.update(value=h['diameter'],alternate=None)
            seen=set()
            for r,z in items:
                signature=tuple((s['kind'],s['diameter'],s['depth'])for s in r['stages']if s['kind']=='deep_drill')
                if signature in seen:continue
                if seen or not common:z['tasks']=z['tasks'][:2]
                elif len(items)>1:z['tasks'][-1]['prefix']=str(len(items))+'-'+D
                z['members']=[a['face']for a,_ in items if
                    tuple((s['kind'],s['diameter'],s['depth'])for s in a['stages']if s['kind']=='deep_drill')==signature]
                if len(z['members'])>1:z['tasks'][0]['prefix']=str(len(z['members']))+'-'+D
                seen.add(signature)
                sections.append(z)
            groups.append(label)
        except Exception as e:issues.append(('管螺纹断面',members,str(e)))
    from turret_sections import space_sections
    space_sections(sections,data,limits)
    from turret_compact import projected_members, process_links
    from pitch_space import arrange_wizard
    constraints=work['chains']+[t for s in sections for t in s['tasks']]
    openings=projected_members(ph,groups,qs) if patterns else {}
    arrange_wizard(patterns,groups,data,openings,constraints,limits,issues,blocked)
    for m in groups:
        if not m['xy']:issues.append(('缺少空白',m['members'],m['layout_review']))
    work.update(holes=[m for m in groups if m['xy']],circles=patterns,sections=sections,review=issues)
    # 入口面和工序都来自本次三维识别结果。不同深度的投影重合孔不能视为同一排。
    work['openings']=(openings if patterns and len(work['holes'])==len(groups)
                      else projected_members(ph, work['holes'], qs))
    centers=work.setdefault('centers',[])
    count=0
    for k,members in work['openings'].items():
        known=[p['line'] for p in centers if p['view']==k]
        extra=process_links(members,known)
        centers.extend(dict(t,view=k) for t in extra)
        count+=len(extra)
    work['statistics']['process_centers']=count
    work['statistics'].update(physical_openings=len(hs),wizard_stages=ledger['summary']['holes'],
       pattern_copies=ledger['summary']['copies'],patterns=len(patterns),groups=len(groups),
       coverage_seconds=round(perf_counter()-t,3))
    return ph,ledger

def verify_text(t,h,count,role='hole'):
    """确认真实显示的规格、孔数、孔深符号与成品工序一致，错误时禁止记作覆盖。"""
    s=re.sub(r'\s+','',t).replace('Φ',D).replace('⌀',D)
    s=re.sub(r'\d+\.\d+',lambda x:x[0].rstrip('0').rstrip('.'),s)
    prefix=str(count)+'-'if count>1 else ''
    require(s.startswith(prefix)and (count>1 or not re.match(r'\d+-',s)),'孔数与对应孔口不符')
    s=s[len(prefix):].replace('均布','')
    def equals(pattern):require(s==pattern,'孔工序应为 '+pattern+'，实际为 '+s)
    if role=='reverse':
        equals(D+number(h['diameter']));return
    if h['kind']=='thread':
        from thread_specs import normalized,readback
        s=readback(s)
        spec=normalized(h['spec'])
        if h['tap_through']is not True:spec+=Z+number(h['nominal_thread_depth'])
        if h['bore_through']is not True:
            spec+=D+number(h['diameter'])+Z+number(h.get('bore_depth') or h['nominal_bore_depth'])
        if h.get('entry_cone') is not None:spec+=_lead_in(h)
        equals(spec)
    elif h['kind']=='counterbore':
        c=h['counterbore']
        spot='<HOLE-SPOT>'+D+number(c['diameter'])+Z+number(c['depth'])
        head=D+number(h['diameter'])
        if h['bore_through']is not True:head+=Z+number(h['bore_depth'])
        equals(('' if role=='spot' else head)+spot)
    elif h['kind']in ('plain','clearance'):
        head=D+number(h['diameter'])
        if h['bore_through'] is True:equals(head+(_countersink(h) or ''))
        else:equals(head+Z+number(h.get('bore_depth')or h['nominal_bore_depth']))
    elif h['kind']=='pipe':
        # Keep the distinction between e.g. 1 1/4 NPT and 11/4 NPT.
        spec=h['spec']
        if ' ' in spec and '/' in spec:
            from thread_specs import callout
            require(callout(t.strip())[1]==spec,'管螺纹制式或尺寸代号不符')
        spec=spec.replace(' ','')
        if h.get('opposing_bore') is not None:
            equals(spec);return
        head=spec+D+number(h['diameter'])+Z+number(h['bore_depth'])
        if not s.startswith(head):raise ValueError('管螺纹规格、孔径或实际钻深不符')
        stages=_stages(h)
        recess=stages.get('recess')
        if not recess or recess['depth'] is not None:
            if recess:head+='<HOLE-SPOT>'+D+number(recess['diameter'])+Z+number(recess['depth'])
            for stage in h['stages']:
                if stage['kind']=='deep_drill':head+=D+number(stage['diameter'])+Z+number(stage['depth'])
            equals(head)
        else:
            # 非整周沉台由单独的断面尺寸或已核实的沉孔向导控制。禁止把孔深与其他数字连写。
            remain=s[len(head):]
            spot='<HOLE-SPOT>'+D+number(recess['diameter'])
            require(not remain or re.fullmatch(re.escape(spot)+'(?:'+re.escape(Z)+r'[1-9]\d*(?:\.\d+)?)?',remain),
                    '非整周沉台标注与加工面不一致')
    else:raise ValueError('未识别工序')
    require('<hw-' not in s.lower() and '总深' not in s and '#REF!' not in s,'未解析的孔向导字段')

def emit(batch,job):
    """拒绝错绑。在本组有第二个已知可见孔时，撤回错误项后改挂到同组实体。"""
    from turret_writer import dimension
    k=job['view'];role=job['role']
    b=batch.b
    direct=role=='reverse' or job['expected'].get('simple_native',False)
    opt={'schema':job['schema']}if not direct else {'prefix':job['schema'][1].split(D)[0]+D}
    if job['expected'].get('simple_native'):
        from turret_writer import decimals
        opt['precision']=decimals(job['value'])
        if '均布' in job['schema'][1]:opt['suffix']=' 均布'
    for candidate in (job,job.get('alternate')):
        if not candidate:break
        edge=candidate['edge']
        ann=None
        try:
            batch.verify_edge(k,edge)
            ann=dimension(batch,k,[edge],job['xy'],'d'if direct else 'hole',
                          candidate['value'],spec=opt)
            verify_emitted(batch,ann,job,candidate)
            require(not ann.GetSpecificAnnotation.GetDimension2(0).Tolerance.Type,
                    '孔向导标注不应附加尺寸公差')
        except (AssociationError,ValueError)as exc:
            if ann is not None:
                name=ann.GetName
                require(batch.api['remove'](b.m,ann),'不能撤销错误挂接')
                batch.ob[k].pop(name,None)
            if candidate is not job or not job.get('alternate') or '未能撤销' in str(exc):raise
            job['rebound_from']=edge
            continue
        if candidate is not job:job.update(candidate)
        job['binding']=[b.V[k].GetName2,ann.GetName]
        b.latest=ann
        b.hist.append((k,[edge],ann.GetName,'d' if direct else 'hole',job['value']))
        return ann
    raise ValueError('没有同组可挂接孔口')

def _precise_variables(ann,schema,h):
    """Allow an inch-derived metric pilot to show the verified fourth decimal.
    Only increase the precision of the driving variable, never its value.
    """
    fields=''.join(schema)
    precision={}
    for name,key in [('hw-tapdrldia','diameter'),('hw-tapdrldepth','bore_depth'),
                     ('hw-threaddepth','nominal_thread_depth')]:
        if '<'+name+'>' not in fields or not h.get(key):continue
        digits=len(number(h[key]).partition('.')[2])
        if digits>3:precision[name]=(digits,h[key])
    if precision:
        for v in ann.GetSpecificAnnotation.GetHoleCalloutVariables or ():
            name=v.VariableName.lower()
            if name not in precision:continue
            digits,target=precision[name]
            require(abs(v.Length*1000-target)<.00005,'向导变量与实际尺寸不符')
            if v.Precision<digits:v.Precision=digits

def verify_emitted(batch,ann,job,candidate):
    """SW 2021 may resolve the standard thread length instead of a custom wizard length.
    Accept a fallback only when the wizard and the driving cosmetic depth agree.
    Keep the parent callout, model reference and all unaffected live fields.
    """
    h=candidate['expected'];n=len(job['members']);role=job['role']
    _precise_variables(ann,job['schema'],h)
    read=lambda:''.join(batch.api['ddtext'](ann))
    try:
        text=read()
        verify_text(text,h,n,role)
        return
    except (ValueError,AssociationError):
        if (role!='hole' or h.get('kind')!='thread' or h.get('thread_end')!=0
            or h.get('tap_through') or '<hw-threaddepth>' not in job['schema'][0]):raise
        from thread_specs import depth_only
        revised=depth_only(''.join(text.split()),n,number(h['nominal_thread_depth']))
        verify_text(revised,h,n,role)
        model=batch.b.V[candidate['view']].ReferencedDocument
        feat=model.FeatureByName(h['feature'])
        require(feat and feat.GetTypeName2=='HoleWzd','非直接孔向导特征')
        length=h['nominal_thread_depth']
        require(abs(feat.GetDefinition.ThreadDepth*1000-length)<.001,'向导牙深不一致')
        drv=feat.GetFirstDisplayDimension
        refs=[]
        while drv:
            d=drv.GetDimension2(0)
            if abs(d.SystemValue*1000-length)<.001:
                owner=model.FeatureByName(d.FullName.split('@')[1])
                if owner and owner.GetTypeName2=='CosmeticThread':refs.append(d.FullName)
            drv=feat.GetNextDisplayDimension(drv)
        require(len(refs)==1,'没有唯一的螺纹线驱动深度')
        top=job['schema'][0].replace('<hw-threaddepth>',number(length))
        di=ann.GetSpecificAnnotation
        di.SetText(3,top)
        verify_text(read(),h,n,role)
        require(di.IsHoleCallout and not di.GetOverride and not ann.IsDangling,'孔标注失去关联')
        job['driving_thread_depth']=(refs[0],length)

def results(inventory,completed,circles,stepped=()):
    """沉孔从两侧表达时，通径和沉台都成功才计为覆盖。"""
    ph,ledger=inventory[:2]
    rev={tuple(j['members']) for j in completed if j['role']=='reverse'}
    done=[j['members']for j in completed if j['role']=='hole' or
          (j['role']=='spot' and tuple(j['members'])in rev)]
    done.extend([fid] for fid,names in stepped if names)
    return verify_inventory(ph,ledger,done,circles)
