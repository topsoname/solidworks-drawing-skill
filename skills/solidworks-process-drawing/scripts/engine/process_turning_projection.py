"""Native SOLIDWORKS turning projections for one registered, approved work copy.

The caller loads the identified sheet format and properties, controls the CAD
session and owns the subsequent DrawingBatch and release verification.
"""
from math import dist
from pathlib import Path
from process_chain import require
from process_projection import orientation
from process_paper_views import _basis, _follow, _format, _move, new_primary
from process_rough_radii import fingerprint
from process_rough_scale import factor, print_widths
from process_turning_paper import paper_plan


def native_profile(model,*,api):
    """Scan a single read-only roughing model before any drawing views exist."""
    from types import SimpleNamespace
    from process_rough_contour import trace
    from process_section_trace import rings
    from turret_scan import scan_model
    require(model.GetType==1 and model.GetPathName and model.IsOpenedReadOnly,
            '请使用本序的只读零件工作副本')
    path=Path(model.GetPathName)
    config=model.ConfigurationManager.ActiveConfiguration.Name
    digest=fingerprint(path)
    require(len(model.GetBodies2(0,False) or ())==1,'工序回转件须是单个实体')
    service=SimpleNamespace(call=api['call'],vector=api['vector'])
    scan=scan_model(model,service.call,service.vector)
    report=rings(model,scan,service,rough_turning=True)
    require('section_rings' in report,'未能从整圆边和邻面识别完整回转轮廓')
    require(model.IsOpenedReadOnly and Path(model.GetPathName)==path and
            model.ConfigurationManager.ActiveConfiguration.Name==config==scan.config and
            digest==fingerprint(path),'三维采集前后模型、配置或文件内容发生变化')
    report.update(faces=scan.faces,model_digest=digest,solid_count=1,config=config)
    trace(report)
    return report


def _keys(plan):
    return ['E','S'] if plan['caption'] else ['S']


def _load_outlines(view,call):
    """Resolve the native projected curves and supporting faces before picking.

    A fresh drawing can have a correct transform and a stale silhouette set
    after a redraw. The enumerator may repeat or omit edges. It is never the
    proof of count, completeness or identity of a measurement target.
    """
    parts=call(view.GetVisibleComponents)
    require(parts and len(parts)==1,'外轮廓视图须来自同一个工序零件')
    support=False
    for edge in view.GetVisibleEntities2(parts[0],4) or ():
        if edge is None or not hasattr(edge,'GetFace'):
            continue
        a=edge.GetStartPoint
        b=edge.GetEndPoint
        curve=edge.GetCurve
        face=edge.GetFace
        if a is None or b is None or curve is None or face is None:
            continue
        p,q=a.ArrayData,b.ArrayData
        ident=curve.Identity
        surface=face.GetSurface
        if surface is not None and surface.Identity==4002 and ident==3001 and dist(p,q)>1.e-9:
            support=True
    require(support,'显示刷新后仍没有实体圆柱面支承的可见母线')


def _caption(view,api):
    items=[]
    for a in view.GetAnnotations or ():
        if a.GetType!=6 or a.Visible!=1:
            continue
        if a.GetSpecificAnnotation.PropertyLinkedText=='<VLLABEL>':
            items.append(a)
    require(len(items)==1 and items[0].GetAttachedEntityCount3==0 and
            api['ddtext'](items[0])==['A-A'],'需核实唯一原生剖视标题和显示字母')
    return items[0]


def _line(plan):
    """Axis in the rotated parent view, in model mm relative to the projected origin."""
    first=plan['views'][0]
    x,y=[(a-b)/plan['scale'] for a,b in zip(first['axis_point'],first['origin_mm'])]
    r=(plan['body'][3]-plan['body'][1])/2
    h=(r+plan['overhang_mm'])/plan['scale']
    return [(x,y+h),(x,y-h)]


def _section(doc,views,plan,api):
    from turret_views import NativeViews
    tool=NativeViews(api,doc,views)
    tool._lines(views['E'],_line(plan))
    x,y=plan['views'][1]['axis_point']
    reverse=plan['views'][0]['basis'][2]==plan['views'][1]['basis'][0]
    empty=api['w'].VARIANT(api['c'].VT_EMPTY,None)
    try:
        return doc.CreateSectionViewAt5(x*.001,y*.001,0.,'A',5 if reverse else 1,empty,0.)
    finally:
        doc.ClearSelection2(True)


def _working(doc,model,api,picture):
    """On replay exclude only the exact post-layout pictorial already checked."""
    if picture is None:
        return list(api['blank'](doc))
    from process_rough_picture import _state,_matrix,_no_labels
    _,working,extra=_state(doc,model,api)
    require(len(extra)==1,'原轴测小图缺失')
    v=extra[0]
    require(v.Type==7 and not v.GetBaseView and not v.UseSheetScale and
            v.GetName2==picture['name'] and picture['orientation']==v.GetOrientationName and
            v.ReferencedConfiguration==picture['config'] and
            dist(_matrix(v),picture['matrix'])<1.e-7,'额外视图与已核实的轴测小图不符')
    _no_labels(v,new=False)
    return working


