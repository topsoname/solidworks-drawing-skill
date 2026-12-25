"""Reduce complete coaxial ring faces to one verified radial wall per side."""
from collections import defaultdict
from fractions import Fraction
from math import atan2, fsum, hypot, isclose, pi
from typing import NamedTuple

from process_chain import fields, number, require
from process_compare import AXES, EPS, _axis, _read, _vector, geometry_signature
from process_facets import _faces


class Edge(NamedTuple):
    face: str
    a: tuple
    b: tuple
    center: tuple | None = None

    def radius_at(self, z):
        u, r = self.a
        v, s = self.b
        if z == u:
            return r
        if z == v:
            return s
        require(u < z < v and not self.center, '圆角中间位置不能按直线插值')
        return r+(s-r)*(z-u)/(v-u)

    def measures(self):
        """Area of revolution, meridian area and volume down to the axis."""
        u, r = self.a
        v, s = self.b
        h = v-u
        if self.center:
            # Quarter circle r(z) = R ± sqrt(a² - (z-c)²).
            _, major = self.center
            sense = 1 if max(r, s) > major else -1
            area = 2*pi*h*(major*pi/2+sense*h)
            section = major*h+sense*pi*h*h/4
            volume = pi*(major*major*h+sense*pi*major*h*h/2+2*h**3/3)
        else:
            area = pi*(r+s)*hypot(h, s-r)
            section = (r+s)*h/2
            volume = pi*h*(r*r+r*s+s*s)/3
        return area, section, volume


def _rings(data, specs, *, end_disks=False):
    fields(data, ('edges', 'volume_mm3', 'area_mm2'))
    rows = data['edges']
    require(isinstance(rows, list), '圆边记录缺失')
    if end_disks:
        require(len(specs)>=3 and len(rows) in (len(specs)-1,len(specs)), '实体端面和圆边数量不符')
    else:
        require(len(rows) == len(specs) >= 4, '通孔回转件需要完整的圆边记录')
    endpoints = defaultdict(list)
    axis, origin = None, None
    joints = {}
    for row in rows:
        fields(row, ('center', 'diameter', 'normal', 'sweep', 'faces', 'supports', 'circumference_mm'))
        names = row['supports']
        require(isinstance(names, list) and len(names) == 2 and names[0] != names[1]
                and all(isinstance(k, str) and k in specs for k in names)
                and row['faces'] == geometry_signature([specs[k] for k in names]), '整圆边两侧面不符')
        p = tuple(map(number, _vector(row['center'], 3)))
        n = _vector(row['normal'], 3)
        k = _axis(n)
        dia, angle, length = _vector([row['diameter'], row['sweep'], row['circumference_mm']], 3)
        require(k is not None and abs(abs(n[k])-1) < 1e-7 and dia > 0 and
                abs(angle-360) <= 1e-6 and abs(length-pi*dia) <= 1e-6, '圆边法向、周长或转角不符')
        line = tuple(x if i != k else Fraction(0) for i, x in enumerate(p))
        if axis is None:
            axis, origin = k, line
        require((axis, origin) == (k, line), '实际圆边未同轴或存在偏心')
        point = p[k], number(dia)/2
        require(point not in joints, '圆边位置重复')
        joints[point] = tuple(sorted(names))
        for key in names:
            endpoints[key].append(point)
    if end_disks and len(rows)==len(specs)-1:
        disks=[key for key,ps in endpoints.items() if len(ps)==1]
        require(len(disks)==2,'实心段必须有且只有两个封闭端')
        for key in disks:
            (x,r),=endpoints[key]
            kind,area,box=specs[key]['code']
            require(kind==4001 and abs(box[axis]-box[axis+3])<=EPS and
                    isclose(area,pi*r*r,rel_tol=1e-8,abs_tol=.00003),'端面并非完整实心圆盘')
            # The axis endpoint belongs to the meridian only. Never invent
            # a model edge or dimension at r = 0.
            endpoints[key].append((x,Fraction(0)))
    require(set(endpoints) == set(specs) and all(len(ps) == 2 for ps in endpoints.values()),
            '每个实面必须恰有两条整圆边界')
    return axis, origin, joints, endpoints


def _wall(key, face, ends, k, origin):
    (u, r), (v, s) = sorted(ends)
    span = v-u
    kind, area, box = face['code']
    require(kind in (4001, 4002, 4003, 4005), '仅接受轴向端面、圆柱、圆锥和四分之一圆角')
    raw = _vector(face.get('props'), {4001: 3, 4002: 7, 4003: 8, 4005: 8}[kind])
    extent = max(r, s)
    for i, x in enumerate(origin):
        low, high = (u, v) if i == k else (x-extent, x+extent)
        require(box[i]-EPS <= low and high <= box[i+3]+EPS, '实面范围未包含整圆边界')
    center = None
    if kind == 4001:
        require(u == v and r < s and _axis(raw) == k and abs(abs(raw[k])-1) <= 1e-7,
                '台肩或端面不垂直于公共轴线')
        side = 1 if raw[k] > 0 else -1
    else:
        require(span > 0 and _axis(raw[3:6]) == k and abs(abs(raw[k+3])-1000) <= EPS and
                all(abs(raw[i]-x) <= EPS for i, x in enumerate(origin) if i != k)
                and type(face.get('rev')) is bool, '回转面方向、轴线或材料侧不符')
        side = 'inner' if face['rev'] else 'outer'
        if kind == 4002:
            require(r == s and abs(raw[6]-r) <= EPS, '柱面半径与实测整圆不符')
        elif kind == 4003:
            slope = (s-r)/span
            require(r != s and slope*raw[k+3] < 0
                    and abs(atan2(abs(s-r), span)*1000-raw[7]) <= .000051
                    and abs(r+(raw[k]-u)*slope-raw[6]) <= EPS*(1+abs(slope)),
                    '锥面半角、收缩方向或基圆不符')
        else:
            options = [(z, radius) for z, radius in ((u, s), (v, r))
                       if abs(raw[k]-z) <= EPS and abs(raw[6]-radius) <= EPS]
            require(len(options) == 1 and span == abs(s-r) and abs(raw[7]-span) <= EPS
                    and raw[6] > raw[7] > 0, '需要完整的四分之一圆过渡')
            center, = options
            if min(r, s) < center[1]:
                side = 'outer' if face['rev'] else 'inner'
    edge = Edge(key, (u, r), (v, s), center)
    require(isclose(edge.measures()[0], area, rel_tol=1e-8, abs_tol=.00003),
            '由整圆边界计算的面积与实面不符')
    return side, edge


