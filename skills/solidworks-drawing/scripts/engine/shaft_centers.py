"""Native shaft axes from a pair of opposite, projected cylinder generators.

A face selection on a multi-land revolved feature may produce a centreline
whose attachment SW 2021 reports as swSelNOTHING. Never accept that as a
verified face. When available use two real, fully visible silhouettes.
"""
from math import dist
from association_guard import require
from journal_controls import _facts,_same,_rendered,_unique_display,pickable
from turret_surfaces import _project


def generators(row,mat,face):
    h=row['shaft']
    d=0 if abs(row['axis'][0][0]-row['axis'][1][0])>.01 else 1
    if abs(mat[3*h['axis']+d])<.999999999:return []
    edges=[]
    for sign in (-1,1):
        p=[x+sign*h['diameter']*.5*mat[3*i+1-d] for i,x in enumerate(h['origin'])]
        a,b=p[:],p[:]
        a[h['axis']],b[h['axis']]=h['interval']
        edges.append(dict(_facts(face),line=[a,b],paper=[list(_project(mat,t)[:2]) for t in (a,b)]))
    return edges


def matched(targets,refs):
    if len(refs)!=2 or len(targets)!=2:return False
    if refs[0]['line']==refs[1]['line']:return False
    return any(_same(targets[i],refs[0]) and _same(targets[1-i],refs[1]) for i in (0,1))


def associations(ann,view,scan,rails,call):
    if list(ann.GetAttachedEntityTypes or ())!=[46,46]:return
    from turret_proof import _Geometry
    raw=ann.GetAttachedEntities3 or ()
    if len(raw)!=2 or not all(raw):return
    j=scan.matchf(raw[0].GetFace)
    if j not in rails or scan.matchf(raw[1].GetFace)!=j:return
    geo=_Geometry(view.GetName2,call)
    if matched([geo.target(obj) for obj in raw],rails[j]):return j


class Axes:
    def __init__(self,batch,scan,view,table,ff):
        self.view=view
        self.scan=scan
        self.b=batch.b
        self.b_null=batch.api.get('nul')
        m=list(view.ModelToViewTransform.ArrayData)
        self.rails={j:generators(r,m,ff[j]) for j,r in table.items()}
        self.display=None

    def member(self,ann):
        return associations(ann,self.view,self.scan,self.rails,self.b.call)

    def select(self,j):
        from turret_proof import _Geometry
        doc=self.b.m
        v=self.view
        pair=self.rails[j]
        if not pair:return False
        if self.display is None:self.display=_rendered(v)
        if not all(_unique_display(self.display,r) for r in pair):return False
        doc.ClearSelection2(True)
        require(doc.ActivateView(v.GetName2),'轴线视图无法激活')
        sm=doc.SelectionManager
        geo=_Geometry(v.GetName2,self.b.call)
        for i,ref in enumerate(pair):
            x,y=[(u+v)/2 for u,v in zip(*ref['paper'])]
            selected=False
            for size in (.000012,.00035):
                selected=doc.Extension.SelectByRay(x*.001,y*.001,.01,0.,0.,-1.,size,46,bool(i),0,0)
                if selected or sm.GetSelectedObjectCount2(-1)!=i:break
            if not selected and self.b_null is not None and sm.GetSelectedObjectCount2(-1)==i:
                selected=doc.Extension.SelectByID2('','SILHOUETTE',x*.001,y*.001,0.,bool(i),0,
                                                    self.b_null,0)
            if (not selected or sm.GetSelectedObjectCount2(-1)!=i+1 or
                    sm.GetSelectedObjectType3(i+1,-1)!=46):return False
            p=sm.GetSelectionPoint2(i+1,-1)
            obj=sm.GetSelectedObject6(i+1,-1)
            if (not p or not obj or dist([p[0]*1000,p[1]*1000],[x,y])>.002 or
                    not obj.GetView or obj.GetView.GetName2!=v.GetName2 or not obj.GetFace or
                    self.scan.matchf(obj.GetFace)!=j or
                    not pickable(geo.target(obj),ref,obj.GetFace,lambda:self.display)):return False
        return True
