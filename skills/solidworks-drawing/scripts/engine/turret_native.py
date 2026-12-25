"""新零件的原生工程图写入器。宿主提供本轮独立桌面和工作副本，绝不自行启动应用。"""
import math
import re
from collections import defaultdict,Counter
from types import SimpleNamespace
from pathlib import Path
from contextlib import contextmanager
from math import dist
from association_guard import select,confirm,require,center_endpoints,same_entities
from turret_scan import scan_model,scan_views
from turret_engine import view_plan,plan,num,CANVAS
import turret_projection as projection
from turret_alignment import redundant_angles
from turret_finish_layout import fit_symbols
from smart_dimensions import displayed,tolerance_default,tolerance_fonts
import turret_production as production
import turret_cosmetics as cosmetics
import turret_sw_centers as native_centers
from drawing_batch import DrawingBatch
from drawing_copies import digest


@contextmanager
def fast_mode(sw,hide=True):
    previous={t:sw.GetDocumentVisible(t)for t in (1,3)}
    frame=sw.FrameState
    before=sw.CommandInProgress
    sw.CommandInProgress=True
    was=sw.GetUserPreferenceToggle(10)
    try:
        if was:sw.SetUserPreferenceToggle(10,False)
        if hide and frame!=2:sw.FrameState=2
        if not previous[3]:sw.DocumentVisible(True,3)
        if hide and previous[1]:sw.DocumentVisible(False,1)
        yield
    finally:
        for t in previous:sw.DocumentVisible(previous[t],t)
        if sw.FrameState!=frame and not sw.GetDocumentCount:sw.FrameState=frame
        if was:sw.SetUserPreferenceToggle(10,True)
        sw.CommandInProgress=before


def layout(api,part,scan,created,*,drawing_plan=None):
    sw,ts=api['sw'],api['ts']
    base,frame,standard=ts.template,ts.frame,ts.standard
    for path in (base,frame,standard):
        if path is not None:require(path.is_file(),'模板或文档属性缺失 '+str(path))
    m=sw.NewDocument(str(base),11,1.189,.841)
    require(m is not None and not m.GetPathName,'新工程图创建失败')
    created.append(m)
    require(len(m.GetSheetNames)==1 and not api["blank"](m),"请使用只有一张空白图纸的工程图模板")
    if m.ActiveView:m.ActiveView.EnableGraphicsUpdate=False
    layout=drawing_plan if drawing_plan is not None else view_plan(scan.span)
    ratio=layout['denominator']
    from shaft_sheet import ratio as native_ratio
    num,den=native_ratio(ratio)
    sheet=m.GetCurrentSheet
    original=sheet.GetName
    pp=list(sheet.GetProperties2)
    if abs(pp[5]-1.189)+abs(pp[6]-.841)>.0001 or int(pp[4])!=1:
        require(frame is not None,'非 A0 第一角模板请指定 A0 横向图框')
        label='A0' if original.casefold()!='a0' else 'A0-1'
        require(m.NewSheet4(label,11,12,num,den,True,str(frame),1.189,.841,'',.025,.01,.01,.01,16,24),
                'A0 图幅未建立')
        require(m.ActivateSheet(label),'不能切换至新幅面')
        require(m.Extension.SelectByID2(original,'SHEET',0.,0.,0.,False,0,api['nul'],0)and m.Extension.DeleteSelection2(0),
                '模板空白页未移除')
        m.ClearSelection2(True)
        sheet=m.GetCurrentSheet
        # Restore the template's sheet name after replacing its blank sheet.
        sheet.SetName(original)
    if frame is not None:
        sheet.SetTemplateName(str(frame))
        require(sheet.ReloadTemplate(False)==0,'图框加载失败')
    if standard is not None:
        require(m.Extension.LoadDraftingStandard(str(standard)),'文档属性加载失败')
    # 样板可能打开了自动中心符号。仅在本次新文档中关闭，统一由真实孔口生成。
    for preference in (189,190,248,308,309,402):
        if m.Extension.GetUserPreferenceToggle(preference,0):
            m.Extension.SetUserPreferenceToggle(preference,0,False)
            require(not m.Extension.GetUserPreferenceToggle(preference,0),'模板仍启用了自动插入标注')
    sheet.SetScale(num,den,True,True)
    require(len(m.GetSheetNames)==1 and sheet.GetName==original,'不是本件单张图')
    center=[(min(f['code'][2][j]for f in scan.faces)+max(f['code'][2][j+3]for f in scan.faces))/2000.
            for j in range(3)]
    result={}
    for k,(x,y) in layout['centers'].items():
        m.ClearSelection2(True)
        m.ActivateView('')
        title=ts.views[k]
        v=m.CreateDrawViewFromModelView3(part.GetPathName,title,x/1000.,y/1000.,0.)
        require(v and v.ReferencedDocument is not None and Path(v.ReferencedDocument.GetPathName)==Path(part.GetPathName),
                '视图未连接零件 '+title)
        v.SetDisplayTangentEdges2(0)
        v.SetDisplayMode4(False,2,False,False,False)
        v.UseSheetScale=1
        result[k]=v
    sheet.SetScale(num,den,True,True)
    require(abs(sheet.GetProperties2[2]/sheet.GetProperties2[3]-1./ratio)<1.e-6,'图纸比例错误')
    for v in result.values():
        if not v.UseSheetScale:v.UseSheetScale=1
        if abs(v.ScaleDecimal-num/den)>1.e-6:v.ScaleRatio=api['vec']([num,den])
    projection.place(result,layout['centers'],center,sheet.GetProperties2,api['vec'],api['project'])
    return m,result


