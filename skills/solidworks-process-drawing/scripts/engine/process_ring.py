"""Closed intersections from individual radial cuts in an annular blank."""
from math import fsum, hypot, isclose, pi, sin, sqrt

from process_chain import require
from process_compare import AXES, EPS, _axis, _cylinder, _vector, geometry_signature
from process_ring_trace import check


def candidate(faces, *, include_stock=False):
    if not (4 if include_stock else 5) <= len(faces) <= 8:
        return False
    planes = [f for f in faces if f['code'][0] == 4001]
    if len(planes) != 2 or any(f['code'][0] not in (4001, 4002) for f in faces):
        return False
    z = _axis(planes[0]['props'])
    axes = [_axis(f['props'][3:6]) for f in faces if f['code'][0] == 4002]
    return z is not None and _axis(planes[1]['props']) == z and axes.count(z) == 2 and None not in axes


def _ends(report, planes, walls, axis, center):
    rims = report.get('ring_rims')
    require(isinstance(rims, list) and len(rims) == 4, '缺少环件端面真实圆边，请重新读取模型')
    result = []
    for plane in sorted(planes, key=lambda f: f['props'][axis]):
        heights = []
        for surface in walls.values():
            signature = geometry_signature([plane, surface])
            rows = [r for r in rims if isinstance(r, dict) and r.get('faces') == signature]
            require(len(rows) == 1, '环形端面的内外圆邻面不唯一')
            row, = rows
            circle = _vector(row.get('circle'), 7)
            sweep, = _vector([row.get('sweep')], 1)
            require(abs(sweep-2*pi) < 1.e-6 and _axis(circle[3:6]) == axis
                    and abs(circle[6]-surface['props'][6]) <= EPS
                    and all(abs(circle[AXES.index(k)]-v) <= EPS for k, v in center.items()),
                    '环件端部圆边的方向、范围或半径不符')
            heights.append(circle[axis])
        require(abs(heights[0]-heights[1]) <= EPS, '内外圆边不在同一端面')
        result.append(heights[0])
    require(result[1] > result[0], '环件长度或端面方向无效')
    return result


def _base(report, info):
    require(not info['source_issues'] and not info['unsupported_faces'] and not report['holes']
            and not report.get('wizards'), '环件存在未核实孔记录、斜面或其他加工')
    planes = [f for f in report['faces'] if f['code'][0] == 4001]
    require(len(planes) == 2, '需保留两个完整的环形端面')
    z = _axis(planes[0]['props'])
    require(z is not None and _axis(planes[1]['props']) == z, '环件两端面法向不一致')
    axis = AXES[z]
    slots = [i for i in range(3) if i != z]
    walls, holes = {}, []
    for f in report['faces']:
        kind, area, span = f['code']
        if kind == 4001:
            continue
        require(kind == 4002, '仅核实直圆环及垂直轴线的直孔')
        c = _cylinder(f, span, area)
        require(c is not None, '斜孔另核')
        if c['axis'] != axis:
            holes.append(f)
            continue
        key = c['side']
        require(key not in walls, '内外圆存在分段或同轴台阶')
        walls[key] = f
    require(set(walls) == {'inner', 'outer'}, '需要唯一的内圆和外圆')
    outside, inside = (walls[k]['props'][6] for k in ('outer', 'inner'))
    require(outside > inside+EPS and all(abs(walls['inner']['props'][i]-walls['outer']['props'][i]) <= EPS
                                         for i in slots), '内外圆不同心或壁厚无效')
    center = {AXES[i]: walls['outer']['props'][i] for i in slots}
    low, high = _ends(report, planes, walls, z, center)
    for j, f in enumerate(sorted(planes, key=lambda p: p['props'][z])):
        _, area, _ = f['code']
        require(f['props'][z]*(2*j-1) > 0 and isclose(area, pi*(outside**2-inside**2), rel_tol=1e-5, abs_tol=.0001),
                '径向孔影响了端面或端面范围、方向不符')
    shape = dict(axis=axis, center=center, ends=[low, high], outer=outside, inner=inside)
    return shape, walls, holes


