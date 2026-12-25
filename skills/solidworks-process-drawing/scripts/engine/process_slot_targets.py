"""Native plate references. Match both adjacent faces and the actual trimmed rim."""
from math import dist, isfinite, pi

from process_chain import require
from process_compare import AXES, _axis, _vector
from process_diameter_check import _cylinder
from process_rough_stations import _eq, _match, _project
from process_surface_gap import _check_transform


def projection_pick(position_m, outline_m, direction, station_mm):
    """Drop the dependent view on the current screen axis of its parent.

    The unchanged coordinate is the live parent centre in metres. It cannot
    be inferred from the unscaled height, model origin, or sheet template.
    """
    require(direction in ('+X','-X','+Y','-Y'), '请选择纸面上的投影方向')
    k=0 if direction[1]=='X' else 1
    require(len(position_m) in (2,3) and len(outline_m)==4 and
            all(type(x) in (int,float) and isfinite(x)
                for x in [*position_m,*outline_m,station_mm]), '主视中心、外框或投影位置无效')
    require(all(outline_m[i] < position_m[i] < outline_m[i+2] for i in (0,1)),
            '请更新主视后再读取位置')
    p=[1000*position_m[i] for i in (0,1)]
    if direction[0]=='+':
        require(station_mm > 1000*outline_m[k+2], '投影没有落在主视外侧')
    else:
        require(station_mm < 1000*outline_m[k], '投影没有落在主视外侧')
    p[k]=station_mm
    return dict(point_mm=p,alignment=2+k)


def _basis(view):
    mat = _vector(view['transform'], 13)
    _check_transform(mat[:12])
    require(mat[12] > 0, '视图比例无效')
    axes = [_axis(mat[k:9:3]) for k in range(3)]
    require(set(axes) == {0, 1, 2}, '需要正投影和板厚投影')
    return axes


def plates(proof, layout, config):
    """Use actual view types, alignments, matrices and origins on the sheet."""
    require(len(layout) == len(proof['views']) == 2, '本工序应提供主视和板厚投影')
    result = {}
    for v in layout.values():
        name = v['name']
        raw = proof['views'][name]
        view = dict(raw, name=name, position=_vector(v['position'], 2))
        axes = _basis(view)
        mat = view['transform']
        require(v['type'] == raw['type'] and (v['parent'] or '') == raw['parent'] and
                config == raw['config'] and abs(v['scale']-mat[12]) < 1.e-7 and
                dist(_vector(v['matrix'][:13], 13), mat) < .000001, '投影、配置或位置记录不一致')
        kind = view['type']
        require(kind in (4, 7) and kind not in result, '需要唯一主投影和从属投影')
        view['axes'] = axes
        view['alignment'] = v['alignment']
        result[kind] = view
    main, side = result[7], result[4]
    ma, mb = main['transform'], side['transform']
    axis = main['axes'][2]
    require(not main['parent'] and side['parent'] == main['name'] and
            main['alignment'] == 1 and side['alignment'] == 2 and
            abs(ma[12]-mb[12]) < 1.e-8 and axis in side['axes'][:2], '未保留板厚投影或原生对齐')
    fixed = 1-side['axes'].index(axis)
    require(all(_eq(ma[i], mb[i], 1.e-7) for i in range(fixed, 12, 3)) and
            _match(main['position'][fixed], side['position'][fixed]), '投影实际位置未对齐')
    normal = ('+' if ma[axis*3+2] > 0 else '-')+AXES[axis]
    return main, side, normal


def _face(v, f):
    kind, area, box = f['code']
    if v[:2] != ['face', kind] or not _eq(v[2], area, .0011):
        return False
    # Bounds are a consistency check. Endpoints and the two supports identify the edge.
    if len(v[3]) != 6 or not all(_eq(a, b, .0011) for a, b in zip(v[3], box)):
        return False
    return kind != 4001 or dist(v[4], f['props']) < .00001


def _pair(a, b):
    return len(a) == len(b) == 2 and any(all(dist(p, q) <= .001 for p, q in zip(a, row))
                                        for row in (b, b[::-1]))


