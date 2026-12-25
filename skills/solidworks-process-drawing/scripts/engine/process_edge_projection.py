"""Track each physical edge from its first 3D endpoint in every projection."""
from collections import Counter

from process_chain import fmt, pair, require, sqrt_interval
from process_facets import dot


def project_point(p, basis):
    return tuple(p['XYZ'.index(v[1])] * (1 if v[0] == '+' else -1) for v in basis)


def coords(ends):
    return [[fmt(x) for x in p] for p in ends]


def _length(a, b):
    delta = tuple(y-x for x, y in zip(a, b))
    return pair(sqrt_interval(dot(delta, delta)))


def trace(edge, basis, cuts, strokes):
    # Do not sort the endpoints in the output. The same spatial endpoint
    # can be the left end in one view and the right end in another.
    p, q = (project_point(pt, basis) for pt in edge)
    a, b = p[:2], q[:2]
    data = dict(line_mm=coords((a, b)), length_mm=_length(a, b))
    if a == b:
        return dict(data, kind='point', runs=[])
    span = tuple(sorted((a, b)))
    points = cuts[span] if a < b else cuts[span][::-1]
    axis = 0 if a[0] != b[0] else 1
    runs = []
    for s, t in zip(points, points[1:]):
        style, nearest = strokes[tuple(sorted((s, t)))]
        end = (t[axis]-a[axis])/(b[axis]-a[axis])
        if runs and runs[-1][1:] == (style, nearest):
            runs.pop()
        runs.append((end, style, nearest))
    intervals, start = [], 0
    for end, style, nearest in runs:
        require(start < end <= 1, '投影段次序与三维边不一致')
        part = dict(fraction=pair((start, end)), style=style)
        if nearest != edge:
            part.update(style='masked', nearer_edge_mm=coords(nearest), nearer_style=style)
        intervals.append(part)
        start = end
    require(start == 1, '投影未覆盖整条实体边')
    return dict(data, kind='true_length' if p[2] == q[2] else 'foreshortened', runs=intervals)


def _overlap(edge, others):
    # Shared length on one 3D line only. A common endpoint, parallelism,
    # identical projected lines and matching lengths are insufficient.
    a, b = edge
    axis = next(i for i in range(3) if a[i] != b[i])
    delta = tuple(y-x for x, y in zip(a, b))
    pieces = []
    for c, d in others:
        if d <= a or c >= b:
            continue
        lo, hi = [(p[axis]-a[axis])/delta[axis] for p in (c, d)]
        if max(lo, 0) >= min(hi, 1):
            continue
        if all(tuple(x+t*v for x, v in zip(a, delta)) == p for t, p in ((lo, c), (hi, d))):
            pieces.append((max(0, lo), min(1, hi), (c, d)))
    pieces.sort()
    require(all(x[1] <= y[0] for x, y in zip(pieces, pieces[1:])), '同一边区间多重对应')
    shared = sum(hi-lo for lo, hi, _ in pieces)
    return dict(common_fraction=fmt(shared),
                spans=[dict(fraction=pair((lo, hi)), other_edge_mm=coords(other))
                       for lo, hi, other in pieces])


def analyze(shapes, axes, snapshots):
    """Compare geometry only. No persistent model identity is inferred."""
    edges = shapes[-1][1]
    rows, counts = [], Counter()
    prior = shapes[0][1] if len(shapes) == 2 else None
    for edge, adj in sorted(edges.items()):
        views = {k: trace(edge, basis, *snapshots[basis]) for k, basis in axes.items()}
        clear = [k for k, view in views.items() if view['runs']
                 and all(r['style'] == 'visible' for r in view['runs'])]
        row = dict(edge_mm=coords(edge), length_mm=_length(*edge), faces=sorted(adj), views=views,
                   fully_visible=clear, true_and_visible=[k for k in clear if views[k]['kind'] == 'true_length'])
        if prior is not None:
            if edge in prior:
                kind = 'same_extent'
            else:
                overlap = row['before'] = _overlap(edge, prior)
                value = overlap['common_fraction']
                kind = ('new' if value == '0' else 'partial' if value != '1' else
                        'shorter' if len(overlap['spans']) == 1 else 'joined')
            row['extent'] = kind
            counts[kind] += 1
        rows.append(row)
    result = dict(status='review_only', released=False, edges=rows)
    if prior is not None:
        result['counts'] = dict(counts)
        result['changed_before'] = [dict(edge_mm=coords(edge), **_overlap(edge, edges))
                                    for edge in sorted(prior.keys()-edges.keys())]
    return result