def _connected(keys, joints, point):
    require(joints[point] == tuple(sorted(keys)), '回转轮廓未接到同一对实面')


def _join(left, a, right, b, sense, planes, joints):
    """A step has two distinct rims. A smooth or sharp joint has only one."""
    require(a[0] == b[0], '沿轴向存在断口、重叠或回折')
    if a == b:
        _connected((left.face, right.face), joints, a)
        for edge, other in ((left, right), (right, left)):
            if edge.center:
                require(a[0] == edge.center[0] and not other.center and other.a[1] == other.b[1],
                        '圆角未与相邻圆柱面相切')
        return None
    ends = tuple(sorted((a, b)))
    require(ends in planes, '缺少与轴向台阶一致的圆环面')
    direction, plane = planes.pop(ends)
    require(direction == sense, '端面或台肩的材料侧不符')
    for edge, point in ((left, a), (right, b)):
        require(not edge.center or point[1] == edge.center[1], '圆角未与台面相切')
        _connected((edge.face, plane.face), joints, point)
    return plane


def _positive(inner, outer):
    for inside in inner:
        for outside in outer:
            low = max(inside.a[0], outside.a[0])
            high = min(inside.b[0], outside.b[0])
            if low > high:
                continue
            if inside.center or outside.center:
                # A conservative bound is sufficient. Do not fit chords to arcs.
                require(max(inside.a[1], inside.b[1]) < min(outside.a[1], outside.b[1]),
                        '圆角段壁厚不能确认大于零')
            else:
                require(all(inside.radius_at(z) < outside.radius_at(z) for z in (low, high)),
                        '同截面内外壁相交或厚度为零')


def meridian(report):
    info, _, _ = _read(report)
    data = report.get('section_rings')
    require(report.get('solid_count') == 1 and not info['source_issues'] and not report['holes']
            and not report.get('wizards') and data, '请用当前 inspect 提取单实体同轴通孔件的完整圆边')
    faces = report['faces']
    require(all(type(f.get('j')) is int and f['j'] >= 0 for f in faces), '缺少扫描面号')
    lookup = _faces(faces)
    specs = {lookup[f['j']]: f for f in faces}
    k, origin, joints, endpoints = _rings(data, specs)
    walls = dict(inner=[], outer=[])
    planes = {}
    for key, points in endpoints.items():
        side, edge = _wall(key, specs[key], points, k, origin)
        if side in walls:
            walls[side].append(edge)
        else:
            require((edge.a, edge.b) not in planes, '重复端面')
            planes[edge.a, edge.b] = side, edge
    steps = {}
    for side, edges in walls.items():
        require(edges, '缺少外壁或贯通内壁')
        edges.sort(key=lambda edge: edge.a)
        for left, right in zip(edges, edges[1:]):
            normal = 1 if (left.b[1] < right.a[1]) == (side == 'inner') else -1
            plane = _join(left, left.b, right, right.a, normal, planes, joints)
            if plane:
                steps[side, left.b[0]] = plane
    outer, inner = walls['outer'], walls['inner']
    _positive(inner, outer)
    ends = []
    for a, b, key, sign in ((inner[0], outer[0], 'a', -1), (inner[-1], outer[-1], 'b', 1)):
        p, q = getattr(a, key), getattr(b, key)
        require(p[1] < q[1], '端部内外径次序不符')
        ends.append(_join(a, p, b, q, sign, planes, joints))
    require(not planes, '实面存在未解释的额外台阶')
    area = fsum(e.measures()[0] for e in [*outer, *inner, *ends, *steps.values()])
    section, volume = [fsum(sign*e.measures()[i] for edges, sign in ((outer, 1), (inner, -1))
                             for e in edges) for i in (1, 2)]
    raw_area, raw_volume = _vector([data['area_mm2'], data['volume_mm3']], 2)
    require(section > 0 and volume > 0 and isclose(area, raw_area, rel_tol=1e-8, abs_tol=.0001)
            and isclose(volume, raw_volume, rel_tol=1e-8, abs_tol=.0001), '截面复算与原生表面积或体积不符')
    source = {k: info[k] for k in ('model_digest', 'config', 'geometry_signature')}
    return dict(source=source, axis=AXES[k], origin=origin, joints=joints, walls=walls,
                steps=steps, ends=ends, section_area_mm2=round(section, 8),
                surface_area_mm2=round(area, 8), volume_mm3=round(volume, 8))