def _finish_rows(annotations, edges, objects, face_id):
    """Read native symbol attributes and resolve attachment only inside its own view."""
    from turret_scan import _Objects
    enriched={}
    for key,rows in annotations.items():
        marked=[a for a in rows if a['t'] in (2,5,7)]
        if not marked:
            enriched[key]=rows
            continue
        index=_Objects()
        for i,edge in edges[key].items():
            group=index.find(edge)
            if group is None:index.put(edge,[i])
            else:group.append(i)
        enriched[key]=[]
        for row in rows:
            if row['t'] in (2,5):
                ann=objects.get(key,{}).get(row['n'])
                attached=ann.GetAttachedEntities3 if ann is not None and not ann.IsDangling else None
                if attached and len(attached)==1 and attached[0] is not None:
                    hits=index.find(attached[0])
                    if hits is None and hasattr(attached[0],'GetCurveParams3'):
                        hits=[j for j,edge in edges[key].items() if edge==attached[0]]
                    if hits and len(hits)==1:row=dict(row,control_edge=hits[0])
            if row['t']!=7:
                enriched[key].append(row)
                continue
            ann=objects[key][row['n']]
            refs=[]
            for entity in ann.GetAttachedEntities3 or ():
                if entity is None:
                    refs.append(None)
                    continue
                hits=index.find(entity)
                if hits is None:
                    hits=[j for j,edge in edges[key].items() if edge==entity]
                if hits:
                    refs.append(hits[0] if len(hits)==1 else None)
                else:
                    try:
                        j=face_id(entity)
                    except (AttributeError,TypeError,ValueError):
                        j=None
                    refs.append('face'+str(j) if type(j) is int and j>=0 else None)
            from surface_process import capture
            native=ann.GetSpecificAnnotation
            process=capture(native)
            angle=getattr(native,'GetAngle',None)
            current=dict(row,kind=process['symbol'],process=process,
                         targets=refs,ref=bool(ann.IsDangling))
            if angle is not None:current['sf_angle']=float(angle() if callable(angle) else angle)
            enriched[key].append(current)
    return enriched


def finish_pass(data, scan, rows, objects, refs, requested, bounds):
    """Resolve whole series before writing. Read back with the same model and view keys."""
    from turret_surfaces import analyze_surfaces
    annotated=_finish_rows(rows,data.E,objects,scan.matchf)
    def analyze(records):
        return analyze_surfaces(data.G,data.A,scan.faces,data.views,records,refs,
                                requirements=requested,wizards=scan.wizards,**bounds)
    result=analyze(annotated)
    unknown=[(k,a['n']) for k,items in annotated.items() for a in items if a['t']==7
             and (not a['targets'] or None in a['targets'])]
    if unknown:
        # A missing parent cannot safely be treated as an absent symbol.
        result['review'].append(dict(reason='unresolved_finish_attachment',sources=unknown))
        result['additions']=[]
        result['coverage']['planned']=[]
        result['coverage']['unplanned']=result['coverage']['outstanding'][:]
    elif result['review']:
        from finish_branches import propose
        propose(result,annotated,requested,analyze)
    return result


def display(b,k,a,full=True):
    v=b.vector
    t=a.GetType
    row=dict(n=a.GetName,t=t,p=v(a.GetPosition),ref=bool(a.IsDangling))
    if t==4:
        di=a.GetSpecificAnnotation
        dm=di.GetDimension2(0)
        row.update(type=di.Type2,hole=bool(di.IsHoleCallout),value=dm.SystemValue*1000.,
                   over=bool(di.GetOverride),tol=dm.Tolerance.Type,par=bool(di.ShowParenthesis))
    if t in (2,5,6,7):
        row['leader']=[v(a.GetLeaderPointsAtIndex(j))for j in range(a.GetLeaderCount)]
        if t==6:row['s']=a.GetSpecificAnnotation.GetText
    dd=b.call(a.GetDisplayData)
    if dd:
        if t==4 and row['type'] in (2,3,11,12):
            row['side']=di.ArrowSide
        if t==4 and row['type']==3:
            from turret_polar import native_sector
            from angular_text import fixed_text
            row['fixed_angle_text']=fixed_text(di,b.m)
            row['sector']=native_sector(dd,dm.SystemValue,row['p'][:2])
        row['line']=[[p[4],p[5],p[7],p[8]]for p in (v(dd.GetLineAtIndex3(j))for j in range(dd.GetLineCount))]
        row['text']=[[dd.GetTextAtIndex(j),*v(dd.GetTextPositionAtIndex(j),3),dd.GetTextHeightAtIndex(j)*1000,
                      dd.GetTextAngleAtIndex(j)]for j in range(dd.GetTextCount)]
    return row


