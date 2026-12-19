"""Native hooks for editing an authorized working copy. No drawing-specific coordinates."""
from math import dist
from pathlib import Path
from types import SimpleNamespace
from association_guard import require, confirm
from drawing_batch import DrawingBatch
from turret_scan import scan_views
from turret_writer import dimension, actual


def call(x):
    return x() if type(x).__name__=='method' else x


def vector(data,d=4):
    return [round(t*1000,d) for t in data] if data is not None else []


def annSupport(b,k,an):
 adj,matchf=b.scan.adj,b.scan.matchf
 result=[]
 for e in an.GetAttachedEntities3 or []:
  if not e:result.append(None);continue
  idx=next((i for i,co in b.E[k].items()if co==e),None)
  if idx!=None:
   result.append(idx);continue
  try:
   p=vector(e.GetPoint)
   if p:result.append(('pt',p));continue
  except Exception: pass
  try:
   e0=call(e.GetCurveParams3)
   result.append(('edge',vector(e0.StartPoint),vector(e0.EndPoint),adj(e)));continue
  except Exception:pass
  try:
   i=matchf(e)
   if i>=0:result.append(('face',i));continue
  except Exception:pass
  try:result.append(('obj',e.GetType))
  except Exception:result.append('other')
 return result


def diag(b,k,idx,x,y,tx=None,ty=None):
 row=b.G[k][idx]
 if row[1]=='l':
  p=row[2:4];q=row[4:6];t=[tx,ty] if tx!=None else [x,y]
  l2=dist(p,q)**2
  if l2<1.e-8:return p
  t0=min(1.,max(0.,sum((q[j]-p[j])*(t[j]-p[j])for j in range(2))/l2))
  return [p[j]+t0*(q[j]-p[j])for j in range(2)]
 if tx!=None:return [tx,ty]
 return [x,y]


def skPaper17(vi):
 vv=[]
 sc=vi.ScaleDecimal;p=vector(vi.Position)
 for sg in vi.GetSketch.GetSketchSegments or []:
  rec={'type':sg.GetType,'cn':sg.ConstructionGeometry,'id':list(sg.GetID)}
  def xy(n):
   x,y=vector([n.X,n.Y])
   return [round(p[0]+sc*x,4),round(p[1]+sc*y,4)]
  try:
   rec['line']=xy(sg.GetStartPoint2)+xy(sg.GetEndPoint2)
   if sg.GetType==1:rec.update(center=xy(sg.GetCenterPoint2),diam=round(2000*sg.GetRadius,6))
  except Exception as e:rec['error']=str(e)[:90]
  vv.append(rec)
 return vv


def textlead(a,sty=3):
 a.SetLeader3(sty,0,True,False,False,False)
 return a


def rsym(b,k,faces,idx,x,y,val,label='',tx=None,ty=None,style=None,ang=None):
    ids=[faces] if type(faces)==int else list(faces)
    idx=int(idx)
    edge=b.batch.verify_edge(k,idx)
    require(bool(set(ids).intersection(b.scan.adj(edge))),'目标面与投影不匹配')
    require(not label,'请使用原生粗糙度符号和投影线')
    xy=diag(b,k,idx,x,y,tx,ty)
    if style is None:style=2 if tx is not None else 0
    a=b.batch.api['rough'](b.m,b.V[k],edge,x,y,str(val),xy,style,ang)
    confirm(b.V[k],a,[edge],style!=0)
    require(a.GetSpecificAnnotation.GetSymbolType==1,'粗糙度符号类型发生变化')
    return a


