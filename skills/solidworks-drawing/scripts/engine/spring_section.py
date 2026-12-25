"""Cylindrical round-wire compression springs, drawing exercises only.

The ground-end height convention must be supplied. Never recover winding
hand from a conventional view or turn drawing proportions into load ratings.
"""
from math import hypot,isclose
from projection_intervals import number

STANDARD='GB/T 4459.4-2003'
_DIMS={'wire','outer','mean','inner','active','support','total','pitch','free'}
_END='closed_ground'


def _same(a,b):
    return isclose(a,b,rel_tol=1.e-9,abs_tol=1.e-7)


def _positive(x):
    if not 0<number(x)<1.e6:raise ValueError('给定尺寸和圈数须为正数')
    return float(x)


def evaluate(item):
    if set(item)-_DIMS-{'kind','id','standard','ends','hand','hand_required','depicted',
                         'shown','omit'}:
        raise ValueError('仅复核圆柱压缩弹簧的图样条件')
    if item.get('standard') not in (STANDARD,STANDARD.replace('-','—')):
        return dict(issues=['confirm_spring_edition'])
    if item.get('ends')!=_END:return dict(issues=['confirm_ground_ends'])
    for k in ('omit','hand_required'):
        if k in item and type(item[k]) is not bool:raise ValueError('核实省略画法与旋向是否受控')
    hand=item.get('hand')
    drawn=item.get('depicted','right')
    if hand not in (None,'left','right') or drawn not in ('left','right'):
        raise ValueError('区分实物和图示旋向')
    issues=[]
    out=dict(issues=issues,depicted=drawn,hand=hand)
    if drawn=='left' and hand!='left':issues.append('check_spring_depiction')
    if item.get('hand_required') and hand is None:issues.append('confirm_winding_hand')
    if hand and (item.get('hand_required') or hand=='left'):out['hand_note']=hand
    data={k:_positive(item[k]) for k in sorted(_DIMS.intersection(item))}
    shown=item.get('shown',{})
    if not isinstance(shown,dict) or set(shown)-_DIMS-{'hand_note'}:
        raise ValueError('未识别的弹簧图样参数')
    if 'shown' in item:
        if 'hand_note' in shown:
            if shown['hand_note'] not in ('left','right'):raise ValueError('核实已注旋向')
            if hand is None or hand!=shown['hand_note']:issues.append('check_winding_note')
        elif 'hand_note' in out:issues.append('missing_winding_note')
    # D1, D, D2 form an arithmetic progression. Any two can locate d.
    index={'inner':-1,'mean':0,'outer':1}
    known=[k for k in index if k in data]
    d=data.get('wire')
    if d is None and len(known)>1:
        a,b=known[:2]
        d=(data[b]-data[a])/(index[b]-index[a])
    if d is None or not known:
        issues.append('confirm_wire_and_diameter')
        return out
    mean=data[known[0]]-index[known[0]]*d
    if mean<=d or d<=0:
        issues.append('spring_diameters_inconsistent')
        return out
    calc=dict(wire=d,mean=mean,inner=mean-d,outer=mean+d)
    present=[k for k in ('active','support','total') if k in data]
    n,s,z=[data.get(k) for k in ('active','support','total')]
    h,t=data.get('free'),data.get('pitch')
    if len(present)>=2:
        if n is None:n=z-s
        if s is None:s=z-n
    if s is not None and n is None and h is not None and t is not None:
        n=(h-(s-.5)*d)/t
    if n is not None and s is not None:
        if n<=0 or s<=.5:issues.append('check_active_and_support')
        else:
            calc.update(active=n,support=s,total=n+s)
            if t is None and h is not None:t=(h-(s-.5)*d)/n
            if t is not None:
                if t<=d:issues.append('check_free_pitch')
                else:calc.update(pitch=t,free=n*t+(s-.5)*d)
            else:issues.append('confirm_free_height_or_pitch')
            if item.get('omit') and n<=4:issues.append('show_active_turns')
            out['omit']=item.get('omit',n>4)
    else:issues.append('confirm_active_and_support')
    for key,value in calc.items():
        if key in data and not _same(data[key],value):issues.append('inconsistent_'+key)
        if key in shown and not _same(_positive(shown[key]),value):issues.append('check_'+key)
    out.update(calc)
    return out


def _pair(p,q,r):
    dx,dy=q[0]-p[0],q[1]-p[1]
    u,v=-dy*r/hypot(dx,dy),dx*r/hypot(dx,dy)
    return [[(x+s*u,y+s*v) for x,y in (p,q)] for s in (-1,1)]


def section(item):
    """Rear half of an axial section. Points in mm, increasing downward.

    Two and a half support turns in the reference construction. A broken
    section places each group from its own end, even for half active turns.
    """
    out=evaluate(item)
    if out['issues']:return out
    d,D,H,n,t=[out[k] for k in ('wire','mean','free','active','pitch')]
    # Keep numerical evaluation available for other support constructions.
    if not _same(out['support'],2.5):
        out['issues'].append('confirm_end_construction')
        return out
    if not out['omit'] and (not _same(n,round(n)) or n>120 or n<1):
        out['issues'].append('confirm_full_turn_layout')
        return out
    if t*D/hypot(D,t/2)<=d:
        out['issues'].append('check_coil_clearance')
        return out
    l=-D/2 if out['depicted']=='right' else D/2
    r=d/2
    pairs=[((l,r),(-l,d))]
    if out['omit']:
        ends=[d+t,H-d-t,H-d]
    else:ends=[d+i*t for i in range(1,round(n)+1)]
    pairs.extend(((l,stop-t/2),(-l,stop)) for stop in ends)
    pairs.append(((l,H-r),(-l,H)))
    out.update(pairs=pairs,tangents=[_pair(p,q,r) for p,q in pairs],
               half_ends=[(-l,0),(-l,H)])
    return out
