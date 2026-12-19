"""同族件直接复用已校核的原生图。无登记依据不转移旧件工艺和基准。"""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import json
import re

from drawing_delivery import ensure
from turret_verify import compare,_key
from drawing_copies import digest
from smart_dimensions import normalize,DEPTH,DIA
from turret_engine import num

from turret_delivery import OPTIONS

def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def sig(f):
    def rounded(params,n=4):
        return tuple(round(float(v),n)or 0. for v in params or ())
    kind,area,box=f['code']
    color=tuple(f.get('fc')or())
    # 保持所有颜色，未经当前使用者确认的分色差异不自动等同。
    return (kind,f['ft'],round(area,3),rounded(box,3),rounded(f.get('props'),3),bool(f.get('rev')),
            color,tuple(f.get('ftc')or()))


def _bound(f,delta,w):
    """沿钻孔轴归一化锥尖和柱壁。其他方向、起算面及加工颜色不得变化。"""
    from math import pi
    t,area,bb=f['code']
    props=list(f['props'])
    out=dict(f)
    axis=next((j for j in range(3)if abs(abs(props[j+3])-1000.)<.001),None)
    if axis is None or abs(props[6]*2-w['HoleDiameter'])>.001:return None
    bb=list(bb)
    if t==4002:
        if abs(area-pi*w['HoleDiameter']*w['HoleDepth'])>.005:return None
        if abs(bb[axis+3]-bb[axis]-w['HoleDepth'])>.0003:return None
        near=axis if abs(bb[axis]-props[axis])<.0003 else axis+3
        if abs(bb[near]-props[axis])>.0003:return None
        other=2*axis+3-near
        direction=1 if near==axis else -1
        bb[other]-=direction*delta
        area-=pi*w['HoleDiameter']*delta
    elif t==4003:
        d=delta*props[axis+3]/1000.
        props[axis]-=d
        bb[axis]-=d
        bb[axis+3]-=d
    else:return None
    out.update(code=[t,area,bb],props=props)
    return out


def _drill(w):
    if not w.get('ThreadDepth'):return w
    return dict(w,HoleDiameter=w['TapDrillDiameter'],HoleDepth=w['TapDrillDepth'])


def _feature_change(a,b,keys):
    if a.get('EndCondition')!=0:return
    thread=bool(a.get('ThreadDepth'))
    if thread:
        if (a.get('Type')!=46 or a['ThreadEndCondition']!=0 or
            not re.fullmatch(r'M\d+(\.\d+)?',a.get('FastenerSize',''))):return
        if keys!={'TapDrillDepth'}:return
        if not (a['ThreadDepth']<=a['TapDrillDepth'] and b['ThreadDepth']<=b['TapDrillDepth']):return
    elif keys!={'HoleDepth'}:return
    x,y=_drill(a),_drill(b)
    if not (x.get('HoleDiameter') and y.get('HoleDepth',0)>0 and x.get('HoleDepth',0)>0):return
    return y['HoleDepth']-x['HoleDepth']


def _size_change(desc,a,b):
    x,y=_drill(a),_drill(b)
    fields=''.join(desc.get('fields',())).lower()
    variable='<hw-tapdrldepth>' if a.get('ThreadDepth')else '<hw-depth>'
    diameter='<hw-tapdrldia>' if a.get('ThreadDepth')else '<hw-diam>'
    if fields.count(variable)!=1 or fields.count(diameter)!=1:return
    if a.get('ThreadDepth') and '<hw-threaddepth>' not in fields:return
    before=DIA+num(x['HoleDiameter'])+DEPTH+num(x['HoleDepth'])
    after=DIA+num(y['HoleDiameter'])+DEPTH+num(y['HoleDepth'])
    if desc['text'].count(before)!=1:return
    if len(after)>len(before):return  # 不挤入未验证的文字空间，交由新件排版处理。
    return desc['text'].replace(before,after)


