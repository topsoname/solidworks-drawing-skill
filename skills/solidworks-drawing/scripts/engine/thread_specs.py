"""Interpret a single-start metric callout without inventing pitch or fit."""
import re
from functools import lru_cache

_DEC=r'[0-9]+(?:\.[0-9]+)?'
_METRIC=re.compile(rf'M({_DEC})(?:[xX×]({_DEC}))?(-(?:[0-9]+[A-Za-z])+)?((?:-[SL])?(?:-LH)?)')
_SPACES=re.compile(r'\s+')

def _trim(s):
    a,_,b=s.partition('.')
    return a+('.'+b.rstrip('0') if b.rstrip('0') else '')

@lru_cache(4096)
def parts(size):
    """Never turn M20 into a pitch inferred from tap drill diameter."""
    if not size or not isinstance(size,str):return None
    m=_METRIC.fullmatch(_SPACES.sub('',size))
    if not m:return None
    d,p,grade,suffix=m.groups()
    if float(d)<=0 or p and not 0<float(p)<float(d):return None
    return _trim(d),_trim(p) if p else '',grade or '',suffix or ''

def normalized(size):
    fields=parts(size)
    if fields is None:return size
    d,p,g,h=fields
    return 'M'+d+('x'+p if p else '')+g+h

def identity(h):
    """Keep the class as metadata. A vendor's inch class is not a metric fit."""
    if h.get('kind') not in ('thread','pipe'):return h['spec']
    return (normalized(h['spec']),str(h.get('thread_class') or '').strip(),
            h.get('standard'),h.get('fastener_type'),h.get('thread_problem'))

def readback(s):
    head,tag,tail=s.partition('<')
    m=_QTY.match(head)
    return (m[0] if m else '')+normalized(head[m.end():] if m else head)+tag+tail

def depth_only(s,count,value):
    """Check whether the thread length is the sole difference before any CAD edit."""
    prefix=f'{count}-' if count>1 else ''
    if not s.startswith(prefix):return s
    a,sep,b=s[len(prefix):].partition('<HOLE-DEPTH>')
    if not sep or not parts(a):return s
    return prefix+a+sep+re.sub(r'^'+_DEC+r'(?=<|$)',value,b,count=1)

# Keep the diameter and the complete suffix. A fastener such as M12×50
# designates a length in a parts list and must not pass as a thread here.
_QTY=re.compile(r'^\s*([1-9]\d*)\s*(?:[xX×]|[-－–])(?=\s*(?:M|Tr|B|R[cCpP]?|G|[1-9]\d*(?:/\d+)?\s*NPT|<MOD-DIAM>|<HOLE-(?:SPOT|SINK)>))')
_PIPE_SIZE=r'(?:[1-9]\d*|[1-9]\d*/[1-9]\d*|[1-9]\d* [1-9]\d*/[1-9]\d*)'
_PIPE=re.compile(rf'(Rc|Rp|G)\s*({_PIPE_SIZE})\s*([AB])?(?:\s*-\s*(LH))?')
_TAP_RE=re.compile(r'(?:[1-9]\d?[GH]){1,2}')
_EXT_RE=re.compile(r'(?:[1-9]\d?[a-z]){1,2}')
def quantity(s):
    m=_QTY.match(s)
    return (int(m[1]),s[m.end():]) if m else (1,s)

def split_grade(size):
    """Base spec retains pitch, engagement and hand. Class is a separate comparison."""
    m=parts(size)
    if not m:return size,None
    d,p,grade,suffix=m
    return 'M'+d+('x'+p if p else '')+suffix,grade[1:] or None

def with_grade(size,grade):
    p=parts(size)
    if not p or p[2] or not grade:return size
    return normalized(size).removesuffix(p[3])+'-'+grade+p[3]

def callout(s):
    """Read a complete designation before looking at pilot, counterbore and depth."""
    count,body=quantity(s)
    segment=re.split(r'<(?!HOLE-DEPTH>)|均布',body,1)[0].strip()
    lead,tag,value=segment.partition('<HOLE-DEPTH>')
    lead=lead.strip()
    thread_depth=None
    if parts(lead):
        spec,grade=split_grade(lead)
        if tag and re.fullmatch(_DEC,value.strip()):thread_depth=float(value)
        return count,spec,grade,thread_depth
    p=_PIPE.fullmatch(lead)
    if p and (not p[3] or p[1]=='G'):
        return count,p[1]+p[2]+(p[3] or '')+('-LH' if p[4] else ''),None,None
    npt=_NPT.fullmatch(lead)
    if npt:return count,npt[1]+' NPT',None,None
    old=re.fullmatch(rf'({_PIPE_SIZE})\s*Rc',lead)
    if old:return count,'Rc'+old[1],None,None
    return count,None,None,None

# SOLIDWORKS 2021: swWzdHoleStandards_e and swWzdHoleStandardFastenerTypes_e.
# swPipeTapBlind=37 describes shape, not a thread standard.
_PIPE_SYSTEMS={(13,360):'Rc',(0,25):'NPT'}
_NPT=re.compile(rf'({_PIPE_SIZE})\s*NPT')
def pipe_field(spec):
    if _NPT.fullmatch(spec):return '<hw-fstsze> NPT'
    if spec.startswith('Rc') and _PIPE.fullmatch(spec):
        return 'Rc<hw-fstsze>'+('-LH' if spec.endswith('-LH') else '')
    raise ValueError('无法核实管螺纹制式')

