"""Profile-view evidence from both actual circular edges of each turned journal."""
from math import dist

from process_chain import require
from process_compare import EPS


def profile_view(proof, basis):
    if proof.get('profile') not in ('bar', 'taper'):
        return None
    edges = 'taper_edges' if proof['profile'] == 'taper' else 'profile_edges'
    axis = proof[edges][0]['entry'][1]
    view = next((key for key in ('F', 'R', 'L', 'U', 'D')
                 if key in basis and basis[key][2][1] != axis), None)
    require(view, '缺少轴向长度投影')
    return view


def journal_edges(api, part, scan, targets, matrix, project, displayed):
    """Match every model rim. In a side view an inner shoulder edge may be occluded."""
    from process_edges import _faces
    from process_index_view import capture
    from turret_scan import _geometry

    bodies = part.GetBodies2(0, False)
    require(bodies and len(bodies) == 1, '阶梯轴需为单一实体')
    model = {}
    for edge in api.call(bodies[0].GetEdges) or ():
        shape = _geometry(0, edge, project, api.call, api.vector)
        if not shape or shape[1] != 'c':
            continue
        capture(targets, shape, _faces(scan, scan.adj(edge)), matrix, project, model)
    return join_rims(targets, model, displayed, matrix[12])


def join_rims(targets, model, displayed, scale):
    """An overlying rim must be larger, on the same physical face and coaxial."""
    result = {}
    for rim in targets:
        token = rim['entry'], rim['journal']
        require(token in model, f"{rim['face']} 缺少实体轴段圆边")
        item = model[token]
        if token in displayed:
            require(displayed[token] == item, f"{rim['journal']} 轴段圆边关联改变")
            result[token] = dict(item, source='display')
            continue
        peers = [(e['entry'], e['journal']) for e in targets
                 if e.get('role') != 'od_limit' and e['face'] == rim['face']
                 and e['diameter'] > rim['diameter']]
        require(len(peers) == 1 and peers[0] in displayed
                and dist(displayed[peers[0]]['xy_mm'], item['xy_mm']) <= 2*EPS*scale+4e-6,
                f"{rim['face']} 缺少可见的轴肩外缘或端面圆边")
        result[token] = dict(item, source='model', covered_by=peers[0][1])
    return result


def lengths(proof, key, matrix, found):
    """The two rims of a shoulder must project to one axis station."""
    result, stations, pairs = [], {}, {}
    scale = matrix[12]
    epsilon = 2*EPS*scale+4e-6
    for target in proof['profile_edges']:
        name, face = target['journal'], target['face']
        token = (target['entry'], name)
        require(token in found, f'{name} 在 {face} 一端缺少真实投影圆边')
        item = found[token]
        xy = item['xy_mm']
        require(face not in stations or dist(xy, stations[face]) <= epsilon,
                f'{face} 台肩的内外圆边投影错位')
        stations[face] = xy
        pairs.setdefault(name, {})[target['entry'][0]] = dict(item, face=face)
    for name, edges in pairs.items():
        require(set(edges) == {'-', '+'}, f'{name} 未读回两个轴端')
        a, b = edges['-'], edges['+']
        paper = dist(a['xy_mm'], b['xy_mm'])
        span = proof['outgoing'][name]['span']
        require(abs(paper - (span[1]-span[0])*scale) <= epsilon, f'{name} 轴向投影长度不符')
        result.append(dict(journal=name, view=key, start=a, stop=b, paper_mm=round(paper, 6)))
    for change in proof['geometry']['actual']:
        if 'reference' in change:
            a, b = change['face'], change['reference']
            require(abs(dist(stations[a], stations[b])-float(change['size'])*scale) <= epsilon,
                    f'{a} 对 {b} 的本序实测距离不能从轴向视图追回')
    return result
