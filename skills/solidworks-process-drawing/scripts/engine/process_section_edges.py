"""Trace retained rear edges back to the uncut solid, in model and paper space."""
from math import dist

from process_chain import require
from process_compare import EPS, geometry_signature
from process_edge_projection import project_point
from process_edges import _faces


def _found(actual, ends, mid, length, arc):
    a, b = ends
    p, q = actual['ends']
    if min(max(dist(a, p), dist(b, q)), max(dist(a, q), dist(b, p))) > EPS:
        return False
    return (actual['kind'] == (3002 if arc else 3001) and
            dist(actual['mid'], mid) <= EPS and abs(actual['length']-length) <= EPS)


def original_edges(api, doc, scan, measures):
    """Find the source edge at both ends and midway, including a clipped arc."""
    body, = doc.GetBodies2(0, False)
    entries = []
    for edge in api.call(body.GetEdges):
        faces = _faces(scan, scan.adj(edge))
        key = sorted(geometry_signature([f]) for f in faces)
        entries.append((key, edge))
    for row, mid, _ in measures:
        points = [*row['model_ends_mm'], mid]
        hits = [edge for key, edge in entries if key == row['supports'] and
                all(dist(api.vector(edge.GetClosestPointOn(*[v/1000 for v in p])[:3], 8), p)
                    <= EPS for p in points)]
        require(len(hits) == 1, '后方实边与原件两相邻面不符 '+row['kind'])


def on_cut(rims, basis, depth):
    # Rear walls can have the same normal as the freshly cut face.
    return bool(rims) and all(abs(project_point(p, basis)[2]-depth) <= EPS
                              for rim in rims for p in [*rim['ends'], rim['mid']])


def straight_loop(edges, segments):
    remaining = list(edges)
    for a, b in segments:
        mid = [(v+w)/2 for v, w in zip(a, b)]
        hits = [e for e in remaining if _found(e, (a, b), mid, dist(a, b), False)]
        if len(hits) != 1:
            return False
        remaining.remove(hits[0])
    return not remaining


def check_rear(basis, measures, edges):
    observed, projected = {}, {}
    for row, mid, length in measures:
        hits = [e for e in edges if _found(e, row['model_ends_mm'], mid, length, row['curve'] == 'arc')]
        require(len(hits) == 1, '剖切后未能复核后方可见边 '+row['kind'])
        edge, = hits
        a, b = [project_point(p, basis)[:2] for p in edge['ends']]
        p, q = row['ends_mm']
        require(min(max(dist(a, p), dist(b, q)), max(dist(a, q), dist(b, p))) <= EPS,
                '后方可见边投影端点不符 '+row['kind'])
        observed[row['kind']] = round(edge['length'], 8)
        projected[row['kind']] = round(dist(a, b), 8)
    return observed, projected
