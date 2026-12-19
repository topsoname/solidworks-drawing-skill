"""从实际孔口恢复失去实体的模型装饰螺纹，保持原零件不变。"""
from math import dist,pi,cos,sin,isclose
import re
from turret_hole_intent import entrance
from turret_reproject import Projection,dot
from association_guard import select,require

def sketch_mm(v,uv):
    mat=v.ModelToViewTransform.ArrayData
    u,w=[(mat[9+i]-v.Position[i])*1000/mat[12]+a for i,a in enumerate(uv)]
    t=v.Angle
    return u*cos(t)+w*sin(t),w*cos(t)-u*sin(t)

def _point(s):
    p=s.GetCenterPoint2
    return (p.X*1000,p.Y*1000)

def _shape(s,u,r):
    return (s.GetType==1 and not s.ConstructionGeometry and
            dist(_point(s),u)<.0015 and abs(r-s.GetRadius*1000)<.001 and
            abs(s.GetLength*1000-1.5*pi*r)<.002)

def resolve(ann,part,k,data,physical):
    """只接管孤立的装饰螺纹。特征、规格、视图方向和实际加工入口须同时对应。"""
    require(ann.GetType==1 and ann.IsDangling and not any(ann.GetAttachedEntities3 or ()),'只处理缺附着的装饰螺纹')
    q=Projection(data.views[k],data.G[k],data.A[k])
    ft=part.FeatureByName(ann.GetName)
    require(ft and ft.GetTypeName2=='CosmeticThread','未在本件找到同名装饰螺纹特征')
    parents=[r.Name for r in ft.GetParents or ()]
    dia=round(1000*ft.GetDefinition.Diameter,5)
    holders=[h for h in physical['holes'] if h['feature'] in parents and h['kind']=='thread'
        and dot(q.a[2:9:3],h['normal'])>.99999]
    require(holders and len(set(h['feature']for h in holders))==1,'模型中找不到唯一的孔向导')
    series=[]
    for h in holders:
        s=re.fullmatch(r'M(\d+(?:\.\d+)?)(?:[xX×].*)?',h['spec'] or '')
        require(s and abs(float(s.group(1))-dia)<.002 and h['diameter']<dia,'大径与实际孔不符')
        i=entrance(q,h)
        require(i is not None and q.edges[i][5]>359.99,'没有完整的正视孔口')
        series.append(dict(center=list(q.elements[i][0]),edge=i,dia=dia,
            xyz=list(h['entry']),face=h['face'],pilot=h['diameter'],feature=h['feature']))
    require(len({t['edge']for t in series})==len(holders),'孔口重复')
    return series

def repair(doc,v,ann,part,k,data,physical):
    series=resolve(ann,part,k,data,physical)
    doc.ClearSelection2(True)
    require(doc.ActivateView(v.GetName2),'无法激活装饰螺纹视图')
    sk=doc.SketchManager
    prev=sk.AddToDB
    lock=v.FocusLocked
    v.FocusLocked=True
    try:
        existing=[s for s in v.GetSketch.GetSketchSegments or () if s.GetType==1 and not s.ConstructionGeometry]
        for job in series:
            u=sketch_mm(v,job['center'])
            r=job['dia']/2
            jobs=[s for s in existing if _shape(s,u,r)]
            require(len(jobs)<2,'重复螺纹弧')
            if jobs:
                a=jobs[0]
            else:
                sk.AddToDB=True
                def p(t):
                    return (u[0]+r*cos(t))/1000,(u[1]+r*sin(t))/1000,0.
                a=sk.CreateArc(u[0]/1000,u[1]/1000,0.,*p(3*pi/4),*p(9*pi/4),1)
                require(a is not None,'未创建螺纹大径圆弧')
                a.ConstructionGeometry=False
                a.Width=0
                sk.AddToDB=prev
            require(_shape(a,u,r),'原生圆弧的中心、直径或弧长有误')
            if not a.GetRelationsCount:
                doc.ClearSelection2(True)
                select(doc,v,data.E[k][job['edge']])
                select(doc,v,a,True)
                doc.SketchAddConstraints('sgCONCENTRIC')
                doc.ClearSelection2(True)
            require(_shape(a,u,r),'同心约束改变了螺纹投影')
            require(a.GetRelationsCount>0,'未能建立与孔口的同心约束')
            job.update(relations=int(a.GetRelationsCount),id=list(a.GetID),sketch=list(u))
        return dict(view=v.GetName2,source=ann.GetName,component=part.GetTitle,series=series)
    finally:
        sk.AddToDB=prev
        doc.ClearSelection2(True)
        v.FocusLocked=lock