def dimension(b,k,sources,x,y,kind,nominal=None,prec=None,*,reference=False):
    """从视图中的原始边关联新建尺寸，选取失配时不保留错误项。"""
    m,v=b.m,b.V[k]
    targets=[b.E[k][z]if type(z)==int else z for z in sources]
    m.ClearSelection2(True)
    require(m.ActivateView(v.GetName2),'未能激活目标视图 '+k)
    try:
        for ix,target in enumerate(targets):select(m,v,target,ix>0)
        di=getattr(m,{'d':'AddDiameterDimension2','hole':'AddHoleCallout2',
                    'h':'AddHorizontalDimension2','v':'AddVerticalDimension2'}[kind])(x/1000.,y/1000.,0.)
    finally:m.ClearSelection2(True)
    require(di is not None,'不能在指定实体建立智能尺寸')
    dm=di.GetDimension2(0)
    a=di.GetAnnotation
    b.latest=a
    if di.Type2==5 and kind=='d':di.Diametric=True
    if kind in ('h','v'):
        center_endpoints(a,dm,targets,[type(s)==int and b.G[k][s][1]=='c' for s in sources])
    actual=dm.SystemValue*1000.
    require(not a.IsDangling and not di.GetOverride,'新建尺寸已失去关联')
    if nominal is not None:require(abs(actual-nominal)<.0004,f'测量值 {actual:g} 与方案 {nominal:g} 不符')
    if prec is not None:di.SetPrecision3(prec,-1,2,-1)
    if reference:
        require(not dm.Tolerance.Type,'受控尺寸不得改成参考尺寸')
        di.ShowParenthesis=True
        require(di.ShowParenthesis,'参考尺寸括号未保留')
    di.CenterText=False
    b.move(a,x,y)
    attachments=a.GetAttachedEntities3 or ()
    require(same_entities(targets,attachments),'选中实体与实际附着不对应')
    b.hist.append((k,sources,a.GetName,kind,actual))
    b.ob[k][a.GetName]=a
    return a.GetName


def center_groups(b, work, k):
    """All members come from this part. Never copy view sketch geometry."""
    current=lambda field:[r for r in work[field] if r['view']==k]
    return native_centers.center_plan(k,b.G[k],current('centers'),current('circles'),
                                      work['openings'].get(k,()))


def view_note_boxes(b):
    """Reserve rendered view labels before planning new dimensions.

    Section labels can return an empty INote.GetText or a property token.
    Only the actual displayed runs carry the scale, orientation and ink.
    """
    from sheet_layout import bounds
    out=[]
    for key,items in b.ob.items():
        for a in items.values():
            if a.GetType!=6 or not b.call(a.Visible):continue
            rec=display(b,key,a)
            marks=[box for run in rec.get('text',()) if run[0] and
                   (box:=bounds(run,6,pad=.65))]
            if marks:
                out.extend(marks)
            elif '<VLLABEL>' in (a.GetSpecificAnnotation.PropertyLinkedText or '') and rec.get('p'):
                # A newly inserted label may not have display data yet.
                x,y=rec['p'][:2]
                out.append((x-10.,y-4.5,x+10.,y+4.5))
    return out


