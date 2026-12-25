"""SOLIDWORKS 2021 工程图选取和关联检查。坐标向外统一用图纸毫米。"""
from math import dist, hypot, atan2, pi, cos, sin, isfinite
from collections import Counter


class AssociationError(RuntimeError):
    """当前对象不符合计划，调用方应丢弃未验证的工作副本。"""


def require(ok, message):
    if not ok:
        raise AssociationError(message)


def project(view, point):
    a = view.ModelToViewTransform.ArrayData
    return tuple(1000*(a[9+i]+a[12]*sum(point[j]*a[3*j+i] for j in range(3)))
                 for i in range(3))


def _name(view):
    return view.GetName2 if view else None


def end_projection(center,axis,radius,sweep,transform):
    """An untrimmed circle seen exactly edge-on has a line as its projection."""
    if (len(axis)!=3 or len(transform)<13 or not all(map(isfinite,(*center,*axis,radius,sweep))) or
            abs(sweep-2*pi)>.000001 or radius<.001 or abs(hypot(*axis)-1.)>.000001):
        return
    x,y,z=(sum(a*b for a,b in zip(axis,transform[i:9:3]))for i in range(3))
    if abs(z)>1.e-7 or abs(hypot(x,y)-1.)>.000001:return
    a,b=center[:2]
    return (a-y*radius,b+x*radius),(a+y*radius,b-x*radius)


def driver_position(ann):
    """Snapshot the selected model dimension before InsertGtol/InsertDatumTag2."""
    di=ann.GetSpecificAnnotation
    p=tuple(ann.GetPosition)
    require(len(p)==3 and all(map(isfinite,p)) and not ann.IsDangling and not di.GetOverride,
            '标注的父尺寸无效')
    return p,di.GetDimension2(0).SystemValue,tuple(ann.GetAttachedEntities3 or ())


def keep_driver(ann,state):
    """Undo a native placement snap on the dimension itself without editing geometry."""
    p,value,refs=state
    def delta():return dist(ann.GetPosition[:2],p[:2])
    moved=delta()>1.e-6
    if moved:ann.SetPosition2(*p)
    di=ann.GetSpecificAnnotation
    require(not ann.IsDangling and not di.GetOverride and delta()<=1.e-6
            and abs(di.GetDimension2(0).SystemValue-value)<1.e-9 and
            same_entities(refs,ann.GetAttachedEntities3 or ()),
            '关联标注后父尺寸偏移或测量对象发生变化')
    return moved


def shape(view, edge):
    """用实时投影计算落点。只处理可可靠求解的直线和正投影圆弧。"""
    try:
        curve = edge.GetCurve
        p = edge.GetCurveParams3
    except Exception:
        return None
    if not p or not curve:
        return None
    a, b = (project(view, pt)[:2] for pt in (p.StartPoint, p.EndPoint))
    from turret_scan import straight_section
    if curve.Identity==3001 or (curve.Identity==3006 and straight_section(curve,p,lambda x:x)):
        return ('line', a, b) if dist(a,b) > .0001 else None
    c = curve.CircleParams
    if not c:
        return None
    o = project(view, c[:3])[:2]
    xf = view.ModelToViewTransform.ArrayData
    r = abs(c[6]*1000*xf[12])
    sweep = abs(p.UMaxValue-p.UMinValue)
    if abs(sum(c[3+i]*xf[3*i+2] for i in range(3))) < .999999 or r < .001:
        ends=end_projection(o,c[3:6],r,sweep,xf)
        return ('line',*ends) if ends else None
    if abs(dist(o,a)-r) > .01 or abs(dist(o,b)-r) > .01:
        return None
    start = atan2(a[1]-o[1],a[0]-o[0])
    stop = atan2(b[1]-o[1],b[0]-o[0])
    if sweep < 2*pi-1.e-5:
        if abs((stop-start)%(2*pi)-sweep) > .0001:
            start = stop
        if abs(sweep-pi) < .0001:
            # 两端点不足以判定半圆方向
            try:
                from trimmed_arc import middle
                mid = middle(edge,c,p.StartPoint,p.EndPoint,sweep)
                if mid is None:return None
                q = project(view,mid)
                start = atan2(q[1]-o[1],q[0]-o[0])-.5*sweep
            except Exception:
                return None
    return 'circle',o,r,start,sweep


