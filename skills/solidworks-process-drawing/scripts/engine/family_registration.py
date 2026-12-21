"""Register a *local*, human-approved single-sheet family baseline.

The source files are never modified or embedded. The caller must explicitly
approve this particular design basis. Fingerprints are invalidation checks,
not a signature or a manufacturer's approval.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from collections import defaultdict
import json
import os
import shutil

from drawing_delivery import ensure, identity
from drawing_copies import digest
from smart_dimensions import normalize
from turret_delivery import FAMILIES, TEMPLATES, dependencies
from turret_scan import scan_model
from turret_proof import take, compare


def policy():
    templates, logic = dependencies(False)
    return identity(sorted([(str(p.resolve()),digest(p)) for p in templates + logic]))


def _key(f):
    return (int(f[0]), round(f[1],3), tuple(round(x,3) for x in f[2]))


def reference(data, baseline):
    """Map native target faces by geometric identity. A tie is never a fallback."""
    index=defaultdict(list)
    for f in data['faces']:
        index[_key(f['code'])].append(f['j'])
    records=[]
    for r in baseline['records']:
        dim=r.get('dimension',{})
        targets=[]
        for t in r['targets']:
            if t[0]!='edge':
                targets.append([t[0]])
                continue
            ids=[]
            for face in t[2]:
                if face[0]!='face':continue
                matches=index.get(_key(face[1:4]),[])
                if len(matches)==1:
                    ids.append(matches[0])
            targets.append(['edge',t[1],sorted(ids)])
        label=normalize(''.join(t[0] for t in r['text'])) if dim else ''
        records.append(dict(view=r['view'],name=r['name'],kind=r['kind'],targets=targets,
            hole=bool(dim.get('hole')),arc=dim.get('arc'),tol=dim.get('tolerance',{}).get('type'),
            diameter=dict(text=label,fields=dim.get('fields',[]))))
    views={k:[k,baseline['model']['name'],v['config']] for k,v in baseline['views'].items()}
    ensure({v[2] for v in views.values()}=={data['config']},'配置不一致')
    return dict(views=views,records=records)


def _capture(api, model, drawing, collect):
    from turret_native import display
    ensure(not api.docs(), '仅允许在本次独占空会话验证')
    with api.job_directory(drawing.parent):
        try:
            doc=api.open_for_proof(drawing)
            api.check_path(doc,model)
            api.prepare_proof(doc)
            baseline=take(doc,model,api.call)
            if TEMPLATES.frame:
                ensure(Path(baseline['sheet']['template'])==TEMPLATES.frame,'核准图使用的图框与配置不一致')
            if not collect:return baseline
            views={v.GetName2:v for v in api.blank(doc)}
            part=next(iter(views.values())).ReferencedDocument
            scan=scan_model(part,api.call,api.vector)
            data=dict(faces=scan.faces,wizards=scan.wizards,config=scan.config)
            chart=dict(views={k:dict(name=k)for k in views},
                       ann={k:[display(api,k,a)for a in v.GetAnnotations or ()] for k,v in views.items()})
            return baseline,data,chart
        finally:
            api.close_job(drawing.parent,[])


def register(api,part,drawing):
    ensure(part.parent==drawing.parent,'核准图与引用的零件需在同一目录')
    ensure(not part.is_symlink() and not drawing.is_symlink(),'请选择本地普通文件')
    ensure(api.dependency(drawing)==part,'核准图必须仅直接引用同目录的指定零件')
    key=digest(drawing)
    source=digest(part)
    stamp=policy()
    FAMILIES.mkdir(parents=True,exist_ok=True)
    first,data,chart=_capture(api,part,drawing,True)
    ensure(first['model']['sha256']==source,'核准模型变化')
    ref=reference(data,first)
    with TemporaryDirectory(prefix='verify-',dir=FAMILIES.parent) as tmp:
        p=Path(tmp)/part.name
        d=Path(tmp)/drawing.name
        shutil.copyfile(part,p)
        shutil.copyfile(drawing,d)
        ensure(digest(p)==source and digest(d)==key,'临时副本与原件不同')
        moved=_capture(api,p,d,False)
        count=compare(first,moved)
        ensure(digest(p)==source and digest(d)==key,'只读验证修改了文件')
    ensure(source==digest(part) and key==digest(drawing) and stamp==policy(),'登记期间原件或配置变化')
    body=dict(schema=1,drawing=key,model=source,part=str(part),path=str(drawing),
              policy=stamp,bindings=count,scan=data,native=first,chart=chart,reference=ref)
    path=FAMILIES/(key+'.json')
    temp=FAMILIES/(uuid4().hex+'.tmp')
    with temp.open('x',encoding='utf8') as f:
        json.dump(dict(body=body,checksum=identity(body)),f,ensure_ascii=False,allow_nan=False)
    os.replace(temp,path)
    return dict(bindings=count,record=str(path),model_digest=source,drawing_digest=key)


def lookup(drawing):
    if not drawing:return
    path=Path(drawing).resolve(strict=True)
    key=digest(path)
    record=FAMILIES/(key+'.json')
    if not record.is_file():return
    envelope=json.loads(record.read_text('utf8'))
    body=envelope.get('body',{})
    ensure(envelope.get('checksum')==identity(body),'核准记录内容已变，请重新登记')
    if (body.get('schema')!=1 or path!=Path(body['path']) or key!=body['drawing']
            or body['policy']!=policy()):return
    original=Path(body['part'])
    if not original.is_file() or digest(original)!=body['model']:return
    ensure(body['native']['model']['sha256']==body['model'] and
           len(body['native']['records'])==body['bindings'] and
           reference(body['scan'],body['native'])==body['reference'],'登记中的视图或挂接数量不符')
    return body
