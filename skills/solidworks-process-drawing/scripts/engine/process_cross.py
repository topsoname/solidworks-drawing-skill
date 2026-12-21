"""Resolve two perpendicular bores from rims and bounded intersection edges.

Neither a count of cylindrical faces nor their approximate bounding boxes can
establish hole count, entry direction or the shape of the projected seam.
"""
from collections import defaultdict
from math import atan2, dist, hypot, isclose, pi

from process_chain import number, pair, require, sqrt_interval
from process_compare import AXES, EPS, _axis, _read, _vector, geometry_signature
from process_cross_trace import candidate
from process_projection import frames


def _index(faces):
    faces = list(faces)
    result = {geometry_signature([f]): f for f in faces}
    require(len(result) == len(faces), '孔壁或端面不唯一')
    return result


def _planes(faces, box):
    planes = {}
    for key, face in faces.items():
        n = _axis(face['props'])
        require(n is not None, '六面体端面不平行于模型平面')
        k = AXES[n]
        sign = int(face['props'][n] > 0)
        p = box[k][sign]
        bounds = face['code'][2]
        require(all(abs(bounds[i+3*t]-(p if a == k else box[a][t])) <= EPS
                    for i, a in enumerate(AXES) for t in (0, 1)), '端面不在完整外轮廓上')
        planes[key] = '-+'[sign]+k
    require(len(set(planes.values())) == 6, '需要六个相对端面')
    return planes


def _rims(faces, planes, walls, rows, box):
    require(isinstance(rows, list) and len(rows) in (3, 4), '交叉孔需要三个或四个完整外孔口')
    cuts, to_axis, mouths = {}, {}, defaultdict(list)
    for row in rows:
        require(isinstance(row, dict), '孔口记录无效')
        plane, wall = row.get('plane'), row.get('wall')
        require(isinstance(plane, str) and plane in planes
                and isinstance(wall, str) and wall in walls, '孔口未关联实际平面和圆柱面')
        side = planes[plane]
        axis = side[1]
        i = AXES.index(axis)
        face = walls[wall]
        p = _vector(face['props'], 7)
        c = _vector(row.get('circle'), 7)
        sweep, = _vector([row.get('sweep')], 1)
        require(_axis(p[3:6]) == _axis(c[3:6]) == i and abs(sweep-2*pi) < 1e-6
                and abs(c[i]-box[axis][int(side[0] == '+')]) <= EPS
                and abs(c[6]-p[6]) <= EPS and c[6] > 0, '孔口轴向、起算面或整圆不符')
        center = {d: c[j] for j, d in enumerate(AXES) if i != j}
        require(all(abs(p[AXES.index(k)]-x) <= EPS
                    and box[k][0]+c[6] < x < box[k][1]-c[6] for k, x in center.items()),
                '孔口错心或离开外端面')
        _, area, bounds = face['code']
        length = bounds[i+3]-bounds[i]
        require(length > 0 and 0 < area <= 2*pi*c[6]*length*1.0001+.0001
                and abs(bounds[i+3*int(side[0] == '+')]-c[i]) <= EPS
                and all(abs(bounds[j]-c[j]+c[6]) <= EPS and abs(bounds[j+3]-c[j]-c[6]) <= EPS
                        for j in range(3) if j != i), '孔壁范围与实际外孔口不符')
        cut = cuts.setdefault(axis, dict(center=center, radius=c[6], openings=[]))
        require(cut['center'] == center and cut['radius'] == c[6] and side not in cut['openings'],
                '同向孔的轴线或半径不同，或重复读取孔口')
        cut['openings'].append(side)
        cut['openings'].sort()
        to_axis[wall] = axis
        mouths[wall].append(side)
    require(len(cuts) == 2 and set(to_axis) == set(walls), '需要两组有外孔口的正交孔壁')
    for key, face in faces.items():
        side = planes[key]
        area = 1
        for k in AXES:
            if k != side[1]:
                area *= box[k][1]-box[k][0]
        for cut in cuts.values():
            if side in cut['openings']:
                area -= pi*cut['radius']**2
        require(isclose(area, face['code'][1], rel_tol=1e-7, abs_tol=.00005),
                '外端面扣除实际孔口后的面积不符')
    return cuts, to_axis, mouths


def _curve(row, walls, to_axis, cuts):
    require(isinstance(row, dict), '相贯边无效')
    ids, ends, raw = row.get('walls'), row.get('ends'), row.get('points')
    require(isinstance(ids, list) and len(ids) == 2 and all(isinstance(w, str) and w in walls for w in ids)
            and {to_axis[w] for w in ids} == set(cuts), '相贯边没有关联两个方向的孔壁')
    require(isinstance(raw, list) and 33 <= len(raw) <= 65
            and isinstance(ends, list) and len(ends) == 2, '缺少完整的相贯边采样')
    pts = [dict(zip(AXES, _vector(p, 3))) for p in raw]
    require(all(dist(_vector(e, 3), v) < EPS for e, v in zip(ends, (raw[0], raw[-1]))),
            '曲线采样与实际端点不符')
    for wall in ids:
        cut = cuts[to_axis[wall]]
        box = walls[wall]['code'][2]
        for p in pts:
            r = hypot(*(p[k]-x for k, x in cut['center'].items()))
            require(abs(r-cut['radius']) <= 1e-6 and all(
                box[i]-EPS <= p[k] <= box[i+3]+EPS for i, k in enumerate(AXES)),
                '相贯边未同时落在两侧孔壁上')
    return pts