def check(v,record):
    require(v.GetName2==record['view'],'螺纹视图不一致')
    segments=[s for s in v.GetSketch.GetSketchSegments or () if s.GetType==1 and not s.ConstructionGeometry]
    for job in record['series']:
        u=sketch_mm(v,job['center'])
        found=[s for s in segments if _shape(s,u,job['dia']/2)]
        require(len(found)==1 and found[0].GetRelationsCount>=job['relations']>0,'螺纹投影缺失、重复或同心关系失效')
    return len(record['series'])

def _geometry(scan,ph):
    """仅去掉易变的面序号，保留全部孔向导参数、几何与加工层。"""
    def wizard(z):return {k:v for k,v in z.items() if k!='codes'}
    def hole(h):
        keys=('entry','normal','kind','diameter','feature','spec','nominal_bore_depth',
              'nominal_thread_depth','bore_through','tap_through','stages')
        return {k:h[k] for k in keys}
    return dict(span=scan.span,config=scan.config,
        wizards=sorted([wizard(w)for w in scan.wizards],key=lambda x:x['feature']),
        holes=sorted([hole(h)for h in ph['holes']],key=lambda x:str(x['entry'])),
        faces=sorted([[f['ft'],f['code'],f['props'],f['rev']]for f in scan.faces],key=str))

def _bodies(part):
    items=sorted(list(b.GetMassProperties(1.))for b in part.GetBodies2(0,False))
    require(items and all(len(row)>=10 for row in items),'无法核验实体属性')
    return items

def _equivalent(expected,actual):
    require(len(expected)==len(actual) and all(len(u)==len(v) and
        all(isclose(a,b,rel_tol=2e-12,abs_tol=1e-15)for a,b in zip(u,v))
        for u,v in zip(expected,actual)),'实体质量属性变化')

def validate(views,receipt,api,*,read_geometry=False):
    if not receipt:return 0
    from drawing_delivery import identity
    from drawing_copies import digest
    from pathlib import Path
    ix={v.GetName2:v for v in views.values()}
    part=next(iter(ix.values())).ReferencedDocument
    require(digest(Path(part.GetPathName))==receipt['copy'],'引用零件已改变')
    count=0
    for record in receipt['repairs']:
        ft=part.FeatureByName(record['source'])
        if record.get('retired_parent'):
            parent=part.FeatureByName(record['retired_parent'])
            require(ft and ft.GetTypeName2=='CosmeticThread' and ft.IsSuppressed and
                    parent and parent.GetTypeName2=='HoleWzd' and not parent.IsSuppressed and
                    not (parent.GetFaces or ()) and
                    [p.Name for p in ft.GetParents or ()]==[parent.Name],
                    '被后续切除的孔已有实体或父特征变更')
            continue
        require(ft and ft.GetTypeName2=='CosmeticThread' and ft.IsSuppressed and
                [p.Name for p in ft.GetParents or () if not p.IsSuppressed]==[record['series'][0]['feature']],
                '被替代的装饰特征与真实孔特征不一致')
        count+=check(ix[record['view']],record)
    _equivalent(receipt['mass'],_bodies(part))
    if read_geometry:
        from turret_scan import scan_model
        from turret_production import feature_work
        scan=scan_model(part,api['call'],api['vector'])
        require(identity(_geometry(scan,feature_work(scan)[0]))==receipt['before']==receipt['after'],
                '重新打开后，实体面或向导参数与源模型不符')
    return count

