"""Reconstruct points independently from the displayed front and rear edges."""
from math import isfinite

from process_blank_scan import contours
from process_blank_view import check_thickness
from process_chain import require
from process_compare import EPS
from process_panel_view import projected_edges
from process_profile import _same, measure, resolve
from turret_scan import _projector


def unproject(seen, matrix, role):
    """Both sets are reported in front coordinates to avoid a mirrored offset."""
    scale = matrix[12]
    require(role in ('F', 'B') and isfinite(scale) and scale > 0, '轮廓主视方向或比例无效')
    x0, y0 = _projector(matrix)([0., 0., 0.])[:2]
    sign = 1 if role == 'F' else -1
    return {key: [[sign*(x-x0)/scale, (y-y0)/scale] for x, y in pts]
            for key, pts in seen.items()}


def readback(api, views, proof, scan):
    check, info = proof['contour_views'], proof['geometry']['after']
    expected = check['expected']
    require(set(views) == set(check['views']) and {'F', 'B', 'R', 'U'} <= set(views),
            '缺少两端轮廓或侧向投影')
    doc = views['F'].ReferencedDocument
    report = dict(faces=scan.faces, **contours(doc, scan, api))
    setup = proof['fixture']['setup_view']
    level = expected['level_direction']
    actual, targets, areas = resolve(report, info, setup, level)
    require(actual == expected, '复开模型的轮廓与给定记录不同')
    opposite = [t['panel_faces'] for t in targets['B'] if t['outer']]
    result = {}
    for role, view in views.items():
        if role not in targets:
            value = check_thickness(api, view, role, scan, targets['F'], opposite,
                                    setup['front'], actual['thickness_mm'])
            result[role] = dict(profile_thickness_mm=value)
            continue
        rows = targets[role]
        seen, marks = projected_edges(api, view, role, scan, rows)
        require(not marks, '轮廓核实不指定本序加工边')
        matrix = view.ModelToViewTransform.ArrayData
        points = unproject(seen, matrix, role)
        tolerance = EPS+6e-6/matrix[12]
        reading = measure(rows, points, actual['basis'], info['envelope'], areas, level, tolerance)
        require(_same({k: expected[k] for k in reading}, reading, tolerance),
                '图面轮廓构造点、孔心或投影接点不符')
        result[role] = dict(profile_projection=reading, profile_edges_mm=seen)
    return result
