"""Spatial distance from paired projectors, keeping trims and calibration.

Only finite geometry admits the endpoint-error bound used here. A length
measured from a practice print cannot authorize a production dimension.
"""
from math import dist,hypot,sqrt,ulp
from projector_marks import registered
from projection_intervals import number
from folded_projection import _frame,_point,_delta,_cross,_dot,_unit,_allowed


def _at(ends,t):
    return tuple(x+t*(y-x) for x,y in zip(ends[0],ends[-1]))


def closest(first,second,extend,eps):
    """Interior stationary point plus all finite boundary minima.

    A length on an extension is permitted only if the request explicitly
    refers to an infinite axis. Never clamp two skew parameters in tandem.
    """
    rows=first,second
    v=[_delta(r[0],r[-1]) for r in rows]
    lengths=[hypot(*d)for d in v]
    if any(len(r)>1 and h<=eps for r,h in zip(rows,lengths)):
        return {},['short_edge']
    dirs=[_unit(d) if h else d for h,d in zip(lengths,v)]
    tests=set()
    flags=[]
    def project(i,t):
        j=1-i
        w=_delta(rows[j][0],_at(rows[i],t))
        u=_dot(dirs[j],w)/lengths[j] if lengths[j] else 0.
        if not extend[j]:u=min(1.,max(0.,u))
        tests.add((t,u) if i==0 else (u,t))
    for i,row in enumerate(rows):
        if not extend[i]:
            for t in range(len(row)):project(i,float(t))
    if all(lengths):
        n=_cross(*dirs)
        sine=hypot(*n)
        gap=_delta(first[0],second[0])
        if sine>32*ulp(1.):
            unit=_unit(n)
            t=_dot(_cross(gap,dirs[1]),unit)/sine/lengths[0]
            u=_dot(_cross(gap,dirs[0]),unit)/sine/lengths[1]
            if all(free or 0<=s<=1 for s,free in zip((t,u),extend)):tests.add((t,u))
            if sine*min(lengths)<=2*eps:flags.append('unstable_direction')
        else:
            if not tests:project(0,0.)
            if sine:flags.append('unstable_direction')
            # Parallel finite lines have more than one minimum only
            # when their intervals along the common axis overlap.
            a,b=sorted(_dot(_delta(first[0],q),dirs[0]) for q in second)
            if any(extend) or min(lengths[0],b)>max(0.,a)+eps:
                flags.append('nonunique_feet')
    def pair(ts):return [_at(row,t) for row,t in zip(rows,ts)]
    ts=min(tests,key=lambda x:(dist(*pair(x)),x))
    a,b=pair(ts)
    h=number(dist(a,b))
    kinds=[]
    for row,t in zip(rows,ts):
        kinds.append('point' if len(row)==1 else 'extension' if not 0<=t<=1 else
                     'end' if t in (0.,1.) else 'interior')
    return dict(length_mm=h,parameters=list(ts),feet_mm=[a,b],where=kinds,
                front_mm=hypot(a[0]-b[0],a[2]-b[2]),plan_mm=hypot(a[0]-b[0],a[1]-b[1]),
                height_mm=abs(b[2]-a[2])),flags


def _calibration(job):
    if 'print_scale' not in job and 'measure_print' not in job:
        return number(job.get('mm_per_unit',1)),None
    if job.get('measure_print') is not True or 'mm_per_unit' in job:
        raise ValueError('题目须明确允许量图，一次只用一种比例依据')
    data=job.get('print_scale')
    _allowed(data,('bar_units','bar_error','length_mm','coordinate_error','uniform'))
    if data.get('uniform') is not True:
        raise ValueError('量图须先确认两投影在同一等比例区域')
    w,d,l,e=(number(data.get(k))for k in ('bar_units','bar_error','length_mm','coordinate_error'))
    if not 0<d<w or l<=0 or e<=0:raise ValueError('校尺长度和读数误差须有效')
    return l/w,(w,d,e)


def _set(job):
    points=job.get('points')
    refs=job.get('features')
    ext=job.get('extend',[False,False])
    if not isinstance(points,dict) or not isinstance(refs,list) or len(refs)!=2:
        raise ValueError('给出成对投影以及两组点名')
    if not isinstance(ext,list) or len(ext)!=2 or any(type(t)!=bool for t in ext):
        raise ValueError('分别指定是否允许取无限直线')
    for group,infinite in zip(refs,ext):
        if (not isinstance(group,list) or not 1<=len(group)<=2 or
                any(type(n)!=str or n not in points or not n or n.strip()!=n for n in group)
                or len(set(group))!=len(group) or infinite and len(group)!=2):
            raise ValueError('每组给一个点或一直线上的两个不同点')
    if set(points)!={p for r in refs for p in r}:raise ValueError('只需要参与计算的同名点')
    return refs,ext


@registered
def evaluate(job):
    _allowed(job,('id','kind','axis','y_down','mm_per_unit','resolution_mm','points',
                  'features','extend','measure_print','print_scale','decimals'))
    refs,ext=_set(job)
    scale,bar=_calibration(job)
    eps=number(job.get('resolution_mm',1.e-6))
    digits=job.get('decimals',2)
    if scale<=0 or eps<=0 or type(digits)!=int or not 0<=digits<=8:
        raise ValueError('比例、分辨率和显示位数须明确')
    if bar:eps=max(eps,2*bar[2]*scale)
    read=_frame(dict(job,mm_per_unit=scale),eps)
    issues=[]
    xyz={}
    for k,v in job['points'].items():
        _allowed(v,('front','plan'))
        pos,why=_point(v,read,eps)
        if why=='misaligned':issues.append(k+':misaligned')
        else:xyz[k]=pos['xyz_mm']
    out=dict(issues=issues,source='measured_exercise' if bar else 'registered',points_mm=xyz)
    if issues:return out
    a,b=[[xyz[n] for n in r] for r in refs]
    closest_pair,flags=closest(a,b,ext,eps)
    issues.extend(flags)
    if not closest_pair:return out
    out.update(closest_pair)
    out['projected_feet']=[{v:_at([job['points'][k][v] for k in names],t)
                        for v in ('plan','front')} for names,t in zip(refs,out['parameters'])]
    if not bar:return out
    if any(ext):
        issues.append('print_infinite_extension')
        return out
    # Under one common calibration, move each vertex by at most sqrt(3)*e
    # in registered units. Every convex interpolation moves by no more.
    # Thus the two finite sets' separation changes by at most twice that
    # bound. No assumptions about which foot remains optimal are needed.
    w,delta,e=bar
    if eps>2*e*scale and any(abs(read(v['front'])[0]-read(v['plan'])[0])>2*e*scale
                              for v in job['points'].values()):
        issues.append('print_registration_conflict')
        return out
    d=out['length_mm']
    gap=2*sqrt(3)*e*scale
    lo=max(0.,d-gap)*w/(w+delta)
    hi=(d+gap)*w/(w-delta)
    out['range_mm']=[lo,hi]
    rounded=round(d,digits)
    if max(abs(rounded-lo),abs(hi-rounded))<.5*10**(-digits):
        out['exercise_mm']=rounded
    else:issues.append('print_rounding_uncertain')
    return out
