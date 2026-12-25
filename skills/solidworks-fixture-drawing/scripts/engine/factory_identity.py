"""Fixture numbers from approved names. A model change only invalidates previous checks."""
import re,hashlib,json
from fixture_sheet import require

def number(name,*,confirmed=None):
    s=str(name or '').strip()
    if confirmed is not None:
        require(isinstance(confirmed,str) and re.fullmatch(r'[0-9]+',confirmed),'图号应为保留前导零的数字字符串')
        return confirmed
    head=re.match(r'^([0-9]+)(?=[^0-9.]|$)',s)
    if head:return head[1]
    # Company convention for these fixture block names. Do not parse screw sizes, operations or versions.
    m=re.fullmatch(r'(?:侧边顶紧块|定位块)(?:[0-9]+\.)?([0-9]{5,})(?:[-－].*)?',s)
    require(m is not None,'名称缺少可核实图号，请核对正式来源')
    return m[1]

def configuration_properties(scan,physical,model_hash):
    """Keep part-file defaults out of material, mass and revision checks for a machining configuration."""
    require(scan.get('config') and scan['config']==physical.get('config'),
            '标题栏材质和重量必须取出图配置')
    require(model_hash and model_hash==physical.get('model_hash'),'模型已更改，应刷新配置属性')
    mat=physical.get('substance')
    require(mat and (not scan.get('material') or mat==scan['material']),'同一配置的材质不一致')
    mass=physical.get('weight')
    from math import isfinite
    require(isinstance(mass,(int,float)) and isfinite(mass) and mass>0,'缺少出图配置的质量')
    return dict(scan,material=mat,mass_kg=mass)

def model_key(scan):
    """Use the active geometry, material and operation parameters, not timestamps or drawing annotations."""
    def canon(x):
        if isinstance(x,float):return round(x,7) or 0
        if isinstance(x,dict):return {str(k):canon(v)for k,v in x.items()if k not in ('j','codes','fc','ftc','path','feature')}
        if isinstance(x,(list,tuple)):return list(map(canon,x))
        return x
    def encode(x):return json.dumps(canon(x),sort_keys=True,ensure_ascii=False,separators=(',',':'))
    def ordered(xs):
        if isinstance(xs,dict):xs=xs.values()
        return sorted(encode(f)for f in xs)
    require(scan.get('config') and scan.get('faces') and len(scan.get('span',()))==3,'缺少模型或配置证据')
    faces=ordered([{k:f[k]for k in ('code','props','rev')if k in f}for f in scan['faces']])
    data=[scan['config'],scan['span'],faces,ordered(scan.get('wizards',[])),scan.get('material')]
    return hashlib.sha256(encode(data).encode('utf-8')).hexdigest()

def revision_text(value):
    """Accept the prior one-digit ledger when migrating. Every issued drawing gets two digits."""
    text=str(value).strip()
    require(re.fullmatch(r'[0-9]{1,2}',text) is not None,'工艺图版本应为 00 至 99')
    return text.zfill(2)

def issue(name,model,*,previous=None,confirmed=None,revision=None):
    """Preserve an explicit same-number revision and never infer one from a model change."""
    ident=number(name,confirmed=confirmed if confirmed is not None else (previous or {}).get('number'))
    token=model_key(model)
    same_number=bool(previous and previous.get('number')==ident)
    old=revision_text(previous['revision'] if same_number else '00')
    if revision is not None:revision=revision_text(revision)
    if previous:
        require(previous.get('key') and previous.get('name')==name,'需先核实同件记录，不能只按相同图号匹配')
    changed=bool(previous and previous['key']!=token)
    active=int(old)
    if revision is not None:
        require(int(revision)>=active,'同图号版本回退，请核对来源')
        active=int(revision)
    return dict(name=name,config=model['config'],number=ident,key=token,revision=revision_text(active),changed=changed)

class IssuedDrawings:
    """Only promote a validated drawing. A same-number support block and base plate are distinct.
    The caller keeps this private, per project. Changes of configuration need an explicit decision.
    """
    def __init__(self,path):
        from pathlib import Path
        self.path=Path(path)
        self.initial=self.path.read_bytes() if self.path.is_file() else None
        self.rows=json.loads(self.initial.decode('utf-8-sig')) if self.initial else {}
    @staticmethod
    def key(name,config):
        return json.dumps([name,config],ensure_ascii=False,separators=(',',':'))
    def propose(self,name,model,*,confirmed=None,revision=None):
        row=self.rows.get(self.key(name,model['config']))
        if not row and any(t['name']==name for t in self.rows.values()):
            require(revision is not None,'同名件切换了配置，请核对配置和版本')
        return issue(name,model,previous=row,confirmed=confirmed,revision=revision)
    def accept(self,card,fields,*,verified):
        require(revision_text(card['revision'])==card['revision'],'未使用两位工艺版本')
        require(verified is True and all(fields.get(k)==card[v] for k,v in
              [('名称','name'),('图号','number'),('版本','revision')]),'未读回已交付工程图的完整图签')
        key=self.key(card['name'],card['config'])
        old=self.rows.get(key)
        if old and old['number']==card['number']:
            require(int(card['revision'])>=int(old['revision']),'同图号版本回退')
        self.rows[key]={k:card[k]for k in ('name','config','key','number','revision')}
    def save(self):
        from tempfile import NamedTemporaryFile
        import os
        def current():return self.path.read_bytes() if self.path.exists() else None
        require(current()==self.initial,'有其他人在更新版本台账，须先重新载入')
        content=(json.dumps(self.rows,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode('utf-8')
        if content==self.initial:return False
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with NamedTemporaryFile(dir=self.path.parent,delete=False)as fh:
            fh.write(content)
        try:
            require(current()==self.initial,'版本台账已更新')
            os.replace(fh.name,self.path);self.initial=content
        finally:
            if os.path.exists(fh.name):os.unlink(fh.name)
        return True

def apply_owned(doc,card,previous_fields):
    """Only edit the two linked properties of an owned working file. Preserve preset personnel and fonts."""
    from fixture_native import readproperties,write_form
    require(not doc.IsOpenedReadOnly,'属性页为只读')
    actual=readproperties(doc)
    goal={'图号':card['number'],'版本':card['revision']}
    require(actual.get('名称')==card['name'],'模型与属性页名称不符')
    for label,value in goal.items():
        require(actual.get(label,'') in (previous_fields.get(label,''),value),'保留工程师对'+label+'的改动')
    out=write_form(doc,goal,owned=goal)
    require(all(out.get(k)==v for k,v in goal.items()),'未能读回图号或版本')
    return out
