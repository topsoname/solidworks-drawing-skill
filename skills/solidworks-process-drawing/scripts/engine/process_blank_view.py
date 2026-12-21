"""Re-measure the active cutting contour and the gauge on the working drawing."""
from math import dist, isclose

from process_blank_load import totals
from process_chain import require
from process_compare import AXES, EPS, geometry_signature
from process_panel_view import projected_edges
from turret_scan import _projector


def check_plan(targets, seen, measured, matrix):
    scale = matrix[12]
    require(scale > 0, '落料图比例无效')
    unscaled = {key: [[x/scale, y/scale] for x, y in pts] for key, pts in seen.items()}
    check = totals(targets, unscaled, tolerance=EPS+6e-6/scale)
    for k in ('length', 'outer_length', 'net_area', 'gross_area'):
        require(isclose(check[k], measured[k], rel_tol=1e-5, abs_tol=.001),
                '图面实边反算刃长或面积与实体不符')
    center = dict(zip(measured['axes'], measured['pressure_center']))
    model = [center.get(a, 0.)/1000 for a in AXES]
    projected = _projector(matrix)(model)[:2]
    actual = [x*scale for x in check['pressure_center']]
    require(dist(actual, projected) <= EPS*scale+1e-5, '图上压力中心与实际加工边不符')
    return dict(length=round(check['length'], 5), area=round(check['net_area'], 4),
                pressure_center_mm=[round(x, 5) for x in actual], edges_mm=seen)


def _thickness(api, view, role, scan, proof):
    plan = proof['blank_views']
    return check_thickness(api, view, role, scan, plan['targets'], plan['opposite'],
                           proof['view_from'][plan['stock']], proof['shearing']['thickness'])


def check_thickness(api, view, role, scan, targets, opposite, normal, thickness):
    from process_edges import _display, _attributes, _faces
    from turret_scan import _geometry
    front = {e['panel_faces'] for e in targets if e['outer']}
    back = set(opposite)
    matrix = view.ModelToViewTransform.ArrayData
    project, scale = _projector(matrix), matrix[12]
    j = AXES.index(normal[1])
    dx, dy = matrix[3*j:3*j+2]
    require(abs(dx*dx+dy*dy-1) < 1e-6, '落料侧向投影没有给出真实厚度')
    levels = [[], []]
    for edge, color, weight in _attributes(*_display(api, view, role)):
        require(color != 255 and weight != 3, '板厚投影不应突出剪切轮廓')
        if not hasattr(edge, 'GetCurveParams3'):
            continue
        sig = geometry_signature(_faces(scan, scan.adj(edge)))
        if sig not in front and sig not in back:
            continue
        geom = _geometry(0, edge, project, api.call, api.vector)
        require(geom, '侧视图缺少板面实边')
        pts = (geom[2:4], geom[4:6]) if geom[1] == 'l' else (geom[7][:2], geom[8][:2], geom[2:4])
        levels[int(sig in front)].extend(x*dx+y*dy for x, y in pts)
    require(all(group and max(group)-min(group) <= EPS*scale+1e-5 for group in levels),
            '侧视图缺少两板面轮廓或板厚不一致')
    value = (max(levels[1])-max(levels[0]))/scale * (1 if normal[0] == '+' else -1)
    require(abs(value-float(thickness)) < EPS+1e-5/scale, '投影板厚与来料不符')
    return round(value, 5)


def readback(api, views, proof, roles, scan):
    plan = proof['blank_views']
    main, side = roles[plan['stock']], plan['profile']
    require(main != side and main in views and side in views and set(roles.values()) == {main},
            '落料图需要冲入面投影与板厚视图')
    result = {k: {} for k in views}
    for role, view in views.items():
        if role == side:
            result[role]['strip_thickness'] = _thickness(api, view, role, scan, proof)
            continue
        targets = plan['targets'] if role == main else []
        seen, marks = projected_edges(api, view, role, scan, targets)
        if targets:
            result[role]['blank_plan'] = check_plan(targets, seen, proof['shearing'],
                                                    view.ModelToViewTransform.ArrayData)
        if marks:
            result[role]['machined_edges'] = [marks[k] for k in sorted(marks)]
    return result
