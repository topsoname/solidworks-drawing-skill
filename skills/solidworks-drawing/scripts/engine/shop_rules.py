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


def status(scope=None,model=None,config=None,*,model_stamp=None):
    """Only explicit scopes are eligible for reuse. Do not borrow a different shop's defaults."""
    book=load()
    profile=book['scopes'].get(scope,{}) if scope else {}
    token=identity(profile)
    saved=book['parts'].get(model_stamp or digest(model),{}) if model else {}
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
        ensure(key in FIELDS+MACHINING+('machining_link','scope_note','exceptions','angle_standard'),'不支持的规则字段 '+key)
        if value is None:result.pop(key,None)
        elif key=='angle_standard':
            from angular_text import select_standard
            result[key]=select_standard(value)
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
    if 'angle_standard' in profile.get('rules',{}):
        preferred=profile['rules']['angle_standard']
        ensure(not derived or answer.get('angle_standard',preferred)==preferred,
               '推导结果不能覆盖已确认的角度标注制式')
        answer.setdefault('angle_standard',preferred)
    targets=packet.get('targets',{})
    ensure(isinstance(targets,dict) and set(targets)<=(set(FACE_SETS)|{'order','faces','ra','actions','machining_uses','surface_standard','half_section'}),
           '只允许本件实体、加工分类、顺序、粗糙度和原生标注操作')
    _face_sets(targets,answer)
    if 'half_section' in targets:
        from half_sections import choice
        choice(targets['half_section'])
    if 'surface_standard' in targets:
        from surface_process import GB131
        ensure(targets['surface_standard']==GB131,'未知表面结构标准，需先确认版本和实施范围')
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
    if 'surface_standard' in targets:profile['surface_standard']=targets['surface_standard']
    if 'angle_standard' in case['answer']:profile['angle_standard']=case['answer']['angle_standard']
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


def brief_geometry(scan,part,before,*,analysis=None):
    """The assembly already contains the target's active configuration and face table."""
    from turret_scene import raw
    from turret_production import feature_work
    from turret_fixture import from_geometry
    from drawing_triage import build
    snap=raw(scan)
    inventory=feature_work(snap)
    ph,ledger,issues=inventory
    fixture=(analysis or {}).get('fixture')
    if fixture is None:fixture=from_geometry(snap,filename=part.name)
    cfg=snap['config']
    state=status(model=part,config=cfg,model_stamp=before)
    review=[['装配',v] for v in (analysis or {}).get('review',())]
    if not fixture.get('complete') and not state['case'].get('targets',{}).get('order'):
        review.append(fixture.get('reason') or '核实本件检具基准')
    walls={f['j']:f for f in snap['faces']}
    keys={i:face_key(f) for i,f in walls.items()}
    from keyways import suggestions as keyways
    seats=keyways(snap['faces'],snap.get('bores',{}),keys)
    from fit_standard import review_items
    from geometric_frames import review_items as inspect_frames
    actions=state['case'].get('targets',{}).get('actions',())
    review.extend(review_items(actions,walls,keys,seats))
    from keyway_standard import review_items as inspect_seats
    review.extend(inspect_seats(actions,seats))
    review.extend(inspect_frames(actions))
    from standard_editions import review as editions, alerts
    standards=editions(dict(case=state['case'],rules=state['rules']))
    review.extend(alerts(standards))
    queue=build(inventory,dict(issues=issues,fixture=fixture),model=before,config=cfg,
                stage='inspect',extra=review)
    from turning import list_lands
    common=dict(model_digest=before,config=cfg,holes=ph['holes'],
        outer_lands=list_lands(snap['faces'],face_key),
        solid_profiles=ph.get('solid_profiles',[]),inventory=ledger['summary'],issues=issues,
        rings=ledger['rings'],example_fixture_candidate=fixture,ai_review=queue)
    from bore_recesses import suggestions as recesses
    common['internal_recesses']=list(recesses(ph.get('internal_recesses',()),keys))
    from round_pockets import suggestions as pockets
    common['round_pockets']=pockets(ph.get('round_pockets',()),keys)
    from solid_series import suggestions
    common['solid_series']=suggestions(common['solid_profiles'],walls,keys)
    from bore_pitch import suggestions as circles
    common['solid_circles']=circles(common['solid_profiles'],walls,keys)
    from half_sections import candidates
    common['symmetry_candidates']=candidates(snap['faces'])
    from taper_geometry import suggestions as tapers
    common['tapers']=tapers(snap['faces'],face_key)
    if standards:common['standards']=standards
    common['keyways']=seats
    from shaft_flats import suggestions as flats
    common['shaft_flats']=flats(scan,keys)
    from shaft_eccentric import suggestions as eccentric
    common['shaft_offsets']=list(eccentric(scan.faces,keys))
    from round_sections import suggestions as split_lands
    common['interrupted_lands']=list(split_lands(walls,keys))
    from slot_features import find, suggestions as slot_hints
    from opening_sections import suggestions as openings
    slots=find(walls,snap.get('bores',{}))
    common['rounded_slots']=slot_hints(slots,keys)
    from radius_surfaces import suggestions as radii
    skip={j for s in slots if len(s['ends'])>1 for j in s['ends']}
    skip.update(j for h in common['solid_profiles'] for j in h['faces'])
    common['radius_candidates']=radii(walls,keys,skip)
    common.update(openings(walls,slots,keys,native=True,symmetry=common['symmetry_candidates']))
    if analysis is not None:
        # No second face table and no mutable rule state in assembly evidence.
        common['face_keys']={str(f['j']):face_key(f) for f in snap['faces']}
        common['shaft_interfaces']=[dict(q,key=common['face_keys'][str(q['face'])])
                                    for q in analysis.get('shaft_interfaces',())]
    else:
        common.update(faces=[dict(f,key=face_key(f)) for f in snap['faces']],
                      wizards=snap['wizards'],rule_state=state)
    return common


def brief(api,part):
    """Read the source in isolation. No drawing, dimension, note or save operation."""
    from turret_scan import scan_model
    before=digest(part)
    doc=api.work_open(part,True)
    try:
        return brief_geometry(scan_model(doc,api.call,api.vector),part,before)
    finally:
        api.sw.CloseDoc(doc.GetTitle)
        ensure(before==digest(part),'分析期间源文件发生变化')
