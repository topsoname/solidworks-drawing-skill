"""GB/T 4459.7-2017 §4.3, one confirmed rolling bearing in one view.

Angles are in degrees on paper. Pitch is measured perpendicular to the
lines in paper mm, not a hatch scale factor. An empty patch has no ink.
Only compare patches assigned to this bearing by component and cut face.
"""
from projection_intervals import xy


def _style(value):
    a,p=xy(value)
    if p<=0:raise ValueError('按纸面给出正的垂直线距')
    return [a%180,p]


def _same(a,b):
    if not a or not b:return a==b
    return abs((a[0]-b[0]+90)%180-90)<1.e-5 and abs(a[1]-b[1])<=1.e-6*max(a[1],b[1])


def _members(item):
    roles={}
    for key,role in [('rings','bearing_ring'),('rolling','rolling_element'),('accessories','bearing_accessory')]:
        names=item.get(key,[])
        if not isinstance(names,list):raise ValueError('按装配实例列出剖到的套圈、滚动体及配套件')
        for name in names:
            if not isinstance(name,str) or not name or name.strip()!=name or name in roles:
                raise ValueError('一个装配实例仅能指定一种轴承用途')
            roles[name]=role
    if not item.get('rings'):raise ValueError('标明本轴承的实际套圈，不能仅凭直径判断')
    return roles


def _prefer(samples,default,avoid=None):
    # Minimise changed patches without rotating already consistent hatches.
    candidates=[v for v in samples if v and not _same(v,avoid)]
    if candidates:
        return max(candidates,key=lambda s:sum(_same(s,t) for t in candidates))
    if _same(default,avoid):return [(default[0]+90)%180,default[1]]
    return default


def evaluate(item):
    if set(item)-{'id','kind','method','rings','rolling','accessories','shown','style','omit_confirmed'}:
        raise ValueError('未知轴承剖面参数')
    method=item.get('method')
    if method not in ('general','characteristic','prescribed'):
        raise ValueError('区分通用画法、特征画法和规定画法')
    roles=_members(item)
    omit=item.get('omit_confirmed',False)
    if type(omit)!=bool or (omit and method!='prescribed'):
        raise ValueError('仅在规定画法且已确认省略不会引起误解时允许省略')
    shown=item.get('shown',{})
    if not isinstance(shown,dict) or set(shown)-roles.keys():
        raise ValueError('以本组装配实例为索引读回实际剖面块')
    rows={}
    for k,styles in shown.items():
        if not isinstance(styles,list) or not styles:
            raise ValueError('每个实例列出各剖面块，留白块用 null')
        rows[k]=[_style(s) if s is not None else None for s in styles]
    hatched=method=='prescribed' and not omit
    if not hatched and 'style' in item:raise ValueError('套圈留白时不能另设套圈剖面线样式')
    samples=[v for k in item['rings'] for v in rows.get(k,())]
    ring=(_style(item['style']) if 'style' in item else _prefer(samples,[45.,2.4])) if hatched else None
    out=dict(standard='GB/T 4459.7-2017',clause='4.3.2' if method=='prescribed' else '4.3.1',
             method=method,roles=roles,target={},changes={},unread=[],issues=[])
    for k,role in roles.items():
        values=rows.get(k,[])
        if role=='bearing_ring':
            target=ring
        elif role=='rolling_element' or omit:
            target=None
        else:
            # An external accessory is a separate component.
            target=_prefer(values,[135.,2.4],ring)
        out['target'][k]=target
        if 'shown' not in item:continue
        if not values:
            out['issues'].append(k+':unread')
            out['unread'].append(k)
            continue
        bad=[i for i,s in enumerate(values) if not _same(s,target)]
        if bad:
            what=('leave_blank' if target is None else
                  'match_rings' if role=='bearing_ring' else 'separate_accessory')
            out['changes'][k]=dict(patches=bad,style=target,reason=what)
            out['issues'].append(k+':'+what)
    out['state']=('plan' if 'shown' not in item else 'review' if out['unread'] else
                  'adjust' if out['changes'] else 'consistent')
    return out


def bind(groups,roles,names,styles=None,*,native=False):
    """Register roles for actual cut geometry. Simplified symbols need a different view."""
    if not isinstance(groups,list) or not groups or not isinstance(roles,dict):
        raise ValueError('按每套轴承列出其装配成员')
    if (names is None)!=native or (styles is not None and not isinstance(styles,dict)):
        raise ValueError('核对装配实例名及剖面线设置')
    parts=dict(roles)
    styles=dict(styles or {})
    reports={}
    used=set()
    for group in groups:
        if not isinstance(group,dict) or set(group)-{'id','rings','rolling','accessories','style'}:
            raise ValueError('实体剖切采用轴承规定画法')
        if native and 'style' in group:
            raise ValueError('原生剖面线须从实际图案读回，不能直接用图面线距代替原生比例')
        key=group.get('id')
        if not isinstance(key,str) or not key.strip() or key in reports:raise ValueError('每套轴承需要唯一编号')
        members=_members(group)
        if (not native and set(members)-set(names)) or used.intersection(members):
            raise ValueError('轴承成员缺失或被重复分组')
        used.update(members)
        observed={k:[styles[k]] for k in members if k in styles}
        result=evaluate(dict(group,method='prescribed',shown=observed))
        for k,role in members.items():
            if k in parts:
                old=parts[k]
                value=old.get('role') if isinstance(old,dict) else old
                if value not in ('unknown',role) or (isinstance(old,dict) and set(old)-{'role'}):
                    raise ValueError(k+' 的用途或指定的局部剖与轴承分组冲突')
            parts[k]=role
            v=result['target'][k]
            if v is None:styles.pop(k,None)
            else:styles[k]=v
        reports[key]=dict(roles=members) if native else dict(roles=members,target=result['target'])
    return parts,styles,reports
