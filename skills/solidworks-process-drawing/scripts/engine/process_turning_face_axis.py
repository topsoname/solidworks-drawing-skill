"""One native centreline extended over consecutive coaxial turned lands."""
from math import isfinite
from process_chain import require
from process_turning_layout import _snap
from process_turning_native import _support


def applicable(profile,plan):
    """The silhouette of an adjoining bevel may mask a cylindrical generator."""
    return not plan['section'] and not profile['has_internal'] and any(
        p['kind']==4003 for p in profile['profile'])


def _order(plan):
    """Start with the longest land. Native merging may keep the longer support."""
    rows=plan['segments']
    def width(i):
        a,b=rows[i]['ends']
        return _snap(b-a),-min(rows[i]['straight'])
    pivot=max(range(len(rows)),key=width)
    return list(reversed(rows[:pivot+1]))+rows[pivot+1:]


def _covered(row,plan,profile,segments):
    first=min(segments,key=lambda t:t['ends'][0])
    last=max(segments,key=lambda t:t['ends'][1])
    anchor=segments[0]['face']
    k=plan['axis']
    require(applicable(profile,plan) and row['view']==plan['view'] and row['kind']==15 and
            row['visible']==1 and row['name'] and len(row['targets'])==1,
            '轴线需在当前纵向视图中唯一关联本序圆柱面')
    source=row['targets'][0]
    face=profile['by_id'][anchor]
    require(source[:2]==['face',4002] and face['code'][0]==4002 and
            _support(face,source),'中心线未保留最初选取的圆柱实面')
    points=row['native_center']['axis']
    require(len(points)==2 and all(len(p)==2 and all(type(x) in (float,int) and
            isfinite(x)for x in p) and abs(p[1-k]-plan['baseline'])<.0003 for p in points),
            '外圆中心线未通过实际回转轴线')
    a,b=sorted(p[k] for p in points)
    size=plan['extension_mm']
    require(abs(a-(first['ends'][0]-size))<.001 and abs(b-(last['ends'][1]+size))<.001,
            '中心线未按两端实测母线和指定外伸量接通')
    return dict(name=row['name'],face=anchor,display=[a,b],
                support=[first['ends'][0],last['ends'][1]],
                covered=[s['face'] for s in segments])


def checked(row,plan,profile):
    item=_covered(row,plan,profile,_order(plan))
    a,b=item['display']
    left,right=plan['ends']
    lo,hi=plan['limits']
    lengths=[_snap(left-a),_snap(b-right)]
    require(all(lo-.001<=n<=hi+.001 for n in lengths),'投影外的实际轴线长度不符')
    return dict(complete=True,plan=plan,bindings=[item],overhang_mm=lengths)


def apply(batch,plan,profile,view,model,geom):
    """Prove every face and every extension. Later native calls can extend in place."""
    from turret_sw_centers import capture
    m=batch.m
    call=batch.api['call']
    sm=m.SelectionManager
    body,=model.GetBodies2(0,False)
    surfaces=[(e,geom.target(e))for e in call(body.GetFaces) if e.GetSurface.Identity==4002]
    targets=[]
    segments=_order(plan)
    for segment in segments:
        face=profile['by_id'][segment['face']]
        hits=[e for e,obj in surfaces if _support(face,obj)]
        require(len(hits)==1,'未能唯一重取本段真实圆柱面')
        targets.append((hits[0],face))
    def select(e,face):
        m.ClearSelection2(True)
        require(m.ActivateView(view.GetName2),'中心线投影无法激活')
        data=sm.CreateSelectData
        data.View=view
        require(e.Select4(False,data) and sm.GetSelectedObjectCount2(-1)==1 and
                sm.GetSelectedObjectType3(1,-1)==2 and
                sm.GetSelectedObjectsDrawingView2(1,-1).GetName2==view.GetName2 and
                _support(face,geom.target(sm.GetSelectedObject6(1,-1))),
                '中心线选取的圆柱面、直径、轴向位置或视图不符')
    for e,face in targets:
        select(e,face)
    steps=[]
    for i,(e,face) in enumerate(targets):
        select(e,face)
        call(m.InsertCenterLine2)
        m.ClearSelection2(True)
        call(m.GraphicsRedraw2)
        marks=[a for a in view.GetAnnotations or () if a.GetType==15]
        require(len(marks)==1,'共轴各段未形成单一原生中心线')
        a,=marks
        require(not a.IsDangling and a.GetAttachedEntityCount3==1,'圆柱面轴线失去原生关联')
        row=dict(kind=15,name=a.GetName,view=view.GetName2,visible=a.Visible,
                 targets=[geom.target(q) for q in a.GetAttachedEntities3 or ()],
                 native_center=capture(a,call))
        item=_covered(row,plan,profile,segments[:i+1])
        require(not steps or steps[-1]['name']==item['name'],'扩展后原生中心线已更换')
        steps.append(item)
    result=checked(row,plan,profile)
    batch.record('turning_axis',next(k for k,v in batch.b.V.items() if v.GetName2==plan['view']),
                 item['name'],dict(segments=segments,extensions=steps))
    return result['bindings']
