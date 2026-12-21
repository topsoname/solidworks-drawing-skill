"""Read both ends from the entry view and an independent axial projection."""
from fractions import Fraction
from math import dist

from process_chain import number, pair, require
from process_compare import AXES, EPS, geometry_signature
from process_taper_stage import rims


def _contact(gauge, targets, index):
    large, small = targets
    first, last = (number(t['center'][index]) for t in targets)
    sign = 1 if last > first else -1
    front = gauge['end'] == large['entry']
    require(front or gauge['end'] == small['entry'], '锥孔检验端没有对应圆边')
    origin = first if front else last
    inferred = gauge['inferred']

    def station(start, factor, ranges):
        return [pair(sorted(start+factor*Fraction(v) for v in interval)) for interval in ranges]

    centers = station(origin, sign if front else -sign, inferred['center_depths'])
    contacts = station(first, sign, inferred['contact_depths_from_large'])
    lo, hi = sorted([first, last])
    require(all(lo < Fraction(a) <= Fraction(b) < hi for a, b in contacts),
            '读回量球接点不在两真实端面间')
    return dict(feature=gauge['feature'], method=gauge['method'], datum=gauge['datum'],
                end=gauge['end'], reference_rim='large_end' if front else 'small_end',
                origin=large['center'] if front else small['center'],
                center_stations=centers, contact_stations=contacts,
                contact_verified=False, access_verified=False, released=False)


def generator_ends(targets, matrix, sign):
    axis = AXES.index(targets[0]['entry'][1])
    normal = [k for k in range(3) if abs(abs(matrix[3*k+2])-1) < 1e-7]
    require(len(normal) == 1 and normal[0] != axis, '锥面母线需从垂直于锥轴的方向观察')
    across = 3-normal[0]-axis
    expected = []
    for t in targets:
        p = list(t['center'])
        p[across] += sign*t['diameter']/2
        expected.append(p)
    return expected


def generator(targets, matrix, face, points):
    """Identify one of the two true model-space silhouettes, independent of edge sense."""
    if face['code'][0] != 4003:
        return None
    require(geometry_signature([face]) == targets[0]['taper_wall'], '轮廓线属于其他锥面')
    matches = []
    for sign in (-1, 1):
        expected = generator_ends(targets, matrix, sign)
        for ends in [points, points[::-1]]:
            if all(dist(p, q) <= EPS for p, q in zip(expected, ends)):
                matches.append((sign, ends))
    require(len(matches) == 1, '锥面轮廓不能唯一追到两条完整圆边')
    return matches[0]


def record(api, view, edge, scan, targets, matrix, project, seen):
    from process_outline import silhouette
    face, points = silhouette(api, edge, view, scan)
    match = generator(targets, matrix, scan.faces[face], points)
    if match:
        sign, ends = match
        require(sign not in seen, '同一侧锥面轮廓重复')
        seen[sign] = [project([x/1000 for x in p])[:2] for p in ends]


def _section(targets, matrix, lines):
    require(set(lines) == {-1, 1}, '锥面侧视需同时读回两侧原生轮廓')
    from turret_scan import _projector
    project = _projector(matrix)
    points = []
    for i, t in enumerate(targets):
        a, b = lines[-1][i], lines[1][i]
        center = [(x+y)/2 for x, y in zip(a, b)]
        reference = project([x/1000 for x in t['center']])[:2]
        tol = 2*EPS*matrix[12]+4e-6
        require(abs(dist(a, b)-t['diameter']*matrix[12]) <= tol and dist(center, reference) <= tol,
                '侧视母线间距或中点与实际端部圆边不符')
        points.append(center)
    return points


def on_paper(proof, roles, side, matrices, found, native, lines):
    targets = proof['taper_edges']
    first, last = targets
    key = first['feature']
    front = roles[key]
    wall = proof['outgoing'][key]
    require(front != side and side in matrices and front in matrices, '锥孔缺少独立轴向视图')
    require(len(native) == 2 and first['diameter'] > last['diameter']
            and [t['diameter'] for t in targets] == [wall['large_diameter'], wall['small_diameter']],
            '锥孔真实端径不全或大小端次序错误')
    axis = AXES.index(wall['axis'])
    for t, edge in zip(targets, native):
        require(t['taper_faces'] == edge['faces'] and t['diameter'] == edge['diameter']
                and t['center'] == edge['center'] and t['sweep'] == edge['sweep'],
                '原生锥孔端部与工序读回不符')
    circles = []
    for t in targets:
        mark = found.get((t['entry'], key))
        require(mark and mark['faces'] == t['taper_faces'], f"{front} 未读回 {t['role']} 实际投影")
        circles.append(mark['xy_mm'])
    require(dist(*circles) <= 2*EPS*matrices[front][12]+4e-6, '大小端在进刀视图未同心')
    matrix = matrices[side]
    a, b = _section(targets, matrix, lines)
    projected_length = dist(a, b)
    delta = last['center'][axis]-first['center'][axis]
    tol = 2*EPS*matrix[12]+4e-6
    require(abs(projected_length-float(wall['length'])*matrix[12]) <= tol
            and all(abs(y-x-delta*matrix[axis*3+j]*matrix[12]) <= tol
                    for j, (x, y) in enumerate(zip(a, b))), '锥孔轴向投影长度或方向不符')
    detail = dict(feature=key, entry=first['entry'], large_diameter=first['diameter'],
                  small_diameter=last['diameter'], xy_mm=circles,
                  faces=[t['taper_faces'] for t in targets], profile_view=side, shared_cone=True)
    section = dict(feature=key, entry_view=front, large_mm=a, small_mm=b,
                   length_mm=wall['length'], paper_mm=round(projected_length, 6), angles=wall['angles'],
                   generators_mm=[lines[-1], lines[1]], wall=first['taper_wall'])
    result = {front: dict(taper_opening=detail), side: dict(taper_profile=section)}
    if 'taper_gauge' in proof:
        result[side]['taper_gauge'] = _contact(proof['taper_gauge'], targets, axis)
    return result


def readback(api, part, scan, proof, roles, side, matrices, found, lines):
    rings = rims(part, scan, api).get('taper_rims', [])
    return on_paper(proof, roles, side, matrices, found, rings, lines)
