"""Validate a full longitudinal channel section on an isolated temporary body."""
from math import asin, dist, isclose, sqrt

from process_chain import fields, require
from process_channel import channel
from process_channel_section import project, to_model
from process_compare import EPS, geometry_signature
from process_edges import _faces
from process_projection import vector
from process_edge_projection import project_point
from process_section_native import _edge, cut_copy


def _box(ch):
    l, r, n, f, t = ch.outside
    half = 1+max(r-l, f-n, t)
    pos = to_model(ch.basis, [ch.x, ch.z(t/2), -ch.y+half])
    pos[2] -= half
    return tuple(v/1000 for v in [*pos, half])


def _expected(plan, row):
    """Ends, actual midpoint and true length of an edge retained behind the cut."""
    a, b = row['model_ends_mm']
    chord = dist(a, b)
    if row['curve'] == 'line':
        return [(v+w)/2 for v, w in zip(a, b)], chord
    radius = plan['pocket_diameter_mm']/2
    x, z = plan['pocket_center_mm'][0], row['ends_mm'][0][1]
    basis, depth = plan['basis'], plan['cut_plane_depth_mm']
    c = to_model(basis, [x, z, depth])
    direction = [p+q-2*o for p, q, o in zip(a, b, c)]
    norm = sqrt(sum(v*v for v in direction))
    if norm < 1e-8:
        mid = to_model(basis, [x, z, depth-radius])
    else:
        mid = [o+radius*v/norm for o, v in zip(c, direction)]
    return mid, 2*radius*asin(min(1., chord/(2*radius)))


def _found(actual, ends, mid, length, arc):
    a, b = ends
    p, q = actual['ends']
    if min(max(dist(a, p), dist(b, q)), max(dist(a, q), dist(b, p))) > EPS:
        return False
    return (actual['kind'] == (3002 if arc else 3001) and
            dist(actual['mid'], mid) <= EPS and abs(actual['length']-length) <= EPS)


def _original(api, doc, scan, plan):
    """Find the source edge at both ends and midway, including a clipped arc."""
    body, = doc.GetBodies2(0, False)
    entries = []
    for edge in api.call(body.GetEdges):
        faces = _faces(scan, scan.adj(edge))
        key = sorted(geometry_signature([f]) for f in faces)
        entries.append((key, edge))
    for row in plan['rear_visible']:
        mid, _ = _expected(plan, row)
        points = [*row['model_ends_mm'], mid]
        hits = [edge for key, edge in entries if key == row['supports'] and
                all(dist(api.vector(edge.GetClosestPointOn(*[v/1000 for v in p])[:3], 8), p)
                    <= EPS for p in points)]
        require(len(hits) == 1, '后方实边与原件两相邻面不符 '+row['kind'])


def _on_cut(rims, basis, depth):
    # Rear walls can have the same normal as the freshly cut face.
    return bool(rims) and all(abs(project_point(p, basis)[2]-depth) <= EPS
                              for rim in rims for p in [*rim['ends'], rim['mid']])


def check(plan, area, volume, section, edges):
    require(isclose(area, plan['section_area_mm2'], abs_tol=.0001, rel_tol=1e-6)
            and isclose(volume, plan['retained_volume_mm3'], abs_tol=.0001, rel_tol=1e-6),
            '槽凹纵剖实测面积或剩余体积不符')
    basis = plan['basis']
    remaining = list(section)
    for item in plan['section_boundary']:
        a, b = [to_model(basis, [*p, plan['cut_plane_depth_mm']]) for p in item['ends_mm']]
        mid = [(v+w)/2 for v, w in zip(a, b)]
        hits = [e for e in remaining if _found(e, (a, b), mid, dist(a, b), False)]
        require(len(hits) == 1, '切面材料边界缺失或接点不符')
        remaining.remove(hits[0])
    require(not remaining, '切面存在多余轮廓')
    observed, projected = {}, {}
    for row in plan['rear_visible']:
        mid, length = _expected(plan, row)
        hits = [e for e in edges if _found(e, row['model_ends_mm'], mid, length, row['curve'] == 'arc')]
        require(len(hits) == 1, '剖切后未能复核后方可见边 '+row['kind'])
        edge, = hits
        a, b = [project_point(p, basis)[:2] for p in edge['ends']]
        p, q = row['ends_mm']
        require(min(max(dist(a, p), dist(b, q)), max(dist(a, q), dist(b, p))) <= EPS,
                '后方可见边投影端点不符 '+row['kind'])
        observed[row['kind']] = round(edge['length'], 8)
        projected[row['kind']] = round(dist(a, b), 8)
    return dict(status='geometry_checked', released=False, section='channel',
                source=plan['source'], basis=basis, section_area_mm2=round(area, 8),
                retained_volume_mm3=round(volume, 8), boundary_segments=len(section),
                rear_edge_lengths_mm=observed, rear_projected_lengths_mm=projected)


def prove(api, doc, scan, report, request):
    fields(request, ('setup', 'section', 'expected'))
    source = dict(report, action='inspect')
    plan = project(source, request['setup'])
    require(request['section'] == 'channel' and plan == request['expected'],
            '待核实的槽凹纵剖与零件、方向或配置不符')
    _original(api, doc, scan, plan)
    ch, _ = channel(source, request['setup'])
    body, = doc.GetBodies2(0, False)
    require(isclose(plan['volume_mm3'], body.GetMassProperties(1.)[3]*1e9, abs_tol=.0001, rel_tol=1e-6),
            '原件体积与槽凹相交范围不符')
    cut = cut_copy(api, doc, _box(ch))
    looking = vector(ch.basis[2])
    matches = []
    for face in api.call(cut.GetFaces):
        normal = api.call(face.Normal)
        if normal and dist(normal, looking) < 1e-7:
            rims = [_edge(e, api) for e in api.call(face.GetEdges)]
            if _on_cut(rims, ch.basis, -ch.y):
                matches.append((face, rims))
    require(len(matches) == 1, '临时纵剖须有唯一的朝前切面')
    (face, section), = matches
    edges = [_edge(e, api) for e in api.call(cut.GetEdges)]
    return check(plan, api.call(face.GetArea)*1e6, cut.GetMassProperties(1.)[3]*1e9, section, edges)