def nearest(g, xy, margin=0.):
    """返回投影线内的点、到该点距离和到最近交角的沿边距离。"""
    x,y = xy[:2]
    if g[0]=='line':
        a,b = g[1:]; length = dist(a,b)
        u,v = (b[0]-a[0])/length,(b[1]-a[1])/length
        station = (x-a[0])*u+(y-a[1])*v
        gap = min(margin,length*.36)
        t = min(length-gap,max(gap,station))
        out = a[0]+t*u, a[1]+t*v
        return out,dist((x,y),out),min(t,length-t)
    o,r,start,sweep = g[1:]
    t = (atan2(y-o[1],x-o[0])-start)%(2*pi)
    if sweep < 2*pi-.00001:
        if t > sweep and t-sweep > 2*pi-t:
            t=0.
        gap=min(margin/r,.36*sweep)
        t=min(sweep-gap,max(gap,t))
        clear=min(t,sweep-t)*r
    else:
        clear=float('inf')
    out = o[0]+r*cos(start+t), o[1]+r*sin(start+t)
    return out,dist((x,y),out),clear


def finish_point(view, edge, xy, leader):
    g = shape(view, edge)
    if not g or xy is None:
        return xy
    point,error,_ = nearest(g,xy)
    # 先验证原目标。选错边时不可自动吸附到附近另一条线。
    if leader:
        require(error < .06, f'{_name(view)} 粗糙度引线落点偏离目标轮廓 {error:.3f} mm')
        point = nearest(g,point,.85)[0]
    return point


def midpoint_edge(point):
    """只接受仍以原生中点约束关联到单条模型边的视图草图点。"""
    active = [rel for rel in point.GetRelations or () if not rel.Suppressed]
    require(len(active) == 1 and active[0].GetRelationType == 12,
            '投影轴心缺少唯一的中点约束')
    pair = active[0].GetDefinitionEntities2 or ()
    require(len(pair) == 2 and all(e is not None for e in pair), '中点约束缺少定义实体')
    edges = [e for e in pair if hasattr(e, 'GetCurveParams3')]
    require(len(edges) == 1, '投影轴心没有唯一的模型边')
    return edges[0]


def same_entity(a,b):
    """模型对象必须相同。草图段代理还可按所属草图、完整 ID、类型和构造属性核实。"""
    if a is None or b is None:return False
    if a is b or a==b:return True
    try:
        if a.GetSketch is None or a.GetSketch!=b.GetSketch:return False
        one,two=tuple(a.GetID),tuple(b.GetID)
        if len(one)!=2 or one!=two:return False
        if hasattr(a,'X') and hasattr(b,'X'):
            return (dist((a.X,a.Y,a.Z),(b.X,b.Y,b.Z)) < 1.e-8
                    and midpoint_edge(a)==midpoint_edge(b))
        return (len(one)==2 and one==two and a.GetType==b.GetType and
                a.ConstructionGeometry==b.ConstructionGeometry and
                a.GetStartPoint2 is not None and b.GetStartPoint2 is not None)
    except (AttributeError,TypeError,AssociationError):
        return False


def match_entities(planned,actual):
    """按附着对象的回读顺序返回原选取下标。重复项不可顶替另一条边。"""
    if len(planned)!=len(actual):return None
    remaining=list(range(len(planned)))
    result=[]
    for other in actual:
        idx=next((i for i in remaining if same_entity(planned[i],other)),None)
        if idx is None:return None
        remaining.remove(idx)
        result.append(idx)
    return result


def same_entities(planned,actual):
    return match_entities(planned,actual) is not None


def center_endpoints(ann,dm,targets,circular):
    """弧端条件按实际附着次序设置，不能假设 SW 保留了选取顺序。"""
    order=match_entities(targets,ann.GetAttachedEntities3 or ())
    require(order is not None and len(order)==len(circular),'尺寸实际引用与预选不一致')
    for j,i in enumerate(order,1):
        if circular[i] and dm.GetArcEndCondition(j) in (2,3):
            dm.SetArcEndCondition(j,1)
            require(dm.GetArcEndCondition(j)==1,'未能定位到真实孔心')


