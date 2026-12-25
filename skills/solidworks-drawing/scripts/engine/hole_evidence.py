"""Read each verified hole independently of drawing scale and the answer key.

This is a read-only check. Supply one actual occurrence or one confirmed
hole family per item. Recesses on different sides need separate items.
"""
from collections import defaultdict
from math import atan2, degrees, isclose, isfinite, radians, tan
import re
from thread_specs import callout, THREAD

_N=r'(?:\d+(?:\.\d+)?|\.\d+)'
_COUNT=re.compile(r'^([1-9]\d*)\s*(?:HOLES?\b|[-－–×xX](?=\s*(?:[MGRØ⌴⌵]|\d+\s*/\d+\s*NPT)))\s*',re.I)
_PLAIN=re.compile(rf'(?:底孔|DRILL\s*)?Ø\s*({_N})(?:\s*↧\s*({_N}))?')
_RECESS=re.compile(rf'⌴\s*Ø\s*({_N})(?:\s*↧\s*({_N}))?')
_SINK=re.compile(rf'⌵\s*Ø\s*({_N})(?:\s*[×xX]\s*({_N})\s*°)?')
_FLAT=re.compile(rf"Ø\s*({_N})(?:\s*[×xX]\s*({_N}))?\s*S(?:['’]|\s*POT\s*)FACE(?:S)?",re.I)
_CSK=re.compile(rf'CSK\s*(Ø|↧)?\s*({_N})\s*(?:AT|[×xX])\s*({_N})\s*°',re.I)
_LINEAR={'thread_depth','pilot_depth','pilot_diameter','spot_diameter','spot_depth','sink_depth','sink_diameter'}
_BOOL={'thread_through','pilot_through'}
_KEYS=_LINEAR|_BOOL|{'thread','count','sink_angle','thread_grade'}
_ANGLE=('sink_angle','sink_diameter','sink_depth','pilot_diameter')
_SYMBOLS={'<MOD-DIAM>':'Ø','<MOD-DEG>':'°','<HOLE-SPOT>':'⌴','<HOLE-SINK>':'⌵',
          '<HOLE-DEPTH>':'↧','深度':'↧','深':'↧','Φ':'Ø','φ':'Ø','⌀':'Ø'}


def _valid(k,v):
    if k not in _KEYS:
        raise ValueError('不支持的孔标注量')
    if k=='thread':
        if isinstance(v,str):
            m=THREAD.fullmatch(v.strip())
            if m and not m[1] and not m[3]:
                _,base,grade,_=callout(v.strip())
                if base and not grade:return base
        raise ValueError('须给完整螺纹规格，精度等级另列')
    if k=='thread_grade':
        if isinstance(v,str) and re.fullmatch(r'(?:[1-9]\d?[A-Za-z]){1,2}',v):return v
        raise ValueError('无效螺纹公差带')
    if k in _BOOL:
        if type(v) is bool:return v
    elif k=='count':
        if type(v) is int and v>0:return v
    elif type(v) in (int,float) and isfinite(v) and v>0 and (k!='sink_angle' or v<180):
        return v
    raise ValueError('孔标注量类型或范围无效')


def parse(text, *, axial_at=False):
    """Consume all tokens. Refuse incomplete, repeated or ambiguous fields."""
    if not isinstance(text,str) or not text.strip():raise ValueError('缺少孔标注原文')
    body=text.strip()
    for a,b in _SYMBOLS.items():body=body.replace(a,b)
    fields={}
    def set_value(k,v):
        if v is None:return
        if k in fields:raise ValueError('同一标注有多层同名尺寸，先按面和起止点分开')
        fields[k]=_valid(k,float(v) if k in _LINEAR or k=='sink_angle' else v)

    m=_COUNT.match(body)
    if m:
        set_value('count',int(m[1]))
        body=body[m.end():]
    if not body.strip():raise ValueError('只有孔数')
    # Use the native thread parser for the lead designation only.
    lead=body.replace('↧','<HOLE-DEPTH>')
    m=THREAD.match(lead)
    if m:
        if m[1]:raise ValueError('重复数量')
        _,base,grade,depth=callout(m[0])
        if not base:raise ValueError('无法确定螺纹规格')
        set_value('thread',base)
        set_value('thread_grade',grade)
        set_value('thread_depth',depth)
        body=lead[m.end():].replace('<HOLE-DEPTH>','↧').strip()
        if body.startswith('攻通'):
            set_value('thread_through',True)
            body=body[2:].strip()

    while body:
        if body in ('均布','EQS') and fields:break
        if (m:=_CSK.match(body)):
            if not m[1] and not (axial_at and 'AT' in m[0].upper()):
                raise ValueError('CSK 未明确深度或直径')
            set_value('sink_diameter' if m[1]=='Ø' else 'sink_depth',m[2])
            set_value('sink_angle',m[3])
        elif (m:=_SINK.match(body)):
            set_value('sink_diameter',m[1])
            set_value('sink_angle',m[2])
        elif (m:=_FLAT.match(body)) or (m:=_RECESS.match(body)):
            set_value('spot_diameter',m[1])
            set_value('spot_depth',m[2])
        elif (m:=_PLAIN.match(body)):
            set_value('pilot_diameter',m[1])
            set_value('pilot_depth',m[2])
            rest=body[m.end():].strip()
            through=re.match(r'^(?:贯穿|通孔|通|THRU\b|THROUGH\b)',rest,re.I)
            if through:
                set_value('pilot_through',True)
                body=rest[through.end():].strip()
                continue
        else:raise ValueError('孔标注中有未判定的符号、角度或终止条件')
        body=body[m.end():].strip()
    return fields


