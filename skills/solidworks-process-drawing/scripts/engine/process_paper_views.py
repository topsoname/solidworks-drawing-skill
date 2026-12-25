"""Native view position, presentation and horizontal relation on working sheets."""
from math import dist,isfinite
from process_chain import require
from process_projection import DIRECTIONS,correction,orientation


def _basis(view):
    return list(view.ModelToViewTransform.ArrayData)


def _move(view,target,vec):
    m=_basis(view)
    p=view.Position
    view.Position=vec([p[i]+target[i]/1000.-m[i+9] for i in (0,1)])


def _format(view,ratio,vec):
    require(view is not None,'原生视图创建失败')
    view.SetDisplayTangentEdges2(0)
    view.SetDisplayMode4(False,2,False,False,False)
    view.ScaleRatio=vec(list(ratio))


def _follow(first,child,vec):
    """Check that moving the parent carries the section before any annotation."""
    original=list(first.Position)
    before=list(child.Position)
    try:
        first.Position=vec([original[0],original[1]+.0015])
        moved=child.Position
        require(abs(moved[1]-before[1]-.0015)<1.e-6 and abs(moved[0]-before[0])<1.e-6,
                '母图移动后从属视图未沿对齐方向跟随')
    finally:
        first.Position=vec(original[:2])
    require(dist(list(child.Position)[:2],before[:2])<1.e-6,'母图回位后子视图未恢复原位')


def new_primary(doc,model,plan,key,point,api,refresh):
    """Use the model's native standard view and move its projected origin."""
    sh=doc.GetCurrentSheet
    doc.ClearSelection2(True)
    doc.ActivateView('')
    first=plan['views'][0]
    vec=api['vec']
    ratio=plan['ratio']
    sh.SetScale(*ratio,False,False)
    names_map=api.get('view_names')
    if not names_map:
        from turret_delivery import TEMPLATES
        names_map=TEMPLATES.views
    title=names_map[DIRECTIONS[first['basis'][2]]]
    x,y=point
    vw=doc.CreateDrawViewFromModelView3(str(model.GetPathName),title,x/1000.,y/1000.,0.)
    _format(vw,ratio,vec)
    sh.SetScale(*ratio,False,False)
    vw.UseSheetScale=1
    angle=correction(_basis(vw),first['basis'])
    if abs(angle)>1.e-7:
        vw.Angle=vw.Angle+angle
        refresh(doc)
    orientation(key,_basis(vw),first['basis'])
    _move(vw,first['origin_mm'],vec)
    refresh(doc)
    return vw

def prepare_display(doc,*,api,zoom,reference=None):
    """Recreate a registered working camera before the host's final rebuild.

    A later zoom cannot correct text which SOLIDWORKS placed at rebuild time.
    Keep sheet and model transforms intact. This routine neither rebuilds
    nor saves. The caller captures ink at the same factor after rebuilding.
    """
    api['require_copy'](doc)
    require(type(zoom) in (float,int) and isfinite(zoom) and zoom>0,'需要本次校核采用的屏幕倍率')
    require(doc.GetType==3 and doc.GetEditSheet and len(doc.GetSheetNames)==1,'检查当前单张工程图状态')
    call=api['call']
    def state():
        views=list(api['blank'](doc))
        rows={v.GetName2:_basis(v) for v in views}
        require(len(rows)==len(views)>0,'未取得本次工程图全部视图')
        return rows,list(doc.GetCurrentSheet.GetProperties2[2:4])
    before,ratio=state()
    doc.ClearSelection2(True)
    require(doc.ActivateView(''),'无法切回图纸')
    call(doc.ViewZoomtofit2)
    camera=doc.ActiveView
    require(camera and camera.EnableGraphicsUpdate,'请先恢复工程图窗口的图形更新')
    fit=camera.Scale2
    require(isfinite(fit) and fit>0,'当前窗口比例错误')
    camera.ZoomByFactor(zoom)
    call(doc.GraphicsRedraw2)
    scale=camera.Scale2
    offset=list(camera.Translation3.ArrayData)
    require(abs(scale-fit*zoom)<1.e-8 and len(offset)==3 and all(isfinite(x)for x in offset),
            '工程图窗口未到达本次检查比例')
    after,now=state()
    require(ratio==now and before.keys()==after.keys() and all(
        dist(row,after[key])<1.e-9 for key,row in before.items()),'统一校核显示时图纸比例或投影变动')
    if reference is not None:
        require(reference['zoom']==zoom and abs(scale-reference['scale'])<1.e-8 and
                dist(offset,reference['offset'])<1.e-8,'复开时工程图窗口比例或屏幕位置改变')
    return dict(zoom=zoom,scale=scale,offset=offset)