def leader_segment(ann):
    """取原生引线末段。显示数据的最后一条线还可能是框线或延长线。"""
    require(ann.GetLeaderCount==1,'缺少唯一引线')
    pts=ann.GetLeaderPointsAtIndex(0)
    require(pts and len(pts)>=6 and len(pts)%3==0,'引线点不完整')
    x,y=pts[-3:-1]
    for i in range(len(pts)-6,-1,-3):
        u,v=pts[i:i+2]
        if hypot(x-u,y-v)>.00001:return tuple(p*1000 for p in (u,v,x,y))
    raise AssociationError('没有有效的引线末段')


def check_selection(doc, view, item, expected_count):
    sm = doc.SelectionManager
    n = sm.GetSelectedObjectCount2(-1)
    try:
        require(n==expected_count, f'{_name(view)} 选择数量异常 {n}/{expected_count}')
        owner = sm.GetSelectedObjectsDrawingView2(n,-1)
        actual = sm.GetSelectedObject6(n,-1)
        require(_name(owner)==_name(view), f'目标视图 {_name(view)}，实际为 {_name(owner)}')
        require(same_entity(actual,item), f'{_name(view)} 选中对象与指定对象不符')
    except Exception:
        doc.ClearSelection2(True)
        raise


def select(doc, view, item, append=False, xy=None):
    sm=doc.SelectionManager
    n=sm.GetSelectedObjectCount2(-1) if append else 0
    if n:
        for i in range(1,n+1):
            other=sm.GetSelectedObjectsDrawingView2(i,-1)
            if _name(other)!=_name(view):
                doc.ClearSelection2(True)
                raise AssociationError('同一标注混合选取了不同视图的对象')
    sd=sm.CreateSelectData
    sd.View=view
    if xy is not None:
        require(all(isfinite(t) for t in xy[:2]),'无效选择坐标')
        sd.X,sd.Y,sd.Z=xy[0]*.001,xy[1]*.001,0.
    try:
        ok=item.Select4(append,sd)
    except AttributeError:
        ok=view.SelectEntity(item,append)
    if not ok:
        doc.ClearSelection2(True)
        raise AssociationError(f'{_name(view)} 无法按视图选择实体')
    check_selection(doc,view,item,n+1)
    return True


def confirm(view, ann, targets=(), leader=False):
    key=f'{_name(view)} / {ann.GetName}'
    require(not ann.IsDangling, key+' 未附着')
    # 查对象身份，不只比较名称。同一个模型边在母视图和局部图内可以是同一个 COM 对象。
    require(any(other==ann for other in (view.GetAnnotations or [])),key+' 标注归属视图发生变化')
    if targets:
        actual=list(ann.GetAttachedEntities3 or [])
        require(same_entities(targets,actual),key+' 附着对象不符')
    if leader and ann.GetType in (6,7):
        require(ann.GetLeaderCount==len(targets),key+' 引线数量不符')
        for i,edge in enumerate(ann.GetAttachedEntities3 or []):
            g=shape(view,edge)
            if not g:
                continue
            tip=ann.GetLeaderPointsAtIndex(i)
            require(tip and len(tip)>=6,key+' 无可检验的箭头')
            _,error,gap=nearest(g,[v*1000 for v in tip[-3:-1]])
            require(error<.06,key+f' 箭头偏离 {error:.3f} mm')
            if ann.GetType==7:
                require(gap>.10,key+' 粗糙度箭头落在交角')
    return ann


def finish_plan(view, edges, picks, all_views, use_leader=True):
    """在任何插入或修改前完成全部选点。返回可直接逐条插入的操作清单。"""
    require(edges and len(edges)==len(picks),'缺少对应投影边或落点')
    plan=[]
    for edge,pick in zip(edges,picks):
        g=shape(view,edge)
        require(g is not None and pick is not None, f'{_name(view)} 未找到可验证的投影轮廓')
        point=finish_point(view,edge,pick,use_leader)
        other=[_name(v) for v,items in all_views if _name(v)!=_name(view) and edge in items]
        plan.append(dict(point=point,shared=other,owner=_name(view),entity=edge))
    return plan


