"""Editable ME drawing cards. All project identifiers and personnel stay in the calling workspace."""
import re
from datetime import date
from fixture_sheet import field_defaults,require
from fixture_native import drawing_fields,readproperties,write_form,read_title
import frame_fit

KEYS=('设计人员','设计日期','工艺人员','工艺日期','标准化人员','标准化日期',
      '批准人员','批准日期','图号','版本','名称','比例','图类')

def _value(t):
    # Revision zero and IDs with leading zeroes are significant.
    s='' if t is None else str(t).strip()
    return '' if s.startswith(('$PRP','"SW-','=')) else s

def _single(key,*args):
    active=list(dict.fromkeys(s for s in map(_value,args) if s))
    require(len(active)<2,'核对本件属性来源 '+key)
    return active[0] if active else ''

def resolve(files,prior,model=None,configuration=None,*,prefix='',designation='',number='',
            revision=None,day=None,category='工装图',owned=(),issued=None):
    """Prefer applied fields, then the actual model and corroborated identifiers.
    Caller supplies only verified fragments, never a screenshot name or an unchecked file stem.
    owned refers exclusively to fields the caller previously wrote into this particular drawing.
    """
    current={k:v for k,v in prior.items() if k not in owned}
    defaults=field_defaults(files.properties)
    doc=model or {}
    cfg=configuration or {}
    def form(key):
        return _value(current.get(key)) or _value(defaults.get(key))
    def part(key):
        return _value(cfg.get(key)) or _value(doc.get(key))
    product=_single('产品图号',prefix,form('产品图号'),part('产品图号'))
    data=part('Description')
    candidate=data if re.fullmatch(r'[0-9]{4}GZ[0-9]{4,}',data,re.I) else ''
    code=issued['number'] if issued else _single('图号',number,form('图号'),part('图号'),candidate)
    def full(s):
        s=_value(s)
        if not s or not product or s.startswith(product):return s
        require(not re.match(r'^[0-9]{3,}',s),'产品图号与名称前缀冲突')
        return product+s
    captions=[full(v) for v in [form('名称'),part('名称'),designation]]
    caption=_single('名称',*(x for x in captions if x!=product)) or product
    if issued:require(caption==issued['name'],'工装身份记录不符合本件名称')
    from factory_identity import revision_text
    # A product revision is not the initial revision of a new process drawing.
    rev=revision_text(issued['revision']) if issued else _single('版本',*(revision_text(v) for v in
                      (revision,current.get('版本')) if _value(v))) or '00'
    opts=drawing_fields(files,current,product_code=product,designation=caption,drawing_number=code,
                       revision=rev,drawing_date=day or date.today(),kind=category)
    opts['版本']=rev
    # Do not manufacture a name or an ID from dimensions or from an unrelated sample.
    require(all(not str(opts.get(k,'')).startswith('$PRPSHEET:') for k in KEYS),'未转换为绘图属性')
    return {k:opts.get(k,'') for k in KEYS}

def apply(drawing,files,*,part=None,configuration='',**evidence):
    """Only alter the editable document properties. Never replace a title note with text."""
    prior=readproperties(drawing)
    local=readproperties(part) if part is not None else {}
    variant=readproperties(part,configuration) if part is not None and configuration else {}
    target=resolve(files,prior,local,variant,**evidence)
    # Detect all conflicts before a single COM write.
    owned=set(evidence.get('owned',()))
    for k,v in target.items():
        old=prior.get(k)
        if old==v or not old or k in owned or old.startswith('$PRPSHEET:'):continue
        require(k=='名称' and v.endswith(old) and _value(evidence.get('prefix'))+old==v,
                '保留已填写字段 '+k)
        owned.add(k)
    actual=write_form(drawing,target,owned=owned)
    require(all(actual.get(k)==v for k,v in target.items()),'属性写入前后不一致')
    return target

def compare(links,expected,scale):
    """Call after the ordinary batch rebuild and both reopens. Require the original PRP links."""
    out={}
    for k in KEYS:
        refs=[s for ref,s in links.get(k,[]) if ('$PRP:"'+k+'"') in ref]
        require(len(refs)==1,'图框中未找到唯一的自定义属性链接 '+k)
        value=expected[k] if k!='比例' else ':'.join('%g'%x for x in scale)
        require(refs[0]==value,'标题栏显示与实际属性不符 '+k)
        out[k]=refs[0]
    return out

def verify(drawing,expected,call):
    raw=readproperties(drawing)
    require(all(raw.get(k)==expected[k] for k in KEYS),'复开后自定义属性有变化')
    size=drawing.GetCurrentSheet.GetProperties2
    return compare(read_title(drawing,call),expected,size[2:4])

def surfaces(drawing,center,y,values,vector,ddtext,move,insert,*,width=30.,check_only=False):
    """Use the actual frame cell. Reuse the original symbols, or place them once in a blank cell."""
    require(values,'缺少已确认的粗糙度序列')
    xs=frame_fit.slots(center,width,values)
    if not check_only:
        if frame_fit.sheet_marks(drawing,center,y,vector,ddtext):
            frame_fit.spread(drawing,center,y,values,vector,ddtext,move,width=width)
        else:
            for x,v in zip(xs,values):
                insert(drawing,None,None,x,y,str(v))
    return frame_fit.verify(drawing,center,y,values,vector,ddtext,width=width)
