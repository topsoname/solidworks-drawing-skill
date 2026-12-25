"""Native turned 45-degree chamfers in projected fixture views, with the diameter measured separately."""
from math import dist,pi
from fixture_sheet import require
from turret_proof import _point

def outline_chamfer(o,k,root,rim,x,y,*,call,move,read):
    """Both real edges must belong to a single conical face. Pick the nearer projected silhouette."""
    m=o.m;v=o.V[k];mat=o.base['ex'][k]['mat']
    a,b=[o.key(k,j)for j in (root,rim)]
    require(all(e[1]=='c' and abs(e[5]-360)<.002 and 'projected' in e for e in (a,b)),'需在凸台真形侧视图内选取完整圆边')
    size=abs(a[4]-b[4])/2
    require(size>.001 and abs(dist(a[9],b[9])-size)<.001,'非45度倒角须改用实长和角度')
    normal=[(t-s)/size for s,t in zip(a[9],b[9])]
    require(abs(sum(i*j for i,j in zip(normal,mat[2:9:3])))<.0001,'斜投影不可用来确定倒角')
    def on(p,ring):
        return (abs(dist(p,ring[9])-ring[4]/2)<.001 and
                abs(sum((r-h)*u for r,h,u in zip(p,ring[9],normal)))<.001)
    def project(p):
        return [mat[9+j]*1000+mat[12]*sum(r*h for r,h in zip(p,mat[j:9:3])) for j in (0,1)]
    e1,e2=[o.edge(k,t)for t in (root,rim)]
    faces=[f for f in call(e1.GetTwoAdjacentFaces2)if f is not None and f in call(e2.GetTwoAdjacentFaces2)]
    require(len(faces)==1 and call(faces[0].GetSurface).Identity==4003,'圆边未相邻或无共用圆锥面')
    choices=[]
    for comp in call(v.GetVisibleComponents) or ():
        for outline in v.GetVisibleEntities2(comp,4)or ():
            if call(outline.GetFace)!=faces[0]:continue
            p,q=[_point(call(t),call)for t in (outline.GetStartPoint,outline.GetEndPoint)]
            if on(q,a)and on(p,b):p,q=q,p
            if not (on(p,a)and on(q,b)):continue
            start,end=project(p),project(q)
            mid=[(t+u)*.5 for t,u in zip(start,end)]
            choices.append((dist([x,y],mid),outline,p,q,mid,end))
    require(choices,'未找到与倒角相符的真实轮廓')
    _,sil,p,q,mid,end=min(choices,key=lambda t:t[0])
    ring=[.68*t+.32*u for t,u in zip(end,b[2:4])]
    require(m.ActivateView(v.GetName2),'倒角所属视图无法激活')
    def datum(pt):
        dd=call(m.SelectionManager.CreateSelectData);dd.View=v
        dd.X,dd.Y,dd.Z=pt[0]*.001,pt[1]*.001,0.
        return dd
    m.ClearSelection2(True)
    try:
        require(sil.Select2(False,datum(mid)) and e2.Select4(True,datum(ring)),'倒角实体未选中')
        d=m.AddChamferDim(x*.001,y*.001,0.)
    finally:m.ClearSelection2(True)
    require(d is not None and d.Type2==10 and abs(d.GetDimension2(0).SystemValue-pi/4)<1e-5,'未生成45度原生倒角')
    an=d.GetAnnotation
    require(sorted(an.GetAttachedEntityTypes or ())==[1,46]and not an.IsDangling,'倒角轮廓引用不完整')
    move(an,x,y)
    require(''.join(read(an)).strip()=='C'+format(size,'.8g'),'倒角实长与几何不一致 '+str(read(an)))
    o.batch.ob[k][an.GetName]=an
    o.done.append(dict(k=k,n=an.GetName,kind='c',ref=[{'silhouette':sorted([p,q])},rim],
                       xy=[x,y],mm=size,opt={}))
    return an
