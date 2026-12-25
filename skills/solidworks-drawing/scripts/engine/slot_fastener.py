"""Travel in a straight, two-level obround slot with captive hex heads.

Planar geometry only. Each bolt remains on the slot centreline. All heads
have the same orientation. Positive longitudinal hole play is reported as a
separate feasibility bound, never silently used as a design clearance.
"""
from math import acos, cos, sin, pi, radians, sqrt
from axial_stack import _q, _value, _pair

EPS=1.e-8


def _mm(a):
    return _value(_q(a))


def _positive(a):
    x=_mm(a)
    if x<=0:raise ValueError('实际尺寸须为正')
    return x


def _slot(row,deep=False):
    fields={'ends_mm','width_mm'}
    if deep:fields.add('depth_mm')
    if not isinstance(row,dict) or set(row)!=fields:
        raise ValueError('给出圆端圆心两站、槽宽，沉槽另给槽深')
    l,h=map(_mm,_pair(row['ends_mm']))
    if h<l:raise ValueError('圆端中心位置须按移动方向排序')
    return l,h,_positive(row['width_mm'])/2


def _hex(row):
    """Regular hexagon, optionally limited by a coaxial turning diameter."""
    if not isinstance(row,dict) or set(row)!={'flats_mm','height_mm','corners','flat_deg'}:
        raise ValueError('需给出头高、对边、平面方向及尖角或实测截角圆直径')
    s=_positive(row['flats_mm'])/2
    a=radians(_mm(row['flat_deg'])%60)
    R=s/cos(pi/6)
    r=R if row['corners']=='sharp' else _positive(row['corners'])/2
    if r<s or r>R+EPS:raise ValueError('截角圆直径应介于对边及理想对角之间')
    r=min(r,R)
    # Containment of every flat follows by convexity. On a concentric
    # corner arc extrema of the permissible shift lie on a cardinal ray
    # or at an arc end (when radii coincide a whole arc may attain it).
    normals=[a+j*pi/3 for j in range(6)]
    da=acos(s/r)
    rays=[v+w for v in normals for w in (da,-da)]
    for p in (0,pi/2,pi,3*pi/2):
        if r*max(cos(v-p) for v in normals)<=s+EPS:rays.append(p)
    gap=2*min(r,s/max(sin(v) for v in normals))
    return [(r*cos(v),r*sin(v)) for v in rays],gap,_positive(row['height_mm'])


def _head_limit(points,slot):
    l,h,r=slot
    if max(abs(x) for x,y in points)>r+EPS:return None
    margins=[(sqrt(max(0.,r*r-x*x))-y,(x,y)) for x,y in points]
    slack,corner=min(margins)
    return [l-slack,h+slack],corner


def _travel(L,H,offsets,pitch,play):
    """Intersect per-hole intervals with the ordered spacing constraints."""
    n=len(offsets)
    if H-L<(n-1)*pitch-EPS:return None
    left,right=L,H-(n-1)*pitch
    reach=None
    for i,d in enumerate(offsets):
        x=d-i*pitch
        reach=x if reach is None else max(x,reach)
        if reach-x>2*play+EPS:return None
    q=[d-i*pitch for i,d in enumerate(offsets)]
    a,b=left-min(q)-play,right-max(q)+play
    if a>b+EPS:return None
    return [a,max(a,b)]


def _trial(t,L,H,offsets,pitch,play):
    """Prefer nominal centres. Reserve room for all downstream bolts."""
    upper=H
    bounds=[]
    for q in reversed(offsets):
        upper=min(upper,t+q+play)
        bounds.append(upper)
        upper-=pitch
    y=[]
    lower=L
    for q,cap in zip(offsets,reversed(bounds)):
        lower=max(lower,t+q-play)
        if lower>cap+EPS:return None
        v=max(lower,min(t+q,cap))
        y.append(v)
        lower=v+pitch
    return y


def evaluate(item):
    if set(item)-{'kind','id','shank_slot','recess','head','bolt_mm','hole_mm',
                  'offsets_mm','positions_mm'}:
        raise ValueError('未识别的沉槽行程参数')
    l,h,r=_slot(item['shank_slot'])
    recess=_slot(item['recess'],True)
    pts,gap,height=_hex(item['head'])
    size=_positive(item['bolt_mm'])
    hole=_positive(item['hole_mm'])
    play=(hole-size)/2
    for key in ('positions_mm','offsets_mm'):
        if not isinstance(item[key],list) or not item[key]:
            raise ValueError('须列出孔位及待查行程位置')
    offsets=sorted(map(_mm,item['offsets_mm']))
    targets=list(map(_mm,item['positions_mm']))
    if any(b-a<hole-EPS for a,b in zip(offsets,offsets[1:])):
        raise ValueError('仅支持同排独立圆孔')
    if recess[2]<r or recess[0]-recess[2]>l-r+EPS or recess[1]+recess[2]<h+r-EPS:
        raise ValueError('仅支持沉槽平面覆盖直通槽的同向双层圆端槽')
    axial=_positive(item['recess']['depth_mm'])-height
    bound=_head_limit(pts,recess)
    r0=r-size/2
    span=[l-r0,h+r0]
    pitch=max(gap,size)
    out=dict(shank_centres_mm=span,head_recess_mm=axial,
             head_projected_width_mm=2*max(abs(x) for x,y in pts),
             min_centre_pitch_mm=pitch,offsets_mm=offsets,hole_play_mm=play,issues=[])
    issues=out['issues']
    if play<-EPS:issues.append('shank_larger_than_hole')
    if axial<-EPS:issues.append('head_projects_below_recess')
    if r0<-EPS:issues.append('shank_larger_than_slot')
    if not bound:issues.append('head_larger_than_slot')
    else:
        ends,point=bound
        out.update(head_centres_mm=ends,limiting_corner_mm=point)
        if ends[0]>ends[1]+EPS:issues.append('head_longer_than_slot')
    if issues:return out
    if out['head_projected_width_mm']<=2*r+EPS:issues.append('check_head_retention')
    L,H=max(ends[0],span[0]),min(ends[1],span[1])
    nominal=_travel(L,H,offsets,pitch,0)
    possible=_travel(L,H,offsets,pitch,play)
    out.update(centres_mm=[L,H],centred_travel_mm=nominal,with_play_mm=possible,trials=[])
    if possible is None:
        issues.append('no_common_placement')
        return out
    for i,t in enumerate(targets):
        row=dict(position_mm=t)
        out['trials'].append(row)
        trial=_trial(t,L,H,offsets,pitch,play)
        if trial is None:
            row.update(status='outside',excess_mm=max(possible[0]-t,t-possible[1],0.))
            issues.append('outside_travel:'+str(i))
            continue
        delta=[v-q-t for v,q in zip(trial,offsets)]
        row.update(centres_mm=trial,adjust_mm=delta,status='centred')
        if max(map(abs,delta))>EPS:
            row['status']='uses_hole_play'
            issues.append('confirm_hole_play:'+str(i))
    return out
