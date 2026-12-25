"""Topology, contact and orthographic review for two independent planar solids."""
from collections import defaultdict
from fractions import Fraction

from process_chain import fmt, require
from process_compare import _read
from process_contact_regions import regions
from process_contours import region_of, rings, transform
from process_edge_projection import coords, _length
from process_facets import _cross, _faces, boundaries, cycle, dot
from process_material import _coverage, _surface, describe
from process_projection import frames
from process_visibility import _covers, _split, _sub, _view


def bodies(info, faces, groups):
    """Validate two closed shells separately. Each face has exactly one owner."""
    require(isinstance(groups, list) and len(groups) == 2 and
            all(type(f.get('j')) is int and f['j'] >= 0 for f in faces),
            '需要当前 inspect 提取的两个完整直边实体')
    lookup = _faces(faces)
    available = {lookup[f['j']]: f for f in faces}
    shapes = []
    for rows in groups:
        require(isinstance(rows, list) and rows and all(isinstance(row, dict)
                and isinstance(row.get('faces'), list) and len(row['faces']) == 2
                and all(isinstance(k, str) for k in row['faces']) for row in rows),
                '每个实体需要独立的直边及相邻面')
        keys = {k for row in rows for k in row['faces']}
        require(keys <= available.keys(), '实体之间的面归属重复或不明确')
        separate = [available.pop(k) for k in sorted(keys)]
        shapes.append((info, *boundaries(separate, rows)))
    require(not available, '有面未归入任何实体')
    return sorted(shapes, key=lambda shape: sorted(shape[2]))


def unpack(report):
    info, _, _ = _read(report, two_bodies=True)
    require(not info['source_issues'] and not report['holes'] and not report.get('wizards')
            and 'planar_edges' not in report, '双实体投影要求无待查项且不与单实体记录混用')
    return bodies(info, report['faces'], report.get('planar_bodies'))


def split_owners(shapes):
    """Split only at a positive 3D overlap. Never fabricate an interior model vertex."""
    edges = [s[1] for s in shapes]
    result = {}
    for original, other in (edges, edges[::-1]):
        for (a, b), adj in original.items():
            cuts = {a, b}
            for c, d in other:
                if max(a, c) < min(b, d) and _collinear(a, b, c) and _collinear(a, b, d):
                    cuts.update(p for p in (c, d) if a < p < b)
            points = sorted(cuts)
            result[(a, b), adj] = list(zip(points, points[1:]))
    return result


def outline(shapes):
    """Projection intervals keep the face pairs of every actual owner."""
    adj = defaultdict(list)
    for (_, keys), spans in split_owners(shapes).items():
        for span in spans:
            adj[span].extend(keys)
    loops = {k: loop for _, _, faces in shapes for k, loop in faces.items()}
    return shapes[0][0], {e: tuple(sorted(keys)) for e, keys in adj.items()}, loops


def _spans(shapes):
    """Index split or shared spans by the whole measured source edges."""
    by_span = defaultdict(list)
    for (edge, adj), spans in split_owners(shapes).items():
        for span in spans:
            by_span[span].append((edge, adj))
    return [dict(span_mm=coords(span), owners=[
                dict(edge_mm=coords(edge), faces=list(keys)) for edge, keys in sorted(owners)])
            for span, owners in sorted(by_span.items()) if len(owners) > 1 or span != owners[0][0]]


def _at(a, b, t):
    return tuple(x+t*(y-x) for x, y in zip(a, b))


def _contacts(edges, surfaces, points, spans):
    for (n, d), axis, _, loop in surfaces.values():
        def project(p):
            return p[:axis]+p[axis+1:]
        contour = transform(loop, project)
        rim = [tuple(sorted(e)) for e in cycle(contour)]
        for a, b in edges:
            da, db = dot(n, a)-d, dot(n, b)-d
            if da*db > 0:
                continue
            if da != db:
                p = _at(a, b, da/(da-db))
                if _covers(project(p), contour):
                    points.add(p)
                continue
            # Coplanar: split at the entire boundary before testing the open
            # intervals. A concave face may have multiple disjoint contacts.
            u, v = project(a), project(b)
            line = tuple(sorted((u, v)))
            j = 0 if u[0] != v[0] else 1
            cuts = _split([line, *rim])[line]
            spatial = [_at(a, b, (p[j]-u[j])/(v[j]-u[j])) for p in cuts]
            points.update(q for p, q in zip(cuts, spatial) if _covers(p, contour))
            for p, q in zip(spatial, spatial[1:]):
                if _covers(project(_at(p, q, Fraction(1, 2))), contour):
                    spans.add(tuple(sorted((p, q))))


def _collinear(a, b, p):
    return not any(_cross(_sub(b, a), _sub(p, a)))


def _merge(spans):
    result = []
    for a, b in sorted(spans):
        for i, (p, q) in enumerate(result):
            if a <= q and _collinear(p, q, a) and _collinear(p, q, b):
                result[i] = p, max(b, q)
                break
        else:
            result.append((a, b))
    return result


def contact(shapes):
    """Report the highest contact dimension without claiming a boolean union."""
    counts = describe(shapes)
    require(counts['status'] == 'review_only', counts.get('reason', '无法核实两个实体的重叠量'))
    require(counts['common_mm3'] == '0', '两实体有体积重叠，先核实材料干涉')
    first, second = shapes
    a, b = [{k: _surface(loop) for k, loop in loops.items()} for _, _, loops in shapes]
    opposite = {k: _surface(region_of(r[::-1] for r in rings(loop)))
                for k, loop in second[2].items()}
    patches = []
    for ka, row in _coverage(a, opposite).items():
        area = a[ka][2]
        for kb, fraction in row['by_face'].items():
            projected = area*Fraction(fraction)/2
            support = regions(a[ka], opposite[kb], projected)
            patches.append(dict(support, faces=[ka, kb],
                                fractions=[fraction, fmt(2*projected/b[kb][2])]))
    result = dict(solids=counts['solids'], single_solid=False, common_mm3='0')
    if patches:
        return dict(result, kind='face', patches=patches)
    points, spans = set(), set()
    _contacts(first[1], b, points, spans)
    _contacts(second[1], a, points, spans)
    lines = _merge(spans)
    isolated = [p for p in sorted(points)
                if not any(l <= p <= r and _collinear(l, r, p) for l, r in lines)]
    return dict(result, kind='line' if lines else 'point' if isolated else 'separate',
                segments=[dict(ends_mm=coords(edge), length_mm=_length(*edge)) for edge in lines],
                points_mm=coords(isolated))


def review(shapes):
    return dict(contact(shapes), projection_spans=_spans(shapes))


def project(report, setup, other=None, *, same_frame=False):
    axes = frames(setup)
    sets = [unpack(report)]
    if other is not None:
        require(same_frame is True, '两件对比前须核实原点、方向和单位一致')
        sets.append(unpack(other))
    contacts = [review(parts) for parts in sets]
    shapes = [outline(group) for group in sets]
    sources = [{key: info[key] for key in ('model_digest', 'config', 'geometry_signature')}
               for info, _, _ in shapes]
    views = {key: _view(shapes, basis) for key, basis in axes.items()}
    result = dict(status='review_only', released=False, units='mm', sources=sources,
                  body_pairs=contacts, views=views)
    if other is not None:
        result['distinguishing_views'] = [k for k, v in views.items() if v['distinguishable']]
        result['only_source_changed'] = [k for k, v in views.items()
                                         if not v['distinguishable'] and v['changes']]
    return result
