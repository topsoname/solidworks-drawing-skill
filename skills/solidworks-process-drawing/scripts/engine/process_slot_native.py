"""Native output of a reviewed blanking plan in a managed DrawingBatch only.

The owner supplies the sheet format, the approved process note and the rebuild
and release workflow. A failed write invalidates that scratch copy. Never save
a partial attempt or delete existing dimensions to make a plan fit.
"""
from math import dist, pi, remainder
from pathlib import Path

from process_blank_review import blank_review
from process_chain import require
from process_compare import geometry_signature
from process_rough_radii import fingerprint
from process_slot_plan import prepare
from process_slot_targets import actual_edge


def _scaled(p):
    return [round(x*1000, 6) for x in p]


def _targets(plan):
    for op in plan['dimensions']:
        yield 4,op,op['refs']
    groups = plan['center_groups'] if 'center_groups' in plan else [plan['centers']]
    for centers in groups:
        yield 13,centers,centers['refs']
    for sym in plan['skins']:
        yield 7,sym,[sym['ref']]


def _validate_live(batch, request, report, main, side):
    batch.api['require_copy'](batch.m)
    require(not batch.m.IsOpenedReadOnly, '需在可写工序图工作副本中操作')
    require(geometry_signature(batch.faces)==geometry_signature(request['stock']['faces']),
            '当前工序模型的实体面发生变化')
    active,views,models=[],{},set()
    require(len(batch.b.V)==2, '当前工序工作副本须只有主视和板厚投影')
    for key,vw in batch.b.V.items():
        v=main if vw.GetName2==main['name'] else side
        mat=list(vw.ModelToViewTransform.ArrayData)[:13]
        model=vw.ReferencedDocument
        require(model is not None and vw.GetVisible and vw.GetName2==v['name'] and vw.Type==v['type']
                and vw.GetAlignment==v['alignment'] and vw.GetName2 not in views and
                abs(vw.ScaleDecimal-v['transform'][12])<1.e-8 and
                dist(mat,v['transform'][:13])<2.e-7 and dist(_scaled(vw.Position)[:2],v['position'])<.002,
                '图纸中的位置、对齐、类型或比例已经改变')
        parent=vw.GetBaseView
        require((parent.GetName2 if parent else '')==v['parent'],'投影的实际父视图不符')
        require(vw.ReferencedConfiguration==report['config']==model.ConfigurationManager.ActiveConfiguration.Name
                and fingerprint(model.GetPathName)==report['model_digest'],'模型、配置或版本不符')
        models.add(Path(model.GetPathName))
        views[vw.GetName2]=key
        for a in vw.GetAnnotations or ():
            # Projected views can carry an unused, invisible caption object.
            if a.GetType==6 and a.Visible!=1 and not a.IsDangling and not a.GetAttachedEntityCount3:
                d=batch.api['call'](a.GetDisplayData)
                if not d or not (d.GetTextCount or d.GetLineCount or d.GetArrowHeadCount):
                    continue
            require(a.GetType in (4,7,13) and not a.IsDangling and a.Visible==1,
                    '存在额外、隐藏或悬空的视图标注')
            active.append((key,a))
    require(len(models)==1,'投影视图的模型路径不同')
    return views,models.pop(),active


def _resolve(batch, views, stock, side, plan):
    """Preflight all requested edges against the real trim and its two faces."""
    from turret_proof import _Geometry
    recipe={}
    by_view={}
    for _,op,refs in _targets(plan):
        vk=views[op['view']]
        for ref in refs:
            name=vk,ref['skin'],ref['edge']
            upper=int((ref['skin']=='front')==(stock['normal'][0]=='+'))
            faces=tuple(sorted([stock['walls'][ref['edge']]['j'],stock['caps'][upper]['j']]))
            by_view.setdefault(vk,{}).setdefault(faces,set()).add(name)
            recipe[name]=[]
    for vk,needed in by_view.items():
        view=batch.b.V[vk]
        geo=_Geometry(view.GetName2,batch.api['call'])
        projection=side if view.GetName2==side['name'] else None
        for index,ids in batch.adj[vk].items():
            group=tuple(sorted(ids))
            if group not in needed:
                continue
            edge=batch.verify_edge(vk,index)
            target=geo.target(edge)
            key,upper=actual_edge(stock,target,side=projection)
            skin='front' if bool(upper)==(stock['normal'][0]=='+') else 'back'
            name=vk,skin,key
            require(name in needed[group],'模型相邻面和实际边不一致')
            recipe[name].append(index)
    require(all(len(v)==1 for v in recipe.values()),'计划的实际轮廓边缺失或无法唯一绑定')
    return {key:v[0] for key,v in recipe.items()}


