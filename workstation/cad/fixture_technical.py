"""Read note text only, in the station's existing isolated read-only session."""
from pathlib import Path
import json
import math
import re

from drawing_copies import digest
from drawing_delivery import ensure
from worker_tasks import read_only


def properties(doc, call, configs):
    # File defaults, then the active configuration. Do not evaluate links
    # as literal requirements or confuse a property named "工艺" with a note.
    for config in reversed(configs):
        try:
            manager=doc.Extension.CustomPropertyManager(config)
            keys=call(manager.GetNames) or ()
        except Exception:
            continue
        found=[]
        if isinstance(keys,str):
            keys=(keys,)
        for key in keys:
            m=re.fullmatch(r'(?:图纸)?(?:技术要求|技术条件|technicalrequirements?)[_\-]?(\d*)',
                           re.sub(r'\s+', '', str(key)), re.I)
            if not m:
                continue
            try:
                value=str(manager.Get(key) or '').strip()
            except Exception:
                continue
            if value and '$PRP' not in value and not value.startswith('"SW-'):
                found.append((int(m.group(1) or '0'), value))
        if found:
            return [v for _,v in sorted(found,key=lambda t:t[0])]
    return []


def _open(api, path):
    # Use saved drawing data. Do not rebuild views or resolve external models
    # to retrieve a static note. Older drawings may not have detailing data.
    try:
        spec=api.sw.GetOpenDocSpec(str(path))
        spec.DocumentType=3
        spec.Silent=True
        spec.ReadOnly=True
        spec.DetailingMode=True
        doc=api.sw.OpenDoc7(spec)
        if doc:
            return doc
    except Exception:
        if api.docs():
            raise
    return read_only(api, path, 3)


def _notes(view, call):
    result=[]
    for note in view.GetNotes or ():
        try:
            text=str(call(note.GetText) or '').strip()
            if not text or '$PRP' in text or not re.match(
                    r'^(?:技\s*术\s*(?:要\s*求|条\s*件)|[（(]?\d{1,3}[、.．)）]|[①-⑳])',text):
                continue
            item={'text':text}
            try:
                pos=call(call(note.GetAnnotation).GetPosition)
                if pos and len(pos)>=2 and all(math.isfinite(x) for x in pos[:2]):
                    item.update(x=round(pos[0]*1000,3),y=round(pos[1]*1000,3))
            except Exception:
                pass
            result.append(item)
        except Exception:
            continue
    return result


def read_drawing(api, job):
    path=Path(job['drawing']).resolve(strict=True)
    ensure(path.suffix.lower()=='.slddrw' and path.is_file(),'请选择原生工程图')
    before=digest(path)
    doc=_open(api,path)
    ensure(doc and doc.GetType==3 and doc.IsOpenedReadOnly and Path(doc.GetPathName)==path,
           '工程图未以原生只读方式打开')
    try:
        props=properties(doc,api.call,[''])
    except Exception:
        props=[]
    refs=set()
    assembly=False
    pages=[]
    for index,name in enumerate(api.call(doc.GetSheetNames) or ()):
        if doc.GetCurrentSheet.GetName!=name:
            ensure(doc.ActivateSheet(name),'无法核对工程图各页')
        view=doc.GetFirstView
        groups=[]
        while view:
            if groups:
                try:
                    ref=Path(str(api.call(view.GetReferencedModelName) or ''))
                    if ref.suffix.lower()=='.sldprt':
                        refs.add(ref.name)
                    elif ref.suffix.lower()=='.sldasm':
                        assembly=True
                except Exception:
                    pass
            groups.append(_notes(view,api.call))
            view=api.call(view.GetNextView)
        pages.append(dict(page=index+1,groups=[g for g in groups if g]))
    ensure(digest(path)==before,'读取时工程图发生变化')
    # Keep drawing text out of the reader's persistent broker reports.
    evidence=dict(properties=props,pages=pages,models=sorted(refs),assembly=assembly)
    with (Path(job['out'])/'notes.json').open('x',encoding='utf8') as f:
        json.dump(evidence,f,ensure_ascii=False,allow_nan=False)
    return dict(ok=True,technical=True,digest=before)
