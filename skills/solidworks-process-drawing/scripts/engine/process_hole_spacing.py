"""Bound the distance of two parallel circular holes from one-dimensional measurements."""
from process_chain import bounds, fields, fmt, identifier, pair, require
from process_projection import DIRECTIONS

# Four tangent coordinates in the direction of measurement: A-, A+, B-, B+.
_EDGES = {'outside': (0, 3), 'inside': (1, 2), 'negative_edges': (0, 2), 'positive_edges': (1, 3)}


def _joint(diameters, readings):
    """Tighten all differences without treating a shared diameter as two variables."""
    costs = [[None]*4 for _ in range(4)]
    for i in range(4):
        costs[i][i] = 0
    edges = {(0, 1): diameters[0], (2, 3): diameters[1]}
    edges.update({_EDGES[k]: v for k, v in readings.items()})
    for (i, j), (lo, hi) in edges.items():
        costs[i][j], costs[j][i] = hi, -lo
    # A path i -> j gives an upper bound on x[j] - x[i].
    for k in range(4):
        for i in range(4):
            for j in range(4):
                if costs[i][k] is not None and costs[k][j] is not None:
                    v = costs[i][k]+costs[k][j]
                    if costs[i][j] is None or v < costs[i][j]:
                        costs[i][j] = v
    if any(costs[i][i] < 0 for i in range(4)):
        return None

    def upper(a, b, c, d):
        # The objective x[c]+x[d]-x[a]-x[b] sends one unit from each of
        # a,b to c,d. The minimum-cost pairing of shortest paths is tight.
        return min(costs[a][c]+costs[b][d], costs[a][d]+costs[b][c])/2

    ranges = {k: (-costs[j][i], costs[i][j]) for k, (i, j) in _EDGES.items()}
    return (-upper(2, 3, 0, 1), upper(0, 1, 2, 3)), ranges


def _profile(raw, names):
    fields(raw, names)
    return [bounds(raw[n], True) for n in names]


def _pin_group(pins, radii, readings):
    solution = _joint(pins, readings)
    if solution is None:
        return None
    span, limits = solution
    # Let S be pin spacing, P the sum of pin radii, B the sum of hole
    # radii. The possible hole spacing is S ± (B-P), i.e. [outside-B,
    # inside+B]. Do not add the largest play to independent extremes of S.
    interval = limits['outside'][0]-radii, limits['inside'][1]+radii
    return interval, dict(pin_spacing=pair(span), hole_spacing=pair(interval))


def spacing(data, finding):
    fields(data, ('method', 'units', 'features', 'direction', 'readings', 'target'),
           ('diameters', 'pins', 'seating'))
    require(data['units'] == 'mm', '孔距测量以 mm 为单位')
    names = data['features']
    require(isinstance(names, list) and len(names) == 2 and identifier(names[0]) != identifier(names[1]),
            '须按量取方向给出两个不同的孔名')
    direction = identifier(data['direction'])
    require(direction == 'centerline' or direction in DIRECTIONS, '需要两孔连心方向或有向模型轴')
    target = bounds(data['target'], True)
    raw = data['readings']
    require(isinstance(raw, dict) and raw, '至少给一项孔距读数')
    fields(raw, (), tuple(_EDGES))
    readings = {k: bounds(v, True) for k, v in raw.items()}
    out = dict(method='hole_spacing', features=list(names), direction=direction, target=pair(target),
               units='mm', readings={k: pair(v) for k, v in readings.items()},
               status='hold', released=False, contact_verified=False)
    require(('pins' in data) == ('seating' in data), '使用量销时须明确两销直径及各次读数间是否移位')
    conflict = '各次读数和直径条件无共同解，复核量向、测头接触和量销是否移位'
    if 'diameters' not in data:
        require('pins' not in data and set(readings) == {'inside', 'outside'},
                '仅直接读取同一对孔的内外跨距时可省略孔径')
        outer, inner = readings['outside'], readings['inside']
        require(outer[0] > inner[1], '外跨距须能与内隙分开')
        interval = tuple((a+b)/2 for a, b in zip(outer, inner))
        out['diameter_sum'] = pair((outer[0]-inner[1], outer[1]-inner[0]))
    else:
        holes = _profile(data['diameters'], names)
        out['diameters'] = {n: pair(v) for n, v in zip(names, holes)}
        if 'pins' not in data:
            result = _joint(holes, readings)
            if result is None:
                return dict(out, finding='inconsistent_readings', reason=conflict)
            interval, limits = result
            if limits['inside'][0] <= 0:
                return dict(out, finding='remeasure', reason='无法确认量取方向上孔口轮廓分离')
        else:
            mode = identifier(data['seating'])
            require(mode in ('unchanged', 'repositioned'), '量销应明确未移位或分别放置')
            pins = _profile(data['pins'], names)
            require(all(h[0] >= p[1] for h, p in zip(holes, pins)), '孔径下限与量销上限无法保证装入')
            play = {n: fmt((h[1]-p[0])/2) for n, h, p in zip(names, holes, pins)}
            out.update(pins={n: pair(v) for n, v in zip(names, pins)}, seating=mode,
                       radial_play_upper=play, measurements={})
            radii = sum(h[1] for h in holes)/2
            # When reseated, each separate range is widest for both smallest
            # pins and both largest bores. All readings can share those sizes.
            groups = {'joint': readings} if mode == 'unchanged' else {k: {k: v} for k, v in readings.items()}
            ranges = []
            for key, group in groups.items():
                current = _pin_group(pins, radii, group)
                if current is None:
                    return dict(out, finding='inconsistent_readings', reason=conflict)
                limits, out['measurements'][key] = current
                ranges.append(limits)
            interval = max(v[0] for v in ranges), min(v[1] for v in ranges)
            if interval[0] > interval[1]:
                return dict(out, finding='inconsistent_readings', reason=conflict)
            if interval[0] <= radii:
                return dict(out, finding='remeasure', reason='量销偏移后不能确认两孔沿量取方向分离')
    flag = finding(interval, target)
    return dict(out, closed=pair(interval), finding=flag,
                status='review_only' if flag == 'within_target' else 'hold')