def populate(api,m,model,views,scan,register,*,profile=None):
    """一次获取、一次规划、按视图连续写入。只保存实际已通过的原生对象。"""
    if profile is None:profile={}
    inventory=profile.get('inventory') or production.feature_work(scan)
    data=scan_views(views,scan,api['call'],api['vector'])
    repair=None
    if profile.get('source'):
        scan,data,inventory,repair=cosmetics.reconcile(api,m,views,scan,data,inventory,profile['source'],model)
        if repair:register('恢复装饰螺纹',arcs=sum(len(r['series']) for r in repair['repairs']))
    profile['inventory']=inventory
    from thread_endviews import apply as thread_rims
    ends=thread_rims(m,views,scan,data,api) if profile.get('omit_thread_chamfer',True) else []
    if ends:register('外螺纹端视',omitted=len(ends))
    from turret_fixture import from_geometry
    from shop_rules import attach
    attach(profile,scan,profile.get('case'))
    candidate=from_geometry(vars(scan),filename=Path(model).name,
                          mates=profile.get('mates'),components=profile.get('components'),
                          primary_face=profile.get('primary_face'))
    fixture=profile.get('shop_fixture') or candidate
    if profile.get('shop_fixture') and not fixture['complete']:
        fixture['candidate_only']=candidate.get('faces',{})
    profile['fixture']=fixture
    if profile.get('surface_standard'):
        from surface_process import configure_new
        configure_new(m,profile['surface_standard'])
    register('检具定位',faces=fixture['faces'],order=fixture['order'],complete=fixture['complete'])
    b=SimpleNamespace(m=m,V=views,E=data.E,G=data.G,ob={},call=api['call'],move=api['move'],
                      vector=api['vector'],latest=None,hist=[])
    def fresh(doc):
        require(doc==m and not doc.GetPathName and not doc.IsOpenedReadOnly,'仅可写入当前未保存的新建工程图')
    ops=dict(api,require_copy=fresh,ff=scan.faces,adj=scan.adj,matchf=scan.matchf,
             dn=dimension,anno4=display)
    from native_adapters import connect
    batch=connect(DrawingBatch(b,ops,adjacent=data.A,faces=scan.faces),scan)
    tolerance_default(batch)
    from section_symbols import obstacles
    marks=obstacles(views,api['call'])
    symbols=[row['box'] for row in marks]
    reserved=[*profile.get('exclusions',()),*view_note_boxes(b),*symbols]
    work=plan(data.G,data.A,scan.faces,scan.wizards,data.views,bores=scan.bores,
              approved_depths=profile.get('approved_depths'),physical_inventory=True,
              limits=profile.get('limits',CANVAS),blocked=reserved)
    production.generate(scan,data,work,inventory=inventory,limits=profile.get('limits',CANVAS),
                        blocked=reserved)
    completed=[];circles=[];stepped=[];cuts=[];centers=[];angles=[]
    joined={}
    owners={h['face']:h for h in inventory[0]['holes']}
    register('识别',**work['statistics'])
    issues=list(profile.get('view_issues',()))+list(work['review'])
    if not fixture['complete']:issues.append(fixture['reason'])
    issues.extend(['装配',item] for item in profile.get('assembly_review',[]))
    counts=Counter()
    failed_groups={}
    def attempt(k,group,source,action,members=()):
        h=len(b.hist)
        b.latest=None
        try:
            action()
            counts[group]+=1
        except Exception as exc:
            m.ClearSelection2(True)
            if b.latest:
                name=b.latest.GetName
                require(api['remove'](m,b.latest),'不能撤销未通过的标注')
                b.ob[k].pop(name,None)
                del b.hist[h:]
            if group=='hole':
                failed_groups.setdefault(k,{})[str(source)]=list(members)
            issues.append([k,group,source,str(exc)[:150]])
    from shop_actions import prefer_spans
    actions=profile.get('actions',())
    work['chains']=prefer_spans(data,scan,actions,work['chains'])
    from pilot_dimensions import plate_dimensions, reserve_levels
    pilots=list(plate_dimensions(work,data.G,data.A,scan.faces,data.views,inventory[0]['holes']))
    reserve_levels(work['chains'],pilots,profile.get('limits',CANVAS))
    preferred=None
    if any(it['kind']=='slot' for it in actions):
        from slot_sizes import prepare_native as ready_slots
        actions,preferred=ready_slots(data,scan,actions,work,profile.get('limits',CANVAS),
                                      reserved)
    for k,v in views.items():
        current=lambda typ:[t for t in work[typ]if t['view']==k]
        for item in current('holes'):
            def put():
                production.emit(batch,item)
                completed.append(item)
            attempt(k,'hole',item['edge'],put,item['members'])
        for sec in current('sections'):
            # 同一个阶梯孔的各层为一个整体。失败时不作任何完整性登记。
            from turret_writer import dimension as write_dimension
            bindings=[]
            for task in sec['tasks']:
                ids=task['edges']
                for i in ids:batch.verify_edge(k,i)
                spec=dict(prefix=task['prefix'])
                if task['kind']=='depth' and task['axis'] in ('h','v'):
                    index=int(task['axis']=='v')
                    gap=min(abs(task['xy'][index]-data.G[k][e][index+2]) for e in ids)
                    if gap>3.2+1.1*len(f"{task['value']:g}"):spec['arrow']=0
                ann=write_dimension(batch,k,ids,task['xy'],task['axis'],task['value'],spec=spec)
                binding=(v.GetName2,ann.GetName)
                bindings.append(binding)
                b.hist.append((k,ids,ann.GetName,task['axis'],task['value']))
                cuts.append(dict(binding=binding,source=sec['source'],kind=task['kind'],
                                 lo=task['lo'],hi=task['hi'],value=task['value']))
                counts['section']+=1
            if owners[sec['source']]['kind']=='stepped':stepped.append((sec['source'],bindings))
        for task in current('chains'):
            # A pair on an established pitch circle is located by radial
            # angles. X/Y chord projections duplicate the same coordinates
            # and can dangle when the marks rotate to their radial directions.
            if task.get('role')=='pitch' and any(set(task['edges'])<=set(t['members'])
                                                 for t in current('circles')):
                continue
            attempt(k,'chain',task['edges'],lambda:dimension(b,k,task['edges'],*task['xy'],
                    task['axis'],task['value'],task['precision'],reference=task.get('reference',False)))
        register('写入'+k,counts=dict(counts),exceptions=len(issues))
    from turret_writer import decimals,dimension as measured
    for k,index,sizes in pilots:
        for mode,ids,point,length in sizes:
            def put_pilot():
                a=measured(batch,k,ids,point,mode,length,
                           spec={'precision':decimals(round(length,4)), 'middle':mode!='d'})
                b.hist.append((k,ids,a.GetName,mode,length))
            attempt(k,'pilot',index,put_pilot)
    # 通径与沉台分视图时，某一侧挂接失败只撤下这一组，不能把半条标注计入成品。
    partial=defaultdict(list)
    for item in completed:
        if item['role']!='hole':partial[tuple(item['members'])].append(item)
    for members,pair in partial.items():
        if len(pair)==2 and {i['role'] for i in pair}=={'spot','reverse'}:continue
        for item in pair:
            k=item['view'];name=item['binding'][1]
            require(api['remove'](m,b.ob[k][name]),'不能撤销不完整的两侧标注')
            b.ob[k].pop(name)
            b.hist[:]=[c for c in b.hist if (c[0],c[2])!=(k,name)]
            completed.remove(item)
            counts['hole']-=1
    # Existing linear dimensions provide SW's center sketch after insertion.
    # Do not cache pre-insertion proxies. SW may rebind a circle to its mark.
    for k in views:
        plans=center_groups(b,work,k)
        half=profile.get('half_section')
        if half and half['k']==k:
            from half_sections import divider
            guide=divider(m,views[k],data,half,api['call'])
            key=guide['members'][0]['p']
            require(not any(dist(key,row['p'])<.003 for plan in plans for row in plan['members']),
                    '半剖分界圆弧与孔组中心符号位置重合')
            centers.append(guide)
        for plan_row in plans:
            cm=native_centers.create_group(b,k,plan_row)
            if 'pattern' in plan_row:
                row=plan_row['pattern']
                def pitch():
                    decimals=len(num(row['diameter']).partition('.')[2])
                    if plan_row.get('two_point'):
                        curve=native_centers.paired_circle(b,k,plan_row)
                        n=dimension(b,k,[curve],*row['xy'],'d',row['diameter'],decimals)
                        di=b.ob[k][n].GetSpecificAnnotation
                        di.SolidLeader=False
                        di.SetSecondArrow(False,False)
                        plan_row['dimension']=n
                    else:
                        native_centers.insert_pitch(b,k,plan_row,cm,api['nul'],decimals)
                    circles.append(row['ring'])
                attempt(k,'PCD',row['diameter'],pitch)
            centers.append({key:value for key,value in plan_row.items() if key!='pattern'})
        group_rows=[row for row in centers if row['k']==k]
        pairs=native_centers.bridge_plan(group_rows,work['openings'].get(k,()),fixture)
        if pairs:
            try:
                native_centers.bridge_groups(views[k],group_rows,pairs)
                joined[k]=pairs
            except ValueError as exc:
                issues.append(['中心线接续',k,str(exc)])
        for axis in native_centers.section_axes(k,data.G[k],current('sections'),views[k].ScaleDecimal):
            def put_axis():
                native_centers.insert_axis(b,k,axis)
                centers.append(axis)
            attempt(k,'axis',axis['ix'],put_axis)
        from turret_polar import pitch_angles
        segments=None
        for plan_row in plans:
            if 'dimension' not in plan_row:
                continue
            pattern=plan_row['pattern']
            clocking=pattern.get('clocking')
            if clocking is None:
                clocking=pitch_angles(pattern,data.G[k],work['openings'].get(k,()))
            for spec in clocking:
                if segments is None:
                    segments=native_centers.view_segments(views[k])
                def put_angle():
                    radius=spec.get('radius') or max(21.,pattern['diameter']*views[k].ScaleDecimal/2+17.)
                    from angular_text import GB
                    spec['angle_standard']=profile.get('angle_standard',GB)
                    a=native_centers.insert_angle(b,k,segments,spec,radius,api['v'])
                    angles.append(dict(k=k,name=a.GetName,center=spec['c'],start=spec['start'],
                                       span=spec['span'],pitch=plan_row['dimension'],
                                       angle_standard=spec['angle_standard']))
                attempt(k,'angle',spec['edges'],put_angle)
    from slot_features import apply as slot_centers
    slot_centers(batch,data,scan,centers,issues,preferred=preferred)
    solid_sizes=[]
    size_controls=[]
    control_links=[]
    if actions:
        from shop_actions import apply
        blocked=list(reserved)
        for job in [*work['chains'],*completed]:
            if job.get('xy'):
                x,y=job['xy']
                blocked.append((x-8,y-4,x+8,y+4))
        counts.update(apply(batch,data,scan,actions,completed,
                            limits=profile.get('limits',CANVAS),blocked=blocked,
                            profiles=inventory[0]['solid_profiles'],receipts=solid_sizes,center_plans=centers,
                            control_links=control_links,size_controls=size_controls,
                            angle_standard=profile.get('angle_standard'),angle_plans=angles,
                            auto_ra=profile.get('ra') or ()))
    register('原生中心标注',sets=len(centers),pitch=len(circles),angular=len(angles))
    remaining=production.results(inventory,completed,circles,stepped)
    for key in ('absent','duplicates','rings_left','rings_extra'):
        if remaining[key]:issues.append(['实体差集',key,remaining[key]])
    register('孔口对账',**remaining)
    batch.read()
    tolerance_fonts(batch)
    if any(t.get('datum_location') for t in control_links):
        from axis_datum import restore
        reset=restore(m,views,control_links,api['call'])
        if reset:register('排版前复位基准',count=reset)
    ann=batch.data()
    refs={k:{} for k in views}
    for k,sources,n,kind,value in b.hist:
        refs[k][n]=[e if type(e)==int else ['obj',e.GetType]for e in sources]
    bounds=dict(limits=profile.get('limits',CANVAS),exclusions=[*profile.get('exclusions',()),*symbols],
                details=profile.get('details'))
    finish_coverage=None
    sf={}
    if profile.get('ra'):
        req={int(i):str(v)for i,v in profile['ra'].items()}
        from surface_process import document_mode
        sf_bounds=dict(bounds,explicit_ra=document_mode(m.Extension))
        sf=finish_pass(data,scan,ann,batch.ob,refs,req,sf_bounds)
        if sf.get('branch_repair'):
            from finish_branches import replace
            changed=replace(batch,data,scan,refs,req,sf_bounds,sf)
            counts['finish']+=changed-len(sf['branch_repair']['originals'])
            ann=batch.data()
            sf=finish_pass(data,scan,ann,batch.ob,refs,req,sf_bounds)
        for row in sf.get('additions',[]):
            k=row['view']
            edge=batch.verify_edge(k,row['edge'])
            xy=row.get('point',row['xy'])
            a=api['rough'](m,views[k],edge,*row['xy'],row['ra'],xy,2 if 'point'in row else 0,row.get('angle'))
            confirm(views[k],a,[edge],'point'in row)
            counts['finish']+=1
        if sf['additions']:
            batch.read()
            ann=batch.data()
            sf=finish_pass(data,scan,ann,batch.ob,refs,req,sf_bounds)
    elif any(a['t']==7 for rows in ann.values() for a in rows):
        req={}
        sf_bounds=bounds
        sf=finish_pass(data,scan,ann,batch.ob,refs,req,sf_bounds)
    from turret_clearance import bind_half_arcs
    bind_half_arcs(data,refs,api['call'])
    direct=fit_symbols(batch,ann,data.G,data.views,guides=sf.get('finish_directions',()),**bounds)
    if direct:
        sf=finish_pass(data,scan,ann,batch.ob,refs,req,sf_bounds)
    if profile.get('ra'):
        finish_coverage=sf['coverage']
        if finish_coverage['outstanding']:
            issues.append(['粗糙度覆盖',finish_coverage['outstanding'],sf['review']])
        register('加工面与粗糙度',**finish_coverage)
    for warning in sf.get('review',()):
        if warning.get('reason') in ('finish_material_side','finish_lettering','unknown_finish_side'):
            if not finish_coverage or not set(warning['faces']).intersection(finish_coverage['outstanding']):
                issues.append(['复核粗糙度指向与读向',warning])
    from drawing_loop import close_layout
    layout,moved=close_layout(batch,ann,data.G,data.views,refs,openings=work['openings'],
                              completed=completed,strokes=[z['line'] for z in work['centers']],**bounds)
    chain_views={k:views[k].GetName2 for k in {s[0] for s in layout['joints']}}
    from turret_short import apply_dots
    layout['stats']['short_ends']=apply_dots(batch,layout['endpoints'])
    for issue in layout['unresolved']:issues.append(['排版',str(issue)[:100]])
    register('排版',counts=dict(counts),moves=len(moved),direct=direct,
             refinements=layout['stats'],exceptions=len(issues))
    from turret_proximity import geometry_hulls
    from sheet_layout import Layout
    envelopes=geometry_hulls(Layout({},data.G,{k:v['scale'] for k,v in data.views.items()},
                                  details=profile.get('details')))
    m.ClearSelection2(True)
    m.ActivateView('')
    require(counts['chain']+counts['hole']+counts['size']+counts['section']>0,'没有可核对的模型尺寸')
    return dict(total=dict(counts),issues=issues,thread_ends=ends,analysis=work['statistics'],inventory=remaining,fixture=fixture,
                auxiliary_directions=profile.get('auxiliary_directions',{}),
                failed_groups=failed_groups,control_links=control_links,size_controls=size_controls,
                section_marks=marks,half_section=profile.get('half_section'),breakouts=profile.get('breakouts',[]),
                bore_sections=profile.get('bore_sections',[]),
                finish_coverage=finish_coverage,direct_finishes=sf.get('direct_finishes',[]),
                shared_finishes=sf.get('shared_finishes',[]) if finish_coverage is not None else [],
                routing=[(z['binding'],z['view'],z['center']) for z in completed],
                envelopes=envelopes,openings=work['openings'],
                native_centers=centers,native_angles=angles,joined=joined,
                repair=repair,stepped=stepped,cuts=cuts,solid_sizes=solid_sizes,moved=moved,
                dimension_joints=[(chain_views[k],a,b) for k,a,b in layout['joints']],
                location_links=layout['location_links'],endpoints=layout['endpoints'],
                detail_plans=layout['detail_plans'],loop=layout['loop'],decisions=profile.get('answer'),
                groups=[(z['binding'],z['members'],z['role'])for z in completed if z['role']!='reverse'],
                back=[(z['binding'],z['members'])for z in completed if z['role']=='reverse'],
                rebound=[(z['binding'],z['rebound_from'],z['edge'])for z in completed if 'rebound_from'in z],
                dimensions=[(k,n,kind,v)for k,_,n,kind,v in b.hist])

