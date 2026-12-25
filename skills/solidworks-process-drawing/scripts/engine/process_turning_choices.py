"""Compare axial control chains on a nominal, measured rough-turn contour.

A candidate can restart at the end already specified for that arm. It cannot
move a datum, change a bridge, remove the overall length, or enlarge a
tolerance. No measured drawing, stock allowance or approval is fabricated.
"""
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction

from process_chain import fields,fmt,number,require
from process_printed_chain import m_deviation
from process_rough_contour import trace
from process_rough_limits import GRADE,_chain,_limits,_paths
from process_turning_controls import _origins,_section,scheme,turn_plan


def _width(x,role='linear'):
    return number(m_deviation(fmt(x),role))


def _segments(profile,spec):
    from process_diameter_groups import groups
    rows={v['face']:v for v in profile['profile']}
    if any(r['kind']==4003 for r in rows.values()):
        from process_turning_bevels import ordinary
        require('bevel_rule'in spec,'有锥面，应先确认哪些是本序的等边倒角')
        ordinary(profile,spec['bevel_rule'])
    slots={f for g in groups(profile) for f in g.get('interruptions',[])}
    outer=sorted((s for s in profile['segments'] if s['side']=='outer'),key=lambda s:s['ends'])
    direct=spec.get('direct_segments',[])
    require(isinstance(direct,list),'直接读数要求应为轴段清单')
    fixed={_section(outer,m) for m in direct}
    require(len(fixed)==len(direct),'同一轴段重复指定直接读数')
    limits={}
    minimums=spec.get('minimums',[])
    require(isinstance(minimums,list),'有效接触长度需按本次实面给出')
    for item in minimums:
        fields(item,('face','minimum_mm'))
        key=item['face']
        value=number(item['minimum_mm'])
        require(type(key)is int and key not in limits and value>0,'各外圆仅可指定一个正接触长度')
        limits[key]=value
    result=[]
    for i,s in enumerate(outer):
        wall=s['wall_face']
        trims={}
        for f in s['members']:
            if f==wall:
                continue
            v=rows[f]
            a,b=[abs(number(q)-number(r))for q,r in zip(v['start'],v['stop'])]
            require(v['kind'] in (4003,4005) and abs(a-b)<=Fraction(1,100000),
                    '只支持与轴线成 45° 的倒角及相切四分之一圆角')
            trims[f]=a
        span=number(s['span'])
        straight=span-sum(trims.values())
        require(straight>0 and abs(straight-number(s['straight_length']))<=Fraction(1,100000),
                '直长与实际轮廓切点不符')
        result.append(dict(s,straight_nominal=straight,trims=trims,slot=wall in slots,
                           fixed=i in fixed,minimum=limits.pop(wall,None),
                           trim_tolerance=sum(_width(x,'corner')for x in trims.values())))
    require(not limits,'轴向长度要求应对应本序的外圆实面')
    return result


@dataclass(frozen=True)
class _State:
    error: Fraction=Fraction(0)
    ratio: Fraction=Fraction(0)
    missed: int=0
    resets: tuple=()

    def rank(self):
        return self.missed,self.ratio,len(self.resets),self.error,self.resets


def _advance(state,s,tol,origin_error,station=None,indirect=False):
    if indirect and s['fixed']:
        return None
    spread=tol+s['trim_tolerance']
    length=s['straight_nominal']
    low=length-spread
    if low<=0 or s['minimum'] is not None and low<s['minimum']:
        return None
    return _State(origin_error,max(state.ratio,spread/length),
                  state.missed+int(indirect and s['slot']),
                  state.resets+(() if station is None else (station,)))


def _frontier(states):
    """A future shoulder only depends on the error back to its end datum."""
    kept=[]
    for candidate in sorted((c for c in states if c is not None),key=_State.rank):
        if any(a.error<=candidate.error and a.ratio<=candidate.ratio and
               len(a.resets)<=len(candidate.resets) for a in kept):
            continue
        kept.append(candidate)
    return kept


def _arm(seq,root,side,required):
    states=[_State()]
    for i,s in enumerate(seq):
        x=s['ends'][side]
        span=_width(number(s['span']))
        current=[]
        for v in states:
            if not i or x not in required:
                current.append(_advance(v,s,span,v.error+span))
            if i and not s['fixed']:
                whole=_width(abs(number(x)-number(root)))
                current.append(_advance(v,s,v.error+whole,whole,x,True))
        states=_frontier(current)
    return states


