"""SOLIDWORKS 2021 原生表面符号的工艺字段。表面结构的显示字段须与工程图的文档属性一致。"""
from decimal import Decimal, InvalidOperation
import re

# swSFSymType_e, swSFLaySym_e. Keep enum indices separate from the order of
# parameters accepted by InsertSurfaceFinishSymbol3.
TYPES={'basic':0, 'required':1, 'prohibited':2}
LAY={'none':0, 'circular':1, 'cross':2, 'multidirectional':3, 'parallel':4,
     'perpendicular':5, 'radial':6, 'particulate':7}
# Engineering drawing symbols. Lowercase letters or a missing symbol never
# authorize a new lay requirement. P denotes particulate, not parallel.
LAY_SYMBOLS={'=':'parallel','⊥':'perpendicular','X':'cross','M':'multidirectional',
             'C':'circular','R':'radial','P':'particulate'}


def _numeric(value,field):
    try:
        if isinstance(value,bool):raise ValueError
        n=Decimal(str(value))
        if not n.is_finite() or n<=0 or abs(n.adjusted())>24:raise ValueError
    except (ValueError,InvalidOperation) as exc:
        raise ValueError(field+' 应为正数') from exc
    s=format(n,'f')
    return s.rstrip('0').rstrip('.') if '.' in s else s


GB131='GB/T 131-2006'
_SURFACE_2002=222  # swDetailingDisplaySFSymbolsPer2002, document level
_RA=re.compile(r'(Ra[ ]*)?([0-9]+(?:\.[0-9]+)?)')


def document_mode(extension):
    return bool(extension.GetUserPreferenceToggle(_SURFACE_2002,0))


def configure_new(model,standard):
    """Use the 2002 display on request in a new empty drawing only."""
    if standard is None or standard=='':
        return document_mode(model.Extension)
    if standard!=GB131:
        raise ValueError('未实现该版本的表面结构表示法，请核实适用版本')
    ext=model.Extension
    if document_mode(ext):return True
    if model.GetPathName or len(model.GetSheetNames)!=1:
        raise ValueError('不得更改原图、已存图或多张图纸的表面符号制式')
    view=model.GetFirstView
    while view:
        if any(a.GetType==7 for a in view.GetAnnotations or ()):
            raise ValueError('图纸已有表面符号，不能切换整份文档的表示法')
        view=view.GetNextView
    if not ext.SetUserPreferenceToggle(_SURFACE_2002,0,True) or not document_mode(ext):
        raise ValueError('本次新图未能启用表面符号的 2002 显示方式')
    return True


def ra_value(text,record=None):
    """Only match a complete single Ra. Rz, limits and filtering are distinct."""
    s=str(text).strip()
    match=_RA.fullmatch(s)
    if not match or not 0<Decimal(match[2])<Decimal('1e25'):return None
    if record is not None:
        if not plain(record):return None
        slots=record['fields']
        if s!=(slots[7] or slots[4]).strip():return None
    return match[2]


def parameters(ra,process,*,modern=None):
    """Only explicit shop decisions may add lay, treatment or machining allowance."""
    if not isinstance(process,dict) or set(process)-{'removal','lay','method','allowance_mm','sampling_mm','rz_um','ra_rule','rz_rule'}:
        raise ValueError('无法识别表面工艺字段')
    try:
        typ=TYPES[process.get('removal','required')]
        requested=process.get('lay','none')
        lay=LAY[LAY_SYMBOLS.get(requested,requested)]
    except (TypeError,KeyError) as exc:
        raise ValueError('未知的材料去除要求或纹理方向') from exc
    method=process.get('method','')
    if not isinstance(method,str) or any(ch in method for ch in '<>\r\n\0\t'):
        raise ValueError('加工方法应为普通单行文字')
    if typ!=1 and 'allowance_mm' in process:
        raise ValueError('只有明确要求去除材料时才给加工余量')
    allowance=_numeric(process['allowance_mm'],'加工余量') if 'allowance_mm' in process else ''
    sampling=_numeric(process['sampling_mm'],'取样长度') if 'sampling_mm' in process else ''
    grade=_numeric(ra,'Ra') if ra is not None else ''
    rz=_numeric(process['rz_um'],'Rz') if 'rz_um' in process else ''
    if not grade and not rz and (typ!=2 or sampling):
        raise ValueError('请明确本件表面参数，独立的禁止去除材料符号可不填')
    for which,value in (('ra_rule',grade),('rz_rule',rz)):
        if which in process and (not value or process[which]!='max'):
            raise ValueError('仅对本次指定的参数采用已确认的最大规则')
    maximum='ra_rule' in process or 'rz_rule' in process
    if modern is None:modern=bool(rz or maximum)
    if maximum and not modern:raise ValueError('最大规则需要含参数名的原生表面结构字段')
    if modern:
        # GB/T 131-2006 6.5.2. A lone roughness sampling length is the
        # long-wave cutoff. The legacy sampling slot is invisible in this mode.
        prefix='-'+sampling+'/' if sampling else ''
        values=[prefix+param+(' max ' if param.lower()+'_rule' in process else ' ')+value
                for param,value in (('Ra',grade),('Rz',rz)) if value]
        return typ,lay,[allowance,'',method.strip(),'','','','']+values+['']*(3-len(values))
    if rz:raise ValueError('Rz 需使用带参数名的原生字段，请核实表面结构制式')
    # allowance, other, process, sampling length, maximum, minimum, spacing
    return typ,lay,[allowance,'',method.strip(),sampling,grade,'','']


