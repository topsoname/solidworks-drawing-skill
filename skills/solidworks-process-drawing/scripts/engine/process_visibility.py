"""Read-only orthographic comparison of two faceted solids in one frame."""
from process_chain import fmt, number, require
from process_contours import rings, transform
from process_facets import dot, normal, shell
from process_screen import _covers, _split, _sub
from process_projection import frames
from process_material import describe
from process_face_projection import analyze
from process_edge_projection import analyze as edge_map, coords as _coords, project_point as _project


def _projected(shape, basis):
    _, edges, loops = shape
    lines, planes = [], {}
    for edge, adj in edges.items():
        a, b = sorted(_project(p, basis) for p in edge)
        if a[:2] != b[:2]:
            lines.append(((a[:2], b[:2]), a[2], b[2], edge, adj))
    for key, loop in loops.items():
        points = transform(loop, lambda p: _project(p, basis))
        n = normal(points)
        if n[2]:
            planes[key] = n, dot(n, rings(points)[0][0]), transform(points, lambda p: p[:2])
    return lines, planes


def _strokes(lines, planes, cuts):
    # A nearer model edge masks all coincident ones, even when another face
    # hides that nearer edge too. The open intervals have fixed depth order.
    nearest = {}
    for line, z0, z1, edge, adj in lines:
        a, b = line
        axis = 0 if a[0] != b[0] else 1
        points = cuts[line]
        for p, q in zip(points, points[1:]):
            mid = tuple((x+y)/2 for x, y in zip(p, q))
            t = (mid[axis]-a[axis])/(b[axis]-a[axis])
            z = z0+t*(z1-z0)
            older = nearest.get((p, q))
            require(older is None or older[0] != z, '同一投影段有等深重边')
            if older is None or z > older[0]:
                nearest[p, q] = z, mid, edge, adj
    result = {}
    for segment, (z, mid, edge, adj) in nearest.items():
        hidden = any(key not in adj and (offset-dot(n, (*mid, z)))*n[2] > 0
                     and _covers(mid, contour) for key, (n, offset, contour) in planes.items())
        result[segment] = ('hidden' if hidden else 'visible', edge)
    return result


def _source(item):
    if item is not None:
        return dict(style=item[0], edge_mm=_coords(item[1]))


def _view(shapes, basis, *, snapshots=None):
    projected = [_projected(shape, basis) for shape in shapes]
    cuts = _split(line[0] for lines, _ in projected for line in lines)
    first, *others = [_strokes(lines, planes, cuts) for lines, planes in projected]
    if snapshots is not None:
        snapshots[basis] = cuts, others[-1] if others else first
    if not others:
        return dict(basis=basis, strokes=[dict(line_mm=_coords(span), **_source(item))
                                         for span, item in sorted(first.items())])
    second, = others
    changes = []
    for span in sorted(first.keys() | second.keys()):
        a, b = first.get(span), second.get(span)
        if a == b:
            continue
        change = ('added' if a is None else 'removed' if b is None else
                  'visibility' if a[0] != b[0] else 'source')
        changes.append(dict(change=change, line_mm=_coords(span), before=_source(a), after=_source(b)))
    kinds = {item['change'] for item in changes}
    return dict(basis=basis, same_lines=not kinds.intersection(('added', 'removed')),
                distinguishable=bool(kinds-{'source'}), changes=changes)


def project(report, setup, other=None, *, same_frame=False):
    """Compare at model size before layout. Never authorize a drawing or an operation."""
    axes = frames(setup)
    shapes = [shell(report)]
    if other is not None:
        require(same_frame is True, '两件对比前须核实原点、方向和单位一致')
        shapes.append(shell(other))
    snapshots = {}
    views = {key: _view(shapes, basis, snapshots=snapshots) for key, basis in axes.items()}
    sources = [{key: info[key] for key in ('model_digest', 'config', 'geometry_signature')}
               for info, _, _ in shapes]
    result = dict(status='review_only', released=False, units='mm', sources=sources, views=views,
                  material=describe(shapes), edge_projection=edge_map(shapes, axes, snapshots),
                  face_projection=analyze(other if other is not None else report, shapes[-1], axes))
    corrections = []
    for i, (_, edges, _) in enumerate(shapes):
        records = (report, other)[i]['planar_edges']
        captured = {tuple(map(number, p)) for row in records for p in row['ends']}
        for p in sorted({p for edge in edges for p in edge} - captured):
            raw = tuple(round(x, 7) for x in p)
            require(raw in captured, '复算交点缺少原始读数')
            corrections.append(dict(source_index=i, recorded_mm=list(map(fmt, raw)),
                                    reconstructed_mm=list(map(fmt, p))))
    if corrections:
        result['plane_intersections'] = corrections
    if other is not None:
        if result['material']['status'] == 'review_only':
            from process_material_sections import sections
            result['material']['sections'] = sections(shapes, axes['F'], result['material'])
        result['distinguishing_views'] = [k for k, v in views.items() if v['distinguishable']]
        result['only_source_changed'] = [k for k, v in views.items()
                                         if not v['distinguishable'] and v['changes']]
    return result