def before_rebind(view, ann, edges):
    if ann.GetType in (2,4,5,6,7,8):
        raise AssociationError(f'{_name(view)} 使用按视图的原生替换或尺寸端点修正，禁止直接批量覆盖附着对象')
    require(bool(edges),'不可清空标注关联')
    confirm(view,ann)


def dim_annotation(obj):
    """选择管理器可能返回 IDisplayDimension 或 IAnnotation。先归一化 COM 接口。"""
    def fetch(o, attr):
        try:
            p=getattr(o,attr)
            return p() if callable(p) and not hasattr(p,'_oleobj_') else p
        except Exception:return None
    direct=fetch(obj,'GetSpecificAnnotation')
    if direct is not None and hasattr(direct,'GetDimension2'):return obj,direct
    ann=fetch(obj,'GetAnnotation')
    if ann is not None and hasattr(obj,'GetDimension2'):return ann,obj
    return None,None

def dimension_key(ann,display):
    dm=display.GetDimension2(0)
    return ann.GetName,str(dm.FullName),int(display.Type2),round(dm.SystemValue,11)

def match_dimension(view,ann,other):
    if other is None or ann is None:return False
    if ann==other:return True
    di=ann.GetSpecificAnnotation
    if di==other:return True
    a,d=dim_annotation(other)
    if a is None:return False
    if a==ann or d==di:return True
    if dimension_key(a,d)!=dimension_key(ann,di):return False
    if a.IsDangling or ann.IsDangling:return False
    l=list(a.GetAttachedEntities3 or ())
    r=list(ann.GetAttachedEntities3 or ())
    return bool(l) and same_entities(l,r)

def bind_new_datum(view,selected,tag,*,attach=None):
    """Only the tag just returned by InsertDatumTag2 may use this empty-target repair."""
    refs=tag.GetAttachedEntities3 or ()
    count=tag.GetAttachedEntityCount3
    require(count==len(refs) and count<=1 and tag.GetType==2,'新基准的引用数量异常')
    if count:
        require(not tag.IsDangling and match_dimension(view,selected,refs[0]),
                '新基准已有其他引用，不能直接覆盖')
        return False
    members=list(view.GetAnnotations or ())
    require(selected in members and tag in members and selected.GetType==4
            and not selected.IsDangling and not selected.GetSpecificAnnotation.GetOverride,
            '新基准和选定的实测尺寸必须在同一原生视图')
    source=selected.GetSpecificAnnotation
    require(attach_entity(tag,source,attach),'无法将空基准绑定至刚才选中的实测尺寸')
    refs=tag.GetAttachedEntities3 or ()
    require(not tag.IsDangling and len(refs)==tag.GetAttachedEntityCount3==1 and
            match_dimension(view,selected,refs[0]),'补挂基准后引用与选定尺寸不符')
    return True


def attach_entity(a,source,attach=None):
    if attach is not None:return attach(a,source)
    import pythoncom as c
    import win32com.client as w
    a._FlagAsMethod('SetAttachedEntities')
    return a.SetAttachedEntities(w.VARIANT(c.VT_ARRAY|c.VT_DISPATCH,[source]))


def saved_datums(view, selected):
    """在同一孔尺寸追加形位框前，仅记下已核实归属的基准。"""
    saved=[]
    for a in view.GetAnnotations or ():
        if a.GetType!=2 or a.IsDangling or a.GetAttachedEntityCount3!=1:
            continue
        refs=a.GetAttachedEntities3 or ()
        if len(refs)==1 and match_dimension(view,selected,refs[0]):
            saved.append((a,tuple(a.GetPosition)))
    return saved