def _combine(outer,bridge,required):
    lo,hi=outer[0]['ends'][0],outer[-1]['ends'][1]
    left=_arm(outer[:bridge],lo,1,required)
    right=_arm(outer[bridge+1:][::-1],hi,0,required)
    total=_width(number(hi)-number(lo))
    for a in left:
        for b in right:
            state=_State(0,max(a.ratio,b.ratio),a.missed+b.missed,tuple(sorted(a.resets+b.resets)))
            result=_advance(state,outer[bridge],total+a.error+b.error,0,indirect=len(outer)>1)
            if result is not None:
                yield result


def _detail(plan,outer):
    """Independently retrace every span, retaining signs and distinct end trims."""
    tree=defaultdict(list)
    terms={}
    labels=[]
    for i,t in enumerate(plan['axial']):
        if t['role'] in ('depth','bore_station'):
            continue
        name='L'+str(i)
        a,b=t['faces']
        tree[a].append((b,name,1))
        tree[b].append((a,name,-1))
        terms[name]=_limits(fmt(number(t['value_mm'])))
        labels.append(dict(key=name,ends_mm=t['ends'],faces=t['faces'],value_mm=t['value_mm'],
                           group=t['group'],deviation_mm=terms[name]['symmetric']))
    rows=[]
    worst=0
    for s in outer:
        a,b=s['planes']
        path=_paths(tree,a)[b]
        links=path[:]
        for f,value in s['trims'].items():
            key='K'+str(f)
            links.append((key,-1))
            terms[key]=dict(nominal=fmt(value),symmetric=fmt(_width(value,'corner')))
        span=_chain(terms,path,0)
        land=_chain(terms,links,0)
        nominal=number(land['nominal_mm'])
        require(nominal==s['straight_nominal'],'回标后反算的切点与本序几何不符')
        low=number(land['range_mm'][0])
        worst=max(worst,(nominal-low)/nominal)
        entry=dict(face=s['wall_face'],ends_mm=s['ends'],width_mm=span['range_mm'],
                   straight_mm=land['range_mm'],direct=len(path)==1,slot=s['slot'],
                   formula=land['coefficients'],nominal_straight_mm=land['nominal_mm'])
        if s['minimum'] is not None:
            entry.update(minimum_mm=fmt(s['minimum']),margin_mm=fmt(low-s['minimum']))
        rows.append(entry)
    return rows,worst,labels


_OPTIONS=('datum','bridge','direct_segments','from_end_mm','minimums','bevel_rule','diameter_groups','width_groups')


def _setup(data):
    require(('datum'in data)!=('bridge'in data),'应指定单端起算或两端分界中的一种')
    require(data['basis']==GRADE,'须核实本件采用的一般公差及等级')
    base={k:data[k]for k in ('datum','bridge','diameter_groups','width_groups') if k in data}
    base['mode']='chain' if 'datum'in base else 'split_chain'
    return base


def alternatives(data):
    """Pre-drawing selection. The caller fixes both the allowed ends and direct readings."""
    fields(data,('stage','units','profile','basis'),_OPTIONS)
    base=_setup(data)
    start=turn_plan(dict(stage=data['stage'],units=data['units'],profile=data['profile'],station_rule=base))
    require(start['complete'],str(start['checkpoints']))
    options=_schedule(trace(data['profile']),data,base)
    return dict(options,model_digest=start['model_digest'],config=start['config'])


def automatic(profile,rule):
    """Only an explicit auto mode can select a new set of control measurements."""
    fields(rule,('mode','basis'),_OPTIONS)
    require(rule['mode']=='auto','尚未选择自动比较定位方案')
    base=_setup(rule)
    scheme(profile,base)
    options=_schedule(profile,rule,base,first=True)
    require(options['complete'],str(options['checkpoints']))
    preferred=options['plans'][0]
    return dict(scheme(profile,preferred['station_rule']),selection=preferred)


