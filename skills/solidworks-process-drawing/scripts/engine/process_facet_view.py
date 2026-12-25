"""Read back line positions, styles and source edges for a faceted model.

A pending projection check never supplies a machining plan, dimensions or datums.
"""
from collections import defaultdict
from fractions import Fraction
from math import dist, isfinite

from process_body_pair import bodies, outline, review, split_owners, unpack
from process_chain import require
from process_compare import geometry_signature
from process_facets import boundaries, facets, shell
from process_projection import frames
from process_visibility import _coords, _project, _view


def _sources(edges):
    return [dict(edge_mm=_coords(edge), faces=sorted(adj)) for edge, adj in sorted(edges.items())]


def plan(report, setup, analysis, *, six=False, two_bodies=False):
    if two_bodies:
        parts = unpack(report)
        info, edges, _ = outline(parts)
        match = review(parts)
        require(analysis.get('body_pairs', [])[-1:] == [match], '双实体接触数据与模型不符')
    else:
        info, edges, _ = shell(report)
        require('body_pairs' not in analysis, '双实体记录不得用作单实体')
    directions = frames(setup)
    require(analysis['sources'][-1] == {name: info[name] for name in
            ('model_digest', 'config', 'geometry_signature')}
            and all(tuple(analysis['views'][k]['basis']) == v for k, v in directions.items()),
            '待核实体或装夹方向与投影分析不符')
    keys = list(directions) if six else ['F', 'R', 'U']
    changes = analysis.get('distinguishing_views', [])
    if changes and not set(changes).intersection(keys):
        keys.append(next(k for k in ('L', 'D', 'B') if k in changes))
    check = dict(views=keys, edges=_sources(edges), distinguishing=[k for k in keys if k in changes])
    if two_bodies:
        check.update(body_edges=[_sources(p[1]) for p in parts], contact=match)
    return dict(stage='PROJECTION', profile='facet', status='review_only', released=False,
                fixture=dict(setup_view=dict(setup)), view_from={}, outgoing={}, groups=[],
                geometry=dict(after=info), facet_views=check)


def _edge(points):
    return tuple(sorted(tuple(float(Fraction(v)) for v in p) for p in points))


def _ranges(basis, strokes):
    # All distances are along the same physical edge. Separate coincident
    # segments with a different depth, a different owner or a different style.
    groups = defaultdict(list)
    for owner, style, points in strokes:
        a, b = [_project(p, basis)[:2] for p in owner]
        length = dist(a, b)
        require(len(points) == 2 and style in ('visible', 'hidden'), '实体直边或投影区间无效')
        if not length:
            # An edge parallel to the view direction can be returned as a
            # point. Its model endpoints and the two adjacent faces were checked.
            require(owner[0] != owner[1] and dist(*points) < 1e-7
                    and all(dist(p, a) <= .00002 for p in points), '端视投影未在实际端点退化为点')
            continue
        axis = [(y-x)/length for x, y in zip(a, b)]
        positions = []
        for p in points:
            t = sum((x-y)*z for x, y, z in zip(p, a, axis))
            on = [x+t*z for x, z in zip(a, axis)]
            require(isfinite(t) and -.00002 <= t <= length+.00002 and dist(p, on) <= .00002,
                    '显示段偏离实际边或超出端点')
            positions.append(t)
        start, stop = sorted(positions)
        require(start < stop, '原生显示段退化为一个点')
        groups[owner, style].append((start, stop))
    result = {}
    for key, parts in groups.items():
        runs = []
        for a, b in sorted(parts):
            if runs and abs(runs[-1][1]-a) < 1e-7:
                runs[-1] = (runs[-1][0], b)
            else:
                require(not runs or a > runs[-1][1], '同一实体边的显示段重叠')
                runs.append((a, b))
        result[key] = runs
    return result


class EdgeMismatch(ValueError):
    """Localize missing ink, excess ink, style changes and different physical owners."""
    def __init__(self, basis, span, expected, observed, style, actual_style):
        if expected is None:
            kind, why = 'extra', '多出投影线'
        elif observed is None:
            kind, why = 'missing', '缺少投影线'
        elif expected != observed:
            kind, why = 'source', '同位投影的来源边改变'
        else:
            kind, why = 'style', '实虚线型不同'
        expected = _edge(expected) if expected is not None else None
        observed = _edge(observed) if observed is not None else None
        self.details = dict(kind=kind, direction=basis[2], span_mm=span,
                            expected_edge_mm=expected, observed_edge_mm=observed,
                            style=style, observed_style=actual_style)
        def label(owner, line):
            if owner is None:
                return '无'
            return ('虚线' if line=='hidden' else '实线')+str(owner)
        super().__init__(f'{basis[2]} 方向{why}，图段 {span}，'
                         f'应为{label(expected,style)}，实测{label(observed,actual_style)}')

    def at_view(self, key, name, xf):
        """Convert the mismatched model-plane run to actual sheet millimetres."""
        paper = tuple(tuple(round(x*xf[12] + 1000*xf[9+i], 6) for i, x in enumerate(p))
                      for p in self.details['span_mm'])
        self.details.update(view=key, view_name=name, paper_span_mm=paper)
        self.args = (f'{name} ({key}) 纸面 {paper} mm，{self.args[0]}',)