def _sources(broken,part,data,physical):
    """同一螺纹会出现在多个视图的标注列表。仅实际显示入口的正投影能决定修复。"""
    needed={}
    for k,a in broken:
        require(a.GetType==1 and a.IsDangling and not any(a.GetAttachedEntities3 or ()),
                '失效投影仍有其他附着，不能替换')
        if a.Visible!=1 or data.views[k]['type'] in (2,3):continue
        series=resolve(a,part,k,data,physical)
        require(a.GetName not in needed,'同一装饰特征有多组可见正投影，不能自动压制')
        ft=part.FeatureByName(a.GetName)
        require(not ft.IsSuppressed and [t.Name for t in ft.GetParents or ()]==[series[0]['feature']],
                '没有唯一且有效的孔向导父特征')
        needed[a.GetName]=(k,a)
    for k,a in broken:
        name=a.GetName
        if name in needed:continue
        ft=part.FeatureByName(name)
        parents=list(ft.GetParents or ()) if ft else []
        require(ft and getattr(ft,'GetTypeName2',None)=='CosmeticThread' and not ft.IsSuppressed and
                len(parents)==1 and getattr(parents[0],'GetTypeName2',None)=='HoleWzd' and
                not parents[0].IsSuppressed and not (parents[0].GetFaces or ()) and
                all(x.Visible!=1 for _,x in broken if x.GetName==name) and
                [h['status'] for h in physical.get('wizards',()) if
                 h['feature']==parents[0].Name]==['no_surviving_face'],
                '有孤立的螺纹找不到对应的正视入口')
        needed[name]=(k,None)
    return needed


def reconcile(api,doc,views,scan,data,inventory,source,target):
    """只在本次新建的独立副本处理断开的装饰螺纹，不压制真实打孔或切削特征。"""
    from pathlib import Path
    from drawing_copies import digest
    from drawing_delivery import identity
    from turret_production import feature_work
    from turret_scan import scan_model,scan_views
    broken=[(k,a) for k,v in views.items() for a in v.GetAnnotations or ()
            if a.GetType==1 and a.IsDangling]
    if not broken:return scan,data,inventory,None
    source,target=Path(source),Path(target)
    part=next(iter(views.values())).ReferencedDocument
    require(not doc.GetPathName and not part.IsOpenedReadOnly and
        target.resolve(strict=True)==target==Path(part.GetPathName) and not target.is_symlink()
        and target.stat().st_nlink==1 and not source.samefile(target)
        and source.name==target.name and source.parent!=target.parent and
        all(v.ReferencedDocument==part for v in views.values()),'本次只能修复未保存新图引用的独立副本')
    source_hash=digest(source)
    require(digest(target)==source_hash,'工作副本与原模型不同')
    physical=inventory[0]
    before=_geometry(scan,physical)
    mass=_bodies(part)
    needed=_sources(broken,part,data,physical)
    records=[repair(doc,views[k],a,part,k,data,physical) if a is not None else
             dict(source=name,retired_parent=part.FeatureByName(name).GetParents[0].Name,
                  view=views[k].GetName2,series=[]) for name,(k,a) in needed.items()]
    # 逐视图隐藏既不会修复悬空的模型特征，也可能留下未更新的可见性状态。
    # 在已核实的工作副本中处理一次根特征，刷新后重新枚举所有视图。
    doc.ActivateView('')
    empty=api['w'].VARIANT(api['c'].VT_EMPTY,None)
    for name in needed:
        ft=part.FeatureByName(name)
        require(ft.GetTypeName2=='CosmeticThread' and ft.SetSuppression2(0,1,empty) and ft.IsSuppressed,
                '无法隔离失效装饰螺纹')
    active=doc.ActiveView
    prior=active.EnableGraphicsUpdate if active else None
    try:
        if active:active.EnableGraphicsUpdate=True
        api['checked_rebuild'](doc)
        api['call'](doc.GraphicsRedraw2)
        require(not any(a.GetType==1 and (a.IsDangling or a.GetName in needed)
                        for v in views.values() for a in v.GetAnnotations or ()),
                '失效装饰螺纹仍在视图中')
    finally:
        if active:active.EnableGraphicsUpdate=prior
    # 特征树发生变动，必须清空旧实体索引。正常件不进入这个分支。
    scan=scan_model(part,api['call'],api['vector'])
    updated=feature_work(scan)
    after=_geometry(scan,updated[0])
    require(before==after,'装饰修复改变了零件几何或加工参数')
    _equivalent(mass,_bodies(part))
    require(all(check(views[k],r)==len(r['series']) for (k,_),r in zip(needed.values(),records)),
            '同心螺纹弧未保持')
    err,warn=api['v'](),api['v']()
    require(digest(source)==digest(target)==source_hash and part.Save3(1,err,warn)
            and not err.value and not warn.value,'装饰修复副本保存失败')
    receipt=dict(kind='CosmeticThread',original=source_hash,copy=digest(target),mass=mass,
                 before=identity(before),after=identity(after),repairs=records)
    validate(views,receipt,api)
    fresh=scan_views(views,scan,api['call'],api['vector'])
    return scan,fresh,updated,receipt
