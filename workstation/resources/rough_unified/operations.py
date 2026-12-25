from pathlib import Path
import json,sys,os,math,traceback
import pythoncom as c
from win32com.client import VARIANT
import runner as rr
from runner import call,v,nul,vec,vector
from drawing_delivery import ensure
home=Path(__file__).resolve().parent
root=home.parents[1]
rev=root/'rev16'
ts=root/'forms'
profile=ts/'profile.json'
cfg=json.loads(profile.read_text('utf-8-sig'))
suite=Path(cfg['root'])
menu=Path(cfg.get('menu') or suite)
def form(n):
    ensure(n in range(5),'A0 to A4')
    return cfg['pattern'].format(size=n)
def dott(n):
    return suite/'文件模板'/(form(n)+'.drwdot')
dot=dott(4)
pdt=Path(cfg['part_template'])
std=suite/'文档属性'/cfg['standard']
tab=Path(cfg['properties'])
mat=Path(cfg['material'])
def read(p):
    return json.loads(p.read_text("utf-8-sig"))
def store(p,obj):
    p.parent.mkdir(exist_ok=True,parents=True)
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False,default=str),'utf8')
def attempt(f,default=None):
    try:return f()
    except Exception:return default
def output(m,f):
    f=Path(f).resolve()
    ensure(not f.exists() and f.suffix.lower() in ('.sldprt','.slddrw'),'fresh native files only')
    f.parent.mkdir(exist_ok=True,parents=True)
    er,wr=v(),v()
    r=m.Extension.SaveAs(str(f),0,1,nul,er,wr)
    ensure(r and not er.value and Path(m.GetPathName)==f and f.is_file(),str((r,er.value,wr.value,f.name,m.GetPathName)))
    print('native',f.name,wr.value,flush=True)
def props(m):
    out={}
    for ch in ['',str(m.ConfigurationManager.ActiveConfiguration.Name)] if m.GetType==1 else ['']:
        cpm=m.Extension.CustomPropertyManager(ch)
        out[ch]=dict((name,cpm.Get(name)) for name in call(cpm.GetNames) or ())
    return out
def frame_info(m):
    notes=[]
    call(m.EditTemplate)
    try:
        for n in list(m.GetFirstView.GetNotes or []):
            a=n.GetAnnotation
            notes.append([n.PropertyLinkedText,n.GetText,vector(a.GetPosition,2)[:2],a.GetTextFormat(0).TypeFaceName])
    finally:call(m.EditSheet)
    return notes
def templates(api,*args):
    sw=api.sw
    m=sw.NewDocument(str(pdt),0,0.,0.)
    ensure(m and not m.GetPathName,'new part')
    p=props(m)
    for material in ('45','40Cr'):
        m.SetMaterialPropertyName2('',str(mat),material)
        p[material]=m.MaterialIdName
    rr.close(m)
    m=sw.NewDocument(str(dot),11,.42,.297)
    ensure(m and not m.GetPathName,'new dwg')
    s=m.GetCurrentSheet
    out=dict(part=p,frame=s.GetTemplateName,pages=m.GetSheetNames,props=props(m),sheet=s.GetProperties2)
    out['notes']=frame_info(m)
    out['summary']=[len(out['notes']),s.GetName,out['part'],s.GetProperties2]
    rr.close(m)
    return out