def capture(symbol):
    """Snapshot all process-bearing fields even when display text is empty."""
    return dict(symbol=int(symbol.GetSymbolType),lay=int(symbol.GetDirectionOfLay),
                around=bool(symbol.GetSymbolAllAround),texture=int(symbol.GetSymbolSurfaceTexture),
                grinding=bool(symbol.Grinding),gost=bool(symbol.GOSTNotation),
                fields=[str(symbol.GetText(i) or '') for i in range(1,11)])


def plain(record):
    """No semantic reduction of no-cut, all-around, multi-field or process symbols."""
    slots=record['fields']
    return (record['symbol']==1 and record['lay']==0 and record['texture']==-1
            and not any(record[k] for k in ('around','grinding','gost'))
            and len(slots)==10 and not any(v.strip() for j,v in enumerate(slots) if j not in (4,7))
            and bool(slots[4].strip())!=bool(slots[7].strip())
            and (not slots[7] or slots[7].strip().startswith('Ra'))
            and ra_value(slots[4] or slots[7]) is not None)


def reach(label,height=3.5):
    """Allow for SW's right-hand bar and the upright text offset when reversed."""
    if not str(label).strip().startswith('Ra'):return 0.
    # With 3.5 mm type, the bar for 'Ra 0.8' ends 18.92 mm from its vertex,
    # and the reversed text reaches 20.34 mm. Preserve margin for either side.
    return (11.1+1.95*len(str(label).strip()))*height/3.5


def prepare(extension,ra,process):
    """Preserve a verified, single-value symbol verbatim during a reattachment."""
    modern=document_mode(extension)
    if process is not None:
        return parameters(ra,process,modern=modern)
    value=str(ra).strip()
    match=_RA.fullmatch(value)
    if not match or not ra_value(value):
        raise ValueError('只可直接转挂已核实的单个 Ra 值')
    typ,lay,slots=parameters(match[2],{},modern=modern)
    if modern:
        slots[7]=value if match[1] else 'Ra '+value
    else:
        slots[4]=value
    return typ,lay,slots


def insert(extension,style,x,y,prepared):
    """Create in the active display mode. A wrong slot can persist yet show no text."""
    typ,lay,slots=prepared
    symbol=extension.InsertSurfaceFinishSymbol3(typ,style,x/1000,y/1000,0.,lay,0,*slots[:7])
    if not symbol:raise ValueError('未能生成原生表面结构符号')
    for i,label in enumerate(slots[7:],8):
        if label and not symbol.SetText(i,label):
            raise ValueError('表面结构参数未能写入原生显示字段')
    verify(symbol,prepared)
    return symbol


def verify_display(record,strings):
    """At final readback, check that every stored parameter is actually legible."""
    from collections import Counter
    slots=record['fields']
    if len(slots)!=10:
        raise ValueError('表面结构字段不完整')
    if any(slots[7:]) and any(slots[2:7]):
        raise ValueError('表面结构的新旧参数字段混用，可能隐藏实际要求')
    def key(s):
        return re.sub(r'\s+','',str(s))
    expected=Counter(k for s in slots if (k:=key(s)))
    actual=Counter(key(s) for s in strings)
    if expected-actual:
        raise ValueError('表面结构 process 字段已保存但图中未显示 '+str(list(expected-actual)))


def verify(symbol,prepared):
    typ,lay,slots=prepared
    expected=[slots[i] for i in (0,2,3,1,4,5,6)]+(slots[7:] or ['','',''])
    actual=capture(symbol)
    if (actual['symbol']!=typ or actual['lay']!=lay or actual['fields']!=expected
            or actual['around'] or actual['grinding'] or actual['gost'] or actual['texture']!=-1):
        raise ValueError('原生表面符号的材料去除、纹理、工艺、取样长度或数值与确认项不符')
    return actual