def _write_dimension(batch, vw, edges, op, st, typeface):
    import association_guard as guard
    doc=batch.m
    for i,e in enumerate(edges):
        guard.select(doc,vw,e,bool(i))
    x,y=op['position_mm']
    method={'h':'AddHorizontalDimension2','v':'AddVerticalDimension2','r':'AddRadialDimension2',
            'd':'AddDiameterDimension2'}[op['type']]
    di=getattr(doc,method)(x/1000,y/1000,0.)
    doc.ClearSelection2(True)
    require(di is not None,'无法建立原生尺寸')
    a,dm=di.GetAnnotation,di.GetDimension2(0)
    if op['role'] in ('origin','row','pitch','spacing','locate'):
        flags=[True]*2 if op['role'] in ('pitch','spacing') else [False,True]
        guard.center_endpoints(a,dm,edges,flags)
    base={'r':'R','d':'<MOD-DIAM>'}.get(op['type'],'')
    require(di.GetText(1)==base and not di.GetText(2),'模板尺寸带有额外前后缀')
    if op['prefix']:
        di.SetText(1,op['prefix']+base)
    suffix=op.get('suffix','')
    if suffix:
        require(op['type']=='d' and suffix in ('贯穿','通孔'),'贯穿说明只能用于本序孔口')
        di.SetText(2,suffix)
    fmt=a.GetTextFormat(0)
    if typeface:
        fmt.TypeFaceName=typeface
    fmt.CharHeight=st['height']/1000
    require(a.SetTextFormat(0,False,fmt),'未能按本次实际字高设置尺寸')
    if op['type'] in ('h','v'):
        di.ArrowSide=1 if op['arrow']=='outside' else 0
    if 3 in op.get('heads',()):
        dd=a.GetDisplayData
        require(dd.GetArrowHeadCount==2,'原生共端数不符')
        order=[]
        for i in range(2):
            head=dd.GetArrowHeadAtIndex(i)
            pair=[j for j,p in enumerate(op['tips']) if dist(_scaled(head[:2]),p)<.003]
            require(len(pair)==1 and pair[0] not in order and int(head[8])==1,
                    '不得覆盖预设端点或无法对应到实际交点的箭头')
            order.append(pair[0])
        styles=[op['heads'][j] for j in order]
        require(di.SetArrowHeadStyle2(False,*styles),'原生共端圆点未生效')
    require(not di.GetOverride and not di.IsHoleCallout and
            abs(dm.SystemValue*1000-op['value_mm'])<.0001 and
            di.GetText(1)==op['prefix']+base and di.GetText(2)==suffix,
            '原生量值、数量或前后缀不符')
    guard.confirm(vw,a,edges)
    return a


def _write_surface(batch,vw,edges,op):
    import association_guard as guard
    edge,=edges
    x,y=op['position_mm']
    guard.select(batch.m,vw,edge,False,[x,y])
    symbol=batch.m.Extension.InsertSurfaceFinishSymbol3(2,0,x/1000,y/1000,0.,0,0,*(['']*7))
    batch.m.ClearSelection2(True)
    require(symbol is not None and symbol.GetSymbolType==2 and
            all(not symbol.GetText(i) for i in range(1,11)),'未能建立板面非加工符号')
    a=symbol.GetAnnotation
    if abs(remainder(symbol.GetAngle-op['angle'],2*pi))>1.e-6:
        symbol.SetAngle(op['angle'])
    a.SetPosition2(x/1000,y/1000,0.)
    guard.confirm(vw,a,edges)
    return a

