"""Native post-layout pictorial on a registered SOLIDWORKS rough drawing only."""
from math import dist
from pathlib import Path

from process_chain import require
from process_rough_isometric import (fit, isometric, project, projected_limits,
                                     verify_space, compare_print)
from process_sheet_space import Paper


def after_layout(request,plan,*,doc=None,api=None):
    """Derive occupied regions from the actual selected rough drawing template and 2-D plan."""
    require(request['stage']=='rough_turning' and request['units']=='mm',
            '需要已排好的粗车图和毫米制图框')
    matches=[f for f in request['templates'] if f['paper']==plan['paper']]
    require(len(matches)==1,'所选工艺图幅没有唯一对应的图框')
    form,=matches
    from process_rough_template import _covers,_touches,current_note,note_space
    frame=list(form['frame'])
    fixed=[list(b) for b in form['fixed']]
    if doc is not None:
        api['require_copy'](doc)
        notes=[n for n in doc.GetFirstView.GetNotes or ()
               if n.GetText.lstrip().startswith('技术要求') and n.GetAnnotation.Visible==1]
        require(len(notes)==1 or not notes and not plan.get('notes'),
                '当前粗加图的技术要求缺失或不唯一')
    for field,title in (('notes','技术要求'),('caption','剖视标题')):
        if field=='notes' and doc is not None and notes:
            # A changed paragraph must reserve the new space, never the old
            # planned rectangle. Use the native note after the final rebuild.
            native=current_note(doc,notes[0],api=api)
            paper=note_space(**native)
            left=native['position'][0]-paper['inset'][0]
            top=native['position'][1]+paper['inset'][1]
            box=[left,top-paper['size'][1],left+paper['size'][0],top]
        elif plan.get(field):
            box=list(plan[field]['box'])
        else:
            continue
        require(_covers(frame,box) and box[0]<box[2] and box[1]<box[3],title+'不在图框有效区内')
        require(not any(_touches(box,other) for other in fixed),title+'侵入图签、表格或其他文字区域')
        fixed.append(box)
    return dict(stage=request['stage'],frame=frame,fixed=fixed)


def _matrix(view):
    return list(view.ModelToViewTransform.ArrayData)[:13]


def _state(doc,model,api):
    require(doc.GetType==3 and doc.GetEditSheet and len(doc.GetSheetNames)==1,
            '需要当前粗加图的单张图纸')
    all_views=list(api['blank'](doc))
    cfg=model.ConfigurationManager.ActiveConfiguration.Name
    path=Path(model.GetPathName)
    ordinary=[]
    pictures=[]
    for v in all_views:
        require(v.GetVisible and v.ReferencedDocument and
                Path(v.ReferencedDocument.GetPathName)==path and
                v.ReferencedConfiguration==cfg,'视图须显示本工序同一模型及配置')
        (pictures if isometric(_matrix(v)) else ordinary).append(v)
    require(ordinary and len(pictures)<=1,'需要已完成的二维视图，轴测小图只留一张')
    primary={v.GetName2:dict(matrix=_matrix(v),alignment=v.GetAlignment,
                          parent=v.GetBaseView.GetName2 if v.GetBaseView else '',
                          kind=v.Type) for v in ordinary}
    require(len(primary)==len(ordinary),'二维视图名称重复')
    sheet=doc.GetCurrentSheet
    facts=dict(sheet=sheet.GetName,form=sheet.GetTemplateName,
               properties=list(sheet.GetProperties2)[:7],config=cfg,views=primary)
    return facts,ordinary,pictures


def _occupied(ordinary,fixed):
    return list(fixed)+[[x*1000 for x in v.GetOutline] for v in ordinary]


