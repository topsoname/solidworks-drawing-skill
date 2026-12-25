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
 from geometric_frames import label
 label(lab)
 selected=attach(m,vw,q,xy)
 state=assoc_guard.driver_position(selected) if type(q)==str else None
 t=call(m.InsertDatumTag2);m.ClearSelection2(True)
 if t is None:raise ValueError('no datum')
 t.SetLabel(lab)
 assoc_guard.require(call(t.GetLabel)==lab,'原生基准代号与指定内容不符')
 if sty:t.SetDisplayStyle(False,sty)
 t.FilledTriangle=True
 if orient:t.LeaderOrientation=orient
 a=t.GetAnnotation
 active=m.ActiveView if state and not a.GetAttachedEntityCount3 else None
 hidden=active is not None and not active.EnableGraphicsUpdate
 try:
  if hidden:active.EnableGraphicsUpdate=True
  if state:
   if active is not None:call(m.GraphicsRedraw2)
   assoc_guard.keep_driver(selected,state)
   assoc_guard.bind_new_datum(vw,selected,a)
  move(a,x,y)
  if state:assoc_guard.keep_driver(selected,state)
  return confirm_mark(vw,a,selected,type(q)==str)
 finally:
  if hidden:active.EnableGraphicsUpdate=False
def gtol(m,vw,q,x,y,frames,xy=None,style=2,*,median=False):
 from geometric_frames import normalize,write
 assoc_guard.require(not median or type(q)==str,'对称度必须关联已核实的槽宽')
 prepared=normalize(frames,'median' if median else 'axis' if type(q)==str else 'edge')
 selected=attach(m,vw,q,xy)
 state=assoc_guard.driver_position(selected) if type(q)==str else None
 previous=assoc_guard.saved_datums(vw,selected) if state else ()
 t=call(m.InsertGtol);m.ClearSelection2(True)
 if not t:raise ValueError('no GT')
 write(t,prepared,call)
 a=t.GetAnnotation
 if style is not None:a.SetLeader3(style,0,True,False,False,False)
 move(a,x,y)
 if state:assoc_guard.keep_driver(selected,state)
 confirm_mark(vw,a,selected,type(q)==str)
 if previous:assoc_guard.retain_datums(vw,selected,a,previous)
 return a
def rough(m,vw,q,x,y,num,xy=None,style=0,angle=None,*,process=None):
 from surface_process import prepare,insert
 ext=m.Extension
 prepared=prepare(ext,num,process)
 if vw:
  if type(q)==int:q=edges(vw)[q]
  if type(q)!=str:xy=assoc_guard.finish_point(vw,q,xy,style!=0)
  selected=attach(m,vw,q,xy)
 else:m.ClearSelection2(True);m.ActivateView('')
 try:t=insert(ext,style,x,y,prepared)
 finally:m.ClearSelection2(True)
 a=t.GetAnnotation
 if angle is not None:t.SetAngle(angle)
 move(a,x,y)
 if vw:confirm_mark(vw,a,selected,type(q)==str,style!=0)
 return a
