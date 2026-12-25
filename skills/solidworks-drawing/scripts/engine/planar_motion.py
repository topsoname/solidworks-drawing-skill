"""Planar linkage construction with explicitly selected assembly branches.

Supports a common drive angle, fixed pivots, pin-in-slot, line or circle
intersections and points located on or offset from a connecting rod.
Positions in mm, positive X right, Y up. No dynamics or collisions inferred.
"""
from math import radians, cos, sin, sqrt, ceil, isfinite
from projection_intervals import xy, number


def _v(pt):
    return complex(*xy(pt))


def _coords(p):
    return [number(p.real), number(p.imag)]


def _key(name):
    if not isinstance(name,str) or not name.strip() or name.strip()!=name or any(ord(c)<32 for c in name):
        raise ValueError('每个点须有唯一名称')
    return name


def _positive(x):
    if number(x)<=0:
        raise ValueError('杆长及计算分辨率须为正')
    return x


def _names(names, known):
    if (not isinstance(names,list) or len(names)!=2 or
            not all(_key(k) in known for k in names) or names[0]==names[1]):
        raise ValueError('用两个已定义的不同点确定方向')
    return names


def _attr(d,keys):
    if not isinstance(d,dict) or set(d)!=set(keys.split()):
        raise ValueError('运动构件参数不完整或类型不支持')


def _prepare(item):
    if set(item)-{'kind','id','fixed','cranks','joints','trace','step_deg','sweep_deg',
                  'resolution_mm','compare','closed_cycle'}:
        raise ValueError('未知机构参数')
    fixed,cranks,joints=(item.get(k) for k in ('fixed','cranks','joints'))
    if (not isinstance(fixed,dict) or not fixed or not isinstance(cranks,list) or not cranks
            or not isinstance(joints,list) or len(cranks)+len(fixed)+len(joints)>100):
        raise ValueError('须给出固定点、曲柄和按依赖顺序排列的连接点')
    base={_key(k):_v(v) for k,v in fixed.items()}
    known=set(base)
    drivers={}
    for c in cranks:
        if not isinstance(c,dict):
            raise ValueError('曲柄定义不完整')
        limit=None
        if 'oscillate_deg' in c:
            limit=number(c['oscillate_deg'])
            if not 1.<=limit<360.:
                raise ValueError('单向摆角应在 1° 至不足一周之间')
        _attr(c,'point pivot radius_mm start_deg rotation'+(' oscillate_deg' if limit else ''))
        key,pivot=_key(c['point']),_key(c['pivot'])
        if (key in known or pivot not in base or c['rotation'] not in ('cw','ccw')):
            raise ValueError('曲柄须用不同的活动点、固定圆心及明确的转向')
        known.add(key)
        drivers[key]=(base[pivot],_positive(c['radius_mm']),number(c['start_deg'])%360.,
                      -1 if c['rotation']=='cw' else 1,limit)
    steps=[]
    for j in joints:
        if not isinstance(j,dict):
            raise ValueError('连杆点无效')
        k,mode=_key(j.get('point')),j.get('kind')
        if k in known:
            raise ValueError('活动点重名')
        if mode in ('slider','rocker'):
            if type(j.get('branch'))!=int or j['branch'] not in (-1,1):
                raise ValueError('应按初始装配确定交点的正负支')
        if mode=='slider':
            _attr(j,'kind point center guide length_mm branch')
            g,h=_names(j['guide'],base)
            if _key(j['center']) not in known or base[g]==base[h]:
                raise ValueError('滑块必须给出连杆起点和固定导向线')
            steps.append((k,mode,(j['center'],g,h),(_positive(j['length_mm']),j['branch'])))
        elif mode=='rocker':
            _attr(j,'kind point centers lengths_mm branch')
            a,b=_names(j['centers'],known)
            if not isinstance(j['lengths_mm'],list) or len(j['lengths_mm'])!=2:
                raise ValueError('两圆交点须给出对应两根杆长')
            r,s=map(_positive,j['lengths_mm'])
            steps.append((k,mode,(a,b),(r,s,j['branch'])))
        elif mode=='along':
            keys={'point','kind','line','fraction','distance_mm','normal_mm','guide_inside'}
            if (set(j)-keys or ('fraction' in j)==('distance_mm' in j) or
                    type(j.get('guide_inside',False))!=bool):
                raise ValueError('沿杆定位用有向长度或比例之一')
            a,b=_names(j.get('line'),known)
            offset=number(j.get('normal_mm',0))
            pin=j.get('guide_inside',False)
            if pin and (offset or 'fraction' in j):
                raise ValueError('核对导套时须给杆的实长，端点不得偏离杆线')
            steps.append((k,mode,(a,b),('fraction' in j,number(j.get('distance_mm',j.get('fraction'))),
                                         offset,pin)))
        elif mode=='translate':
            _attr(j,'kind point origin delta_mm')
            if _key(j['origin']) not in known:
                raise ValueError('平移须给出已知点')
            steps.append((k,mode,(j['origin'],),(_v(j['delta_mm']),)))
        else:
            raise ValueError('未实现这种约束，不能猜测连接关系')
        known.add(k)
    traces=item.get('trace')
    if (not isinstance(traces,list) or not traces or
            any(_key(k) not in known-base.keys() for k in traces) or len(set(traces))!=len(traces)):
        raise ValueError('须指明所求的活动点轨迹')
    return base,drivers,steps,traces