def _no_labels(view,*,new):
    for a in view.GetAnnotations or ():
        # The named-view preference can insert an automatic scale label.
        # Do not change document-wide settings or touch a designer's notes.
        require(a.GetType==6 and a.GetSpecificAnnotation.PropertyLinkedText=='<VLSCALEV>',
                '轴测小图不承担尺寸、中心线、技术要求或附加注释')
        if new and a.Visible==1:
            a.Visible=3
        require(a.Visible==3,'轴测小图的自动比例标签仍在显示')


def _orientation(model,name):
    names=list(model.GetModelViewNames or ())
    if name is None:
        name=next((v for v in names if v.casefold() in ('*等轴测','*isometric')),None)
    require(name and name in names,'未取得本工序模型的原生轴测方向')
    return name


def _preflight(model,title,bodies,frame,occupied,paper,preferred,gap):
    """Determine real support distances and prove a free site before touching the sheet."""
    # GetNamedViewRotation can return nine zeros for a standard view.
    if title.casefold() in ('*等轴测','*isometric'):
        raw=model.GetStandardViewRotation(7)  # swIsometricView
    else:
        raw=model.Extension.GetNamedViewRotation(title)
    rotation=list(raw or ())
    require(len(rotation)==9 and isometric(rotation+[0.,0.,0.,1.]),
            '模型未返回有效的原生等轴测视向')
    limits=projected_limits(bodies,rotation+[0.,0.,0.,1.])
    size=[limits[2]-limits[0],limits[3]-limits[1]]
    tentative=fit(frame,size,occupied,paper=paper,preferred=preferred,gap=gap)
    return rotation,limits,tentative


def _measure(view,bodies,expected=None):
    require(view.Type==7 and not view.GetBaseView and not view.UseSheetScale and
            view.GetDisplayMode2==2,'小图须为独立比例的原生轴测视图')
    _no_labels(view,new=False)
    mat=_matrix(view)
    limits=projected_limits(bodies,mat)
    box=project(limits,mat)
    ratio=list(view.ScaleRatio)
    require(ratio[1]>0 and abs(ratio[0]/ratio[1]-mat[12])<1.e-8,'小图实际比例与投影不符')
    if expected is not None:
        require(expected['name']==view.GetName2 and expected['orientation']==view.GetOrientationName
                and expected['config']==view.ReferencedConfiguration
                and dist(expected['matrix'],mat)<1.e-7 and dist(expected['box'],box)<.002,
                '复开后轴测小图的方向、比例或位置有变化')
    return dict(name=view.GetName2,orientation=view.GetOrientationName,box=box,
                config=view.ReferencedConfiguration,ratio=ratio,matrix=mat)


def _inspect(view,bodies,frame,occupied,*,paper,expected=None,gap):
    result=_measure(view,bodies,expected)
    verify_space(frame,result['box'],occupied,gap=gap,paper=paper)
    return result


def finish(doc,model,*,stage,frame,fixed,api,refresh,before,orientation=None,expected=None,
           preferred=(24.,22.),gap=2.):
    """Only after all notes and dimensions. The input BMP excludes the pictorial.

    A repeated call or a reopened copy uses the original 2-D BMP, never erases
    a view, and does not redraw. Passing expected makes the entire pass read-only.
    The caller owns the scratch drawing and its save / relocation workflow.
    """
    require(stage in ('rough_turning','rough'),'仅对粗加图执行最后的轴测小图步骤')
    api['require_copy'](doc)
    facts,ordinary,existing=_state(doc,model,api)
    occupied=_occupied(ordinary,fixed)
    bitmap=Paper.open(before,frame,frame)
    bodies=list(model.GetBodies2(0,False) or ())
    if existing:
        item=_inspect(existing[0],bodies,frame,occupied,paper=bitmap,expected=expected,gap=gap)
        return dict(written=0,view=item)
    require(expected is None,'复开时缺少原有轴测小图')
    require(not doc.IsOpenedReadOnly and callable(refresh),'需要可编辑的粗加图工作副本')
    title=_orientation(model,orientation)
    rotation,limits,tentative=_preflight(model,title,bodies,frame,occupied,bitmap,preferred,gap)
    doc.ClearSelection2(True)
    doc.ActivateView('')
    a,b,c,d=frame
    view=doc.CreateDrawViewFromModelView3(str(model.GetPathName),title,
                                         (a+c)/2000.,(b+d)/2000.,0.)
    require(view and view.ReferencedDocument,'无法从本序模型建立原生轴测视图')
    if view.ReferencedConfiguration!=facts['config']:
        view.ReferencedConfiguration=facts['config']
    view.SetDisplayTangentEdges2(0)
    view.SetDisplayMode4(False,2,False,False,False)
    mat=_matrix(view)
    require(isometric(mat) and dist(rotation,mat[:9])<1.e-7,'插入的轴测方向与模型预检方向不一致')
    return _position(doc,model,view,facts,bodies,frame,occupied,bitmap,fixed,preferred,gap,
                     api,refresh,limits,tentative)


