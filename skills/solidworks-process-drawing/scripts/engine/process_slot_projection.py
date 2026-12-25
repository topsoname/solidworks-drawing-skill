"""Two aligned native views of a verified U-slot blank on a process template."""
from math import dist
from pathlib import Path
from types import SimpleNamespace

from process_blank_scan import contours
from process_chain import require
from process_paper_views import _basis, _follow, _format, _move, new_primary
from process_projection import orientation
from process_rough_radii import fingerprint
from process_rough_scale import factor, print_widths
from process_slot_paper import plate_paper
from process_slot_targets import projection_pick


def native_plate(model,*,api):
    """Read the real trim loops in either source or blank coordinates."""
    from turret_scan import scan_model
    require(model.GetType==1 and model.GetPathName and model.IsOpenedReadOnly,
            '板件实测需要只读模型')
    path=Path(model.GetPathName)
    digest=fingerprint(path)
    config=model.ConfigurationManager.ActiveConfiguration.Name
    service=SimpleNamespace(call=api['call'],vector=api['vector'])
    scan=scan_model(model,service.call,service.vector)
    data=contours(model,scan,service)
    solids=model.GetBodies2(0,False) or ()
    require(len(solids)==1 and data.get('strip_contours'),'缺少单一实体的两块实际板面轮廓')
    volume=solids[0].GetMassProperties(1.)[3]*1.e9
    require(volume>0 and model.IsOpenedReadOnly and Path(model.GetPathName)==path and
            config==scan.config==model.ConfigurationManager.ActiveConfiguration.Name and
            fingerprint(path)==digest,'板件模型或配置变动')
    return dict(data,model_digest=digest,config=config,faces=scan.faces,
                solid_count=1,volume_mm3=round(volume,8))


def _verify(doc,model,views,plan,api):
    current=list(api['blank'](doc))
    first,second=views['M'],views['P']
    require(len(current)==2 and {v.GetName2 for v in current}=={first.GetName2,second.GetName2}
            and first.GetName2!=second.GetName2,'工作副本与已登记视图不符')
    require(not first.GetBaseView and second.GetBaseView==first and first.Type==7 and second.Type==4 and
            first.GetAlignment==1 and second.GetAlignment==2,'须由主视建立水平对齐的板厚投影')
    wanted=plan['scale']
    require(abs(factor(doc.GetCurrentSheet.GetProperties2[2:4])-wanted)<1.e-7,
            '下料图纸比例变动')
    for key,row in zip(('M','P'),plan['views']):
        v=views[key]
        m=_basis(v)
        orientation(key,m,row['basis'])
        require(v.GetVisible and v.ReferencedDocument and
                Path(v.ReferencedDocument.GetPathName)==Path(v.GetReferencedModelName)==Path(model.GetPathName)
                and v.ReferencedConfiguration==model.ConfigurationManager.ActiveConfiguration.Name,
                '板件视图来源、配置或可见状态变动')
        require(abs(m[12]-wanted)<1.e-7 and abs(v.ScaleDecimal-wanted)<1.e-7 and
                dist([1000*x for x in m[9:11]],row['origin_mm'])<.003 and
                dist([1000*x for x in v.Position[:2]],row['center_mm'])<.003,
                '板件实际视图比例、中心或投影原点与方案不符')


def assign_plate_views(doc,model,request,*,api,refresh,index=None,names=None):
    """Use an imported, blank work copy. Re-entry is an identity check only."""
    api['require_copy'](doc)
    require(not doc.IsOpenedReadOnly and len(doc.GetSheetNames)==1,'需要可写单张工艺图工作副本')
    part=request['stock']
    require(model.GetType==1 and model.GetPathName and
            model.ConfigurationManager.ActiveConfiguration.Name==part['config'] and
            fingerprint(model.GetPathName)==part['model_digest'],'下料实体或配置改变')
    study=plate_paper(request)
    require(study['complete'],'未能排下主视、板厚投影与成组尺寸')
    if index is None:
        index=study['preference']['index']
    require(type(index)is int and 0<=index<len(study['plans']),'未选到有效下料方案')
    plan=study['plans'][index]
    form,=[f for f in request['templates'] if f['paper']==plan['paper']]
    api['check_template'](doc,form)
    require(doc.GetCurrentSheet.GetProperties2[4] and
            abs(print_widths(doc.Extension)['line_mm']-form['line_mm'])<.0005,
            '下料工艺模板投影法或线宽与方案不符')
    current=list(api['blank'](doc))
    if current or names is not None:
        found={v.GetName2:v for v in current}
        require(isinstance(names,dict) and set(names)=={'M','P'} and
                len(current)==len(found)==2 and set(found)==set(names.values()),
                '已有原生视图，需核对本轮两个视图的记录')
        views={k:found[n]for k,n in names.items()}
        _verify(doc,model,views,plan,api)
        return views,plan,0
    require(not doc.GetPathName and callable(refresh),'仅从当前空白工艺图建立投影')
    main,side=plan['views']
    parent=new_primary(doc,model,plan,'M',main['center_mm'],api,refresh)
    direction='+X' if side['center_mm'][0]>main['center_mm'][0] else '-X'
    target=projection_pick(parent.Position,parent.GetOutline,direction,side['center_mm'][0])
    doc.ActivateView('')
    doc.ClearSelection2(True)
    require(doc.Extension.SelectByID2(parent.GetName2,'DRAWINGVIEW',0.,0.,0.,False,0,api['nul'],0),
            '未能指定板件主视为母视图')
    x,y=target['point_mm']
    try:
        child=doc.CreateUnfoldedViewAt3(x*.001,y*.001,0.,False)
    finally:
        doc.ClearSelection2(True)
    vec=api['vec']
    _format(child,plan['ratio'],vec)
    child.UseSheetScale=1
    refresh(doc)
    require(child.AlignWithView(target['alignment'],parent),'板厚投影未能建立原生中心对齐')
    _move(child,side['origin_mm'],vec)
    refresh(doc)
    _follow(parent,child,vec)
    refresh(doc)
    views=dict(M=parent,P=child)
    _verify(doc,model,views,plan,api)
    return views,plan,2
