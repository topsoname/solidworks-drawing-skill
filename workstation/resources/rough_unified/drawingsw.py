from operations import *
from turnjob import dims,measure
from types import SimpleNamespace as NS
from collections import Counter
from math import hypot,pi
import importlib
import association_guard as guard
from auto_associate import Binder
from drawing_batch import DrawingBatch
from turret_scan import scan_model,scan_views
import release_workflow
from drawing_copies import DrawingCopies,digest
from drawing_delivery import ensure
from trial_native import fill,make_proj,tabfile
from inspect_stage import stamps,dd
from trial_native import template,srcframe
def layout_new(api,s,lay):
    n=lay['paper']
    m=template(api,n)
    sh=m.GetCurrentSheet
    ensure(Path(sh.GetTemplateName)==srcframe(n),'native format path')
    sh.SetName(s['title'])
    ensure(sh.GetName==s['title'],'sheet name')
    sh.SetScale(*map(float,lay['scale']),False,False)
    fill(m,s,lay['scale'])
    return m
def drawbase(m,part,title,xy,scale):
    m.ClearSelection2(True);m.ActivateView('')
    view=m.CreateDrawViewFromModelView3(str(part.GetPathName),title,xy[0]/1000,xy[1]/1000,0.)
    ensure(view and view.ReferencedDocument and Path(view.ReferencedDocument.GetPathName)==Path(part.GetPathName),'projection '+title)
    decorate(view,scale)
    return view
def decorate(view,scale):
    view.SetDisplayTangentEdges2(0)
    view.SetDisplayMode4(False,2,False,False,False)
    view.ScaleRatio=vec(list(map(float,scale)))
def anchor(view,xy,ref=(0.,0.,0.)):
    p=guard.project(view,[x*.001 for x in ref])
    a=view.Position
    view.Position=vec([a[i]+(xy[i]-p[i])/1000 for i in range(2)])
def section(m,end,xy,h,scale,reverse=False):
    ar=end.ModelToViewTransform.ArrayData
    p=end.Position
    x,y=[(ar[9+i]-p[i])/ar[12] for i in range(2)]
    a,b=y+h/1000,y-h/1000
    m.ClearSelection2(True);ensure(m.ActivateView(end.GetName2),'activate end')
    sk=m.SketchManager;old=sk.AddToDB;sk.AddToDB=True
    try:line=sk.CreateLine(x,a,0.,x,b,0.)
    finally:sk.AddToDB=old
    m.ClearSelection2(True)
    ensure(line and line.Select4(False,nul),'section line')
    obj=m.CreateSectionViewAt5(xy[0]/1000,xy[1]/1000,0.,'A',5 if reverse else 1,VARIANT(c.VT_EMPTY,None),0.)
    m.ClearSelection2(True);ensure(obj,'section')
    decorate(obj,scale)
    return obj
def refresh(m):
    m.ClearSelection2(True);m.ActivateView('')
    if m.ActiveView:m.ActiveView.EnableGraphicsUpdate=True
    ensure(m.ForceRebuild3(False),'drawing rebuild failed')
    call(m.ViewZoomtofit2);call(m.GraphicsRedraw2)
def dist2(a,b):return hypot(a[0]-b[0],a[1]-b[1])

def text(a):
    d=call(a.GetDisplayData)
    return [d.GetTextAtIndex(i) for i in range(d.GetTextCount)] if d else []
def geom(m,part,vs,api):
    scan=scan_model(part,call,vector)
    shown={k:vw for k,vw in vs.items() if vw.GetVisible}
    data=scan_views(shown,scan,call,vector)
    for k in set(vs)-set(shown):
        # The hidden parent carries no dimensions. A reopened hidden view has no visible edges.
        vw=vs[k];uv=vw.ModelToViewTransform.ArrayData
        ensure(k=='E' and vs['S'].GetBaseView==vw and vw.ReferencedConfiguration==scan.config and
               Path(vw.GetReferencedModelName)==Path(part.GetPathName) and vw.ScaleDecimal==vs['S'].ScaleDecimal and
               abs(uv[12]-vw.ScaleDecimal)<1.e-7 and all(a.GetType==6 and not a.GetAttachedEntityCount3 and a.Visible!=1 and not a.IsDangling for a in vw.GetAnnotations or ()), 'unverified hidden parent')
        data.views[k]=dict(name=vw.GetName2,scale=vw.ScaleDecimal,mat=list(uv),ref=part.GetPathName,
            configuration=vw.ReferencedConfiguration,outline=vector(vw.GetOutline),type=vw.Type)
        data.E[k]={};data.A[k]={};data.G[k]={}
    def fresh(doc):
        ensure(doc==m and not doc.GetPathName and not doc.IsOpenedReadOnly,'only author in this newly created sheet')
    b=NS(m=m,V=vs,E=data.E,G=data.G,ob={},hist=[],latest=None,call=call,move=api.move,vector=vector)
    if 'S' in vs and 'E' not in vs:b.native_profile_views={'S'}
    ops=dict(vars(api),sw=api.sw,require_copy=fresh,ff=scan.faces,adj=scan.adj,matchf=scan.matchf,call=call,ddtext=text)
    return NS(scan=scan,b=b,data=data,api=ops)
def signature(vs):
    return {k:dict(name=a.GetName2,type=a.Type,alignment=a.GetAlignment,parent=attempt(lambda:a.GetBaseView.GetName2),scale=a.ScaleDecimal,matrix=[round(x,8) for x in a.ModelToViewTransform.ArrayData],box=vector(a.GetOutline,3),position=vector(a.Position,3)) for k,a in vs.items()}
def preview(m,folder,name,w=3750):
    folder.mkdir(parents=True,exist_ok=True)
    call(m.ViewZoomtofit2);call(m.GraphicsRedraw2)
    m.ActiveView.ZoomByFactor(.824)
    call(m.GraphicsRedraw2)
    path=folder/(name+'.bmp')
    ensure(not path.exists() and m.SaveBMP(str(path),w,round(w*.735)) and path.is_file(),'preview failed '+name)