def retain_datums(view,selected,peer,saved,*,attach=None):
    """SW 追加同一孔的公差框后，即使 IsDangling 为假，基准也可能变成零引用。

    只恢复刚才核实过的空绑定，已有对象、异视图或尺寸变化都不覆盖。
    """
    if not saved:return 0
    members=list(view.GetAnnotations or ())
    require(selected in members and peer in members and selected.GetType==4 and peer.GetType==5,
            '基准与尺寸、公差框必须在同一视图')
    require(not selected.IsDangling and not selected.GetSpecificAnnotation.GetOverride and
            not peer.IsDangling and peer.GetAttachedEntityCount3==1,'基准关联来源已失效')
    source,=peer.GetAttachedEntities3
    require(match_dimension(view,selected,source),'公差框未引用目标尺寸')
    repairs=[]
    for a,pos in saved:
        require(a in members and a.GetType==2,'原基准已离开目标视图')
        refs=a.GetAttachedEntities3 or ()
        if refs:
            require(not a.IsDangling and a.GetAttachedEntityCount3==len(refs)==1 and
                    match_dimension(view,selected,refs[0]),'原基准已指向其他要素')
            continue
        require(a.GetAttachedEntityCount3==0,'基准实体读回不一致')
        repairs.append((a,pos))
    for a,pos in repairs:
        require(attach_entity(a,source,attach),'无法恢复原基准的尺寸关联')
        if dist(a.GetPosition[:2],pos[:2])>1.e-7:
            a.SetPosition2(*pos[:3])
        refs=a.GetAttachedEntities3 or ()
        require(not a.IsDangling and len(refs)==a.GetAttachedEntityCount3==1 and
                match_dimension(view,selected,refs[0]) and dist(a.GetPosition[:2],pos[:2])<1.e-6,
                '重挂后基准位置或实际附着尺寸不符')
    return len(repairs)


def select_dimension(doc,view,name):
    """只在已激活的目标视图中重取。禁止靠屏幕邻近或其他视图的同名尺寸命中。"""
    last=''
    for byid in (False,True):
        doc.ClearSelection2(True)
        require(doc.ActivateView(view.GetName2),'无法激活尺寸视图')
        options=[a for a in view.GetAnnotations or()if a.GetType==4 and a.GetName==name]
        require(len(options)==1,f'{view.GetName2}/{name} 尺寸名称冲突或缺失')
        a=options[0]
        require(not a.IsDangling and not a.GetSpecificAnnotation.GetOverride,'目标尺寸脱离或覆盖')
        if byid:
            ok=a.GetSpecificAnnotation.GetAnnotation.Select2(False,0)
        else:ok=a.Select2(False,0)
        if not ok:continue
        sm=doc.SelectionManager
        other=sm.GetSelectedObject6(1,-1)
        check_selection(doc,view,other,1)
        if match_dimension(view,a,other):return a
        aa,di=dim_annotation(other)
        last=(dimension_key(a,a.GetSpecificAnnotation),dimension_key(aa,di)if aa is not None else sm.GetSelectedObjectType3(1,-1))
    doc.ClearSelection2(True)
    raise AssociationError(f'{view.GetName2}/{name} 不能在当前视图确认实际尺寸 {last}')

def perpendicular_frame(a,edge,vw,move,x=None,y=None):
    """从模型的实际投影线自动求末段法向。竖边用水平直引线，横边用折线垂足。"""
    g=shape(vw,edge)
    if not g or g[0]!='line':return False
    x0,y0=[z*1000 for z in a.GetPosition][:2]
    x=x if x is not None else x0
    y=y if y is not None else y0
    tip=[v*1000 for v in a.GetLeaderPointsAtIndex(0)]
    tx,ty=tip[-3:-1]
    dx,dy=g[2][0]-g[1][0],g[2][1]-g[1][1]
    if abs(dx)<.0001:
        a.SetLeader3(1,0,True,False,False,False)
        move(a,x,ty+y0-tip[1])
    elif abs(dy)<.0001:
        a.SetLeader3(2,0,True,True,False,False)
        move(a,x,y)
    else:return False
    p=[v*1000 for v in a.GetLeaderPointsAtIndex(0)]
    for i in range(len(p)-6,-1,-3):
        u,v=p[-3]-p[i],p[-2]-p[i+1]
        if hypot(u,v)>.01:return abs(u*dx+v*dy)<.002*hypot(u,v)*hypot(dx,dy)
    return False
