"""原生标注、边投影与文本格式。"""
from math import degrees
from runner import call,vector
import association_guard as assoc_guard
def edges(vw):return list(vw.GetVisibleEntities2(vw.GetVisibleComponents[0],1) or [])
def project(ar,pt):
 return tuple(round((ar[9+i]+sum(pt[j]*ar[3*j+i] for j in range(3))*ar[12])*1000,6) for i in range(3))
def ddtext(a):
 dd=call(a.GetDisplayData)
 return [dd.GetTextAtIndex(j) for j in range(dd.GetTextCount)] if dd else []
def move(a,x,y):return a.SetPosition2(x/1000,y/1000,0.)
def fmt(a,ht=3.5,face='仿宋',factor=1.):
 t=a.GetTextFormat(0)
 if ht:t.CharHeight=ht/1000
 t.TypeFaceName=face
 if factor:t.WidthFactor=factor
 return a.SetTextFormat(0,False,t)
def pick(m,vw,item,append=False,xy=None):
 return assoc_guard.select(m,vw,item,append,xy)
def note(m,s,x,y,ht=3.5,face='仿宋',factor=1.):
 m.ClearSelection2(True);m.ActivateView('')
 n=m.InsertNote(s);a=n.GetAnnotation;fmt(a,ht,face,factor);move(a,x,y);m.ClearSelection2(True);return a
def adim(vw,n):return next(a for a in vw.GetAnnotations if a.GetName==n)
def remove(m,a):
 m.ClearSelection2(True)
 if a and a.Select2(False,0):return m.Extension.DeleteSelection2(0)
 return False
def geodata(vw):
 ar=vw.ModelToViewTransform.ArrayData
 data=[]
 for j,e in enumerate(edges(vw)):
  cp=e.GetCurveParams3
  if not cp:continue
  A=project(ar,cp.StartPoint);B=project(ar,cp.EndPoint)
  cr=e.GetCurve
  if not cr:continue
  cir=cr.CircleParams
  if cir:
   x,y,z=project(ar,cir[:3]);dia=cir[-1]*2000
   data.append([j,'c',x,y,round(dia,5),round(degrees(cp.UMaxValue-cp.UMinValue),3),z,list(A),list(B),vector(cir[:3])])
  elif cr.Identity==3001:
   data.append([j,'l',A[0],A[1],B[0],B[1],A[2],B[2],vector(cp.StartPoint),vector(cp.EndPoint)])
 return data