def _derive(d):
    """Other inputs must be the nominal intersection with the straight bore."""
    unknown=[key for key in _ANGLE if key not in d]
    if len(unknown)>1:return None
    a,D,h,b=(d.get(k) for k in _ANGLE)
    if a is None:return 'sink_angle',degrees(2*atan2(D-b,2*h))
    t=tan(radians(a/2))
    if not t:raise ValueError('角度超出可计算范围')
    if b is None:return 'pilot_diameter',D-2*h*t
    if D is None:return 'sink_diameter',b+2*h*t
    return 'sink_depth',(D-b)/(2*t)


def evaluate(item):
    keys={'kind','id','feature','measure','callout','sources','compare','axial_at','straight_intersection'}
    if set(item)-keys or any(type(item.get(k,False)) is not bool for k in ['axial_at','straight_intersection']):
        raise ValueError('孔标注复核字段或确认标记无效')
    measure=item['measure']
    if measure not in _KEYS:raise ValueError('须指明被核对的量')
    feature=item.get('feature',item['id'])
    if not isinstance(feature,str) or not feature.strip():raise ValueError('须指明实际孔口或孔系')
    sources=item.get('sources',[])
    if not isinstance(sources,list):raise ValueError('须给出独立依据的列表')
    if 'callout' in item:
        sources=[dict(origin='print',feature=feature,callout=item['callout']),*sources]
    if not sources:raise ValueError('须至少有一项依据')
    reasons=[]
    out=dict(feature=feature,measure=measure,issues=reasons,readings=[])
    all_values=defaultdict(list)
    for src in sources:
        if (not isinstance(src,dict) or set(src)-{'origin','feature','callout','values','section'} or
                len(set(src)&{'callout','values','section'})!=1):
            raise ValueError('每项依据选原文或分量之一')
        origin=src['origin']
        if ('section' in src)!=(origin=='axial_section'):raise ValueError('轴剖轮廓与普通孔标注依据须分开')
        if origin not in ('print','native','model','scale','convention','axial_section'):
            raise ValueError('依据类别无效')
        rec=dict(origin=origin,feature=src['feature'])
        out['readings'].append(rec)
        if src['feature']!=feature:
            rec['ignored']='different_feature'
            continue
        if origin in ('scale','convention'):
            rec['ignored']='non_nominal'
            continue
        if origin=='axial_section':
            from section_passage import inspect
            passage=rec['passage']=inspect(src['section'])
            if 'through' not in passage:
                rec['ignored']='unresolved_section'
                continue
            values=dict(pilot_through=passage['through'])
        elif 'callout' in src:
            try:values=parse(src['callout'],axial_at=item.get('axial_at',False))
            except ValueError as exc:
                rec['unreadable']=str(exc)
                reasons.append('ambiguous_callout')
                continue
        else:
            if not isinstance(src['values'],dict) or not src['values']:raise ValueError('缺少孔标注分量')
            values={k:_valid(k,v) for k,v in src['values'].items()}
        rec['values']=values
        for k,v in values.items():all_values[k].append(v)
    facts={}
    for k,data in all_values.items():
        if len(set(data))!=1:
            reasons.append('source_conflict')
            out.setdefault('conflicts',{})[k]=data
        else:facts[k]=data[0]
    for layer in ('thread','pilot'):
        if facts.get(layer+'_through') and layer+'_depth' in facts:
            reasons.append(layer+'_through_with_depth')
    for layer in ('spot','sink'):
        if facts.get('pilot_diameter',0)>=facts.get(layer+'_diameter',float('inf')):
            reasons.append('invalid_'+layer+'_diameter')
    out['read']=facts
    if not reasons and item.get('straight_intersection'):
        calc=_derive(facts)
        if calc:
            key,val=calc
            if val<=0 or not isfinite(val) or key=='sink_angle' and val>=180:
                reasons.append('invalid_sink_geometry')
            elif key in facts:
                if not isclose(val,facts[key],abs_tol=1.e-9,rel_tol=1.e-12):
                    reasons.append('sink_geometry_conflict')
                    out['geometric']={key:val}
            else:out['derived']={key:val}
    if not reasons:
        derived=out.get('derived',{})
        value=facts.get(measure,derived.get(measure))
        if value is None:reasons.append('missing_quantity')
        else:
            out['expected']=value
            if 'compare' in item:
                try:other=_valid(measure,item['compare'])
                except ValueError:reasons.append('quantity_type_mismatch')
                else:
                    out['compare']=other
                    if measure in derived:
                        matches=isclose(value,other,abs_tol=1.e-9,rel_tol=1.e-12)
                    else:matches=value==other
                    if not matches:reasons.append('reference_conflict')
    if measure in _BOOL and 'missing_quantity' in reasons:
        out['need']=('thread_end' if measure=='thread_through' else 'exit_or_floor')
    out['issues']=list(dict.fromkeys(reasons))
    return out
