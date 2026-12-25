"""在实际投影对象上建立基准、形位公差和粗糙度。"""
import association_guard as assoc_guard
from lib import edges,pick,move,ddtext
from runner import call,vector
def attach(m,vw,q,xy=None):
 m.ClearSelection2(True)
 assoc_guard.require(m.ActivateView(vw.GetName2),'无法激活目标视图')
 if type(q)==int:q=edges(vw)[q]
 if type(q)==str:return assoc_guard.select_dimension(m,vw,q)
 if not pick(m,vw,q,False,xy):raise ValueError('cannot select '+str(q))
 return q
def confirm_mark(vw,a,selected,dimension=False,leader=False):
 if not dimension:return assoc_guard.confirm(vw,a,[selected],leader)
 assoc_guard.confirm(vw,a)
 refs=a.GetAttachedEntities3 or ()
 assoc_guard.require(len(refs)==1 and assoc_guard.match_dimension(vw,selected,refs[0]),
                     '标注没有挂在选定的本视图尺寸上')
 return a
def report_o(a):
 print(a.GetName,a.GetType,vector(a.GetPosition),a.IsDangling,a.GetAttachedEntityCount3,ddtext(a))
def datum(m,vw,q,x,y,lab,xy=None,sty=2,orient=None):
 selected=attach(m,vw,q,xy)
 t=call(m.InsertDatumTag2);m.ClearSelection2(True)
 if t is None:raise ValueError('no datum')
 t.SetLabel(lab)
 if sty:t.SetDisplayStyle(False,sty)
 t.FilledTriangle=True
 if orient:t.LeaderOrientation=orient
 a=t.GetAnnotation;move(a,x,y)
 return confirm_mark(vw,a,selected,type(q)==str)
def gtol(m,vw,q,x,y,frames,xy=None,style=2):
 selected=attach(m,vw,q,xy)
 previous=assoc_guard.saved_datums(vw,selected) if type(q)==str else ()
 t=call(m.InsertGtol);m.ClearSelection2(True)
 if not t:raise ValueError('no GT')
 if isinstance(frames,tuple):frames=[frames]
 for j,fr in enumerate(frames):
  g,num,ds=fr
  t.SetFrameSymbols2(j+1,'<IGTOL-'+g+'>',num.startswith('D'),'',False,'','','','')
  ok=t.SetFrameValues2(j+1,num.lstrip('D'),'',*(list(ds)+['','',''])[:3])
  assoc_guard.require(ok,'形位公差值未能写入')
 a=t.GetAnnotation
 if style is not None:a.SetLeader3(style,0,True,False,False,False)
 move(a,x,y)
 confirm_mark(vw,a,selected,type(q)==str)
 if previous:assoc_guard.retain_datums(vw,selected,a,previous)
 return a
def rough(m,vw,q,x,y,num,xy=None,style=0,angle=None):
 if vw:
  if type(q)==int:q=edges(vw)[q]
  if type(q)!=str:xy=assoc_guard.finish_point(vw,q,xy,style!=0)
  selected=attach(m,vw,q,xy)
 else:m.ClearSelection2(True);m.ActivateView('')
 t=m.Extension.InsertSurfaceFinishSymbol3(1,style,x/1000,y/1000,0.,0,0,'','','','',num,'','')
 m.ClearSelection2(True)
 if not t:raise ValueError('no SF')
 a=t.GetAnnotation
 if angle is not None:t.SetAngle(angle)
 move(a,x,y)
 if vw:confirm_mark(vw,a,selected,type(q)==str,style!=0)
 return a