def _same_runs(a, b):
    return len(a) == len(b) and all(abs(x-u) <= .00002 and abs(y-v) <= .00002
                                     for (x, y), (u, v) in zip(a, b))


def _differences(basis, first, second):
    """Subtract normalized intervals only on the same model edge with the same style."""
    for (edge, style), runs in first.items():
        other = second.get((edge, style), ())
        if _same_runs(runs, other):
            continue
        a, b = [_project(p, basis)[:2] for p in edge]
        length = dist(a, b)
        axis = [(y-x)/length for x,y in zip(a,b)]

        def part(lo, hi):
            points = (tuple(x+t*z for x,z in zip(a,axis)) for t in (lo,hi))
            return (hi-lo, edge, style, tuple(sorted(points)))

        for lo, hi in runs:
            for left, right in other:
                if left >= hi:
                    break
                if lo < left:
                    yield part(lo, left)
                lo = max(lo, right)
                if lo >= hi:
                    break
            if lo < hi:
                yield part(lo, hi)


def _common_span(first, second):
    """Find the part where the two different source or style records share actual ink."""
    a, b = first
    length = dist(a, b)
    if length == 0:
        return None
    u, v = [(y-x)/length for x,y in zip(a,b)]
    offsets = []
    for x,y in second:
        dx, dy = x-a[0], y-a[1]
        if abs(dx*v-dy*u) > .00002:
            return None
        offsets.append(dx*u+dy*v)
    lo, hi = max(0., min(offsets)), min(length, max(offsets))
    if hi-lo > 1e-7:
        return tuple((a[0]+t*u, a[1]+t*v) for t in (lo,hi))


def _diagnose(basis, target, seen):
    absent = max(_differences(basis, target, seen), default=None)
    extra = sorted(_differences(basis, seen, target), reverse=True)
    if absent:
        _, edge, style, span = absent
        for _, observed, actual_style, points in extra:
            if edge == observed and style == actual_style:
                continue
            common = _common_span(span, points)
            if common:
                raise EdgeMismatch(basis, common, edge, observed, style, actual_style)
        # A tiny endpoint difference on the same edge can coexist with a much
        # longer extra span inside a genuine gap. Show the meaningful difference.
        if not extra or absent[0] >= extra[0][0]:
            raise EdgeMismatch(basis, span, edge, None, style, None)
    if extra:
        _, edge, style, span = extra[0]
        # A second line can cover the correct edge without replacing it. Identify
        # the true shared portion separately from any unsupported overrun.
        for _, expected, expected_style, segment in _differences(basis, target, {}):
            common = _common_span(segment, span)
            if common and (edge != expected or style != expected_style):
                err = EdgeMismatch(basis, common, expected, edge, expected_style, style)
                err.details['extra_span_mm'] = span
                err.args = (f'额外图线 {span} 覆盖已有投影，{err.args[0]}',)
                raise err
        raise EdgeMismatch(basis, span, None, edge, None, style)
    raise ValueError('实虚线覆盖区间或遮挡边界不符')


def check(expected, observed):
    """Normalize harmless splits before checking the source, extent and visibility."""
    lines = [(_edge(s['edge_mm']), s['style'], _edge(s['line_mm'])) for s in expected['strokes']]
    target = _ranges(expected['basis'], lines)
    seen = _ranges(expected['basis'], observed)
    if target.keys() != seen.keys() or any(not _same_runs(runs, seen[k]) for k, runs in target.items()):
        _diagnose(expected['basis'], target, seen)
    require(target, '缺少可检查的实体投影')
    return dict(source_edges=len({edge for edge, _ in target}),
                visible_runs=sum(len(v) for (_, style), v in target.items() if style == 'visible'),
                hidden_runs=sum(len(v) for (_, style), v in target.items() if style == 'hidden'))


def _live_sources(edges, records):
    # COM records physical endpoints to seven decimal places. Retain the
    # reconstructed endpoints only when the recorded edge and both faces agree.
    result = {}
    for edge, faces in edges.items():
        key = _edge(tuple(round(x, 7) for x in p) for p in edge)
        require(key not in result, '复算后原生边身份不唯一')
        result[key] = (_edge(edge), sorted(faces))
    require({k: ids for k, (_, ids) in result.items()} ==
            {_edge(r['ends']): sorted(r['faces']) for r in records}, '复算后原生边或相邻面改变')
    return result


