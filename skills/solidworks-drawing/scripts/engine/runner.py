"""在调用方指定的 SOLIDWORKS 会话内提供原生写入辅助函数。"""
from pathlib import Path
import win32com.client as w, pythoncom as c
sw=None
def v(t=c.VT_I4,d=0):return w.VARIANT(c.VT_BYREF|t,d)
def vec(x):return w.VARIANT(c.VT_ARRAY|c.VT_R8,x)
def vecd(x):return w.VARIANT(c.VT_ARRAY|c.VT_DISPATCH,x)
nul=w.VARIANT(c.VT_DISPATCH,None)
def op(f,ro=True):
 f=Path(f).resolve();e,wr=v(),v()
 m=sw.OpenDoc6(str(f),{'.slddrw':3,'.sldasm':2}.get(f.suffix.lower(),1),3 if ro else 1,'',e,wr)
 print('open',f.name,bool(m),e.value,wr.value,flush=True);return m
def close(m):sw.CloseDoc(m.GetTitle)
def call(x):return x() if type(x).__name__=='method' else x
def vector(x,d=4):return [round(i*1000,d) for i in x] if x is not None else []
def feat(m):
 f=m.FirstFeature
 while f:yield f;f=f.GetNextFeature
def active(m):
 e=v();rv=sw.ActivateDoc3(m.GetTitle,False,2,e)
 assert Path(sw.ActiveDoc.GetPathName)==Path(m.GetPathName)
 return rv
def views(m):
 vw=m.GetFirstView
 while vw:yield vw;vw=vw.GetNextView
def blank(m):return list(views(m))[1:]
def rebuild(m):
 m.ClearSelection2(True);m.ActivateView('')
 if not m.ForceRebuild3(False) or m.Extension.NeedsRebuild2:
  raise RuntimeError('工程图未完成重建')
 call(m.ViewZoomtofit2);call(m.GraphicsRedraw2)
def sv(m):
 e,wr=v(),v(); print('save',m.Save3(1,e,wr),e.value,wr.value)
def saveas(m,f):
 e,wr=v(),v();print('saved',m.Extension.SaveAs(str(f),0,1,nul,e,wr),e.value,wr.value)
def docs():return list(sw.GetDocuments or [])
def exact(f):return next((d for d in docs() if Path(d.GetPathName)==Path(f)),None)
def get(f,ro=False):
 m=exact(f) or op(f,ro)
 if not m or Path(m.GetPathName)!=Path(f):raise ValueError('different model loaded '+str(f))
 active(m);return m
def put(t,attr,*args):
 obj=t._oleobj_;return obj.Invoke(obj.GetIDsOfNames(attr),0,c.DISPATCH_PROPERTYPUT,False,*args)
