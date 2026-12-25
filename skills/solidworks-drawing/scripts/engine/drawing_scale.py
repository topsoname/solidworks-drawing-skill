"""Paper-to-object linear scales. GB/T 14690-1993 §§3–5, tables 1–2."""
from fractions import Fraction
from math import isfinite
import re

# The second series differs for a reduction and an enlargement.
_CLASSES=('full','enlargement','reduction')
_SCALE=re.compile(r'\s*([0-9]+(?:\.[0-9]+)?)\s*[:：∶]\s*([0-9]+(?:\.[0-9]+)?)\s*')


def _read(text):
    if not isinstance(text,str) or len(text)>60:raise ValueError('比例按图上长度∶实物长度给出')
    m=_SCALE.fullmatch(text)
    if not m:raise ValueError('核实比例的前后项及分隔号')
    a,b=map(Fraction,m.groups())
    if min(a,b)<=0:raise ValueError('比例的前后项均须为正')
    return a/b


def _series(q):
    if q==1:return 'preferred'
    v=max(q,1/q)
    while v>=10:v/=10
    if v in (1,2,5):return 'preferred'
    extra=(Fraction('2.5'),4) if q>1 else (Fraction('1.5'),Fraction('2.5'),3,4,6)
    return 'supplementary' if v in extra else 'outside'


def reduction(required,maximum=100.,*,preferred_only=False):
    """Use the largest supported view that keeps the specified annotation margin.

    Automatic base views and cropped cuts are capped at full size. Never
    pass an explicitly approved drawing scale through this selector.
    """
    if any(type(x) not in (float,int) or not isfinite(x) or x<=0 for x in (required,maximum)):
        raise ValueError('核实图幅和视图留白')
    if type(preferred_only)!=bool:raise ValueError('核实比例系列')
    power=1
    while power<=maximum:
        for factor in ((1,2,5) if preferred_only else (1,1.5,2,2.5,3,4,5,6)):
            den=power*factor
            if required<=den+1.e-10 and den<=maximum:return float(den)
        power*=10
    raise ValueError('所需视图超出当前图幅的可用比例范围')


def _choices(item):
    bank=item.get('scales')
    if (not isinstance(bank,dict) or not 1<=len(bank)<=128 or not all(
            isinstance(k,str) and k.strip()==k and k for k in bank)):
        raise ValueError('给出带独立标识的比例')
    if item.get('find') not in _CLASSES:raise ValueError('指定放大、缩小或原值比例')
    return {k:_read(v) for k,v in bank.items()}


def family(task):
    if not isinstance(task,dict) or set(task)!={'scales','find'}:raise ValueError('首答只登记已给比例及所求类别')
    return task['find'],sorted(str(x) for x in _choices(task).values())


def evaluate(item):
    if set(item)-{'id','kind','scales','find','actual_mm','published'}:
        raise ValueError('不按扫描纸面长度猜测实物尺寸')
    choices=_choices(item)
    size=item.get('actual_mm')
    if 'actual_mm' in item and (type(size) not in (int,float) or not isfinite(size) or size<=0):
        raise ValueError('实物尺寸须为已知正值，单位为 mm')
    rows={}
    for k,q in choices.items():
        r=rows[k]=dict(category='full' if q==1 else 'enlargement' if q>1 else 'reduction',
                       exact=[q.numerator,q.denominator],series=_series(q))
        if size is not None:
            r.update(paper_mm=float(q*Fraction(str(size))),label_mm=size)
    hits=[k for k,r in rows.items() if r['category']==item['find']]
    out=dict(issues=[],options=rows,matches=hits,criterion=item['find'])
    if 'published' in item:
        out['published']=item['published']
        if len(hits)!=1:out['issues'].append('scale_choice_not_unique')
        elif item['published']!=hits[0]:out['issues'].append('scale_key_conflict')
    return out
