"""Ordinary parallel keyways, GB/T 1095-2003 table 1, millimetres.

The key section and joint class are design inputs. The native dimensions
measure the seat itself. Never recover a key size from a diameter range.
"""
from math import isfinite
from fit_standard import limits

STANDARD='GB/T 1095-2003'
# b: (h, 10*t1, 10*t2). Depth and width breakpoints are independent.
_SECTIONS={
    2:(2,12,10), 3:(3,18,14), 4:(4,25,18), 5:(5,30,23), 6:(6,35,28),
    8:(7,40,33), 10:(8,50,33), 12:(8,50,33), 14:(9,55,38), 16:(10,60,43),
    18:(11,70,44), 20:(12,75,49), 22:(14,90,54), 25:(14,90,54), 28:(16,100,64),
    32:(18,110,74), 36:(20,120,84), 40:(22,130,94), 45:(25,150,104),
    50:(28,170,114), 56:(32,200,124), 63:(32,200,124), 70:(36,220,144),
    80:(40,250,154), 90:(45,280,174), 100:(50,310,195)}
_BANDS={'normal':('N9','JS9'),'tight':('P9','P9'),'loose':('H9','D10')}
_INPUTS={'key','joint','standard'}


def _number(v):
    return type(v) in (int,float) and isfinite(v)


def _same(value,expected):
    if isinstance(expected,(list,tuple)):
        return (isinstance(value,(list,tuple)) and len(value)==len(expected)
                and all(_same(a,b) for a,b in zip(value,expected)))
    if _number(expected):return _number(value) and abs(value-expected)<1.e-7
    return value==expected


def evaluate(item):
    """Check a printed value, or compute the corresponding drawing dimensions."""
    if set(item)-_INPUTS-{'kind','id','side','diameter','shown'}:
        raise ValueError('只核对普通平键的键槽剖面尺寸和公差')
    shown=item.get('shown',{})
    if not isinstance(shown,dict) or set(shown)-{
            'width','depth','span','fit','width_limits','depth_limits','span_limits','radius'}:
        raise ValueError('未识别的键槽标注项目')
    issues=[]
    out=dict(issues=issues)
    if item.get('standard') not in (STANDARD,STANDARD.replace('-','—')):
        return dict(issues=['confirm_keyway_edition'])
    key=item.get('key')
    if not isinstance(key,(list,tuple)) or len(key)!=2 or not all(_number(v) and v>0 for v in key):
        return dict(issues=['confirm_key_section'])
    b,h=key
    if b not in _SECTIONS or _SECTIONS[b][0]!=h:
        return dict(issues=['non_table_key_section'])
    side=item.get('side')
    if side not in ('shaft','hub'):return dict(issues=['confirm_keyway_member'])
    hub=side=='hub'
    t=_SECTIONS[b][1+hub]/10
    delta=.1 if b<=6 else .2 if b<=32 else .3
    radius=next([low,high] for stop,low,high in (
        (4,.08,.16),(8,.16,.25),(18,.25,.40),(32,.40,.60),
        (50,.70,1.),(70,1.2,1.6),(100,2.,2.5)) if b<=stop)
    out.update(standard=STANDARD,side=side,key=list(key),width=b,depth=t,
               depth_limits=[0.,delta],radius_range=radius)
    joint=item.get('joint')
    if not isinstance(joint,str) or joint not in _BANDS:
        issues.append('confirm_joint_class')
    else:
        fit=_BANDS[joint][hub]
        out.update(joint=joint,fit=fit,width_limits=limits(b,fit))
    d=item.get('diameter')
    if not _number(d) or d<=0:issues.append('confirm_carrier_diameter')
    elif d<=b or (not hub and (d/2-t<0 or b*b+4*(d/2-t)**2>=d*d)):
        issues.append('check_diameter_and_seat_intersection')
    else:
        # Controlled drawing span, not a worst-case assembly stack.
        out.update(diameter=d,measure='d+t2' if hub else 'd-t1',
                   span=round(d+(t if hub else -t),9),span_limits=[0.,delta] if hub else [-delta,0.])
    for k,v in shown.items():
        if k=='radius':
            if not _number(v) or not radius[0]<=v<=radius[1]:issues.append('radius_outside_range')
        elif k in out and not _same(v,out[k]):
            issues.append('check_'+k)
    if issues and shown:out['shown']=shown
    return out


def prepare(action,seat):
    """Expand an approved selection without replacing any explicit tolerance."""
    from size_limits import member_spec,specification
    cfg=action.get('key_standard')
    if not isinstance(cfg,dict) or set(cfg)-_INPUTS:
        raise ValueError('键槽按标准标注须给定标准版本、键截面和联结种类，尺寸从本件量取')
    row=evaluate(dict(cfg,side=seat['kind'],diameter=seat['diameter'],
                      shown={k:seat[k] for k in ('width','span','depth')}))
    if row['issues']:raise ValueError('键槽待确认 '+', '.join(row['issues']))
    result=dict(action)
    for name,tol in (('width',8),('span',2)):
        field=name+'_spec'
        if not isinstance(action.get(field,{}),dict):raise ValueError('键槽公差设置无效')
        spec=dict(action.get(field,{}))
        if 'standard' in spec or 'pair' in spec:
            spec=member_spec(spec,row[name],'hole')
        proposed=dict(tol=tol,limits=row[name+'_limits'])
        if name=='width':proposed['fit']=row['fit']
        if not set(spec)<={'precision','middle','arrow',*proposed}:
            raise ValueError('标准键槽尺寸包含不兼容的标注方式')
        for k,v in proposed.items():
            if k in spec and not _same(spec[k],v):raise ValueError(field+' 与已选键槽标准不一致')
            spec.setdefault(k,v)
        specification(spec,2)
        result[field]=spec
    return result


def review_items(actions,seats):
    """Route design or geometry conflicts to the existing pre-write review."""
    for ix,a in enumerate(actions):
        if not isinstance(a,dict) or a.get('kind')!='keyway' or 'key_standard' not in a:continue
        rows=[s for s in seats if s['floor']==a.get('floor') and s['carrier']==a.get('carrier')]
        try:
            if len(rows)!=1:raise ValueError('须唯一确定本件槽底和相应的轴或毂孔')
            prepare(a,rows[0])
        except (ValueError,TypeError,KeyError,AttributeError) as exc:
            yield ['键槽剖面',dict(operation=ix,id=a.get('id'),view=a.get('view'),
                 requested=a['key_standard'],measured=rows,reason=str(exc))]