def _joint(kind, pts, args, eps):
    a=pts[0]
    if kind=='translate':
        return a+args[0],None
    w=pts[-1]-pts[-2]
    d=abs(w)
    if not isfinite(d) or d<=eps:
        return None,'axis_ambiguous'
    u=w/d
    if kind=='along':
        relative,x,y,pin=args
        if pin and d>x+eps:
            return None,'guide_outside'
        return a+u*complex(x*d if relative else x,y),None
    if kind=='slider':
        r,sgn=args
        local=(a-pts[1])*u.conjugate()
        rise=abs(local.imag)
        if rise>r+eps:
            return None,'guide_unreachable'
        if abs(rise-r)<=eps:
            return None,'toggle'
        return pts[1]+(local.real+sgn*sqrt((r-rise)*(r+rise)))*u,None
    r,s,sgn=args
    gap=min(r+s-d,d-abs(r-s))
    if gap < -eps:
        return None,'circles_disjoint'
    if gap<=eps:
        return None,'toggle'
    x=(d+(r-s)*(r+s)/d)*.5
    h2=(r-x)*(r+x)
    if h2<=0:
        return None,'unstable_intersection'
    return a+complex(x,sgn*sqrt(h2))*u,None


def _travel(t,limit):
    if limit is None:
        return t
    return limit-abs(t%(2.*limit)-limit)


def _breaks(limit,sweep):
    """Driver reversals are part of the construction even between steps."""
    if limit is not None:
        return [i*limit for i in range(1,ceil(sweep/limit)) if i*limit<sweep]
    return []


def _roots(coef,lo,hi):
    """Real roots of a low-degree polynomial on [-1,1] or a subinterval."""
    n=max(map(abs,coef))
    if not n:return
    coef=[x/n for x in coef]
    while abs(coef[-1])<1.e-14:coef.pop()
    if len(coef)==1:return
    if len(coef)==2:
        root=-coef[0]/coef[1]
        if lo<=root<=hi:yield root
        return
    def f(t):
        y=coef[-1]
        for c in reversed(coef[:-1]):y=c+t*y
        return y
    deriv=[i*x for i,x in enumerate(coef) if i]
    bounds=[lo,*_roots(deriv,lo,hi),hi]
    for i,left in enumerate(bounds):
        a=f(left)
        if abs(a)<1.e-12:yield left
        if i+1==len(bounds):break
        right=bounds[i+1]
        if a*f(right)>=0:continue
        for _ in range(50):
            mid=(left+right)*.5
            if f(mid)*a>0:left=mid
            else:right=mid
        yield (left+right)*.5