def adapt(old,new,original_wizards,current_wizards,reference):
    """用实体及成孔轮廓核对同系列变更。匹配几何而不依赖面、边或特征枚举顺序。"""
    if len(old)!=len(new):return
    left={w['feature']:w for w in original_wizards}
    right={w['feature']:w for w in current_wizards}
    if len(left)!=len(original_wizards) or len(right)!=len(current_wizards) or left.keys()!=right.keys():return
    changed={}
    adjusted=list(new)
    for name,a in left.items():
        b=right[name]
        if len(a['codes'])!=len(b['codes']):return
        keys={key for key in set(a)|set(b)if key!='codes'and a.get(key)!=b.get(key)}
        if not keys:continue
        diff=_feature_change(a,b,keys)
        if diff is None or abs(diff)<.0001:return
        if (len(set(b['codes']))!=len(b['codes'])or
            any(i<0 or i>=len(new) for i in b['codes'])):return
        types=Counter(new[i]['code'][0]for i in b['codes'])
        if types[4002]<1 or types[4002]!=types[4003] or len(types)!=2:return
        for i in b['codes']:
            if new[i]['ft']!=name:return
            f=_bound(new[i],diff,_drill(b))
            if not f:return
            adjusted[i]=f
        changed[name]=(a,b)
    if Counter(map(sig,old))!=Counter(map(sig,adjusted)):return
    for name,w in left.items():
        was,now=w['codes'],right[name]['codes']
        if any(type(i)!=int or not 0<=i<len(old) for i in [*was,*now]):return
        if Counter(sig(old[i])for i in was)!=Counter(sig(adjusted[i])for i in now):return
    replacements={}
    for name,(a,b)in changed.items():
        found=[]
        for obj in reference['records']:
            if not obj.get('hole'):continue
            hit=any(t[0]=='edge' and set(t[2])&set(a['codes']) for t in obj['targets'])
            if not hit:continue
            expected=_size_change(obj.get('diameter',{}),a,b)
            if not expected:return
            key=obj['view'],obj['name']
            if key in replacements:return
            replacements[key]=expected
            found.append(key)
        if not found:return
    return dict(expected=replacements,changes={k:[_drill(a)['HoleDepth'],_drill(b)['HoleDepth']]
                                               for k,(a,b)in changed.items()})


def _aliases(old,current,wiz,live):
    """特征改名或重排时，用整组模型面和孔向导定义做双向匹配，拒绝歧义。"""
    def grouped(items):
        result={}
        for f in items:result.setdefault(f['ft'],[]).append(f)
        return result
    a,b=grouped(old),grouped(current)
    w={x['feature']:x for x in wiz}
    v={x['feature']:x for x in live}
    if set(a)==set(b) and set(w)==set(v):return current,live
    if len(a)!=len(b) or len(w)!=len(v):return
    def key(fs,tool,canonical):
        profile=tuple(sorted((name,x)for name,x in (tool or {}).items()
                             if name not in ('feature','codes','HoleDepth','TapDrillDepth')))
        shape=[]
        for f in fs:
            t=f['code'][0]
            if tool and (tool.get('HoleDepth') or tool.get('TapDrillDepth')) and t==4002:
                shape.append((t,tuple(f['props']),bool(f['rev'])))
            elif not tool or t!=4003:
                shape.append(sig(dict(f,ft=canonical)))
        return profile,sorted(shape,key=str)
    mapping={}
    remaining=set(a)
    for name,ff in b.items():
        if name in a:
            mapping[name]=name
            remaining.remove(name)
    for name,ff in b.items():
        if name in mapping:continue
        matches=[k for k in remaining if len(a[k])==len(ff) and
                 (name in v)==(k in w) and
                 key(ff,v.get(name),k)==key(a[k],w.get(k),k)]
        if len(matches)!=1:return
        canonical=matches[0]
        mapping[name]=canonical
        remaining.remove(canonical)
    if remaining:return
    # 另一特征加工到同一孔壁时，向导可以没有独占面，须按实际成形面和全部参数匹配。
    def witness(row,records,aliases):
        params=tuple(sorted((k,x)for k,x in row.items()if k not in ('feature','codes')))
        if not row['codes'] or any(i<0 or i>=len(records)for i in row['codes']):return
        geom=[sig(dict(records[i],ft=aliases.get(records[i]['ft'],records[i]['ft'])))for i in row['codes']]
        return params,sorted(geom,key=str)
    extra=set(w)-set(mapping.values())
    for name in set(v)-set(mapping):
        fingerprint=witness(v[name],current,mapping)
        candidates=[k for k in extra if fingerprint and fingerprint==witness(w[k],old,{})]
        if len(candidates)!=1:return
        mapping[name]=candidates[0]
        extra.remove(candidates[0])
    if extra or {mapping.get(n,n)for n in v}!=set(w):return
    return [dict(f,ft=mapping[f['ft']])for f in current],[dict(j,feature=mapping.get(j['feature'],j['feature']))for j in live]


def approved_recipe(scan,drawing=None):
    from family_registration import lookup
    assets=lookup(drawing)
    if assets is None or scan.config!=assets['scan']['config']:return
    source=Path(assets['path'])
    original=Path(assets['part'])
    baseline=assets['native']
    ref=assets['reference']
    chart=assets['chart']
    old=assets['scan']['faces']
    orig=assets['scan']['wizards']
    aliases=_aliases(old,scan.faces,orig,scan.wizards)
    if aliases is None:return
    faces,current=aliases
    motions=[]
    delta=adapt(old,faces,orig,current,ref)
    if delta is None:
        from turret_radial import align
        faces,motions=align(old,faces,orig,current,ref,baseline,chart)
        if not motions:return
        delta=adapt(old,faces,orig,current,ref)
        if delta is None:return
    edits=[]
    for name,(before,after)in delta['changes'].items():
        for face in faces:
            if face['ft']!=name:continue
            expected=_bound(face,after-before,_drill(next(w for w in current if w['feature']==name)))
            match=[f for f in old if sig(f)==sig(expected)]
            if len(match)!=1:return
            edits.append((match[0],face))
    for info in motions:delta['changes'][info['name']+' 孔中心距']=info['radii']
    return dict(source=source,model=original,reference=ref,native=baseline,
                chart=chart,faces=edits,motions=motions,**delta)


