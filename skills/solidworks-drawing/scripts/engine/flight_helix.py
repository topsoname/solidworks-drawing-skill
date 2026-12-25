"""Axial view and end view of a *single* ideal helicoid on a solid shaft.

The positive x axis points to the right on the front view. Looking from
its left end, the starting radius is at start_deg measured anti-clockwise from the
rightmost point. Increasing x turns the LH flight anti-clockwise there.
No multiple starts, thickness, taper, thread conventions or material sizing.
"""
from math import asin, atan2, ceil, cos, degrees, floor, hypot, pi, radians, sin
from projection_intervals import number


def _union(points):
    result=[]
    for x in sorted(points):
        if not result or x-result[-1]>1.e-8:
            result.append(x)
    return result


def _active(a,inner,outer):
    s,c=sin(radians(a)),cos(radians(a))
    near=c>=-1.e-12
    clear=abs(s)*outer>=inner-1.e-10
    lines=[]
    if near:lines.append('root')
    if near or clear:lines.append('tip')
    if not (near and clear and s>0.):lines.append('top')
    if not (near and clear and s<0.):lines.append('bottom')
    return lines


def visible_ranges(phase,sign,end,inner,outer):
    """Split exactly at tangent, silhouette and occlusion events, not a grid."""
    a=degrees(asin(inner/outer))
    events=[0.,end]
    for angle in (90.,270.,a,180.-a,180.+a,360.-a):
        t=(sign*(angle-phase))%360.
        for k in range(ceil(end/360.)):
            if 1.e-8<t+k*360.<end-1.e-8:events.append(t+k*360.)
    edges=_union(events)
    runs={k:[] for k in ('tip','root','top','bottom')}
    for lo,hi in zip(edges,edges[1:]):
        for line in _active(phase+sign*.5*(lo+hi),inner,outer):
            rows=runs[line]
            if rows and rows[-1][1]==lo:rows[-1][1]=hi
            else:rows.append([lo,hi])
    return runs


def evaluate(item):
    if set(item)-{'id','kind','shaft_mm','outside_mm','hand','lead_mm','turns',
                  'length_mm','start_deg','divisions','compare','resolution_mm','labels'}:
        raise ValueError('这里只处理单头、等导程、等直径的薄螺旋面，先确认截面及起点')
    d,D=(number(item.get(k)) for k in ('shaft_mm','outside_mm'))
    pitch=number(item.get('lead_mm'))
    phase=number(item.get('start_deg'))%360.
    n=item.get('divisions',12)
    hand=item.get('hand')
    eps=number(item.get('resolution_mm',.001))
    if not (0.<d<D and pitch>0. and eps>0. and hand in ('LH','RH')
            and type(n)==int and 4<=n<=360):
        raise ValueError('须明确大小径、导程、旋向及每圈等分数')
    if 'length_mm' not in item and 'turns' not in item:
        raise ValueError('给轴向长度或转数，不能用图幅反推')
    turns=number(item['turns']) if 'turns' in item else number(item['length_mm'])/pitch
    if not 0.<turns<=100. or turns*n>7200:
        raise ValueError('转数或等分数超出作图范围')
    labels=item.get('labels',dict(center='P',root='Q'))
    if (not isinstance(labels,dict) or set(labels)-{'center','root','tip'} or
            any(not isinstance(s,str) or not 1<=len(s)<=6 or s!=s.strip()
                or not s.isprintable()for s in labels.values()) or
            len(set(labels.values()))!=len(labels)):
        raise ValueError('按题面给不同的轴心、根部和外缘代号')
    span=turns*360.
    sign=1 if hand=='LH' else -1
    length=turns*pitch
    inner,outer=d/2,D/2
    issues=[]
    if 'length_mm' in item:
        actual=number(item['length_mm'])
        if actual<=0:raise ValueError('轴段长度须为正')
        if abs(length-actual)>eps:issues.append('length_lead_turns')
    def sample(t):
        a=phase+sign*t
        c,s=cos(radians(a)),sin(radians(a))
        return dict(at_deg=t,left_deg=a%360.,x_mm=pitch*t/360.,
                    tip_mm=outer*s,root_mm=inner*s,
                    end_tip_mm=[outer*c,outer*s],end_root_mm=[inner*c,inner*s],
                    visible=_active(a,inner,outer))
    grid=_union([0.,span]+[i*360./n for i in range(1,ceil(turns*n)) if i*360./n<span-1.e-8])
    checks=item.get('compare',[])
    if not isinstance(checks,list) or len(checks)>7200:
        raise ValueError('复核点按转角列出')
    seen=set()
    for q in checks:
        if (not isinstance(q,dict) or 'at_deg' not in q or len(q)<2 or
                set(q)-{'at_deg','left_deg','x_mm','tip_mm','root_mm'}):
            raise ValueError('按正转过的角度比对端视相位或主视图位置')
        t=number(q['at_deg'])
        if t in seen or not 0<=t<=span:
            raise ValueError('重复或超出叶片区间的转角')
        seen.add(t)
        row=sample(t)
        for key in sorted(set(q)-{'at_deg'}):
            delta=number(q[key])-row[key]
            if key=='left_deg':
                failed=abs((delta+180.)%360.-180.)>1.e-6
            else:failed=abs(delta)>eps
            if failed:issues.append(f'{t:g}:conflict_{key}')
    return dict(issues=issues,labels=dict(labels),length_mm=length,turns=turns,phase_deg=phase,direction=sign,
                lead_mm=pitch,shaft_mm=d,outside_mm=D,divisions=n,
                lead_angle_deg=degrees(atan2(pitch,pi*D)),
                tip_length_mm=turns*hypot(pitch,pi*D),
                root_length_mm=turns*hypot(pitch,pi*d),
                ranges_deg=visible_ranges(phase,sign,span,inner,outer),
                stations=[sample(t) for t in grid])