def _areas(outside, inside, r):
    # Periodic quadrature of the cut wall and the two footprints. Areas are
    # secondary checks only. GetArea and GetBox are approximate on trimmed faces.
    n = 128
    xs = [(r*sin(2*pi*i/n))**2 for i in range(n)]
    def rim(t):
        return [sqrt(t*t-x) for x in xs]
    out, bore = rim(outside), rim(inside)
    def removed(t, values):
        return (2*pi/n)*fsum(t*(r*r-x)/v for x, v in zip(xs, values))
    return (2*pi*r/n*fsum(a-b for a, b in zip(out, bore)),
            dict(outer=removed(outside, out), inner=removed(inside, bore)))


def _cut(f, shape, mouth):
    axis, center = shape['axis'], shape['center']
    outside, inside = shape['outer'], shape['inner']
    _, area, box = f['code']
    c = _cylinder(f, box, area)
    x = c['axis']
    y, = center.keys()-{x}
    along, across, z = map(AXES.index, (x, y, axis))
    require(f['rev'] and not c['complete'], '径向孔需由两条相贯线截断同一孔壁')
    props = f['props']
    r, station = props[6], props[z]
    require(abs(props[across]-center[y]) <= EPS, '钻孔轴线未通过环件中心轴')
    lo, hi = shape['ends']
    require(r+EPS < min(inside, station-lo, hi-station), '径向孔越出端面或不能完整进入内孔')
    # Determine the side from the actual outer intersection. The face box
    # can extend beyond the true material and is never a travel datum.
    require(isinstance(mouth, list) and mouth, '缺少外圆相贯线')
    first = _vector(mouth[0], 3)
    side = ('+' if first[along] > center[x] else '-')+x
    expected, loss = _areas(outside, inside, r)
    require(isclose(expected, area, rel_tol=.001, abs_tol=.0001), '径向孔壁面积与贯通范围不符')
    return dict(side=side, station=station, radius=r), loss


def scan(report, info):
    shape, walls, holes = _base(report, info)
    traces = report.get('ring_traces', [])
    require(isinstance(traces, list) and len(traces) == 2*len(holes), '缺少或重复径向孔真实相贯边，请重新读取模型')
    curves = {}
    for record in traces:
        require(isinstance(record, dict) and isinstance(record.get('faces'), str)
                and record['faces'] not in curves, '相贯线邻面记录缺失或重复')
        curves[record['faces']] = record.get('points')
    losses = dict(outer=0., inner=0.)
    cuts, patches = {}, {}
    for f in holes:
        outer_sig = geometry_signature([walls['outer'], f])
        cut, areas = _cut(f, shape, curves.get(outer_sig))
        side = cut['side']
        require(side not in cuts, '同一径向工位有多处切削，需分开核实')
        for prior in cuts.values():
            if prior['side'][1] != side[1]:
                require(hypot(cut['radius'], prior['radius'])+EPS < shape['inner'],
                        '相邻径向孔在内壁可能串通')
        for key, surface in walls.items():
            sig = geometry_signature([surface, f])
            require(sig in curves, '相贯边邻面不对应指定环壁和孔壁')
            check(curves.pop(sig), shape, cut, shape[key])
            losses[key] += areas[key]
        cuts[side] = cut
        patches[side] = f
    for key, f in walls.items():
        length = shape['ends'][1]-shape['ends'][0]
        missing = 2*pi*shape[key]*length-f['code'][1]
        require(isclose(missing, losses[key], rel_tol=.001, abs_tol=.0002), '内外圆材料去除面积不符')
    return dict(shape, cuts=cuts), dict(walls, **patches)


def changes(old, new):
    require(all(old[k] == new[k] for k in ('axis', 'center', 'ends', 'outer', 'inner')),
            '来料端面、内外径或定心轴发生变化')
    for key, prior in old['cuts'].items():
        require(new['cuts'].get(key) == prior, f'前序 {key} 径向孔消失、移位或改径')
    return {k: item for k, item in new['cuts'].items() if k not in old['cuts']}


def compare(before, after, result):
    if not (candidate(before['faces']) or candidate(after['faces'])):
        return None
    try:
        old, _ = scan(before, result['before'])
        new, _ = scan(after, result['after'])
        added = changes(old, new)
        result['ring'] = dict(before=old, after=new, added=added)
    except ValueError as exc:
        result['issues'].append(str(exc))
    return dict(result, status='hold' if result['issues'] else 'review_only',
                cylinders=dict(added=[], unmatched_before=[], changed=[]))
