"""Reuse only a verified, read-only inspection of this exact set of files."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
import json
import os

from drawing_delivery import identity
from drawing_copies import digest
from turret_delivery import BASE,HOST,INTEROP,ROOT,CONFIG

# Joint assembly and part inspections do not require a second CAD launch.
KINDS=('inspect','assembly')

def _path(x):
    return os.path.normcase(str(Path(x).resolve(strict=True)))

def _scope(action,request):
    if action not in KINDS:return None
    part=_path(request['part'])
    if Path(part).suffix.lower()!='.sldprt':return None
    if action=='inspect':return [1,action,part]
    doc=_path(request['document'])
    if Path(doc).suffix.lower()!='.sldasm':return None
    return [1,action,part,doc,request.get('instance') or None]

def _index(scope):
    return ROOT/'reports'/'sources'/(identity(scope)+'.json')

def _stable(path):
    path=Path(path)
    def stat():
        x=path.stat()
        return x.st_dev,x.st_ino,x.st_size,x.st_mtime_ns
    stamp=stat()
    value=digest(path)
    if stat()!=stamp:raise OSError('读取期间输入发生变化')
    return value

def _version(action):
    # Include the complete executable path and the inspection code, not other jobs.
    code={p.name:digest(p) for p in BASE.glob('*.py')}
    for f in (CONFIG,HOST,INTEROP):
        if f.is_file():code[str(f)]=_stable(f)
    if action=='inspect':
        from shop_rules import BOOK
        if BOOK.is_file():code['rules']=_stable(BOOK)
    return identity(code)

def _references(paths):
    unique=sorted(set(paths))
    for p in unique:
        if not Path(p).is_absolute() or Path(p).suffix.lower() not in ('.sldasm','.sldprt'):
            raise ValueError('存在未解析的外部引用')
    if len(unique)<=2:return {s:_stable(s) for s in unique}
    with ThreadPoolExecutor(max_workers=4)as pool:
        return dict(zip(unique,pool.map(_stable,unique)))

def capture(sw,action,request):
    """Before opening: resolve transitive dependencies, including subassemblies.
    An unresolved, missing or unsupported dependency only disables reuse.
    """
    try:
        scope=_scope(action,request)
        if not scope:return None
        parent=scope[2] if action=='inspect' else scope[3]
        requested={scope[2]}
        if action=='assembly':
            requested.update(_path(x['part']) for x in request.get('additional',()))
        paths=requested|{parent}
        expanded=set()
        for file in sorted(paths,key=lambda x:x!=parent):
            pairs=list(sw.GetDocumentDependencies2(file,True,False,False) or ())
            if len(pairs)%2:return None
            for path in pairs[1::2]:
                if not path or not Path(path).is_absolute():return None
                full=_path(path)
                paths.add(full)
                if file==parent:expanded.add(full)
            if action=='assembly' and file==parent:
                if not requested<=expanded:return None
                # Traverse=True already includes references of all loaded parts.
                break
        values=_references(paths)
        return dict(scope=scope,files=values,version=_version(action))
    except Exception:
        return None

def unchanged(manifest,component_paths=()):
    if not manifest:return False
    try:
        files=manifest['files']
        return (all(x and _path(x) in files for x in component_paths)
                and _references(files)==files)
    except (OSError,TypeError,KeyError,ValueError):return False

def register(path,report):
    meta=report.get('sources')
    if not meta:return
    dest=_index(meta['scope'])
    value=dict(file=path.name,digest=digest(path))
    dest.parent.mkdir(exist_ok=True,parents=True)
    temp=dest.with_name(uuid4().hex+'.tmp')
    try:
        with temp.open('x',encoding='utf8') as fp:json.dump(value,fp)
        os.replace(temp,dest)
    finally:
        if temp.is_file():temp.unlink()

def per_target(manifest,request):
    """Derive an individual scope only for a member of the captured assembly."""
    scope=_scope('assembly',request)
    if not scope or scope[3]!=manifest['scope'][3] or scope[2] not in manifest['files']:
        raise ValueError('配对目标不在已核实的装配源内')
    return dict(manifest,scope=scope)


def lookup_many(requests):
    """Same input hashes are verified once for this group of read-only requests."""
    checked={}
    return [lookup('assembly',request,_checked=checked) for request in requests]


def lookup(action,request,*,_checked=None):
    """No session, COM calls, or file writes on a hit."""
    try:
        scope=_scope(action,request)
        if not scope:return
        ref=_index(scope)
        if not ref.is_file():return
        key=json.loads(ref.read_text('utf-8'))
        name=key['file']
        if (not name.startswith(action+'-') or Path(name).name!=name or
                not name.endswith('.json')):return
        path=ROOT/'reports'/name
        if path.is_symlink():return
        blob=path.read_bytes()
        if sha256(blob).hexdigest()!=key['digest']:return
        report=json.loads(blob)
        meta=report['sources']
        if report['action']!=action or scope!=meta['scope']:return
        if report['model_digest']!=meta['files'][scope[2]]:return
        if action=='assembly':
            if report['assembly_digest']!=meta['files'][scope[3]]:return
            if scope[4] and report['evidence']['instance']!=scope[4]:return
        if _checked is None:
            if meta['version']!=_version(action) or not unchanged(meta):return
        else:
            if 'version' not in _checked:_checked['version']=_version(action)
            if meta['version']!=_checked['version']:return
            key=identity(meta['files'])
            if key not in _checked:_checked[key]=unchanged(meta)
            if not _checked[key]:return
        return path,report
    except (OSError,TypeError,ValueError,KeyError,AttributeError,IndexError):
        return
