"""Compare a confirmed sequence of turned diameters to the actual rough body.

The sequence is in increasing model stations, independent of viewing direction.
An explicit empty list of bore diameters means leave the core solid.
"""
from math import isfinite

from process_chain import fields,require


def _size(x):
    return type(x) in (int,float) and isfinite(x) and x>0


def validate(route):
    fields(route,('outer_mm',),('inner_mm','through','length_mm','end_recesses','outer_grooves','defer_small_steps_mm'))
    if 'defer_small_steps_mm' in route:
        require(_size(route['defer_small_steps_mm']),'小台阶界限须为正数，单位 mm')
    for key in ('outer_mm','inner_mm'):
        if key in route:
            values=route[key]
            require(isinstance(values,list) and all(_size(v) for v in values)
                    and (values or key=='inner_mm'),'按轴向正序登记各段实际直径，单位 mm')
    if 'length_mm' in route:
        require(_size(route['length_mm']),'需要已确认的粗车总长')
    if 'through' in route:
        require(type(route['through']) is bool,'明确中心是否贯通')
    if 'outer_grooves' in route:
        require(route['outer_grooves']=='deferred','仅在本序明确不车外圆槽时核实留实')
    ends=route.get('end_recesses',[])
    require(isinstance(ends,list),'按入口分别登记端部内凹')
    seen=set()
    for rec in ends:
        fields(rec,('end','diameter_mm','depth_mm'))
        end=rec['end']
        require(end in ('start','stop') and end not in seen and
                all(_size(rec[k]) for k in ('diameter_mm','depth_mm')),
                '端部内凹应从实际入口量取直径、深度')
        seen.add(end)


def _stages(profile,side):
    return sorted((s for s in profile['segments'] if s['side']==side),
                  key=lambda s:s['ends'])


def small_step_checks(profile,limit):
    """Only adjacent lands sharing a plane, or like-facing planes sharing a wall."""
    require(_size(limit),'小台阶界限须为正数，单位 mm')
    planes={f['face']:f['side'] for f in profile['profile'] if f['side'] in (-1,1)}
    for side in ('outer','inner'):
        lands=_stages(profile,side)
        for a,b in zip(lands,lands[1:]):
            shared=set(a['planes']) & set(b['planes'])
            if len(shared)!=1 or 'diameter' not in a or 'diameter' not in b:
                continue
            h=abs(a['diameter']-b['diameter'])/2
            if 1.e-8<h<=limit+1.e-8:
                keep=(min if side=='inner' else max)(a['diameter'],b['diameter'])
                yield dict(kind='shallow_radial_step',side=side,height_mm=round(h,7),
                           shoulder_face=next(iter(shared)),retain_diameter_mm=keep,
                           walls=[a['wall_face'],b['wall_face']])
        for land in lands:
            if 'diameter' not in land:
                continue
            a,b=land['planes']
            if planes.get(a) not in (-1,1) or planes.get(a)!=planes.get(b):
                continue
            lo,hi=land['ends']
            if 1.e-8<hi-lo<=limit+1.e-8:
                yield dict(kind='shallow_axial_step',side=side,height_mm=round(hi-lo,7),
                           wall_face=land['wall_face'],planes=[a,b],
                           retain_station_mm=hi if planes[a]>0 else lo)


def inspect(profile,route,gap):
    """After independent solid and registration checks, before annotation."""
    validate(route)
    length=round(profile['axial_limits'][1]-profile['axial_limits'][0],7)
    problems=[]
    result=dict(length_mm=length,through=profile['through'],checkpoints=problems)
    if 'length_mm' in route and abs(length-route['length_mm'])>1.e-5:
        problems.append(dict(kind='stage_length',expected_mm=route['length_mm'],actual_mm=length))
    if 'through' in route and profile['through']!=route['through']:
        problems.append(dict(kind='stage_passage',expected=route['through'],actual=profile['through']))
    for side in ('outer','inner'):
        key=side+'_mm'
        stages=_stages(profile,side)
        values=[s.get('diameter') for s in stages]
        result[key]=values
        if key not in route:
            continue
        expected=route[key]
        if len(values)!=len(expected) or any(
                a is None or abs(a-b)>1.e-5 for a,b in zip(values,expected)):
            problems.append(dict(kind='stage_diameters',side=side,expected_mm=expected,
                                 actual_mm=values,intervals_mm=[s['ends'] for s in stages]))
    openings=[]
    for entry in route.get('end_recesses',[]):
        edge=int(entry['end']=='stop')
        pos=profile['axial_limits'][edge]
        matches=[s for s in _stages(profile,'inner') if s.get('function')=='end_recess'
                 and abs(s['mouth']-pos)<1.e-5]
        if len(matches)!=1 or abs(matches[0]['depth']-entry['depth_mm'])>1.e-5 or (
                abs(matches[0]['diameter']-entry['diameter_mm'])>1.e-5):
            problems.append(dict(kind='stage_recess',expected=entry,actual=matches))
        else:
            s=matches[0]
            openings.append(dict(end=entry['end'],face=s['wall_face'],interval_mm=s['ends'],
                                 depth_mm=s['depth'],diameter_mm=s['diameter']))
    result['end_recesses']=openings
    if 'outer_grooves' in route:
        from process_deferred_grooves import retained
        result['recesses']=retained(profile,gap['observed'],gap['minimum_mm'],
                                    route['outer_mm'],problems)
    if 'defer_small_steps_mm' in route:
        problems.extend(small_step_checks(profile,route['defer_small_steps_mm']))
    if problems and 'outer_grooves' in route:
        from process_turning_restore import restoration
        proposal=restoration(profile,result)
        if proposal:
            result['restoration']=proposal
    result['complete']=not problems
    return result


def registered(report,gap):
    """Rebind the meridian to independently measured solids, before creating views."""
    from process_surface_gap import surface_gap
    from process_rough_contour import trace
    from process_deferred_cone import _relink
    require(report['model_digest']==gap['stage_digest'] and report['config']==gap['stage_config'],
            '本次工序的模型或配置与测量记录不一致')
    measured=surface_gap(gap)
    if measured['checkpoints']:
        return None,measured
    profile=trace(report)
    area={q['j']:q['code'][1] for q in report['faces']}
    for item in profile['profile']:
        item['area']=area[item['face']]
    _relink(profile,gap['observed'])
    return profile,measured


def assessment(data):
    """Read-only comparison. A plan for another body is not a corrected model."""
    fields(data,('profile','gap','route'))
    validate(data['route'])
    report,gap=data['profile'],data['gap']
    profile,measured=registered(report,gap)
    result=dict(approved=False,released=False,complete=False,status='hold',nominal_only=True,
                stage_digest=gap['stage_digest'],stage_config=gap['stage_config'],
                finished_digest=gap['finished_digest'],finished_config=gap['finished_config'],
                nominal_minimum_mm=measured['minimum_gap_mm'],pairs=measured['total'])
    if profile is None:
        result['checkpoints']=[dict(q,step='nominal') for q in measured['checkpoints']]
        return result
    checked=inspect(profile,data['route'],gap)
    result.update(checked)
    if result['complete']:
        result['status']='review_only'
    return result
