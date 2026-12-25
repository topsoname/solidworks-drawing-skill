"""本地夹具工艺检查点。先作自动决策，再把剩余问题按工序归并。"""
import json,hashlib,os,tempfile
from pathlib import Path
from collections import Counter
from math import dist
import factory_profile as fp
import factory_holes as holes
import factory_datum as datum
from fixture_sheet import require

def read(path):return json.loads(Path(path).read_text('utf-8-sig'))
def key(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def save(path,value):
    path=Path(path);path.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf8',dir=path.parent,delete=False) as f:
        json.dump(value,f,ensure_ascii=False,indent=2)
        t=f.name
    os.replace(t,path)

def analyze(model,scene,policy,*,decisions=None,plan=None,table=None,locations=None,return_pack=False):
    """Both production and review consume the same model-first plan. No approval by silence."""
    if not isinstance(model,dict):model=vars(model)
    require(model['config'] and model['config']==policy['config'],'加工配置与已确认配置不一致')
    require(policy['family'] in ('plate','stand','block'),'未知工艺类别')
    if policy['family']=='plate':require(policy.get('table') in scene['G'],'底板孔表投影待明确')
    roles=dict(policy.get('roles',{}))
    pack=holes.visible(model,scene,table=policy.get('table'),preferred=policy.get('preferred',()),
                      roles=roles,excluded=policy.get('sections',()),table_origin=policy.get('table_origin','LL'))
    result={'verified':0,'groups':[],'issues':list(pack['issues'])}
    signature=key([model.get('config'),model['faces'],model['wizards'],model['bores'],model.get('pattern_parents'),model.get('native_fits'),policy])
    applied=[]
    for point in pack['issues']:
        if point['code']!='purpose':continue
        token=key([signature,point['code'],sorted(point['faces'])])
        point['id']=token
        action=(decisions or {}).get(token)
        if not action:continue
        require(action.get('evidence','').strip() and action.get('choice')in point['choices'],'工艺判断缺依据')
        for i in point['faces']:roles[str(i)]=action['choice']
        applied.append(token)
    if applied:
        pack=holes.visible(model,scene,table=policy.get('table'),preferred=policy.get('preferred',()),
                           roles=roles,excluded=policy.get('sections',()),table_origin=policy.get('table_origin','LL'))
        result['issues']=list(pack['issues'])
    active=any(p['code']=='purpose' for p in pack['issues'])
    if plan is not None:
        result=holes.audit(pack,plan,table)
        if active:
            pending={f for p in pack['issues'] if p['code']=='purpose' for f in p['faces']}
            result['issues']=[p for p in result['issues']if p['code']!='callout' or not pending.intersection(p['faces'])]
        result['issues'].extend(layout_points(scene,plan,pack))
        if plan.get('err'):result['issues'].append(dict(code='native',problem='有原生对象未创建成功',evidence=plan['err']))
        if locations:
            try:
                by={}
                for h in pack['located']:by.setdefault(h['view'],[]).append(h['rim'])
                for k,ids in policy.get('outer_centers',{}).items():
                    for j in ids:
                        require(j not in by.get(k,()),'外形凸台与孔口重复分类')
                        by.setdefault(k,[]).append(j)
                result['station']=datum.verify(scene,plan['done'],locations,model['span'],by)
            except ValueError as ex:result['issues'].append(dict(code='datum',problem=str(ex)))
        if len(pack['operations'])!=result['verified'] and not result['issues']:
            result['issues'].append(dict(code='coverage',problem='实体与标注数不一致'))
    for step in result['issues']:
        if step['code']=='purpose':step['id']=key([signature,step['code'],sorted(step['faces'])])
        else:step.setdefault('id',key([signature,step]))
        if 'view'not in step and step.get('faces'):
            idx=set(step['faces'])
            options=[(k,int(r)) for k,faces in scene['A'].items() for r,pair in faces.items()
                     if idx.intersection(pair)and str(r)in scene['G'][k]and scene['G'][k][str(r)][1]=='c']
            if options:step.update(view=options[0][0],rims=[options[0][1]])
    result.update(signature=signature,applied=applied,roles=roles,operations=len(pack['operations']),
                  auto=pack['auto'],point_exits=pack['point_exits'],located=len(pack['located']),proposed=pack['groups'])
    if 'datum' in pack:result['datum']=pack['datum']
    return (result,pack) if return_pack else result

def layout_points(scene,plan,pack):
    """Use actual native lines, not the label envelope. Suggest only edits to layout, never a value."""
    import factory_emit as fe
    marks={(k,q['n']):q for k,rows in plan['rows'].items() for q in rows}
    target={(g['view'],j)for g in pack['groups']if not g['table']for j in g['rims']}
    candidates=[]
    for e in plan['done']:
        k,n=e['k'],e['n']
        if e['kind'] not in ('d','hole') or (k,e['ref'][0])not in target:continue
        row=marks.get((k,n),{})
        if not row.get('line'):continue
        leader=row['line'][0];rim=e['ref'][0];gap=fe.clearance(scene,k,rim,leader)
        if gap>=.38:continue
        xy=fe.reroute(scene,k,rim,leader,e['xy'])
        candidates.append(dict(code='leader',view=k,name=n,rims=[rim],problem='箭头或引线与邻孔净空不足',
             gap=round(gap,3),move=xy,box=[min(leader[::2])-12,min(leader[1::2])-9,max(leader[::2])+12,max(leader[1::2])+9]))
    for q in fe.flag_arrows(plan,scene):
        if not any(p.get('view')==q['view'] and p.get('name')==q['name'] for p in candidates):
            candidates.append(q)
    return candidates

def ink_points(file,frame,display,table=()):
    from native_readability import NativeSheet,review
    native=NativeSheet(file,frame)
    result=review(native,display,table)
    marks=[]
    for view,name,kind,text,char in result['inspect']:
        ref=(table if view=='table'else display[view])[int(name)]
        x,y=ref[1:3];r=max(8,ref[4]*len(text)*.72)
        marks.append(dict(code='ink',name=name,view=view,problem='字形笔画与邻近对象疑似接触，核对原生显示',
                          text=text,index=char,box=[x-r,y-r,x+r,y+r]))
    return result['count'],marks

def shots(out,items,scene,image,frame):
    """Save native-resolution local evidence only for open points. Keep full sheet scale."""
    if not items or not image or not frame:return
    from PIL import Image
    from annotation_ink import NativeSheet
    q=NativeSheet(image,frame);a,b,dx,dy=q.proj
    with Image.open(image)as im:
        for item in items:
            k=item.get('view');v=scene['ex'].get(k)
            if not v and not item.get('box'):continue
            v=v or {}
            edges=[scene['G'][k][str(j)] for j in item.get('rims',()) if str(j)in scene['G'][k]]
            if item.get('box'):l,u,r,t=item['box']
            elif edges:
                s=v['mat'][12];halo=16
                l=min(z[2]-s*z[4]/2 for z in edges)-halo
                r=max(z[2]+s*z[4]/2 for z in edges)+halo
                u=min(z[3]-s*z[4]/2 for z in edges)-halo
                t=max(z[3]+s*z[4]/2 for z in edges)+halo
            else:l,u,r,t=v['outline']
            box=max(0,int(a*l+dx)),max(0,int(dy-b*t)),min(im.width,int(a*r+dx+1)),min(im.height,int(dy-b*u+1))
            require(box[2]>box[0]and box[3]>box[1],'检查点不在该图页内')
            file=Path(out)/('detail-'+item['id'][:16]+'.png')
            file.parent.mkdir(parents=True,exist_ok=True);im.crop(box).save(file)
            item.update(crop=str(file),native_view=v.get('name',k),region=[l,u,r,t])

def run(path,*,select=None,choice=None,evidence=None):
    path=Path(path).resolve();job=read(path)
    out=path.parent/(path.stem+'-check')
    def file(k):return (path.parent/job[k]).resolve() if job.get(k)else None
    def get(k):return read(file(k)) if file(k) else None
    events=out/'decisions.json'
    decisions=read(events) if events.is_file()else {}
    model,scene,policy=get('model'),get('scene'),job['policy']
    plan,table=get('plan'),get('table')
    def collect():
        return analyze(model,scene,policy,decisions=decisions,plan=plan,table=table,locations=job.get('locations'))
    state=collect()
    if select:
        issues=[u for u in state['issues'] if u['id']==select]
        require(len(issues)==1,'问题已处理，或输入和规则已经变化')
        one=issues[0]
        require(one['code']=='purpose'and choice in one['choices']and evidence and evidence.strip(),
                '几何、数值或关联错误必须回到原生对象修正，不允许用人工放行代替')
        decisions[select]={'choice':choice,'evidence':evidence.strip()}
        state=collect()
        require(select in state['applied'],'判断未生效')
        save(events,decisions)
    pending=state['issues']
    if file('display'):
        data=get('display')
        state['glyphs'],glyphs=ink_points(file('image'),job['frame'],data['texts'],get('cells') or ())
        for g in glyphs:g['id']=key([state['signature'],g])
        pending.extend(glyphs)
    shots(out,pending,scene,file('image'),job.get('frame'))
    save(out/'facts.json',state)
    save(out/'pending.json',pending)
    return dict(state='review' if pending else ('measured' if plan is not None else 'planned'),
            config=model['config'],operations=state['operations'],verified=state['verified'],
            auto=state['auto'],reviewed=len(state['applied']),pending=len(pending),points=pending,file=str(out/'facts.json'))

def repair_layout(read_native,move_mark,*,limit=4):
    """Use live caller-owned CAD. On a failed change, restore the same item and check the entire snapshot.
    read_native returns immutable data in a fresh dictionary. identity includes configuration, IDs,
    3D targets, links, values, status of unmodified marks and tolerances. No object may be created here.
    """
    from quality_loop import Review,Change,converge
    def inspect(frame):
        require(frame.get('identity')and frame.get('positions') and 'issues'in frame,'需读取完整关联和当前版面')
        problems=frame['issues']
        hard=frozenset((f['code'],f.get('view'),f.get('name'),tuple(f.get('faces',()))) for f in problems)
        risk=sum(f['code']not in ('leader','ink')for f in problems)
        count=sum(f['code']=='ink'for f in problems)
        return Review(key(frame['identity']),key(frame['positions']),hard,(risk,count,len(problems)),tuple(problems))
    def options(frame,review):
        for issue in review.remaining:
            k,n=issue.get('view'),issue.get('name')
            if issue.get('code')!='leader' or not issue.get('move') or n not in frame['positions'].get(k,{}):continue
            old=frame['positions'][k][n]
            if len(old)!=2:continue
            new=issue['move']
            if dist(old,new)<.01:continue
            yield Change('就近移开邻孔', (k,n,tuple(new)),
                         lambda k=k,n=n,xy=new:move_mark(k,n,xy),
                         lambda k=k,n=n,xy=old:move_mark(k,n,xy))
    return converge(read_native,inspect,options,limit=limit)