def _sweep(values):
    delta = [(b-a+pi) % (2*pi)-pi for a, b in zip(values, values[1:])]
    require(all(x*delta[0] > 0 and abs(x) < pi/3 for x in delta), '相贯边采样有缺口、重叠或回折')
    return abs(sum(delta))


def _side(values):
    lo, hi = min(values), max(values)
    require(not (lo < -EPS and hi > EPS) and max(-lo, hi) > EPS, '相贯边跨过另一半孔壁')
    return '+' if hi > EPS else '-'


def _seams(rows, walls, to_axis, mouths, cuts, small, large, third):
    r, R = cuts[small]['radius'], cuts[large]['radius']
    main, cross = cuts[large]['center'], cuts[small]['center']
    equal = r == R
    span = sqrt_interval(number(R)**2-number(r)**2)
    expected = set(cuts[small]['openings'])
    seen, used = set(), set()
    samples = 0
    require(isinstance(rows, list) and len(rows) == len(expected)*(2 if equal else 1),
            '相贯边条数与实际开口不符')
    for row in rows:
        points = _curve(row, walls, to_axis, cuts)
        samples += len(points)
        # u runs along the small bore, v along the large bore. w is normal
        # to both. Along the third viewing axis, u²-v² equals R²-r².
        u = [p[small]-main[small] for p in points]
        v = [p[large]-cross[large] for p in points]
        w = [p[third]-main[third] for p in points]
        side = _side(u)+small
        outer = _side(v)+large if equal else None
        for wall in row['walls']:
            if to_axis[wall] == small:
                require(side in mouths[wall], '接到了小孔另一侧')
            elif equal:
                require(outer in mouths[wall], '等径相贯边接到了另一侧孔壁')
            used.add(wall)
        require(side in expected and (side, outer) not in seen, '相贯边与孔口重复或方向不符')
        seen.add((side, outer))
        angle = _sweep([atan2(y, z) for y, z in zip(v, w)])
        if equal:
            require(row.get('curve') == 3003 and abs(angle-pi) < 1e-5
                    and abs(abs(w[0]-w[-1])-2*r) < 1e-6
                    and all(abs(abs(x)-abs(y)) < 1e-6 for x, y in zip(u, v)),
                    '等径相交须由实面上的半椭圆及其投影共同确认')
        else:
            require(abs(angle-2*pi) < 1e-5 and dist(*row['ends']) <= EPS,
                    '异径相贯边没有完整绕孔一周')
            for sign in (-1, 1):
                require(any(abs(y) < 1e-6 and abs(z-sign*r) < 1e-6
                            and abs(abs(x)-float(span[0])) < 1e-6 for x, y, z in zip(u, v, w)),
                        '缺少小孔轴截面处的真实转折点，请重新读取')
    require(used == set(walls), '有孔壁未对应相贯边')
    return dict(kind='diagonals' if equal else 'curves', along=third,
                small_axis=small, large_axis=large,
                vertex_offset_mm=pair(span), seam_edges=len(rows), sample_count=samples)


def scan(report):
    info, _, _ = _read(report)
    require(not info['source_issues'] and not info['unsupported_faces'], '来料或本序的实体仍有待查项')
    return detect(report['faces'], report.get('crossed_bores'), info['envelope'])


def detect(records, evidence, box):
    require(candidate(records), '需要矩形交叉孔件')
    faces = _index(f for f in records if f['code'][0] == 4001)
    walls = _index(f for f in records if f['code'][0] == 4002)
    require(isinstance(evidence, dict), '请用当前 inspect 读取实际孔口和相贯边')
    planes = _planes(faces, box)
    cuts, link, mouths = _rims(faces, planes, walls, evidence.get('rims'), box)
    small, large = sorted(cuts, key=lambda k: (cuts[k]['radius'], len(cuts[k]['openings']), k))
    third, = set(AXES)-set(cuts)
    require(cuts[small]['center'][third] == cuts[large]['center'][third],
            '两孔轴线偏置，方向垂直也不能按相交轴线处理')
    require(len(cuts[large]['openings']) == 2, '需保留大孔两端的整圆孔口')
    shape = _seams(evidence.get('seams'), walls, link, mouths, cuts, small, large, third)
    return dict(bores=cuts, projection=shape, envelope=box)


def project(report, setup):
    basis = frames(setup)
    shape = scan(report)
    features = shape['bores']
    views = {}
    for name, axes in basis.items():
        side = axes[2]
        cut = features.get(side[1])
        if cut:
            views[name] = dict(basis=axes, axis=side[1], opening=side in cut['openings'])
        else:
            views[name] = dict(basis=axes, intersection=shape['projection']['kind'])
    return dict(status='review_only', released=False, units='mm', views=views,
                model_digest=report['model_digest'], config=report['config'], **shape)
