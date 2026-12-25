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
MACHINING=('machining_effect','machining_basis','important_basis')
FACE_SETS=('machined','important','stock')


def load():
    if not BOOK.is_file():return dict(version=1,scopes={},parts={})
    value=json.loads(BOOK.read_text('utf-8-sig'))
    ensure(value.get('version')==1 and all(isinstance(value.get(k),dict)
           for k in ('scopes','parts')),'本机规则格式有误，保留原文件')
    return value


def missing(block):
    """Ask about the link first. Only a positive decision opens the other questions."""
    link=block.get('machining_link')
    keys=(MACHINING if link is True else ())+FIELDS
    todo=[] if type(link) is bool else ['machining_link']
    return todo+[k for k in keys if not isinstance(block.get(k),str) or not block[k].strip()]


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
    # A pre-upgrade answer remains available for completion, never for silent reuse.
    return dict(state=state,scope=scope,available=sorted(book['scopes']),rules=profile.get('rules',{}),
                missing=missing(profile.get('rules',{})),rule_key=token,
                case=saved if state=='resolved' else {},
                pending=saved if state!='resolved' else {},
                answer_missing=missing(saved.get('answer',{})))


def _merge(base,patch):
    result=dict(base)
    for key,value in patch.items():
        ensure(key in FIELDS+MACHINING+('machining_link','scope_note','exceptions'),'不支持的规则字段 '+key)
        if value is None:result.pop(key,None)
        elif key=='machining_link':
            ensure(type(value) is bool,'请明确标注是否随加工内容变化')
            result[key]=value
        else:
            ensure(isinstance(value,str) and value.strip(),'规则应有明确内容或用 null 删除')
            result[key]=value.strip()
    if result.get('machining_link') is not True:
        ensure(not any(patch.get(k) for k in MACHINING),'先确认标注与加工有关，才记录加工识别规则')
        for key in MACHINING:result.pop(key,None)
    return result


def _face_sets(targets,answer):
    """Only use confirmed local keys. A face outside the lists is unclassified."""
    groups={}
    for k in FACE_SETS:
        values=targets.get(k,[])
        ensure(isinstance(values,list) and all(isinstance(v,str) and v.strip() for v in values),
               '加工分类应使用本件面键列表')
        groups[k]=set(values)
    ensure(answer.get('machining_link') is True or not any(groups.values()),
           '与加工无关时请移除本件加工分类')
    ensure(groups['important'] <= groups['machined'],'重要加工面应属于本件加工面')
    ensure(groups['stock'].isdisjoint(groups['machined']),'同一面被同时列为毛坯和加工面')
    uses=targets.get('machining_uses',[])
    ensure(isinstance(uses,list) and all(k in ('location','holes','finish') for k in uses),
           '加工分类的作用范围无效')
    ensure(not uses or answer.get('machining_link') is True,'与加工无关时请移除作用范围')
    return groups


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
    ensure(isinstance(answer,dict),'本件答案应为按项目填写的对象')
    ensure(not missing(answer),'本件答案缺少 '+', '.join(missing(answer)))
    answer=_merge({},answer)
    ensure(isinstance(packet.get('config'),str) and packet['config'].strip(),'请指定实际配置')
    if derived:
        ensure(not packet.get('rules') and profile.get('usable') and
               packet.get('rule_key')==identity(profile) and not missing(profile.get('rules',{})),
               '规则未确认、已修改或尚未覆盖全部项目')
        ensure(answer['machining_link']==profile['rules']['machining_link'],
               '本件加工关联与所选范围不一致，需单独确认')
    if 'rules' in packet:
        ensure(approved and isinstance(packet['rules'],dict),'仅用户认可后可修改适用规则')
        rules=_merge(profile.get('rules',{}),packet['rules'])
        profile=dict(rules=rules,usable=not missing(rules))
        book['scopes'][scope]=profile
    targets=packet.get('targets',{})
    ensure(isinstance(targets,dict) and set(targets)<=(set(FACE_SETS)|{'order','faces','ra','actions','machining_uses'}),
           '只允许本件实体、加工分类、顺序、粗糙度和原生标注操作')
    _face_sets(targets,answer)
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
    groups=_face_sets(targets,case['answer'])
    ids={k:{resolve(token) for token in tokens} for k,tokens in groups.items()}
    uses=tuple(targets.get('machining_uses',()))
    for face in scan.faces:
        j=face['j']
        face['shop_uses']=uses
        face['shop_machined']=j in ids['machined']
        face['shop_important']=j in ids['important']
        face['shop_stock']=j in ids['stock']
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


def brief(api,part,section=None):
    """Read the source in isolation. No drawing, dimension, note or save operation."""
    from turret_scan import scan_model
    from process_taper_stage import rims
    from process_chamfer_scan import external_rims
    from process_ring_trace import traces
    from process_sheet_native import native
    from process_blank_scan import contours
    from process_facets import facets
    from process_section_trace import rings
    from process_flange_scan import traces as axial_trims
    from process_flat_trace import trace as end_flat
    from process_cross_trace import traces as crossed
    from turret_production import feature_work
    from turret_fixture import from_geometry
    before=digest(part)
    doc=api.work_open(part,True)
    try:
        scan=scan_model(doc,api.call,api.vector)
        ph,ledger,issues=feature_work(scan)
        hint=from_geometry(vars(scan),filename=part.name)
        faces=[dict(f,key=face_key(f)) for f in scan.faces]
        result=dict(model_digest=before,config=scan.config,faces=faces,wizards=scan.wizards,
                    solid_count=len(doc.GetBodies2(0,False) or ()),
                    holes=ph['holes'],inventory=ledger['summary'],issues=issues,
                    example_fixture_candidate=hint,rule_state=status(model=part,config=scan.config),
                    **rims(doc,scan,api),**external_rims(doc,scan,api),**traces(doc,scan,api),
                    **end_flat(doc,scan,api),**rings(doc,scan,api),
                    **native(api,doc),**contours(doc,scan,api),**facets(doc,scan,api),
                    **crossed(doc,scan,api),**axial_trims(doc,scan,api))
        if isinstance(section,dict) and section.get('section')=='keyseat':
            from process_keyseat_native import prove
            result['native_section']=prove(api,doc,scan,result,section)
        elif isinstance(section,dict) and section.get('section')=='channel':
            from process_channel_native import prove
            result['native_section']=prove(api,doc,scan,result,section)
        elif section is not None:
            from process_section_native import prove
            result['native_section']=prove(api,doc,result,section)
        return result
    finally:
        api.sw.CloseDoc(doc.GetTitle)
        ensure(before==digest(part),'分析期间源文件发生变化')
