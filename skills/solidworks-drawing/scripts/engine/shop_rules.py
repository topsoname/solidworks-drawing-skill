"""Local, scope-specific design rules. No company profile is shipped."""
import json
import os
from pathlib import Path
from uuid import uuid4

from drawing_copies import digest
from drawing_delivery import ensure, identity
from turret_delivery import ROOT

BOOK=ROOT/'rules.json'
FIELDS=('datum','fit','geometry','position','roughness')


def load():
    if not BOOK.is_file():return dict(version=1,scopes={},parts={})
    value=json.loads(BOOK.read_text('utf-8-sig'))
    ensure(value.get('version')==1 and all(isinstance(value.get(k),dict)
           for k in ('scopes','parts')),'本机规则格式有误，保留原文件')
    return value


def missing(block):
    return [k for k in FIELDS if not isinstance(block.get(k),str) or not block[k].strip()]


def status(scope=None,model=None,config=None):
    """Only explicit scopes are eligible for reuse. Do not borrow a different shop's defaults."""
    book=load()
    profile=book['scopes'].get(scope,{}) if scope else {}
    token=identity(profile)
    saved=book['parts'].get(digest(model),{}) if model else {}
    if ((scope and saved.get('scope')!=scope) or (config and saved.get('config')!=config)
            or saved.get('rule_key')!=identity(book['scopes'].get(saved.get('scope'),{}))):
        saved={}
    if saved and not scope:
        scope=saved.get('scope')
        profile=book['scopes'].get(scope,{})
        token=identity(profile)
    if saved and not missing(saved.get('answer',{})):
        state='resolved'
    elif profile.get('usable') and not missing(profile.get('rules',{})):
        state='derive_from_rules'
    else:
        state='ask_first'
    return dict(state=state,scope=scope,available=sorted(book['scopes']),rules=profile.get('rules',{}),
                missing=missing(profile.get('rules',{})),rule_key=token,case=saved)


def _merge(base,patch):
    result=dict(base)
    for key,value in patch.items():
        ensure(key in FIELDS+('scope_note','exceptions'),'不支持的规则字段 '+key)
        if value is None:result.pop(key,None)
        else:
            ensure(isinstance(value,str) and value.strip(),'规则应有明确内容或用 null 删除')
            result[key]=value.strip()
    return result


def save(scope,model,packet,*,approved=False,derived=False):
    """Call after an actual decision. Never convert a first suggestion into an approval."""
    ensure(bool(scope and scope.strip()),'请指定适用范围')
    ensure(bool(approved)!=bool(derived),'首次确认与同类推导须分开')
    ensure(set(packet)<={'rules','answer','config','targets','rule_key'},'未知字段')
    model=Path(model).resolve(strict=True)
    ensure(model.suffix.lower()=='.sldprt','请指定实际零件')
    stamp=digest(BOOK) if BOOK.is_file() else None
    book=load()
    profile=book['scopes'].get(scope,{})
    answer=packet.get('answer',{})
    ensure(not missing(answer),'本件答案缺少 '+', '.join(missing(answer)))
    _merge({},answer)
    ensure(isinstance(packet.get('config'),str) and packet['config'].strip(),'请指定实际配置')
    if derived:
        ensure(not packet.get('rules') and profile.get('usable') and
               packet.get('rule_key')==identity(profile) and not missing(profile.get('rules',{})),
               '规则未确认、已修改或尚未覆盖全部项目')
    if 'rules' in packet:
        ensure(approved and isinstance(packet['rules'],dict),'仅用户认可后可修改适用规则')
        rules=_merge(profile.get('rules',{}),packet['rules'])
        profile=dict(rules=rules,usable=not missing(rules))
        book['scopes'][scope]=profile
    targets=packet.get('targets',{})
    ensure(isinstance(targets,dict) and set(targets)<={'order','faces','ra','actions'},
           '只允许本件实体、顺序、粗糙度和原生标注操作')
    book['parts'][digest(model)]=dict(scope=scope,config=packet['config'],answer=answer,
        targets=targets,rule_key=identity(profile),source='confirmed' if approved else 'derived')
    ROOT.mkdir(parents=True,exist_ok=True)
    tmp=ROOT/('rules-'+uuid4().hex+'.tmp')
    try:
        with tmp.open('x',encoding='utf8') as f:
            json.dump(book,f,ensure_ascii=False,indent=2,allow_nan=False)
            f.write('\n')
        ensure((digest(BOOK) if BOOK.is_file() else None)==stamp,'规则已由其他会话更新，请先重新读取')
        os.replace(tmp,BOOK)
    finally:
        if tmp.is_file():tmp.unlink()
    return status(scope,model,packet['config'])


def face_key(f):
    """A match must be unique in the same model and active configuration."""
    return identity([f['code'],f.get('props'),f.get('ft'),f.get('rev')])


def attach(profile,scan,case):
    if not case:return
    ensure(scan.config==case['config'],'当前配置与已确认的答案不同')
    names={}
    for face in scan.faces:names.setdefault(face_key(face),[]).append(face['j'])
    def resolve(token):
        matches=names.get(token,[])
        ensure(len(matches)==1,'本件目标面已改变或不唯一，请重新定位')
        return matches[0]
    targets=case.get('targets',{})
    if 'ra' in targets:
        profile['ra']={resolve(k):str(v) for k,v in targets['ra'].items()}
    # A user's fixture replaces the example even when its labels differ.
    # Text-only answers stay visible for the agent; never manufacture a face ID.
    faces={name:[resolve(token) for token in keys] for name,keys in targets.get('faces',{}).items()}
    order=targets.get('order',[])
    complete=bool(faces and order and all(faces.values()) and all(
        item in faces or all(q in faces for q in item.split('-')) for item in order))
    profile['shop_fixture']=dict(faces=faces,order=order,complete=complete,
        source='user_rules',reason='按用户装夹规则核实基准要素，不能套用示例内挡肩',
        description=case['answer']['datum'])
    profile['answer']=case['answer']
    profile['actions']=targets.get('actions',[])


def brief(api,part):
    """Read the source in isolation. No drawing, dimension, note or save operation."""
    from turret_scan import scan_model
    from turret_production import feature_work
    from turret_fixture import from_geometry
    before=digest(part)
    doc=api.work_open(part,True)
    try:
        scan=scan_model(doc,api.call,api.vector)
        ph,ledger,issues=feature_work(scan)
        hint=from_geometry(vars(scan),filename=part.name)
        faces=[dict(f,key=face_key(f)) for f in scan.faces]
        return dict(model_digest=before,config=scan.config,faces=faces,wizards=scan.wizards,
                    holes=ph['holes'],inventory=ledger['summary'],issues=issues,
                    example_fixture_candidate=hint,rule_state=status(model=part,config=scan.config))
    finally:
        api.sw.CloseDoc(doc.GetTitle)
        ensure(before==digest(part),'分析期间源文件发生变化')
