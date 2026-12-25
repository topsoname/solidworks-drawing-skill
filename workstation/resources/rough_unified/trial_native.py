from operations import *
from inspect_stage import report,vt,stamps,snap
import datetime,hashlib
def srcdot(n):return dott(n)
def srcframe(n):return suite/'图纸格式'/(form(n)+'.slddrt')
def activeframe(n):return srcframe(n)
def finger(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def tabfile(m):
    ext=m.Extension
    disp=ext._oleobj_.GetIDsOfNames('CustomPropertyBuilderTemplate')
    ext._oleobj_.Invoke(disp,0,c.DISPATCH_PROPERTYPUT,0,False,str(tab))
    ensure(Path(ext.CustomPropertyBuilderTemplate(False))==tab,'bound process property form')
def template(api,n,fp=None):
    raw=srcdot(n);fr=fp or srcframe(n)
    m=api.sw.NewDocument(str(raw),0,0.,0.)
    ensure(m and not m.GetPathName,'new doc')
    sheet=m.GetCurrentSheet
    sheet.SetTemplateName(str(fr))
    ensure(sheet.ReloadTemplate(False)==0 and Path(sheet.GetTemplateName)==fr,'import native format')
    ensure(m.Extension.LoadDraftingStandard(str(std)),'import standard')
    tabfile(m)
    return m
def linkkeys(m):
    changed=[]
    call(m.EditTemplate)
    try:
        for nt in (m.GetFirstView.GetNotes or ()):
            p=nt.PropertyLinkedText
            for key in ('名称','图号','版本'):
                source='$PRPSHEET:"'+key+'"'
                target='$PRP:"'+key+'"'
                if p in (source+target,'<FONT size=16PTS>'+source+target):
                    nt.PropertyLinkedText=p.replace(source+target,target)
                    ensure(nt.PropertyLinkedText.endswith(target) and source not in nt.PropertyLinkedText,'invalid field')
                    changed.append(key)
    finally:call(m.EditSheet)
    return changed
def fill(m,s,ratio):
    cp=m.Extension.CustomPropertyManager('')
    now=datetime.date.today().strftime('%Y/%m/%d')
    attrs=dict(cfg['people']);attrs.update({k[:-2]+'日期':now for k in list(attrs)})
    attrs.update(名称=s['title'],图号=s['key'],版本=s['version'],图类=s['kind'],比例='%g:%g'%ratio)
    for k,value in attrs.items():
        if k not in (cp.GetNames or ()):cp.Add3(k,30,value,0)
        if cp.Get(k)!=value:ensure(cp.Set2(k,value)==0,'property '+k)
        ensure(cp.Get(k)==value,'read '+k)
    return attrs
def reset(m):
    m.ClearSelection2(True);m.ActivateView('')
    m.ForceRebuild3(False);call(m.GraphicsRedraw2)
def make_proj(m,vw,x,y):
    m.ActivateView('');m.ClearSelection2(True)
    ensure(m.Extension.SelectByID2(vw.GetName2,'DRAWINGVIEW',0.,0.,0.,False,0,nul,0),'select parent')
    obj=m.CreateUnfoldedViewAt3(x/1000,y/1000,0.,False)
    m.ClearSelection2(True)
    ensure(obj,'native projected view')
    return obj