def actual_edge(stock, target, *, side=None):
    require(target[0] == 'edge' and len(target) == 3 and len(target[2]) == 2, '需要真实边和两相邻面')
    _, shape, pair = target
    arc = shape[0] == 'circle'
    require(arc or shape[0] == 'line', '只接受直边或槽底圆弧')
    circle = arc and len(shape)==5
    if arc:
        _, center, normal, radius, sweep, *ends = shape
        require(len(ends)==(0 if circle else 2) and _eq(sweep,(2 if circle else 1)*pi,.000001)
                and _axis(normal)==stock['axis'], '需要完整的槽底半圆或贯穿孔入口')
        _cylinder(target, stock['axis'], center, radius)
    else:
        ends = shape[1:]
    if side is not None:
        axis = side['axes'][2]
        sign = 1 if side['transform'][axis*3+2] > 0 else -1
        level = max(sign*p[axis] for v in stock['front'].values()
                    for p in v.get('segment', []))
        require(not arc and all(_eq(sign*p[axis], level) for p in ends),
                '板厚标注借用了轮廓背后的投影边')
    found = []
    for label in ('front', 'back') if side is not None else ('front',):
        upper = int((label == 'front') == (stock['normal'][0] == '+'))
        cap = stock['caps'][upper]
        for key, row in stock[label].items():
            if circle:
                if row['outer'] or row.get('sweep')!=360. or row.get('endpoints')!=[]:
                    continue
            elif not row['outer'] or arc != ('arc_mid' in row):
                continue
            if arc and (dist(center, row['center']) > .001 or not _eq(radius*2, row['diameter'])):
                continue
            if not circle and not _pair(ends, row['endpoints'] if arc else row['segment']):
                continue
            if any(_face(s, cap) and _face(t, stock['walls'][key]) for s, t in (pair, pair[::-1])):
                found.append((key, upper))
    require(len(found) == 1, '标注未指向本视图唯一实边或相邻面不符')
    return found[0]


def project(p, view):
    return [_project(p, i, view['transform']) for i in range(2)]


def _paper(p, view):
    return [x+q*view['transform'][12] for x, q in zip(view['position'], p)]


def native_centers(stock, profile, view, auxiliary):
    """Verify individual arc memberships as well as the native linear connection."""
    centers = [r for r in auxiliary if r['kind'] == 13 and r['view'] == view['name']]
    require(len(centers) == 1 and centers[0]['visible'] == 1, '需要一组可见的原生槽底中心符号')
    row = centers[0]
    data = row['native_center']
    targets = [actual_edge(stock, v)[0] for v in row['targets']]
    slots = profile['slots']
    require(sorted(targets) == sorted(v['arc'] for v in slots), '中心符号成员与实际槽底不符')
    group = (3, 1) if len(slots) > 1 else (2, 0)
    require((data['style'], data['connections']) == group and data['extensions'] is True and
            _eq(data['rotation'], 0, 1.e-6), '槽底原生中心符号未连接或方向错误')
    points = data['positions']
    require(len(points) == len(slots), '槽底中心数不一致')
    coordinates = {}
    for slot in slots:
        center = project(slot['center'], view)
        found = [p for p in points if dist(_paper(_vector(p, 3), view), center) <= .001]
        require(len(found) == 1, '中心符号偏离真实圆心')
        mat = view['transform']
        require(_match(found[0][2]*mat[12], _project(slot['center'], 2, mat)),
                '中心符号的投影深度与圆弧不符')
        coordinates[slot['arc']] = found[0]
    return coordinates


def center_edge(target, coordinates, view, k):
    require(target[:3] == ['sketch', 0, False] and len(target) == 5, '不是原生中心符号的直线段')
    a, b = [_vector(p, 3) for p in target[3:]]
    require(_eq(a[k], b[k]) and _eq(a[2], b[2]) and not _eq(a[1-k], b[1-k]),
            '中心标注尺寸方向不符')
    mid = [(x+y)/2 for x, y in zip(a, b)]
    matches = [arc for arc, p in coordinates.items() if dist(p, mid) < .001]
    require(len(matches) == 1, '定位尺寸端点与原生中心符号不符')
    return matches[0], [_paper(q, view) for q in (a, b)]