def _reproject(target,edits):
    """孔口中心、入口边和圆径固定，只改动已经由三维实测确认的孔壁面积和轴向范围。"""
    if target[0]=='edge':
        for adj in target[2]:_reproject(adj,edits)
        target[2].sort(key=_key)
    elif target[0]=='face' and target[1] in (4002,4003):
        for old,new in edits:
            kind,area,bb=old['code']
            if kind!=target[1] or abs(area-target[2])>.0006:continue
            if max(abs(a-b)for a,b in zip(bb,target[3]))>.0006:continue
            if max(abs(a-b*1000)for a,b in zip(old['props'],target[4]))>.0001:continue
            # 平移钻尖而不降低原生参数的精度。
            target[2]=round(new['code'][1],3)
            target[3]=[round(x+v-u,3) or 0. for x,v,u in zip(target[3],new['code'][2],bb)]
            target[4]=[round(x+(v-u)/1000,9) or 0. for x,v,u in zip(target[4],new['props'],old['props'])]
            break


def _title(expected,actual):
    # Only owner-designated, linked properties may change. All other title
    # text, layout and visible technical requirements must match the baseline.
    for key,rule in OPTIONS.get('title_fields',{}).items():
        ensure(rule in ('fixed','variable','positive'),'未知属性策略 '+key)
        linked='$PRPSHEET:"'+key+'"'
        def match(rows):
            hits=[t for t in rows if not t['view'] and t['kind']==6 and
                  (t.get('linked') or '').strip()==linked]
            ensure(len(hits)==1,'属性缺失或重名 '+key)
            text=hits[0]['text']
            ensure(text and text.strip() and '$' not in text and '#' not in text,'属性未解析 '+key)
            return hits[0]
        src,dst=match(expected),match(actual)
        if rule=='positive':
            ensure(re.fullmatch(r'\d+(\.\d+)?',dst['text']) and float(dst['text'])>0,'属性非正数 '+key)
        if rule!='fixed':src['text']=dst['text']



def quality(recipe,snapshot):
    """从双重验证的原生记录推导本件应有的读数。只放行模型证明过的变化。"""
    ref=recipe['reference']
    old=deepcopy(recipe['native'])
    names={v['name']:k for k,v in recipe['chart']['views'].items()}
    ensure(all(names.get(v[0])==k for k,v in ref['views'].items()),'关联视图与布局不一致')
    ensure(set(names)==set(old['views']) and len(old['records'])==len(ref['records']),'基准图不完整')
    expected=recipe.get('expected',{})
    seen=set()
    old['model']=dict(snapshot['model'])
    _title(old['auxiliary'],snapshot['auxiliary'])
    for row in old['records']+old['auxiliary']:
        for target in row['targets']:_reproject(target,recipe.get('faces',[]))
        row['targets'].sort(key=_key)
        if row['kind']!=4:continue
        key=names[row['view']],row['name']
        d=row['dimension']
        if d['tolerance']['type']in (2,4,8):
            ensure(d['tolerance'].get('follow') and len({z[1]for z in row['text']})==1,'公差字号不一致')
        if key not in expected:continue
        updated=expected[key]
        ensure(d['hole'] and any(v in d['fields'][4].lower() for v in ('<hw-depth>','<hw-tapdrldepth>'))
               and DEPTH in updated,'孔深不是由孔向导驱动')
        indices=[i+1 for i,t in enumerate(row['text']) if t[0]==DEPTH]
        index=indices[-1]
        value=updated.split(DEPTH)[-1]
        before=DEPTH+row['text'][index][0]
        ensure(d['fields'][0].endswith(before),'只更新指定钻孔的深度字段')
        d['fields'][0]=d['fields'][0][:-len(before)]+DEPTH+value
        row['text'][index][0]=value
        ensure(normalize(''.join(t[0]for t in row['text']))==updated,'预期读数不唯一')
        seen.add(key)
    ensure(seen==set(expected),'标注变化未能与原图逐项对应')
    if recipe.get('motions'):
        from turret_radial import follow
        follow(old,recipe['motions'])
    old['auxiliary'].sort(key=_key)
    if old.get('version')==2:
        import turret_proof
        return turret_proof.compare(old,snapshot)
    return compare(old,snapshot)
