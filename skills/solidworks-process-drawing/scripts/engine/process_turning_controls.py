"""Derive axial controls from actual shoulder faces and an explicit operation rule.

An axial coordinate is never a face identifier. The caller chooses which
distance is indirect when locating shoulders from both ends. On either arm,
'split_common' keeps one direct origin, 'split_chain' uses adjacent faces.
In a mixed chain explicit shoulder targets restart from their setup end.
The overall span is always direct. If a single reference end is selected, the
same physical end locates axial shoulders and recess stations. Entry-to-floor
depth remains an independently checked property of the machining profile.
"""
from math import isfinite

from process_bar_dimensions import _connect
from process_chain import fields, require
from process_compare import AXES
from process_rough_contour import trace


def planes_of(profile):
    rows = []
    for item in profile['profile']:
        if item['kind'] != 4001:
            continue
        x,y = item['start']
        z,r = item['stop']
        require(x==z and y!=r,'轴向尺寸应关联实际端面')
        rows.append(dict(coordinate=x,inside=min(r,y),outside=max(r,y),normal=item['side'],
                         face=item['face']))
    return sorted(rows,key=lambda v:(v['coordinate'],v['inside']))


def _number(x):
    return type(x) in (int,float) and isfinite(x)


def _section(outer,match):
    """A diameter identifies a whole step only if it occurs once."""
    require(isinstance(match,dict),'需用实际外圆或两端位置确定轴段')
    if 'diameter_mm' in match:
        fields(match,('diameter_mm',))
        d=match['diameter_mm']
        require(_number(d) and d>0,'指定轴段直径不符')
        choices=[i for i,s in enumerate(outer) if abs(s['diameter']-d)<.0001]
    else:
        fields(match,('ends_mm',))
        ends=match['ends_mm']
        require(isinstance(ends,(tuple,list)) and len(ends)==2 and all(map(_number,ends))
                and ends[0]<ends[1],'间接尺寸或必标轴段的起止面不符')
        choices=[i for i,s in enumerate(outer) if all(abs(u-v)<.0001
                 for u,v in zip(s['ends'],ends))]
    require(len(choices)==1,'指定轴段不唯一，请用实际轴肩区间指定')
    return choices[0]


def _origins(outer, axis, rule):
    mode = rule.get('mode')
    optional=('direct_segments','diameter_groups','width_groups')
    if mode=='mixed':
        fields(rule,('mode','from_end_mm'),optional+('datum','bridge'))
        require(('datum' in rule)!=('bridge' in rule),'混合定位需指定单端起算或两端分界中的一种')
        if 'bridge' in rule:
            return _section(outer,rule['bridge']),False
    if mode in ('common','chain','mixed'):
        if mode!='mixed':
            fields(rule,('mode','datum'),optional)
        require(rule['datum'] in ('-'+AXES[axis],'+'+AXES[axis]), '起算端方向与模型回转轴不符')
        return (0 if rule['datum'][0]=='+' else len(outer)-1),mode=='common'
    require(mode in ('split_chain','split_common'),'需指定共基准、连续定位、两端分链或两端分别共基准')
    fields(rule,('mode','bridge'),optional)
    return _section(outer,rule['bridge']),mode=='split_common'


def _restarts(rule,arms,coords):
    """Return the specific shoulders dimensioned directly from an allowed end."""
    if rule['mode']!='mixed':
        return set()
    stations=rule['from_end_mm']
    require(isinstance(stations,list) and stations and all(map(_number,stations)),
            '混合定位须给出相对模型轴向坐标的回标肩面清单')
    choices=[face for _,seq in arms for face in seq[2:]]
    result=set()
    for x in stations:
        hit=[f for f in choices if abs(coords[f]-x)<.0001]
        require(len(hit)==1 and hit[0] not in result,
                '回标目标须为唯一的本序外圆肩面，且不是本端已直接控制的首个肩面')
        result.add(hit[0])
    return result


def _direct_segments(rule,outer,controls):
    requested=rule.get('direct_segments',[])
    require(isinstance(requested,list),'直接读数要求应为轴段清单')
    indexes=[_section(outer,s) for s in requested]
    require(len(set(indexes))==len(indexes),'同一轴段重复指定直接读数')
    pairs={tuple(c['faces']) for c in controls}
    missing=[]
    for i in indexes:
        s=outer[i]
        if tuple(s['planes']) not in pairs:
            a,b=s['ends']
            missing.append(f"Φ{s['diameter']:g} 两肩间距 {b-a:g} mm（{a:g} 至 {b:g}）")
    require(not missing,'当前定位方案需要反算，不能满足直接标注要求。'+'、'.join(missing))
    return {outer[i]['wall_face'] for i in indexes}


def _bores(profile, outer_ends, coords):
    """Walk inward from each real opening. Never use a tangent as a blind floor."""
    inner = [s for s in profile['segments'] if s['side']=='inner']
    main = [s for s in inner if s.get('function')=='main_bore']
    require(len(main)==int(profile['through']),'需明确贯通内孔的实际轴段及其余内台阶的进刀端')
    todo = [s for s in inner if s not in main]
    for mouth,step in zip(outer_ends,(1,-1)):
        current=mouth
        while True:
            options = [s for s in todo if current in s['planes']]
            if not options:
                break
            require(len(options)==1,'内孔台阶分叉，需核对进刀端')
            s=options[0]
            todo.remove(s)
            nxt, = [f for f in s['planes'] if f!=current]
            require((coords[nxt]-coords[current])*step>0,'内孔轴向轮廓折返')
            yield mouth,nxt
            current=nxt
    require(not todo,'未能从真实孔口追溯全部内孔台阶')