def angle_inputs(views,call):
    """在提交前读取有可能成对的草图角度，不为去重再做一次全图快照。"""
    from turret_proof import _Geometry, _annotation
    rows=[]
    for v in views.values():
        anns=list(v.GetAnnotations or ())
        angles=[a for a in anns if a.GetType==4 and a.GetSpecificAnnotation.Type2==3]
        if len(angles)<2:continue
        name=v.GetName2
        geometry=_Geometry(name,call)
        geometry.owner=v
        pending=[_annotation(a,a.GetName,geometry) for a in angles]
        if not redundant_angles(dict(records=pending)):continue
        # 不能删去被基准、公差或其它注解引用的角度。
        protected=set()
        for ann in anns:
            if ann.GetType not in (2,4,5,6,7):continue
            for obj in ann.GetAttachedEntities3 or ():
                linked=getattr(obj,'GetAnnotation',None)
                if linked is not None and linked.GetType==4:
                    protected.add(linked.GetName)
        rows.extend(row for row in pending if row['name'] not in protected)
    return dict(records=rows)


def compact_angles(api,doc,views,proof,report):
    """只在本轮尚未保存的新图删除严格相同的次要对顶角。不同孔系不按角度值推断。"""
    duplicates=redundant_angles(proof)
    if not duplicates:return 0
    require(not doc.GetPathName and not doc.IsOpenedReadOnly,'只整理本轮新图')
    lookup={v.GetName2:k for k,v in views.items()}
    protected={tuple(z[0]) for z in report['groups']+report['back']}
    protected.update(tuple(z['binding']) for z in report['cuts'])
    for view,keep,drop in duplicates:
        require((view,drop) not in protected,'不能删除工艺标注')
        k=lookup[view]
        byname={a.GetName:a for a in views[k].GetAnnotations or ()}
        require(keep in byname and drop in byname and byname[drop].GetType==4,'对顶角已变化')
        require(api['remove'](doc,byname[drop]),'重复角度未能移除')
        report['dimensions']=[r for r in report['dimensions'] if tuple(r[:2])!=(k,drop)]
        report['moved']=[r for r in report.get('moved',()) if (r['view'],r['name'])!=(view,drop)]
    return len(duplicates)


