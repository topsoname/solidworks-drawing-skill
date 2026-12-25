"""Read the two real rims and both native generators of each external chamfer."""
from math import dist

from process_chain import fmt, number, require
from process_compare import EPS


def displayed(pairs, matrix, position, strokes):
    """Verify the actual native lines between the two bound rings.

    A silhouette COM object may repeat an adjacent cylinder. Selection and
    annotation must never use a recovered display segment as a model edge.
    """
    from math import isfinite
    from process_taper_view import generator_ends
    from turret_scan import _projector
    project = _projector(matrix)
    scale = matrix[12]
    tol = 2*EPS*scale+4e-6
    require(len(position) >= 2 and all(isfinite(v) for v in position[:2]), '纵向视图中心无效')
    candidates = []
    for stroke in strokes:
        require(len(stroke) == 6 and all(isfinite(v) for v in stroke), '视图线段数据无效')
        points = [[(position[i]+stroke[j+i]*scale)*1000 for i in (0, 1)] for j in (0, 3)]
        # This profile has only square shoulders, circular rims and equal-leg external bevels.
        if all(abs(a-b) > tol for a, b in zip(*points)):
            candidates.append(points)
    result = {}
    for name, pair in pairs.items():
        lines = {}
        for sign in (-1, 1):
            expected = [project([x/1000 for x in p])[:2] for p in generator_ends(pair, matrix, sign)]
            hits = [(ends, ordered) for ends in candidates for ordered in (ends, ends[::-1])
                    if all(dist(p, q) <= tol for p, q in zip(ordered, expected))]
            require(len(hits) == 1, f'{name} 不能唯一读回倒角两端圆边之间的原生斜线')
            ends, ordered = hits[0]
            candidates.remove(ends)
            lines[sign] = [[round(x, 6) for x in p] for p in ordered]
        result[name] = lines
    require(not candidates, '倒角纵向轮廓有多余斜线')
    return result


def readback(proof, role, matrix, rims, lines):
    from process_taper_view import _section
    pairs = proof['chamfer_edges']
    require(set(pairs) == set(lines), '纵向视图漏掉倒角轮廓')
    scale = matrix[12]
    tol = 2*EPS*scale+4e-6
    axes = {(e['journal'], e['entry'][0]): rims[e['entry'], e['journal']]['xy_mm']
            for e in proof['profile_edges']}
    marks = []
    for name, targets in pairs.items():
        data = proof['outgoing'][name]
        points = _section(targets, matrix, lines[name])
        for target, point in zip(targets, points):
            token = target['entry'], target['feature']
            hit = rims.get(token)
            require(hit and hit['source'] == 'display' and hit['faces'] == target['chamfer_faces']
                    and dist(hit['xy_mm'], point) <= tol, f'{name} 端圆与母线投影不符')
        d = dist(*points)
        require(abs(d-float(data['leg'])*scale) <= tol, f'{name} 倒角轴向投影不符')
        axes[data['source'], data['direction'][0]] = points[0]
        marks.append(dict(feature=name, view=role, source=data['source'], end=data['end'],
                          straight_limit=points[0], flat_station=points[1], leg_mm=data['leg'],
                          paper_mm=round(d, 6), generators=[lines[name][k] for k in (-1, 1)]))
    lengths = []
    for key, obj in proof['outgoing'].items():
        if 'straight_span' in obj:
            a, b = axes[key, '-'], axes[key, '+']
            size = number(obj['straight_span'][1])-number(obj['straight_span'][0])
            paper = dist(a, b)
            require(abs(paper-float(size)*scale) <= tol, f'{key} 倒角间的直段投影不符')
            lengths.append(dict(journal=key, start_xy=a, stop_xy=b, actual_mm=fmt(size),
                                paper_mm=round(paper, 6)))
    return dict(chamfers=marks, straight_lengths=lengths)