def scheme(profile, rule):
    """No drawing, sample dimensions or saved face indices are inputs."""
    require(isinstance(rule,dict),'缺少本序轴向定位方式')
    if rule.get('mode')=='auto':
        from process_turning_choices import automatic
        return automatic(profile,rule)
    planes=planes_of(profile)
    coords={p['face']:p['coordinate'] for p in planes}
    require(len(coords)==len(planes),'重复登记轴向轮廓面')
    segments=profile['segments']
    require(all('wall_face' in s for s in segments),'需逐段确认无圆柱母线的过渡或锥面')
    outer=sorted((s for s in segments if s['side']=='outer'),key=lambda q:q['ends'][0])
    require(outer and all(a['planes'][1]==b['planes'][0] for a,b in zip(outer,outer[1:])),
            '外圆没有共享真实轴肩')
    ids=[s['planes'][0] for s in outer]+[outer[-1]['planes'][1]]
    require([coords[ids[0]],coords[ids[-1]]]==profile['axial_limits']
            and all(coords[a]<coords[b] for a,b in zip(ids,ids[1:])), '外圆起止面与最大长度不符')
    split,common=_origins(outer,profile['axis'],rule)
    controls=[]
    tree={}
    seen=set()

    def direct(a,b,role,group):
        left,right=sorted((a,b),key=coords.__getitem__)
        low,high=coords[left],coords[right]
        require(low<high and (left,right) not in seen and
                not _connect(tree,left,right,len(controls)),'工序尺寸存在闭环、零长或重复')
        seen.add((left,right))
        controls.append(dict(role=role,group=group,origin=a,target=b,faces=[left,right],
                             ends=[low,high],value_mm=round(high-low,7)))

    datum = rule.get('datum')
    root = ids[-1] if datum and datum[0]=='+' else ids[0]
    far = ids[0] if root==ids[-1] else ids[-1]
    direct(root,far,'overall','overall')
    arms=(('-',ids[:split+1]),('+',ids[split+1:][::-1]))
    restarts=_restarts(rule,arms,coords)
    for direction,seq in arms:
        for a,b in zip(seq,seq[1:]):
            direct(seq[0] if common or b in restarts else a,b,'shoulder',direction+AXES[profile['axis']])
    fixed=_direct_segments(rule,outer,controls)
    for a,b in _bores(profile,(ids[0],ids[-1]),coords):
        start=root if datum else a
        direct(start,b,'depth' if start==a else 'bore_station',
               'bore'+('-' if start==ids[0] else '+')+AXES[profile['axis']])
        controls[-1].update(entry=a,depth_mm=round(abs(coords[b]-coords[a]),7))
    require(set(tree)==set(coords) and len(controls)==len(coords)-1,'本序有独立轴肩未定位')
    diameters=[]
    for s in segments:
        diameters.append(dict(face=s['wall_face'],side=s['side'],value_mm=s['diameter'],
                              ends=s['ends'],straight=s['straight'],function=s.get('function')))
    require(max(item['value_mm'] for item in diameters)==profile['max_diameter'],
            '最大外径缺少真实圆柱面')
    from process_diameter_groups import groups
    grouped=groups(profile,rule.get('diameter_groups','auto'))
    from process_turning_widths import groups as widths
    repeated=widths(profile,controls,rule.get('width_groups','auto'),fixed)
    return dict(axis=profile['axis'],section=profile['has_internal'],through=profile['through'],
                datum_face=root if datum else None,
                diameter_groups=grouped,width_groups=repeated,
                planes=planes,axial=controls,diameters=diameters,outer_faces=ids,
                maximum_mm=dict(length=controls[0]['value_mm'],diameter=profile['max_diameter']))


def compare(scheduled, rows):
    """Spot changed endpoints even in a numerically correct, connected tree."""
    wanted={tuple(d['faces']):d for d in scheduled['axial']}
    seen,issues={},[]
    for r in rows:
        if r['reference']:
            continue
        p=tuple(r['faces'])
        expected=wanted.get(p)
        label={k:r[k] for k in ('name','view') if k in r}
        if expected is None or p in seen:
            issues.append(dict(kind='unexpected_span',**label,faces=list(p),ends=r['ends']))
        elif expected['ends']!=r['ends'] or abs(expected['value_mm']-r['span'])>.0001:
            issues.append(dict(kind='span_mismatch',**label,faces=list(p),ends=r['ends']))
        else:
            seen[p]=label
    verified=[]
    for pair,d in wanted.items():
        if pair not in seen:
            issues.append(dict(kind='missing_span',**d))
        else:
            verified.append(dict(**seen[pair],**d))
    return dict(complete=not issues,checked=verified,checkpoints=issues)


def turn_plan(data):
    """Read-only axial and cylindrical sizes, before native placement."""
    try:
        fields(data,('stage','units','profile','station_rule'))
        require(data['stage']=='rough_turning' and data['units']=='mm','只处理毫米制粗车工序模型')
        report=data['profile']
        digest=report['model_digest']
        require(isinstance(digest,str) and len(digest)==64 and
                all(c in '0123456789abcdef' for c in digest) and isinstance(report['config'],str)
                and report['config'].strip(),'缺少工序模型或配置身份')
        result=scheme(trace(report),data['station_rule'])
        return dict(status='review_only',complete=True,released=False,approved=False,
                    plan=result,model_digest=digest,config=report['config'],checkpoints=[])
    except ValueError as exc:
        return dict(status='hold',complete=False,released=False,approved=False,
                    checkpoints=[dict(kind='turn_controls',detail=str(exc))])
    except (KeyError,TypeError,IndexError,AttributeError,OverflowError) as exc:
        raise ValueError('缺少有效的本序轮廓和定位要求') from exc