def _orbit(name,t,base,drivers):
    if name in base:return base[name],0j,0j
    o,r,alpha,sgn,limit=drivers[name]
    theta=radians((alpha+sgn*_travel(t,limit))%360.)
    p=r*complex(cos(theta),sin(theta))
    back=limit and int(t//limit)%2
    return o,p,(-1j if back else 1j)*sgn*p


def _extremes(base,drivers,steps,sweep):
    """Check direct guide distances over continuous constant-speed legs.

    A relative vector is A + B cos(t) + C sin(t). Its squared length has
    harmonics of order at most two, even with two opposed moving cranks.
    Compound downstream constraints still need an independent check.
    """
    from math import atan, degrees, tan
    out=set()
    def dot(a,b):
        return (a*b.conjugate()).real
    for _,mode,names,_ in steps:
        if mode=='translate':continue
        begin,end=names[:2]
        if any(k not in base and k not in drivers for k in (begin,end)):continue
        limits={0.,sweep}
        if sweep>180.:limits.add(180.)
        for k in (begin,end):
            if k in drivers:limits.update(_breaks(drivers[k][-1],sweep))
        line=None
        if mode=='slider':
            line=base[names[2]]-base[names[1]]
            line=(line/abs(line))*1j
        limits=sorted(limits)
        for t0,t1 in zip(limits,limits[1:]):
            mid=(t0+t1)*.5
            dif=[b-a for a,b in zip(_orbit(begin,mid,base,drivers),
                                      _orbit(end,mid,base,drivers))]
            a,b,c=[dot(d,line) for d in dif] if line is not None else dif
            u,v=2*dot(a,c),-2*dot(a,b)
            w,z=2*dot(b,c),dot(c,c)-dot(b,b)
            bound=tan(radians(t1-t0)*.25)
            for x in _roots([u+w,2*v+4*z,-6*w,2*v-4*z,-u+w],-bound,bound):
                t=mid+2.*degrees(atan(x))
                if 0<t<sweep:out.add(round(t,10))
    return out


def evaluate(item):
    base,drivers,steps,traces=_prepare(item)
    sweep=_positive(item.get('sweep_deg',360.))
    inc=_positive(item.get('step_deg',15.))
    eps=_positive(item.get('resolution_mm',.001))
    if sweep>360. or not .25<=inc<=360.:
        raise ValueError('一次给出一程或一周，步长取 0.25 至 360 度')
    if type(item.get('closed_cycle',False))!=bool:
        raise ValueError('closed_cycle 须为布尔值')
    periodic=all(min(_travel(sweep,limit)%360.,(-_travel(sweep,limit))%360.)<1.e-9
                 for _,_,_,_,limit in drivers.values())
    refs=item.get('compare',[])
    if not isinstance(refs,list) or len(refs)>1440:
        raise ValueError('按角度列出轨迹比对点')
    targets={}
    for r in refs:
        _attr(r,'point at_deg xy_mm')
        t,key=number(r['at_deg']),_key(r['point'])
        if not 0<=t<=sweep or key not in traces or key in targets.get(t,{}):
            raise ValueError('核对项应给定行程内互不重复的轨迹点')
        targets.setdefault(t,{})[key]=_v(r['xy_mm'])
    angles={i*inc for i in range(ceil(sweep/inc)) if i*inc<sweep}
    angles.update((0.,sweep))
    turns=set()
    for _,_,_,_,limit in drivers.values():
        turns.update(_breaks(limit,sweep))
    angles.update(turns)
    angles.update(targets)
    construction=angles.copy()
    # Keep requested labels. Avoid nearly coincident analysis-only stations.
    for x in _extremes(base,drivers,steps,sweep):
        if 0<x<sweep and not any(abs(x-t)<1.e-8 for t in angles):
            angles.add(x)
    rows,issues=[],[]
    if item.get('closed_cycle') and not periodic:
        issues.append('incomplete_cycle')
    for t in sorted(angles):
        pos=base.copy()
        for key,(o,r,a,sgn,limit) in drivers.items():
            phi=radians((a+sgn*_travel(t,limit))%360.)
            pos[key]=o+r*complex(cos(phi),sin(phi))
        reasons={}
        for k,kind,names,params in steps:
            if any(p not in pos for p in names):
                reasons[k]='unresolved_parent'
                continue
            where,why=_joint(kind,[pos[u] for u in names],params,eps)
            if why:
                reasons[k]=why
                if k+':'+why not in issues:
                    issues.append(k+':'+why)
            else:
                pos[k]=where
        for k,expect in targets.get(t,{}).items():
            if k in pos and abs(pos[k]-expect)>eps:
                issues.append(f'{k}@{t:g}:position_conflict')
        row=dict(at_deg=t,points={k:_coords(v) for k,v in pos.items() if k not in base})
        if t not in construction:
            row['analysis_only']=True
        if t in turns:
            row['reversal']=True
        if reasons:
            row['unresolved']=reasons
        rows.append(row)
    coverage={}
    for k in traces:
        good=[r['points'][k] for r in rows if k in r['points']]
        info=dict(resolved=len(good),requested=len(rows))
        if good:
            x,y=zip(*good)
            info['sample_bounds_mm']=[min(x),min(y),max(x),max(y)]
        if len(good)==len(rows) and periodic:
            info['closure_mm']=abs(_v(good[0])-_v(good[-1]))
            if info['closure_mm']>eps:
                issues.append(k+':not_closed')
        coverage[k]=info
    return dict(issues=issues,stations=rows,trace=coverage,complete_cycle=periodic)
