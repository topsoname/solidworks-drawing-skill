"""Screen a trapezoidal designation without selecting a user's motion fit.

Checks pitch-diameter classes under GB/T 5796.4-2022 and lead arithmetic.
These checks cannot approve pitch series, engagement lengths or drive design.
"""
from fractions import Fraction
import re

STANDARD='GB/T 5796.4-2022'
_NUM=r'[0-9]+(?:\.[0-9]+)?'
_GRADE=r'[1-9][0-9]?[A-Za-z]'
_FORM=re.compile(rf'Tr(?P<diameter>{_NUM})[xX×](?P<lead>{_NUM})'
                 rf'(?:\(P(?P<pitch>{_NUM})\))?(?:-?LH)?'
                 rf'(?:-(?P<classes>{_GRADE}(?:/{_GRADE})?))?(?:-[NL])?')


def screen(mark,member=None,standard=STANDARD):
    """Never infer handedness or choose c versus e on the basis of a worksheet."""
    token=re.sub(r'\s+','',str(mark)).translate(str.maketrans('—－（）','--()'))
    out=dict(source=mark,standard=standard,member=member,issues=[])
    issues=out['issues']
    if member not in (None,'hole','shaft','pair'):
        raise ValueError('请注明梯形螺纹为内螺纹、外螺纹或配对')
    m=_FORM.fullmatch(token)
    if not m:
        issues.append('梯形螺纹标记未完整识别，核实导程、螺距、旋向和公差带')
        return out
    d,l,p=(Fraction(s) for s in (m['diameter'],m['lead'],m['pitch'] or m['lead']))
    out.update(diameter=float(d),lead=float(l),pitch=float(p),hand='LH' if 'LH' in token else 'RH')
    if d<=0 or l<=0 or p<=0 or (l/p).denominator!=1:
        issues.append('公称直径、导程和螺距须为正，导程须为螺距的整数倍')
    else:out['starts']=int(l/p)
    classes=m['classes']
    if not classes:
        issues.append('没有给出中径公差带，需核实设计依据')
        return out
    out['classes']=grades=classes.split('/')
    if (member=='pair' and len(grades)!=2 or member in ('hole','shaft') and len(grades)!=1):
        issues.append('配合标记须按内外顺序分给两件，单件不能沿用两套公差带')
    if str(standard).replace('—','-').replace(' ','')!=STANDARD.replace(' ',''):
        issues.append('适用标准不同或未确定，须按指定版本核实中径公差带')
        return out
    for i,grade in enumerate(grades):
        if len(grades)==2:side=('hole','shaft')[i]
        else:side=member or ('hole' if grade[-1].isupper() else 'shaft')
        if grade[:-1] not in ('7','8','9'):
            issues.append('梯形螺纹中径等级需按 GB/T 5796.4-2022 核实')
        if side=='hole' and grade[-1]!='H':
            issues.append('梯形内螺纹中径位置应为 H')
        if side=='shaft' and grade[-1] not in ('c','e'):
            issues.append('梯形外螺纹中径位置应为 c 或 e，须由设计确定')
    return out


def review(data):
    """Send issues to the same local queue as missed holes and crossed process groups."""
    seen=set()
    for field,who in (('holes','hole'),('callouts','hole'),('thread_checks',None)):
        for i,row in enumerate(data.get(field,()),1):
            d=row if field=='thread_checks' else row.get('thread') or {}
            label=d.get('size')
            if not label or not str(label).strip().lower().startswith('tr'):continue
            member=who or d.get('member')
            ref=d.get('standard',data.get('thread_standard'))
            key=(label,member,ref)
            if key in seen:continue
            seen.add(key)
            check=screen(label,member,ref)
            if check['issues']:
                yield ['trapezoidal_thread',field,row.get('id',i),check]