def _schedule(p,data,base,first=False):
    outer=_segments(p,data)
    split,_=_origins(outer,p['axis'],base)
    coords=[s['ends'][1]for s in outer[:-1]]
    points=data.get('from_end_mm',[])
    require(isinstance(points,list) and all(type(x) in (int,float) and x in coords for x in points)
            and len(set(points))==len(points),'需从本端面直接标注的目标须为本序实际肩面坐标')
    required=set(points)
    frontier=_frontier(_combine(outer,split,required))
    result=dict(status='hold',complete=False,approved=False,released=False,basis=GRADE,
                checkpoints=[],plans=[])
    if not frontier:
        result['checkpoints'].append(dict(kind='axial_constraints',
                    reasons=_failure(outer,split,required),
                    bridge_mm=outer[split]['ends'],direct_segments=data.get('direct_segments',[]),
                    minimums=data.get('minimums',[]),from_end_mm=points,
                    detail='所给起算端和分界下，无法同时满足直标及接触长度要求'))
        return result
    for v in frontier[:1] if first else frontier:
        use=dict(base)
        if v.resets:
            use.update(mode='mixed',from_end_mm=list(v.resets))
        if 'direct_segments' in data:
            use['direct_segments']=data['direct_segments']
        scheduled=scheme(p,use)
        rows,worst,labels=_detail(scheduled,outer)
        require(worst==v.ratio and sum(r['slot'] and not r['direct'] for r in rows)==v.missed,
                '定位方案的独立反算不一致')
        result['plans'].append(dict(station_rule=use,axial=labels,lands=rows,
                indirect_grooves=v.missed,restarts=len(v.resets),largest_fraction=fmt(worst)))
    result.update(status='plan_only',complete=True)
    return result


def _failure(outer,bridge,required):
    """Locate a conflict without relaxing the limits or changing the setup."""
    problems=[]
    for i,s in enumerate(outer):
        x=s['ends'][int(i<bridge)]
        root_neighbor=i in (0,len(outer)-1)
        if s['fixed'] and len(outer)>1:
            if i==bridge:
                problems.append(dict(kind='closed_loop',ends_mm=s['ends'],face=s['wall_face']))
            elif x in required and not root_neighbor:
                problems.append(dict(kind='two_origins',ends_mm=s['ends'],face=s['wall_face'],
                                     target_mm=x))
        # Under the specified grade a direct span is the best possible
        # tolerance for this land. It need not be a feasible route.
        best=s['straight_nominal']-_width(number(s['span']))-s['trim_tolerance']
        if best<=0 or s['minimum'] is not None and best<s['minimum']:
            problems.append(dict(kind='direct_limit',ends_mm=s['ends'],face=s['wall_face'],
                                 direct_low_mm=fmt(best),required_mm=fmt(s['minimum']or 0)))
    if problems:
        return problems
    # A joint failure can come from the shared path, even when each
    # contact would fit as an independently controlled single width.
    return [dict(kind='shared_measurements',ends_mm=outer[bridge]['ends'])]


def verify_choice(profile,rule,selection,checked):
    """Check the chosen limits against the signed, actually printed dimensions."""
    from process_turning_lands import working_lengths
    require(rule['mode']=='auto' and rule['basis']==GRADE,'自动回读需要本工序已核实的公差依据')
    controls=dict(checked['linear']['observed'],
                  chamfer=checked.get('bevels',{}).get('observed',{}).get('measurements',[]),
                  radius=checked.get('radii',{}).get('verified',[]))
    measured=working_lengths(profile,controls,rule.get('minimums',()))
    rows={d['face']:d for d in measured['cylinders'] if d['side']=='outer'}
    require(len(selection['lands'])==len(rows) and {d['face']for d in selection['lands']}==set(rows),
            '本次测量与规划中的外圆不一致')
    issues=measured['checkpoints'][:]
    for expected in selection['lands']:
        row=rows[expected['face']]
        if (row['stations_mm']!=expected['ends_mm'] or row['range_mm']!=expected['straight_mm']
                or row['span']['range_mm']!=expected['width_mm']
                or row['nominal_mm']!=expected['nominal_straight_mm']
                or (len(row['span']['coefficients'])==1)!=expected['direct']):
            issues.append(dict(kind='axial_change',face=row['face'],ends_mm=row['stations_mm'],
                               expected=expected['straight_mm'],observed=row['range_mm'],
                               names=sorted(row['span']['coefficients'])))
    return dict(complete=not issues,checkpoints=issues,cylinders=list(rows.values()),
                basis=GRADE,approved=False,released=False)


def review_alternatives(data):
    try:
        return alternatives(data)
    except (KeyError,TypeError,IndexError,OverflowError,ValueError,AttributeError) as exc:
        return dict(status='hold',complete=False,released=False,approved=False,plans=[],
                    checkpoints=[dict(kind='axial_plan',detail=str(exc))])
