"""Planar construction at trimmed line ends. No annotation or datum is assigned."""
from math import dist, isfinite

from process_chain import require
from process_compare import EPS
from process_screen import _cross, _sub


DIRECTIONS = ('horizontal', 'vertical')


def _point(p):
    return [round(float(x), 6) for x in p]


def _neighbor(p, center, lines):
    candidates = [(key, a, b) for key, pair in lines.items()
                  for a, b in (pair, pair[::-1]) if dist(p, a) <= EPS]
    if len(candidates) != 1:
        return
    key, end, other = candidates[0]
    length = dist(end, other)
    require(length > EPS, '圆弧邻接直线退化')
    direction = tuple(v/length for v in _sub(end, other))
    # Tangency is checked locally, not inferred from a radius or feature name.
    residual = abs(sum(a*b for a, b in zip(direction, _sub(p, center))))
    return key, end, direction, residual <= EPS


def _transition(key, arc, points, lines, level):
    center, p, q, _ = points
    neighbors = [_neighbor(r, center, lines) for r in (p, q)]
    result = dict(arc=key)
    if not all(neighbors) or arc['sweep'] >= 180:
        return dict(result, kind='not_a_line_pair')
    (left, p, u, tu), (right, q, v, tv) = sorted(neighbors, key=lambda row: (not row[3], row[0]))
    result['edges'] = [left, right]
    if not tu:
        return dict(result, kind='not_tangent')
    if tv:
        kind = 'virtual_sharp'
    else:
        # The second wall ends at the shoulder. Its end fixes a level, but
        # its own direction is NOT the line to intersect with the tangent.
        result['level_anchor_mm'] = _point(q)
        if level is None:
            return dict(result, kind='needs_level_direction')
        axis = DIRECTIONS.index(level)
        if abs(v[axis]) > 1e-7:
            return dict(result, kind='incompatible_level')
        v = (1, 0) if axis == 0 else (0, 1)
        kind = 'level_intersection'
    d = _cross(u, v)
    if abs(d) < 1e-6:
        return dict(result, kind='parallel_or_unstable')
    delta = _sub(q, p)
    s, t = _cross(delta, v)/d, _cross(delta, u)/d
    if s <= EPS or (tv and t <= EPS):
        return dict(result, kind='outside_extension')
    if not tv and not min(0, -delta[axis])+EPS < t < max(0, -delta[axis])-EPS:
        return dict(result, kind='outside_level')
    point = [x+s*y for x, y in zip(p, u)]
    require(all(isfinite(x) for x in point) and
            dist(point, [x+t*y for x, y in zip(q, v)]) <= EPS, '轮廓交点复算不符')
    return dict(result, kind=kind, point_mm=_point(point))



def _span(rows):
    if len(rows) != 2:
        return None
    (_, a), (_, b) = rows
    for i, name in enumerate(DIRECTIONS):
        if abs(a[i]-b[i]) > EPS and abs(a[1-i]-b[1-i]) <= EPS:
            ordered = sorted(rows, key=lambda item: item[1][i])
            return dict(direction=name, members=[k for k, _ in ordered],
                        length_mm=round(abs(a[i]-b[i]), 6),
                        midpoint_mm=_point([(x+y)/2 for x, y in zip(a, b)]))


def _references(lines, limits):
    # Limits are a search window only. Require actual straight support edges.
    refs = {}
    for i, (low, high) in enumerate(limits):
        for bound, label in ((low, 'min'), (high, 'max')):
            hits = [k for k, (a, b) in lines.items()
                    if abs(a[i]-b[i]) <= EPS and max(abs(p[i]-bound) for p in (a, b)) <= EPS]
            if hits:
                coords = [p[i] for k in hits for p in lines[k]]
                require(max(coords)-min(coords) <= EPS, '同一外缘的实边不在同一位置')
                refs[DIRECTIONS[i]+'_'+label] = dict(
                    edges=sorted(hits), coordinate_mm=round((max(coords)+min(coords))/2, 6))
    return refs


def _center(span, refs):
    if span:
        name = span['direction']
        lo, hi = (refs.get(name+s) for s in ('_min', '_max'))
        if lo and hi:
            i = DIRECTIONS.index(name)
            center = (lo['coordinate_mm']+hi['coordinate_mm'])/2
            span['offset_from_edges_mm'] = round(span['midpoint_mm'][i]-center, 6)
    return span


def analyze(targets, seen, limits, level=None):
    """Measure in the chosen front basis. Do not select a dimensioning origin."""
    require(level is None or level in DIRECTIONS, '缺少有效的肩部构造方向')
    require(len(targets) == len(seen) and {t['role'] for t in targets} == set(seen),
            '投影轮廓没有逐一对应实体边')
    lines = {t['role']: seen[t['role']] for t in targets if 'segment' in t}
    refs = _references(lines, limits)
    holes, turns = [], []
    for t in sorted(targets, key=lambda row: row['role']):
        key = t['role']
        pts = seen[key]
        if 'arc_mid' in t:
            turns.append(_transition(key, t, pts, lines, level))
        elif not t['outer']:
            c = pts[0]
            offsets = {name: round(abs(c[DIRECTIONS.index(name.split('_')[0])]-ref['coordinate_mm']), 6)
                       for name, ref in refs.items()}
            holes.append(dict(wall=key, center_mm=_point(c), diameter_mm=round(2*dist(*pts), 6),
                              center_to_edges_mm=offsets))
    # Avoid treating a subset of a larger pattern as an isolated matched pair.
    between = pair = shift = None
    if (len(turns) == 2 and turns[0]['kind'] == turns[1]['kind'] and
            all('point_mm' in t for t in turns)):
        between = _center(_span([(t['arc'], t['point_mm']) for t in turns]), refs)
    if len(holes) == 2 and abs(holes[0]['diameter_mm']-holes[1]['diameter_mm']) <= EPS:
        pair = _center(_span([(h['wall'], h['center_mm']) for h in holes]), refs)
    if between and pair and between['direction'] == pair['direction']:
        axis = DIRECTIONS.index(pair['direction'])
        shift = round(between['midpoint_mm'][axis]-pair['midpoint_mm'][axis], 6)
    return dict(transitions=turns, construction_span=between, outer_edges=refs,
                round_openings=holes, opening_span=pair, construction_minus_opening_center_mm=shift)