def _position(doc,model,view,facts,bodies,frame,occupied,bitmap,fixed,preferred,gap,
              api,refresh,limits,tentative):
    size=tentative['projected_mm']
    vec=api['vec']
    state={}
    sheet=[1000*t for t in facts['properties'][5:7]]
    def register(box,ratio):
        # Account for the native picking margin only at the page boundary.
        # If the adjusted site is occupied, try another size in the same view.
        if state.get('ratio')!=ratio:
            view.ScaleRatio=vec(ratio)
            _no_labels(view,new=True)
            refresh(doc)
            state.update(ratio=ratio,actual=project(limits,_matrix(view)),
                         pad=[1000*t for t in view.GetOutline])
        actual,pad=state['actual'],state['pad']
        shift=[box[j]-actual[j] for j in (0,1)]
        for j in (0,1):
            high=sheet[j]-.25-pad[j+2]
            low=.25-pad[j]
            if low>high:
                return None
            shift[j]=min(high,max(low,shift[j]))
        return [v+shift[j%2] for j,v in enumerate(actual)]
    plan=fit(frame,size,occupied,paper=bitmap,preferred=preferred,gap=gap,register=register)
    point=list(view.Position)
    shift=[plan['box'][j]-state['actual'][j] for j in (0,1)]
    view.Position=vec([point[j]+shift[j]/1000 for j in (0,1)])
    refresh(doc)
    current,views,pictures=_state(doc,model,api)
    require(current==facts and len(pictures)==1 and pictures[0].GetName2==view.GetName2,
            '增加小图影响到已有二维视图、图签比例或对齐')
    item=_inspect(view,bodies,frame,_occupied(views,fixed),paper=bitmap,gap=gap)
    require(dist(item['box'],plan['box'])<.002,'轴测投影未落入实测空位')
    return dict(written=1,view=item,fit=plan,preflight=tentative)


def _registered_picture(view,bodies,previous):
    """Only reuse a known, unmodified, independent operator pictorial."""
    require(isinstance(previous,dict) and
            all(k in previous for k in ('name','matrix','config','box','orientation','ratio')),
            '缺少这张轴测小图的原生读回')
    current=_measure(view,bodies,previous)
    require(current['ratio']==previous['ratio'] and not view.PositionLocked and
            view.GetDependentViewCount(True,0)==0,'小图已被锁定、改过比例或有从属视图')
    return current


def _capture_background(doc,view,before,capture,refresh):
    """Refresh the actual ink under a pictorial, including any newly added dimensions."""
    target=Path(before)
    require(target.suffix.lower()=='.bmp' and not target.exists() and
            callable(capture) and callable(refresh) and view.GetVisible,
            '需要全新的二维画面路径和原生截图接口')
    try:
        view.SetVisible(False,False)
        refresh(doc)
        require(not view.GetVisible,'未能单独隐藏这张轴测小图')
        capture(doc,target)
        require(not view.GetVisible and target.is_file(),'没有采集到本次二维图面')
    finally:
        view.SetVisible(True,False)
        refresh(doc)
        require(view.GetVisible,'轴测小图未能恢复显示')