def restore_note(b,k,indices,text,x,y,height,factor,font,points,sty=3):
    """Restore a pre-existing linked note, not a substitute for a new hole dimension."""
    m=b.m
    api=b.batch.api
    v=b.V[k]
    require(len(indices)==len(points)>0,'注释引用和引线数量不符')
    m.ClearSelection2(True)
    require(m.ActivateView(v.GetName2),'视图不可用')
    selected=[]
    try:
        for j,(i,p) in enumerate(zip(indices,points)):
            g=b.G[k][i]
            require(g[1]=='c' and dist(g[2:4],p)>.0001,'无法确定原孔口的引线落点')
            ratio=g[4]*v.ScaleDecimal*.5/dist(g[2:4],p)
            xy=tuple(c+(t-c)*ratio for c,t in zip(g[2:4],p))
            edge=b.batch.verify_edge(k,i)
            require(api['pick'](m,v,edge,j>0,xy),'选择原引用失败')
            selected.append(edge)
        note=m.InsertNote(text)
    finally:
        m.ClearSelection2(True)
    require(note,'未生成原生链接注释')
    a=note.GetAnnotation
    api['fmt'](a,height,font,factor)
    textlead(a,sty)
    api['move'](a,x,y)
    confirm(v,a,selected,True)
    require(a.GetLeaderCount==len(indices),'引线数量变化')
    return a


def native_dimension(b,k,ids,x,y,mode,nominal=None,prec=None,loc=None,**spec):
    if prec is not None:spec['precision']=prec
    a=dimension(b.batch,k,ids,loc or (x,y),mode,nominal,spec=spec)
    di=a.GetSpecificAnnotation
    b.hist.append((k,ids,a.GetName,mode,actual(di)))
    b.ob[k][a.GetName]=a
    b.latest=a
    return a.GetName


def make_linear(b,k,old,want,targets):
    require(len(targets)==2 and want['axis'] in ('h','v'),'定位方向或引用数量有误')
    require(want['tol'] in (0,1),'该线性尺寸需要单独核实偏差')
    x,y=want['pos'][:2]
    pr=want['precision']
    spec=dict(prefix=want['prefix'],suffix=want['suffix'],tol=want['tol'],
              reference=want['par'],arrow=want['side'])
    key=native_dimension(b,k,targets,x,y,want['axis'],want['value']*1000,
                         prec=pr if pr>=0 else None,**spec)
    new=b.ob[k][key]
    di=new.GetSpecificAnnotation
    require((di.GetText(1) or '')==(want['prefix'] or '') and
            (di.GetText(2) or '')==(want['suffix'] or '') and
            di.GetPrimaryPrecision2==pr,'定位尺寸格式发生变化')
    return new


def connect(batch,scan):
    b=batch.b
    b.batch=batch
    b.scan=scan
    batch.api.update(annSupport=annSupport,make_linear=make_linear,
                     renew14=restore_note,skPaper17=skPaper17,textlead=textlead,
                     rsym=rsym,dn=native_dimension)
    return batch


def on_copy(api,doc,views,scan,require_copy):
    """Attach a batch to a caller-owned, explicitly registered working copy."""
    from turret_native import display
    require_copy(doc)
    require(not doc.IsOpenedReadOnly and bool(views),'需要可写副本和实际视图')
    current=scan_views(views,scan,api['call'],api['vector'])
    b=SimpleNamespace(m=doc,V=views,E=current.E,G=current.G,ob={},call=api['call'],
                      move=api['move'],vector=api['vector'],latest=None,hist=[])
    ops=dict(api,require_copy=require_copy,ff=scan.faces,adj=scan.adj,matchf=scan.matchf,anno4=display)
    return connect(DrawingBatch(b,ops,adjacent=current.A,faces=scan.faces),scan)


def for_release(api,registry):
    """Adapt an isolated session to ReleaseWorkflow without a fixed drawing name."""
    def reference(drawing):
        values=api['sw'].GetDocumentDependencies2(str(drawing),False,False,False) or ()
        require(len(values)==2 and Path(values[1]).suffix.lower()=='.sldprt',
                '仅支持一个实际零件引用')
        return Path(values[1])
    def close_owned(allowed):
        roots={Path(p).resolve() for p in allowed}
        while True:
            docs=api['docs']()
            if not docs:return
            doc=max(docs,key=lambda d:d.GetType)
            path=Path(doc.GetPathName)
            require(path.parent.resolve() in roots and path.suffix.lower() in ('.slddrw','.sldprt')
                    and (doc.IsOpenedReadOnly or not doc.GetSaveFlag),'拒绝关闭其他文档或未保存的改动')
            api['sw'].CloseDoc(doc.GetTitle)
            require(len(api['docs']())<len(docs),'文档仍在使用')
    return dict(api,refs0=reference,closearea=close_owned,managed_copies=registry)
