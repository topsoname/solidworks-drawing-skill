"""Use the native ME drawing document, sheet format, property tab and drafting standard."""
from pathlib import Path
import re
from fixture_sheet import require, ProcessFiles
from fixture_native import SIZES,readproperties,write_form
from fixture_form import KEYS

def sources(files):
    # The registered New/Advanced ME document carries the local property tab. Reload the shared sheet exactly.
    shared=files.source.parent.parent
    frame=shared/'图纸格式'/(files.source.stem+'.slddrt')
    standard=shared/'文档属性'/files.standard.name
    require(frame.is_file() and standard.is_file() and files.properties.is_file(),'缺少原厂工艺图框、属性页或工程图文档属性')
    return ProcessFiles(files.template,frame,standard,files.properties,files.source)

def get_tab(doc):
    ext=doc.Extension
    return ext._oleobj_.Invoke(ext._oleobj_.GetIDsOfNames('CustomPropertyBuilderTemplate'),0,2,True,False)

def import_sheet(sw,files,paper,ratio,name):
    template=files.template
    require(template.stem.casefold()==files.source.stem.casefold() and paper in SIZES,'工艺模板版本或图幅不一致')
    w,h=SIZES[paper]
    doc=sw.NewDocument(str(template),11,w/1000,h/1000)
    require(doc and not doc.GetPathName and len(doc.GetSheetNames)==1,'工艺图纸新建失败')
    sheet=doc.GetCurrentSheet
    require(doc.Extension.LoadDraftingStandard(str(files.standard)),'原生工程图文档属性导入失败')
    sheet.SetTemplateName(str(files.frame))
    require(sheet.ReloadTemplate(False)==0 and Path(sheet.GetTemplateName)==files.frame,
            '工艺图框导入失败')
    # All title notes and the symbols in the title block belong to the template.
    if Path(get_tab(doc) or '')!=files.properties:
        ext=doc.Extension
        ext._oleobj_.Invoke(ext._oleobj_.GetIDsOfNames('CustomPropertyBuilderTemplate'),0,4,False,False,str(files.properties))
    require(Path(get_tab(doc)or '')==files.properties,'自定义属性页不对应工艺模板')
    sheet.SetName(name)
    sheet.SetScale(float(ratio[0]),float(ratio[1]),True,False)
    values=sheet.GetProperties2
    require(max(abs(values[5]*1000-w),abs(values[6]*1000-h))<.005,'纸张大小不符')
    return doc

def template_text(doc,call,vector,ddtext,*,values=False):
    result={}; surface=[]
    call(doc.EditTemplate)
    try:
        for n in doc.GetFirstView.GetNotes or ():
            link=n.PropertyLinkedText
            if '$PRP' not in link:continue
            a=n.GetAnnotation
            tf=a.GetTextFormat(0)
            require(link not in result,'图框属性重复 '+link)
            item=[tf.TypeFaceName,round(tf.CharHeight*1000,6),round(tf.WidthFactor,6),
                  a.GetUseDocTextFormat(0),vector(a.GetPosition)[:2],bool(tf.Bold),bool(tf.Italic)]
            if values:item.extend([n.GetText,vector(n.GetExtent) if n.GetExtent else []])
            result[link]=item
        for a in doc.GetFirstView.GetAnnotations or ():
            if a.GetType==7:surface.append([vector(a.GetPosition)[:2],ddtext(a)])
    finally:call(doc.EditSheet)
    return dict(fields=result,symbols=sorted(surface))

def review_frame(frame,standard,card,scale):
    require(set(frame['fields'])==set(standard['fields']),'标题栏链接发生变化')
    require(frame['symbols']==standard['symbols'],'工艺图框的表面符号发生变化')
    actual={}
    for link,entry in frame['fields'].items():
        saved=standard['fields'][link][:7];current=entry[:7]
        if '$PRP:"名称"' in link:
            require(0<current[1]<=saved[1]+.00001,'名称字号不正确')
            current[1]=saved[1]
        require(saved==current,'原版图框文字格式已改变 '+link+' '+str((saved,current)))
        for key in KEYS:
            if '$PRP:"'+key+'"' not in link:continue
            want=card[key] if key!='比例' else ':'.join('%g'%q for q in scale)
            require(entry[7]==want,'标题栏回读不一致 '+key+' '+str((entry[7],want)))
            actual[key]=entry[7]
    require(set(actual)==set(KEYS),'标题栏属性不完整')
    return actual
