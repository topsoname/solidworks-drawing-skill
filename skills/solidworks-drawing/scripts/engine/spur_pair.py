"""Nominal geometry and axial section of an external spur pair.

Explicitly unshifted full-depth, standard centre distance, 20 degree
involute. The section ordinate points from the first axis to the second.
This is drawing evidence, never a cutter or strength specification.
"""
from fractions import Fraction
from math import cos, isfinite, pi, sin


def _q(x):
    if type(x) not in (int,float) or not isfinite(x):raise ValueError('几何量须为有限数')
    return Fraction(str(x))


def _v(x):
    n=float(x)
    if not isfinite(n) or (x and not n):raise ValueError('齿轮尺寸超出范围')
    return n


def _two(x):
    if not isinstance(x,list) or len(x)!=2:raise ValueError('请依次给出两轮的值，未知量用 null')
    return x


def _equations(data):
    # unknowns are m, d1 and d2. Pitch, tip and root are diameters.
    if not isinstance(data,dict) or not data or set(data)-{
            'module_mm','teeth','pitch_mm','tip_mm','root_mm','center_mm'}:
        raise ValueError('请提供独立的名义齿轮参数')
    if 'module_mm' in data:yield 'module_mm',(1,0,0),_q(data['module_mm'])
    if 'center_mm' in data:yield 'center_mm',(0,1,1),2*_q(data['center_mm'])
    offsets={'pitch_mm':0,'tip_mm':2,'root_mm':Fraction(-5,2)}
    for name in ('teeth',*offsets):
        if name not in data:continue
        for i,x in enumerate(_two(data[name])):
            if x is None:continue
            if name=='teeth':
                if type(x)!=int or x<3:raise ValueError('给出的齿数须为整数并有正的名义齿根直径')
                n,k=-x,0
            else:
                n,k=offsets[name],_q(x)
            yield name+'.'+str(i+1),(n,1-i,i),k


def _solve(values):
    pivots={}
    dependencies={}
    for key,coefs,b in _equations(values):
        if not key.startswith('teeth.') and b<=0:raise ValueError('齿轮名义尺寸须为正数')
        v=list(map(Fraction,(*coefs,b)))
        used={key}
        for j in sorted(pivots):
            if not v[j]:continue
            v=[a-v[j]*k for a,k in zip(v,pivots[j])]
            used.update(dependencies[j])
        j=next((k for k in range(3) if v[k]),None)
        if j is None:
            if v[3]:return None,dict(issues=['gear_conflict'],conflicting_inputs=sorted(used))
        else:
            pivots[j]=[x/v[j] for x in v]
            dependencies[j]=used
    if len(pivots)<3:
        return None,dict(issues=['gear_incomplete'],degrees_of_freedom=3-len(pivots))
    x=[0,0,0]
    for k in (2,1,0):
        r=pivots[k]
        x[k]=r[3]-sum(r[j]*x[j] for j in range(k+1,3))
    if min(x)<=0:return None,dict(issues=['gear_impossible_size'])
    counts=[d/x[0] for d in x[1:]]
    if any(z.denominator!=1 or z<3 for z in counts):
        return None,dict(issues=['gear_invalid_count'],implied_teeth=[_v(z) for z in counts])
    return (x[0],*map(int,counts)),None


def _section(m,pitch,faces,near):
    if type(near)!=int or near not in (1,2):raise ValueError('须指定剖面啮合区露出哪一轮的齿顶')
    spans=[tuple(map(_q,_two(p))) for p in _two(faces)]
    if any(b<=a for a,b in spans):raise ValueError('两轮齿宽按同一轴向起点和正向给出')
    lo=max(a for a,b in spans)
    hi=min(b for a,b in spans)
    if hi<=lo:return None
    out=[]
    def line(kind,gear,y,start,end,style):
        if start<end:
            out.append(dict(feature=kind,member=gear,y_mm=_v(y),span_mm=[_v(start),_v(end)],
                            style=style))
    radii=[d/2 for d in pitch]
    common=radii[0]
    for idx,((a,b),r) in enumerate(zip(spans,radii),1):
        s=1 if idx==1 else -1
        for side in (s,-s):
            y=common if side==s else common-2*r*s
            line('root',idx,y-side*m*Fraction(5,4),a,b,'thick')
            tip=y+side*m
            if side==s and idx!=near:
                line('tip',idx,tip,a,lo,'thick')
                line('tip',idx,tip,lo,hi,'hidden')
                line('tip',idx,tip,hi,b,'thick')
            else:
                line('tip',idx,tip,a,b,'thick')
            if side!=s:line('pitch',idx,y,a,b,'chain')
    # Exactly one phase for the coincident pitch lines.
    line('pitch','shared',common,min(a for a,b in spans),max(b for a,b in spans),'chain')
    return dict(overlap_mm=[_v(lo),_v(hi)],lines=out)


def evaluate(item):
    if set(item)-{'id','kind','profile','given','axial_mm','near','compare'}:
        raise ValueError('请核对直齿轮副字段')
    if item.get('profile')!='standard_external_20_full_depth':
        return dict(issues=['gear_profile_unconfirmed'])
    if 'near' in item and 'axial_mm' not in item:raise ValueError('剖视须给出两轮的有效齿宽区间')
    solved,issue=_solve(item.get('given'))
    if issue:return issue
    m,n1,n2=solved
    p=[m*n1,m*n2]
    center=sum(p)/2
    alpha=pi/9
    out=dict(issues=[],module_mm=_v(m),teeth=[n1,n2],center_mm=_v(center),
             pitch_mm=[_v(x) for x in p],tip_mm=[_v(x+2*m) for x in p],
             root_mm=[_v(x-m*Fraction(5,2)) for x in p],
             base_mm=[_v(x)*cos(alpha) for x in p],clearance_mm=_v(m/4),
             driven_speed_per_driver=-_v(Fraction(n1,n2)))
    # Review generation and modification for small counts. A drawing may
    # still legitimately specify these. Never silently change the counts.
    out['review_undercut']=[i for i,z in enumerate((n1,n2),1) if z*sin(alpha)**2<2]
    if out['review_undercut']:out['issues'].append('gear_review_undercut')
    if 'axial_mm' in item:
        layout=_section(m,p,item['axial_mm'],item.get('near',1))
        if layout:out['section']=layout
        else:out['issues'].append('gear_faces_do_not_overlap')
    if 'compare' in item:
        conflicts=[]
        n=0
        for tag,coefs,actual in _equations(item['compare']):
            n+=1
            expected=sum(a*b for a,b in zip(coefs,(m,*p)))
            if expected==actual:continue
            key,_,s=tag.partition('.')
            value=out[key][int(s)-1] if s else out[key]
            conflicts.append(dict(field=tag,expected=value))
        if not n:raise ValueError('至少提供一个独立比对值')
        if conflicts:out.update(mismatches=conflicts);out['issues'].append('gear_mismatch')
    return out