def readback(api,views,proof,report,inventory):
    """用本轮的原生凭证核实成员、实际引用与工序，不再次打开文件。"""
    from turret_account import verify
    from turret_compact import verify_frames
    from turret_moves import verify_moves
    verify_moves(proof,report.get('moved',()))
    if report.get('section_marks'):
        from section_symbols import verify as verify_symbols
        verify_symbols(views,report,proof,api['call'])
    if report.get('thread_ends'):
        from thread_endviews import verify as verify_thread_ends
        verify_thread_ends(views,report['thread_ends'],api['call'])
    if report.get('direct_finishes'):
        from finish_direction import verify as verify_direction
        verify_direction(proof,report['direct_finishes'])
    if report.get('shared_finishes'):
        from finish_tracks import verify as verify_shared
        verify_shared(proof,report['shared_finishes'])
    if report.get('dimension_joints'):
        from turret_continuous import verify as verify_joints
        verify_joints(proof,report['dimension_joints'])
    verify_frames(proof,sizes=report.get('solid_sizes',()))
    from turret_short import verify_dots
    verify_dots(views,report.get('endpoints',()))
    frame=api['ts'].frame
    if frame is not None:require(Path(proof['sheet']['template'])==frame,'图框与指定模板不符')
    meta={k:dict(n=v.GetName2,loc=api['vector'](v.Position),angle=v.Angle,
                 mat=list(v.ModelToViewTransform.ArrayData)) for k,v in views.items()}
    require({z['n']for z in meta.values()}==set(proof['views']),'新建视图数量或名称发生变化')
    projection.validate({k:z['mat'] for k,z in meta.items()},
                        {k:z['loc'] for k,z in meta.items()},proof['sheet']['properties'])
    if report.get('auxiliary_directions'):
        from turret_auxiliary import verify as verify_auxiliary
        verify_auxiliary(views,report['auxiliary_directions'],api['call'])
    from turret_compact import verify_links
    from turret_proximity import read_layout
    if report.get('breakouts'):
        from shaft_breakout import verify as verify_breakouts
        verify_breakouts(views,report['breakouts'],api['call'])
    for section in report.get('bore_sections',()):
        from bore_reveal import verify as verify_reveal
        require(verify_reveal(views,section,api['call'])==section['hatches'],'全剖重建后剖面线发生变化')
    if report.get('half_section'):
        from half_sections import verify_cut
        verify_cut(views,report['half_section'],api['call'])
    if 'native_centers' in report:
        native_centers.verify_plans(proof,meta,report['native_centers'])
        native_centers.verify_angles(proof,meta,report.get('native_angles',()))
        for k,pairs in report.get('joined',{}).items():
            plans=[z for z in report['native_centers'] if z['k']==k]
            native_centers.bridge_groups(views[k],plans,pairs,repair=False)
    else:
        verify_links(proof,meta,report.get('process_lines',()))
    bindings={tuple(b):dict(members=report['openings'].get(k,()),origin=xy)
              for b,k,xy in report.get('routing',())}
    envelope={meta[k]['n']:q for k,q in report.get('envelopes',{}).items()}
    actual=read_layout(proof,bindings,bindings,envelope)
    report['layout']=actual
    if report.get('location_links'):
        from turret_readability import review_rebuilt
        split=review_rebuilt(proof,meta,report['location_links'])
        report['view_review']=split
        label='孔位难追，连同定位链复核同向投影或另张常规工程图'
        report['issues'][:]=[v for v in report['issues'] if not (isinstance(v,list) and v and v[0]==label)]
        if split:
            report['issues'].append([label,split])
    for label,problems in (('标注压字',actual['contacts']),('引线穿过其他孔口',actual['through'])):
        if problems and [label,problems] not in report['issues']:
            report['issues'].append([label,problems])
    require(sum(1 for r in proof['records'] if r['kind']==4)==len(report['dimensions']),
            '新建尺寸的挂接不完整')
    require(not redundant_angles(proof),'对顶角重复标注')
    ph,ledger=inventory[:2]
    from turret_sections import verify_stage
    hs={h['face']:h for h in ph['holes']}
    by_id={(r['view'],r['name']):r for r in proof['records']}
    if report.get('size_controls'):
        from controlled_sizes import verify as verify_sizes
        verify_sizes(by_id,report['size_controls'])
    if report.get('control_links'):
        from plane_controls import verify as verify_controls
        verify_controls(by_id,report['control_links'])
    if report.get('solid_sizes'):
        from bore_actions import readback as verify_solid, verify_channel_views
        verify_solid(by_id,report['solid_sizes'],ph['solid_profiles'])
        verify_channel_views(views,report['solid_sizes'],ph['solid_profiles'],api['call'],api['vector'])
    for item in report['cuts']:
        verify_stage(by_id[tuple(item['binding'])],hs[item['source']],item['kind'],
                     item['lo'],item['hi'],item['value'])
    return verify(proof,ph,ledger,meta,report['groups'],back=report['back'],
                  stepped=report.get('stepped',()),pending=report['inventory'])