def _verified(info, faces, trace, spec):
    if 'body_edges' in spec:
        groups = trace.get('planar_bodies')
        parts = bodies(info, faces, groups)
        require([_sources(p[1]) for p in parts] == spec['body_edges']
                and review(parts) == spec.get('contact'), '复核时实体分组或接触改变')
        shape = outline(parts)
    else:
        groups = [trace.get('planar_edges')]
        shape = (info, *boundaries(faces, groups[0]))
        parts = [shape]
    require(_sources(shape[1]) == spec['edges'], '复核时实际直边或相邻面改变')
    # An identical 3D segment can belong to two touching solids. Keep the
    # original pair of adjacent faces for each one, never accept a mixed pair.
    split = {}
    if len(parts) == 2:
        split = {(_edge(edge), adj): tuple(map(_edge, pieces))
                 for (edge, adj), pieces in split_owners(parts).items() if len(pieces) > 1}
    sources = {}
    for _, edges, loops in parts:
        rows = [row for group in groups for row in group if row['faces'][0] in loops]
        for edge, (exact, adj) in _live_sources(edges, rows).items():
            identity = edge, tuple(adj)
            require(identity not in sources, '原生同位边来源重复')
            sources[identity] = exact, split.get((exact, tuple(adj)), ())
    return shape, sources


def _subspans(basis, owner, style, points, parts):
    """Clip a validated display segment only at true collinear contact endpoints."""
    start, end = (_project(p, basis)[:2] for p in owner)
    length = dist(start, end)
    if not parts or not length:
        yield owner, style, points
        return
    # Reject an overrun or a displaced segment before doing any clipping.
    ranges = _ranges(basis, [(owner, style, points)])
    ((low, high),) = ranges[owner, style]
    p, q = sorted(points, key=lambda point: sum((b-a)*(x-a) for a, b, x in zip(start, end, point)))
    def at(t):
        return tuple(x+(y-x)*(t-low)/(high-low) for x, y in zip(p, q))
    found = False
    for piece in parts:
        a, b = (dist(start, _project(pt, basis)[:2]) for pt in piece)
        left, right = max(a, low), min(b, high)
        if right-left > 1e-9:
            yield piece, style, [at(left), at(right)]
            found = True
    require(found, '同位边显示范围不在已核实区间内')


def _record(api, view, key, scan, sources, basis):
    from process_edges import _display, _faces, _segments
    xf = view.ModelToViewTransform.ArrayData
    pos = view.Position
    delta = [(pos[i]-xf[9+i])*1000/xf[12] for i in range(2)]
    for edge, kind, color, style, _, weight, raw in _segments(*_display(api, view, key)):
        require(kind == 0 and len(raw) == 6 and color != 255 and (style, weight) in ((0, 1), (1, 0))
                and edge is not None and hasattr(edge, 'GetCurveParams3'), f'{key} 投影边线型或来源未核清')
        cp = api.call(edge.GetCurveParams3)
        owner = _edge(api.vector(api.call(p), 7) for p in (cp.StartPoint, cp.EndPoint))
        faces = _faces(scan, scan.adj(edge))
        identity = owner, tuple(sorted(geometry_signature([f]) for f in faces))
        require(identity in sources, f'{key} 原生投影边未关联原两侧面')
        points = [tuple(raw[i+j]*1000+delta[j] for j in range(2)) for i in (0, 3)]
        exact, parts = sources[identity]
        for segment in _subspans(basis, exact, 'hidden' if style else 'visible', points, parts):
            yield (*segment, identity[1])


def _coincident(records):
    """Collapse only identical display spans with distinct verified solid owners."""
    ink = defaultdict(list)
    for owner, style, points, ids in records:
        require(len(points) == 2 and all(isfinite(x) for p in points for x in p), '实际显示端点无效')
        for span, prior in ink[owner, style]:
            if any(max(dist(p, q) for p, q in zip(span, candidate)) <= 1e-9
                   for candidate in (points, points[::-1])):
                require(len(prior) == 1 and len(ids) == len(prior[0]) == 2
                        and not set(ids).intersection(prior[0]), '同位边的两组相邻面未分清')
                prior.append(ids)
                break
        else:
            ink[owner, style].append((points, [ids]))
    for (owner, style), spans in ink.items():
        for points, _ in spans:
            yield owner, style, points


def readback(api, views, proof, scan):
    spec = proof['facet_views']
    require(set(views) == set(spec['views']), '全平面件的待核视图不符')
    info = proof['geometry']['after']
    part = views['F'].ReferencedDocument
    trace = facets(part, scan, api)
    shape, sources = _verified(info, scan.faces, trace, spec)
    basis = frames(proof['fixture']['setup_view'])
    result = {}
    for key, view in views.items():
        raw = list(_record(api, view, key, scan, sources, basis[key]))
        strokes = list(_coincident(raw))
        try:
            data = check(_view([shape], basis[key]), strokes)
        except EdgeMismatch as exc:
            exc.at_view(key, view.GetName2, view.ModelToViewTransform.ArrayData)
            raise
        if 'body_edges' in spec:
            data['coincident_spans'] = len(raw)-len(strokes)
        result[key] = dict(facet_projection=data)
    return result
