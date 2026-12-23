"""Where an unchanged straight cone meets a resized coaxial cylinder (mm)."""
from fractions import Fraction

from process_chain import bounds, fields, fmt, identifier, interval_sub, number, pair, require
from process_point import point_height_lower, point_height_upper


def _angle_limits(spec):
    fields(spec, ('kind', 'limits_deg'))
    kind = spec['kind']
    require(kind in ('half', 'included'), '明确母线对轴半角或全锥角')
    scale = 2 if kind == 'half' else 1
    a, b = bounds(spec['limits_deg'], True)
    require(scale*b < 180, '锥角范围无效')
    return a*scale, b*scale


def _project(radius, included, lower):
    if included == 90:
        return radius
    return (point_height_lower if lower else point_height_upper)(radius, included)


def taper_transition(data):
    fields(data, ('method', 'basis', 'units', 'surface', 'direction', 'angle',
                  'diameter_before', 'diameter_after', 'station', 'trim', 'target'),
           ('cone_run_min', 'retained_min'))
    require(data['method'] == 'taper_transition' and data['units'] == 'mm', '仅支持毫米')
    bore, sense = data['surface'], data['direction']
    require(bore in ('inner', 'outer'), '请选择内孔或外圆')
    require(sense in ('narrows', 'widens'), '沿基准端面指向工件内部说明原锥面收缩或放大')
    old, new, station, target = (bounds(data[n], True) for n in
                                 ('diameter_before', 'diameter_after', 'station', 'target'))
    trim = bounds(data['trim'])
    require(trim[0] >= 0, '基准端面去量须非负')
    amin, amax = _angle_limits(data['angle'])
    run = number(data['cone_run_min']) if 'cone_run_min' in data else None
    keep = number(data['retained_min']) if 'retained_min' in data else Fraction(0)
    require((run is None or run > 0) and keep >= 0, '原锥面可用轴长须为正，保留长度不能为负')
    change = interval_sub(new, old) if bore == 'inner' else interval_sub(old, new)
    radial = change[0]/2, change[1]/2
    report = dict(method='taper_transition', basis=identifier(data['basis']), units='mm',
                  surface=bore, direction=sense, scope='same_cone_coaxial_sharp_edges',
                  radial_cut=pair(radial), included_deg=pair((amin, amax)),
                  station=pair(station), trim=pair(trim), target=pair(target),
                  retained_min=fmt(keep), trim_window=None,
                  approved=False, applied=False, released=False)
    if radial[0] < 0:
        return dict(report, status='hold', issues=['cut_direction'],
                    reason='不能保证内孔只扩大或外圆只减小，先核实前后直径和关联')
    # In either case cutting back a cylinder moves its edge INTO the retained cone.
    toward_face = (sense == 'narrows') == (bore == 'inner')
    distance = (_project(radial[0], amax, True), _project(radial[1], amin, False))
    shift = (-distance[1], -distance[0]) if toward_face else distance
    changed = station[0]+shift[0], station[1]+shift[1]
    final = interval_sub(changed, trim)
    report.update(axial_travel=pair(distance), signed_shift=pair(shift),
                  from_original_face=pair(changed), from_new_face=pair(final))
    issues = []
    if run is None:
        issues.append('cone_unverified')
    else:
        report['cone_run_min'] = fmt(run)
        if toward_face and run > station[0]:
            issues.append('run_past_face')
        if bore == 'outer' and run >= _project(old[0]/2, amax, True):
            issues.append('run_to_apex')
        left = run-distance[1]
        if left <= 0 or left < keep:
            issues.append('cone_exhausted')
        if not issues:
            # An end cut can also shorten the cone from the opposite end.
            if final[0] > 0:
                report['retained_lower'] = fmt(min(left, final[0]) if toward_face else left)
            lower = max(0, changed[1]-target[1])
            upper = changed[0]-max(target[0], keep if toward_face else 0)
            if lower <= upper:
                report['trim_window'] = pair((lower, upper))
            if toward_face and final[0] < keep:
                issues.append('trim_shortens_cone')
    if final[0] <= 0:
        issues.append('edge_lost')
    if final[0] < target[0] or final[1] > target[1]:
        issues.append('station_limit')
    reasons = dict(cone_unverified='原锥面可用轴长未核实',
                   run_past_face='给定的原锥面保证长度会越过旧基准端',
                   run_to_apex='外锥可用范围不能到达理论尖点',
                   cone_exhausted='不能保证交点仍在原锥面内并留足轴长',
                   trim_shortens_cone='车短端面后不能保证所需锥长',
                   edge_lost='交点可能被端面切去',
                   station_limit='交点至新端面的距离不能保证在目标内')
    return dict(report, status='hold' if issues else 'review_only', issues=issues,
                reason='，'.join(reasons[k] for k in issues))