def _appearance(a, view, call):
    dd=call(a.GetDisplayData)
    require(dd is not None,'缺少尺寸或板面符号的实际显示')
    rows=[[dd.GetTextAtIndex(i),dd.GetTextHeightAtIndex(i)*1000,
           _scaled(dd.GetTextPositionAtIndex(i))[:2],dd.GetTextAngleAtIndex(i)]
          for i in range(dd.GetTextCount)]
    data=dict(display=rows,segs=[_scaled(dd.GetLineAtIndex3(i)[4:10]) for i in range(dd.GetLineCount)],
              arrows=[list(dd.GetArrowHeadAtIndex2(i)) for i in range(dd.GetArrowHeadCount)])
    raw=a.GetSpecificAnnotation
    result=dict(t=a.GetType,view=view,name=a.GetName,position=_scaled(a.GetPosition),
                dangling=bool(a.IsDangling),count=a.GetAttachedEntityCount3,dd=data)
    if a.GetType==4:
        f=a.GetTextFormat(0)
        data['font']=[f.TypeFaceName,1000*f.CharHeight]
        result.update(type=raw.Type2,value=raw.GetDimension2(0).SystemValue*1000,
                      prefix=raw.GetText(1),suffix=raw.GetText(2),override=bool(raw.GetOverride),
                      prec=raw.GetPrimaryPrecision2,text=[r[0] for r in rows])
        if result['type']==10:
            from runner import c,v
            leg,angle=v(c.VT_R8,0.),v(c.VT_R8,0.)
            ok=raw.GetDimension2(0).GetSystemChamferValues(leg,angle)
            result['chamfer']=[bool(ok),leg.value,angle.value]
    else:
        result['angle']=raw.GetAngle
    return result


def _existing(batch,job,model,active):
    """A repeat never adds to a populated drawing or edits its dimensions."""
    from turret_proof import take
    get=batch.api['call']
    from process_plate_centers import with_strokes
    proof=with_strokes(take(batch.m,model,get),batch.b.V)
    display={}
    for key,a in active:
        if a.GetType in (4,7):
            display[str(len(display))]=_appearance(a,batch.b.V[key].GetName2,get)
    evidence=dict(job,drawing=dict(stage='plate_blanking',units='mm',proof=proof,display=display))
    read=blank_review(evidence)
    require(read['complete'],'已有图纸未通过实际关联复核 '+str(read['checkpoints'])[:340])
    return read


def apply_slots(batch, job, *, typeface=None):
    """Apply an authorized plan once. Repeating requires a rebuilt native sheet."""
    report,(stock,_,main,side)=prepare(job)
    views,model,active=_validate_live(batch,job,report,main,side)
    plan=report['plan']
    if active:
        read=_existing(batch,job,model,active)
        return dict(report,written=0,bindings=[],readback=read)
    resolved=_resolve(batch,views,stock,side,plan)
    st=job['paper']['style']
    bindings=[]
    try:
        for typ,op,refs in _targets(plan):
            vk=views[op['view']]
            vw=batch.b.V[vk]
            batch.m.ClearSelection2(True)
            require(batch.m.ActivateView(vw.GetName2),'未激活指定视图')
            indices=[resolved[vk,r['skin'],r['edge']] for r in refs]
            edges=[batch.verify_edge(vk,i) for i in indices]
            if typ==4:
                a=_write_dimension(batch,vw,edges,op,st,typeface)
            elif typ==7:
                a=_write_surface(batch,vw,edges,op)
            else:
                import turret_sw_centers as marks
                scale=vw.ScaleDecimal
                length=st['height']/scale
                # On a view-scaled template the next dash starts at twice
                # Size. Start that dash inside the smallest true rim.
                smallest=min(stock['front'][ref['edge']]['diameter']/2 for ref in refs)
                length=min(length,.46*smallest)
                cm=marks.mark_group(batch.m,vw,edges,op['style'],connections=op['connections'],
                                    extensions=True,size=length*.001,
                                    gap=st['height']*.0002/scale)
                a=marks.attached(cm,edges,13)
            require(a.GetType==typ and a.Visible==1 and not a.IsDangling, '原生标注类型或关联异常')
            bindings.append(dict(kind=typ,view=vk,name=a.GetName,indices=indices,operation=op))
    finally:
        batch.m.ClearSelection2(True)
        batch.read()
    return dict(report,written=len(bindings),bindings=bindings)