def _verify(doc,model,views,plan,api,*,picture=None):
    current=_working(doc,model,api,picture)
    wanted=_keys(plan)
    require(set(views)==set(wanted) and len(current)==len(wanted) and
            {v.GetName2 for v in current}=={v.GetName2 for v in views.values()},
            '实际原生视图数、名称或所选母子图不符')
    ratio=plan['scale']
    require(abs(factor(doc.GetCurrentSheet.GetProperties2[2:4])-ratio)<1.e-7,'工作图比例已变化')
    for name,expected in zip(wanted,plan['views']):
        v=views[name]
        require(v.GetVisible and v.ReferencedDocument and
                Path(v.GetReferencedModelName)==Path(model.GetPathName) and
                Path(v.ReferencedDocument.GetPathName)==Path(model.GetPathName) and
                v.ReferencedConfiguration==model.ConfigurationManager.ActiveConfiguration.Name,
                '实际视图来源、配置或可见性不符')
        mat=_basis(v)
        orientation(name,mat,expected['basis'])
        require(abs(v.ScaleDecimal-ratio)<1.e-7 and abs(mat[12]-ratio)<1.e-7 and
                dist([1000*mat[i]for i in (9,10)],expected['origin_mm'])<.003,
                '视图的实测比例或投影原点已变化')
        if expected['kind']=='section':
            require(v.Type==2 and v.GetAlignment==2 and v.GetBaseView==views['E'],
                    '纵剖视图的母图或原生水平对齐缺失')
            label=_caption(v,api)
            require(dist([x*1000 for x in label.GetPosition[:2]],plan['caption']['anchor'])<.003,
                    '剖视标题已移位')
        else:
            require(v.Type==7 and not v.GetBaseView and v.GetAlignment==int(len(wanted)==2),
                    '母视图或原生对齐状态不符')
    if len(wanted)==2:
        require(abs(views['E'].Position[1]-views['S'].Position[1])<.000002 and
                views['E'].Position[0]<views['S'].Position[0],'投影未按同类样图对齐')


def assign_views(doc,model,request,*,api,refresh,index=None,names=None,picture=None):
    """Create or recheck a single view set on an already loaded process template.

    Return (live views, read-only plan, number added). Reuse requires exact
    native names. For a completed drawing also provide the checked pictorial
    record as picture. A host must never save a failed drawing or substitute a
    previous sheet as a blank.
    """
    api['require_copy'](doc)
    require(not doc.IsOpenedReadOnly and len(doc.GetSheetNames)==1,
            '需要可写的单张工序工程图工作副本')
    raw=request['profile']
    require(model.GetType==1 and model.GetPathName and
            raw['config']==model.ConfigurationManager.ActiveConfiguration.Name and
            raw['model_digest']==fingerprint(model.GetPathName),'工序零件文件或配置不符')
    result=paper_plan(request)
    if index is None and result['complete']:
        index=result['preference']['index']
    require(result['complete'] and type(index)is int and 0<=index<len(result['plans']),
            '未选到有效的粗车图幅和比例')
    plan=result['plans'][index]
    keys=_keys(plan)
    sh=doc.GetCurrentSheet
    props=sh.GetProperties2
    form,=[f for f in request['templates'] if f['paper']==plan['paper']]
    api['check_template'](doc,form)
    require(props[4] and abs(print_widths(doc.Extension)['line_mm']-form['line_mm'])<.0005,
            '工艺模板投影制式或可见边线宽不符')
    made={}
    current=_working(doc,model,api,picture)
    if current or names is not None or picture is not None:
        by_name={v.GetName2:v for v in current}
        require(isinstance(names,dict) and set(names)==set(keys) and
                len(by_name)==len(current)==len(names) and set(by_name)==set(names.values()),
                '保留已有视图，请用本轮记录的全部名称核对')
        made={k:by_name[names[k]] for k in keys}
        _verify(doc,model,made,plan,api,picture=picture)
        return made,plan,0
    require(not doc.GetPathName and callable(refresh),'仅可在登记的新空图中生成本次视图')
    vec=api['vec']
    ratio=plan['ratio']
    point=plan['views'][0]['axis_point']
    vw=made[keys[0]]=new_primary(doc,model,plan,keys[0],point,api,refresh)
    if len(keys)==1:
        _load_outlines(vw,api['call'])
    if len(keys)==2:
        section=_section(doc,made,plan,api)
        _format(section,ratio,vec)
        made['S']=section
        section.UseSheetScale=1
        refresh(doc)
        require(section.AlignWithView(2,vw),'没有建立原生水平中心对齐')
        _move(section,plan['views'][1]['origin_mm'],vec)
        refresh(doc)
        _follow(vw,section,vec)
        refresh(doc)
        label=_caption(section,api)
        x,y=plan['caption']['anchor']
        label.SetPosition2(x*.001,y*.001,0.)
        refresh(doc)
    _verify(doc,model,made,plan,api)
    return made,plan,len(made)
