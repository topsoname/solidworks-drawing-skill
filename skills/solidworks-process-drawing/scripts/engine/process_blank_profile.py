"""Match both face loops to the same set of through walls and the original strip."""
from math import degrees, dist, isclose, isfinite, pi

from process_blank_scan import split
from process_chain import require
from process_compare import AXES, EPS, _cylinder, _vector, geometry_signature


def strip_edges(sheet, env):
    result = {}
    for direction, pair in ((sheet['feed'], sheet['ends']), (sheet['width_direction'], sheet['sides'])):
        axis = direction[1]
        for i, name in enumerate(pair):
            result[name] = (AXES.index(axis), env[axis][i if direction[0] == '+' else 1-i])
    return result


def _check_wall(wall, edge, plane, axis, thickness, windows=False):
    kind, area, span = wall['code']
    length = edge.get('length')
    require(type(length) in (int, float) and isfinite(length) and length > EPS and
            isclose(area, length*thickness, abs_tol=.0001, rel_tol=1.e-5), '刃长与贯穿侧壁面积不符')
    outside = edge.get('outer')
    ends = edge.get('ends')
    require(type(outside) is bool and isinstance(ends, list) and len(ends) == 2, '缺少边的环归属或端点')
    p, q = [_vector(v, 3) for v in ends]
    mid = _vector(edge.get('mid'), 3) if kind == 4002 else None
    for v in (p, q, mid) if mid else (p, q):
        require(abs(v[axis]-plane) <= EPS and all(span[j]-EPS <= v[j] <= span[j+3]+EPS for j in range(3)),
                '轮廓边偏离板面或侧壁')
    group = edge.get('inner_walls')
    if 'inner_walls' in edge:
        require(windows and not outside and kind == 4001 and 'mid' not in edge
                and isinstance(group, list) and len(group) == 4
                and all(isinstance(k, str) for k in group)
                and group == sorted(set(group)) and geometry_signature([wall]) in group,
                '板内环的四个实际侧壁不符')
    if kind == 4001:
        require((outside or group) and abs(dist(p, q)-length) < EPS and
                abs(sum((x-y)*n for x, y, n in zip(p, q, wall['props']))) <= EPS and
                all(abs(a-b) <= EPS for j in range(3) if j != axis
                    for a, b in zip(sorted((p[j], q[j])), (span[j], span[j+3]))),
                '轮廓直线与实际侧壁不符')
        if group:
            return dict(segment=[p, q], inner_walls=group)
        return dict(segment=[p, q])
    cyl = _cylinder(wall, span, area)
    require(cyl and cyl['axis'] == AXES[axis], '圆弧侧壁方向不符')
    r = wall['props'][6]
    center = list(wall['props'][:3])
    center[axis] = plane
    require(all(abs(dist(v, center)-r) <= EPS for v in (p, q, mid)), '圆弧边与圆柱侧壁半径不符')
    if dist(p, q) <= EPS:
        require(cyl['complete'] and wall['rev'] != outside and abs(length-2*pi*r) < EPS
                and abs(dist(p, mid)-2*r) <= EPS, '整圆进出口、圆心或内外侧不符')
        return dict(center=center, diameter=2*r, endpoints=[], sweep=360.)
    require(outside and 0 < length < 2*pi*r, '只支持整圆内孔')
    return dict(center=center, diameter=2*r, endpoints=[p, q], sweep=degrees(length/r),
                keep_center=True, arc_mid=mid)


def _pair(front, back, axis):
    require(front['outer'] == back['outer'] and front.get('inner_walls') == back.get('inner_walls')
            and abs(front['length']-back['length']) <= EPS,
            '两板面轮廓类型或长度不符')
    if 360 in (front.get('sweep'), back.get('sweep')):
        require(front.get('sweep') == back.get('sweep'), '板料两端整圆不对应')
        return
    pts, other = [r.get('segment') or r['endpoints'] for r in (front, back)]

    def same(p, q):
        return all(abs(p[j]-q[j]) <= EPS for j in range(3) if j != axis)

    require(any(all(same(a, b) for a, b in zip(pts, these)) for these in (other, other[::-1]))
            and ('arc_mid' not in front or same(front['arc_mid'], back['arc_mid'])),
            '条料前后两面没有同一条贯穿边')


def profiles(report, normal, env, lines, *, windows=False):
    axis = AXES.index(normal[1])
    caps, walls = split(report['faces'], axis)
    contours = report.get('strip_contours')
    require(isinstance(contours, dict), '缺少板料两面完整边界，请重新 inspect')
    planes = env[normal[1]]
    thickness = planes[1]-planes[0]
    rows = {}
    for side in (int(normal[0] == '+'), int(normal[0] == '-')):
        cap = caps[side]
        direction = '-+'[side]+normal[1]
        edges = contours.get(direction)
        require(isinstance(edges, list) and len(edges) == len(walls), '两块板面均须读回完整轮廓')
        by_key = {e['faces']: e for e in edges if isinstance(e, dict) and isinstance(e.get('faces'), str)}
        items = {}
        for wall in walls:
            signature = geometry_signature([cap, wall])
            edge = by_key.pop(signature, None)
            require(edge is not None, '轮廓边未能以两相邻面唯一匹配')
            target = _check_wall(wall, edge, planes[side], axis, thickness, windows)
            target.update(panel_faces=signature, length=edge['length'], outer=edge['outer'])
            key = geometry_signature([wall])
            require(key not in items, '落料侧壁身份不唯一')
            items[key] = target
        rows[direction] = items
    front, back = rows.values()
    kept, holes = set(), []
    require(any(e['outer'] for e in front.values()), '没有落料外环')
    for key in sorted(front):
        item = front[key]
        _pair(item, back[key], axis)
        if item['outer']:
            hits = []
            if 'segment' in item:
                for name, (i, offset) in lines.items():
                    if all(abs(v[i]-offset) <= EPS for v in item['segment']):
                        hits.append(name)
            require(len(hits) <= 1, '原边归属不唯一')
            if hits:
                item.update(kept=hits[0])
                kept.add(hits[0])
        elif 'inner_walls' not in item:
            p = dict(zip(AXES, item['center']))
            del p[normal[1]]
            holes.append(dict(axis=normal[1], diameter=item['diameter'], center=p, key=key))
    return front, back, holes, sorted(kept), [f['code'][1] for f in caps.values()]


def planar(target, axes):
    if 'segment' in target:
        pts = target['segment']
    elif target['endpoints']:
        pts = [target['center'], *target['endpoints'], target['arc_mid']]
    else:
        p = target['center'][:]
        p[axes[0]] += target['diameter']/2
        pts = [target['center'], p]
    return [[p[j] for j in axes] for p in pts]