def _pipe_thread(w,size):
    key=w.get('Standard2'),w.get('FastenerType2')
    system=_PIPE_SYSTEMS.get(key)
    record=_PIPE.fullmatch(size)
    npt=_NPT.fullmatch(size)
    code=record[2] if record else npt[1] if npt else size
    if not re.fullmatch(_PIPE_SIZE,code):
        raise ValueError('管螺纹规格缺失或尺寸代号尚未确认')
    if record and record[1]!='Rc':
        raise ValueError('圆柱管螺纹与锥管内孔制式冲突')
    explicit='Rc' if record else 'NPT' if npt else None
    if 'Standard2' not in w and 'FastenerType2' not in w:
        # Old offline snapshots can only prove what their explicit marking says.
        system=explicit
    if not system or explicit and explicit!=system:
        raise ValueError('孔向导的标准、紧固件类型与管螺纹制式不唯一或冲突')
    if system=='NPT':return code+' NPT'
    return 'Rc'+code+('-LH' if record and record[4] else '')

def wizard_thread(w):
    """Resolve an internal thread without guessing from the pilot or editing a model."""
    size=str(w.get('FastenerSize') or '').strip()
    typ=w.get('Type')
    if typ in range(37,43):
        matched=_pipe_thread(w,size)
        if typ!=37:raise ValueError('锥管通孔或带锪口须核对入口及独立工序')
        return matched
    if size.lower().startswith('tr'):
        from trapezoid import screen,STANDARD
        row=screen(size,'hole')
        if row['issues']:
            raise ValueError('梯形螺纹按 '+STANDARD+' 初筛，核对实际标准及'+ '、'.join(row['issues']))
        raise ValueError('梯形螺纹须另核运动配合、导程及旋向，不得按普通螺纹出孔标注')
    d=parts(size)
    if d:
        if w.get('FastenerType2') in (25,360):
            raise ValueError('向导锥管类型和公制螺纹冲突')
        if d[2] and not _TAP_RE.fullmatch(d[2][1:]):
            raise ValueError('内孔螺纹等级与外螺纹或无效公差带冲突')
        grade=str(w.get('ThreadClass') or '').strip()
        if _EXT_RE.fullmatch(grade):
            raise ValueError('内孔向导含外螺纹等级')
        if d[2] and _TAP_RE.fullmatch(grade) and d[2][1:]!=grade:
            raise ValueError('螺纹规格与孔向导的公差带冲突')
        if w.get('Standard2')==13:
            from metric_pitch import wizard_issue
            issue=wizard_issue(d[0],d[1])
            if issue:raise ValueError(issue)
        from math import isfinite
        major=w.get('ThreadDiameter')
        pilot=w.get('TapDrillDiameter')
        if pilot and (not isfinite(float(pilot)) or not 0<float(pilot)<float(d[0])):
            raise ValueError('螺纹向导底孔与公称大径冲突，请核实底孔字段和实际加工层')
        if major and (not isfinite(float(major)) or abs(float(major)-float(d[0]))>.003):
            raise ValueError('螺纹规格与向导大径不一致')
        return normalized(size)
    other=_PIPE.fullmatch(size)
    if other and not other[3] and other[1] in ('G','Rp','Rc'):
        return other[1]+other[2]+('-LH' if other[4] else '')
    raise ValueError('未确认螺纹制式、螺距或旋向')

# Linked text includes a count only when it was present. Require a whole
# thread token so M12x1.25 or a second start cannot be consumed as M12.
_NATIVE_M=rf'M{_DEC}(?:[ \t]*[×xX][ \t]*{_DEC})?(?:[ \t]*-[ \t]*(?:\d+[A-Za-z]){{1,2}})?(?:[ \t]*-[ \t]*[SL])?(?:[ \t]*-[ \t]*LH)?'
_NATIVE_P=rf'(?:(?:Rc|Rp|G)[ \t]*{_PIPE_SIZE}(?:-LH)?|{_PIPE_SIZE}[ \t]*NPT)'
THREAD=re.compile(rf'^(?:(\d+)\s*[-×xX]\s*)?({_NATIVE_M}|{_NATIVE_P})(?:<HOLE-DEPTH>({_DEC}))?(?=[\s]*(?:$|均布|攻通|贯穿|底孔|<MOD-DIAM>|<HOLE-SPOT>|<HOLE-SINK>|[ΦØ⌀]))')

def field_schema(schema,h):
    """Tie pipe size to the wizard. Its metric description field is empty in SW 2021."""
    if h['kind']!='pipe':return schema
    if h.get('thread_problem'):raise ValueError(h['thread_problem'])
    spec=h['spec']
    raw=h.get('wizard_size')
    if not raw:return schema
    field=pipe_field(spec)
    if raw==spec:field='<hw-fstsze>'
    if field.replace('<hw-fstsze>',raw)!=spec:raise ValueError('管螺纹代号与孔向导变量不一致')
    return tuple(row.replace(spec,field,1) if spec in row else row for row in schema)

def thread_fields(w):
    try:
        spec=wizard_thread(w)
        issue=None
    except ValueError as exc:
        spec=normalized(w.get('FastenerSize') or '')
        issue=str(exc)
    return dict(spec=spec,thread_problem=issue,wizard_size=w.get('FastenerSize'),
                standard=w.get('Standard2'),fastener_type=w.get('FastenerType2'))