def reflow(doc,model,*,stage,frame,fixed,api,refresh,before,capture,previous,
           preferred=(24.,22.),gap=2.):
    """Explicit follow-up after the 2-D layout changes. Never insert a second view.

    'previous' is the prior finish/reflow view record. Capture must reproduce
    the same camera and rebuild as the final print checks. Use an editable
    scratch drawing and discard it if verification fails. No save occurs here.
    """
    require(stage in ('rough_turning','rough'),'仅对粗加图重排轴测小图')
    api['require_copy'](doc)
    require(not doc.IsOpenedReadOnly,'需要可编辑的粗加图工作副本')
    facts,ordinary,existing=_state(doc,model,api)
    require(len(existing)==1,'需要一张已有的轴测小图')
    view,=existing
    bodies=list(model.GetBodies2(0,False) or ())
    old=_registered_picture(view,bodies,previous)
    occupied=_occupied(ordinary,fixed)
    mat=old['matrix']
    limits=projected_limits(bodies,mat)
    size=[limits[2]-limits[0],limits[3]-limits[1]]
    # Reject a completely full sheet without toggling visibility.
    fit(frame,size,occupied,preferred=preferred,gap=gap)
    _capture_background(doc,view,before,capture,refresh)
    now,views,pictures=_state(doc,model,api)
    require(now==facts and len(pictures)==1 and _occupied(views,fixed)==occupied,
            '采集二维图面后原视图或图签有变化')
    view,=pictures
    _registered_picture(view,bodies,previous)
    bitmap=Paper.open(before,frame,frame)
    tentative=fit(frame,size,occupied,paper=bitmap,preferred=preferred,gap=gap)
    if tentative['ratio']==old['ratio'] and dist(tentative['box'],old['box'])<.002:
        verify_space(frame,old['box'],occupied,paper=bitmap,gap=gap)
        return dict(written=0,view=old,fit=tentative,preflight=tentative)
    original=list(view.Position)[:2]
    try:
        result=_position(doc,model,view,facts,bodies,frame,occupied,bitmap,fixed,preferred,gap,
                         api,refresh,limits,tentative)
        item=result['view']
        require(item['name']==old['name'] and item['orientation']==old['orientation']
                and dist(mat[:9],item['matrix'][:9])<1.e-7,'重排改变了轴测方向或视图身份')
        return result
    except Exception:
        view.ScaleRatio=api['vec'](old['ratio'])
        _no_labels(view,new=True)
        refresh(doc)
        view.Position=api['vec'](original)
        refresh(doc)
        _registered_picture(view,bodies,previous)
        raise


def _without_picture(current,view):
    name=view['name']
    require(name in current['views'],'原生读回缺少对应的轴测小图')
    row=current['views'][name]
    require(row['config']==view['config'] and dist(row['transform'][:13],view['matrix'])<1.e-7,
            '图面证据与轴测视图不一致')
    extras=[a for a in current['auxiliary'] if a['view']==name]
    require(all(a['kind']==6 and a['visible']==3 and a['linked']=='<VLSCALEV>' for a in extras),
            '轴测小图出现额外的标注')
    return dict(current,views={k:v for k,v in current['views'].items() if k!=name},
                auxiliary=[a for a in current['auxiliary'] if a['view']!=name])


def check_result(before,after,frame,view,original,current,compare,*,previous=None):
    """Compare every other view and annotation, plus the full native print."""
    if previous is not None:
        require(previous['name']==view['name'] and previous['config']==view['config'] and
                previous['orientation']==view['orientation'],'不能用其他轴测图代替原图')
        original=_without_picture(original,previous)
    name=view['name']
    require(set(current['views'])==set(original['views'])|{name} and name not in original['views'],
            '新旧图中二维视图或轴测小图数量不符')
    compare(original,_without_picture(current,view))
    return compare_print(before,after,frame,view['box'])
