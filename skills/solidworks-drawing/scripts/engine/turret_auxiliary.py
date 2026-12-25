"""Resolve the signed viewing direction of detached, labelled auxiliary views.

A free placement with a native arrow need not be on a principal projector.
Use the arrow and physical normal, never the side of the sheet it occupies.
"""
from math import dist, hypot, isfinite
from association_guard import require
from turret_reproject import unit, dot


def demands(normal,physical):
    n=unit(normal)
    opposite=tuple(-v for v in n)
    axes=[h.get('normal') for h in physical.get('holes',())]
    for h in physical.get('solid_profiles',()):
        for k in ('entry','other'):
            end=h.get(k)
            if isinstance(end,dict) and end.get('mode')=='open':
                axes.append(end.get('normal'))
    selected=[]
    for candidate in (n,opposite):
        if any(d and len(d)==3 and hypot(*d)>0. and dot(candidate,unit(d))>.99999
               for d in axes):
            selected.append(candidate)
    # Preserve explicit pairs with no known entries. Other features can require
    # both sides; never throw one away merely because the inventory is absent.
    return selected or [n,opposite]


def _basis(matrix):
    require(len(matrix)>=13 and all(isfinite(a) for a in matrix[:13]) and matrix[12]>0,
            '辅助投影的变换或比例无效')
    x,y,z=[matrix[i:9:3] for i in range(3)]
    cross=[x[i-2]*y[i-1]-x[i-1]*y[i-2] for i in range(3)]
    require(max(abs(hypot(*v)-1.) for v in (x,y,z))<1.e-6 and
            max(abs(dot(x,y)),abs(dot(y,z)),abs(dot(z,x)))<1.e-6 and dist(cross,z)<1.e-6,
            '辅助投影存在镜像或坐标轴不正交')
    return x,y,z


def projected(parent,normal):
    x,y,z=_basis(parent)
    n=unit(normal)
    require(abs(dot(z,n))<2.e-5,'斜面未在母视图上积聚成线')
    return unit((dot(x,n),dot(y,n)))


def validate(parent,child,normal,arrow):
    """Arrow start/end are paper XY in metres (or the same linear unit)."""
    side=projected(parent,normal)
    _,_,p=_basis(parent)
    right,_,eye=_basis(child)
    require(dist(eye,unit(normal))<.0002,'辅助视图反向或没有正视指定加工面')
    require(dist(right,p)<.0002,'辅助视图未沿母视图深度轴正向排齐')
    require(len(arrow)>=6 and all(isfinite(x) for x in arrow[:6]),'辅助投影箭头没有有效端点')
    arrow_dir=(arrow[3]-arrow[0],arrow[4]-arrow[1])
    require(hypot(*arrow_dir)>1.e-8 and dist(unit(arrow_dir),(-side[0],-side[1]))<.0002,
            '辅助投影箭头与实际观察方向不一致')


def verify(views,records,call):
    for key,normal in records.items():
        require(key in views and key!='F' and 'F' in views,'辅助投影或母视图缺失')
        v,parent=views[key],views['F']
        base=call(v.GetBaseView)
        arrow=call(v.GetProjectionArrow)
        require(base and base.GetName2==parent.GetName2 and arrow,'辅助投影未关联指定母视图或缺少箭头')
        source,target=call(arrow.GetView),call(arrow.GetProjectedView)
        require(source and target and source.GetName2==parent.GetName2 and target.GetName2==v.GetName2
                and call(arrow.GetLabel)==key,'投影箭头、索引字母和辅助视图不对应')
        validate(parent.ModelToViewTransform.ArrayData,v.ModelToViewTransform.ArrayData,
                 normal,call(arrow.GetCoordinates) or ())


def discard_new(doc,v,parent,api):
    """Only an unregistered auxiliary just created by this builder can be retried."""
    label=v.GetName2
    require(not doc.GetPathName and v.Type==5 and label!=parent.GetName2 and
            api['call'](v.GetBaseView).GetName2==parent.GetName2,'仅可重建新图上本轮未标注的反向辅助投影')
    doc.ClearSelection2(True)
    require(doc.Extension.SelectByID2(label,'DRAWINGVIEW',0.,0.,0.,False,0,api['nul'],0),
            '不能选中本轮反向辅助投影')
    sm=doc.SelectionManager
    picked=sm.GetSelectedObject6(1,-1)
    require(sm.GetSelectedObjectCount2(-1)==1 and picked and picked.GetName2==label,
            '反向辅助视图选择不唯一')
    require(doc.Extension.DeleteSelection2(0),'反向辅助视图未移除')
    doc.ClearSelection2(True)
