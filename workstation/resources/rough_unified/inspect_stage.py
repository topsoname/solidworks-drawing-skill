from operations import *
from collections import Counter
def vt(vw):
    return dict(name=vw.GetName2,typ=vw.Type,pos=vector(vw.Position,4),outline=vector(vw.GetOutline,4),shown=bool(vw.GetVisible),
     align=attempt(lambda:vw.GetAlignment),parent=attempt(lambda:vw.GetBaseView.GetName2),orientation=attempt(lambda:vw.GetOrientationName),
     config=vw.ReferencedConfiguration,transform=list(vw.ModelToViewTransform.ArrayData),scale=list(vw.ScaleRatio),
     ref=attempt(lambda:vw.ReferencedDocument.GetPathName),
     annotations=[(a.GetType,vector(a.GetPosition,3)[:2],attempt(lambda:dd(a))) for a in vw.GetAnnotations or ()])
def dd(a):
    d=call(a.GetDisplayData)
    return [(d.GetTextAtIndex(i),round(d.GetTextHeightAtIndex(i)*1000.,4),vector(d.GetTextPositionAtIndex(i),4)[:2])for i in range(d.GetTextCount)] if d else []
def stamps(m):
    rows=[]
    call(m.EditTemplate)
    try:
        for note in (m.GetFirstView.GetNotes or ()):
            a=note.GetAnnotation;tf=a.GetTextFormat(0)
            rows.append(dict(link=note.PropertyLinkedText,text=note.GetText,pos=vector(a.GetPosition,4)[:2],font=tf.TypeFaceName,mm=round(tf.CharHeight*1000.,5),width=round(tf.WidthFactor,6),
              visible=a.Visible,disp=attempt(lambda:dd(a)),use=attempt(lambda:a.GetUseDocTextFormat(0))))
    finally:call(m.EditSheet)
    return rows
def snap(m,where,width=3150):
    m.ClearSelection2(True);m.ActivateView('')
    call(m.ViewZoomtofit2);call(m.GraphicsRedraw2)
    m.ActiveView.ZoomByFactor(.824)
    call(m.GraphicsRedraw2)
    ensure(not where.exists() and m.SaveBMP(str(where),width,round(width*.735)),'raster')
def report(m):
    sh=m.GetCurrentSheet
    return dict(properties=props(m),template=sh.GetTemplateName,dimension=sh.GetProperties2,
         format=attempt(lambda:sh.GetSheetFormatName),form=m.Extension.CustomPropertyBuilderTemplate(False),
         view=[vt(vw) for vw in rr.blank(m)],notes=stamps(m),
         sheetann=[(a.GetType,vector(a.GetPosition)[:2],attempt(lambda:dd(a))) for a in m.GetFirstView.GetAnnotations or ()])
