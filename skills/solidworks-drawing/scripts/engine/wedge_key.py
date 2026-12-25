"""Straight rectangular sunk taper keys. All lengths are in mm.

Two traces give axial station and radial coordinate in ONE assembled frame.
A key may project out of a hub. Extrapolating a roof beyond its end gives
spurious contacts. Do not reuse the top-clearance test of a parallel key.
"""
from math import sqrt
from axial_stack import _q, _value
from parallel_key import _interval, _minus, _mm


def _line(trace):
    if (not isinstance(trace,(tuple,list)) or len(trace)!=2 or
            any(not isinstance(p,(tuple,list)) or len(p)!=2 for p in trace)):
        raise ValueError('工作面需两个轴向坐标、向径点')
    (a,b),(c,d)=sorted((_q(x),_q(z)) for x,z in trace)
    if a==c or min(b,d)<=0:raise ValueError('核实向径及轴向跨度')
    return a,c,(d-b)/(c-a),b


def _z(line,x):
    a,_,slope,b=line
    return b+(x-a)*slope


def _end(room,groove,key,offset,out,issues):
    # Explicit square end against a full semicircle (no head/chamfer).
    # The nearest limiting point is the outer corner. Do not count the
    # whole nominal slot length as useful flat-bottomed length.
    r=groove[0]/2
    w=key[1]/2+abs(offset)
    if w>r:return  # already rejected by the straight flank test
    d=max(r-room,0)
    margin=r*r-w*w-d*d
    out['shaft_end_min_room_mm']=_value(r)-sqrt(_value(r*r-w*w))
    if margin<0:issues.append('square_corner_hits_round_end')
    elif margin==0:issues.append('square_corner_on_round_end')


def _sides(item,out,issues):
    w=_interval(item['width']) if 'width' in item else None
    if not w:issues.append('confirm_key_width')
    room=_q(item['shaft_tip_room']) if 'shaft_tip_room' in item else None
    for role in ('shaft','hub'):
        name=role+'_width'
        offset=role+'_offset'
        gap=_q(item[offset]) if offset in item else None
        if name not in item:
            issues.append('confirm_'+name)
            continue
        width=_interval(item[name])
        if w is None:continue
        delta=_minus(width,w)
        out[role+'_total_room_mm']=_mm(delta)
        if gap is None:issues.append('confirm_'+offset)
        else:
            out[role+'_side_room_mm']=[_mm([v/2+sign*gap for v in delta]) for sign in (1,-1)]
            if role=='shaft' and room is not None:_end(room,width,w,gap,out,issues)
        lo,hi=(v/2-abs(gap or 0) for v in delta)
        if hi<0:issues.append('flank_interference:'+role)
        elif hi==0:issues.append('flank_no_clearance:'+role)
        elif lo<=0:issues.append('flank_at_risk:'+role)


def _analyze(item,eps=0):
    if (not isinstance(item,dict) or set(item)-{'id','kind','width','shaft_width','hub_width',
            'shaft_offset','hub_offset','shaft_tip_room','key_top','hub_roof','slope',
            'on_floor','coaxial'} or item.get('kind','wedge_key')!='wedge_key'):
        raise ValueError('楔键复算字段无效')
    issues=[]
    out=dict(issues=issues)
    for field,problem in [('on_floor','confirm_key_seating'),('coaxial','confirm_concentricity')]:
        if field in item and type(item[field]) is not bool:raise ValueError('位置条件须为布尔值')
        if not item.get(field):issues.append(problem)
    _sides(item,out,issues)
    target=_q(item['slope']) if 'slope' in item else None
    if target==0:raise ValueError('楔键的指定斜度不能为零')
    lines={}
    for field in ('key_top','hub_roof'):
        if field not in item:
            issues.append('confirm_'+field)
            continue
        line=lines[field]=_line(item[field])
        span=line[1]-line[0]
        out[field+'_slope']=_value(line[2])
        if abs(line[2])*span<=eps:issues.append('no_wedge_slope:'+field)
        if target is not None and abs(line[2]-target)*span>eps:
            issues.append('slope_outside_target:'+field)
    if len(lines)<2:return out
    a,b=lines.values()
    x=max(a[0],b[0])
    y=min(a[1],b[1])
    if y-x<=eps:
        issues.append('no_working_span')
        return out
    out['engaged_x_mm']=_mm((x,y))
    if abs(a[2]-b[2])*(y-x)>eps:issues.append('unmatched_wedge_slopes')
    if item.get('coaxial') and item.get('on_floor'):
        gaps=[_z(b,p)-_z(a,p) for p in (x,y)]
        out['roof_gaps_mm']=_mm(gaps)
        if min(gaps)<-eps:issues.append('wedge_roof_interference')
        if max(gaps)>eps:issues.append('wedge_roof_gap')
    return out


def evaluate(item):
    return _analyze(item)
