"""Finite cylindrical patches from the actual two-sided trims of a drilled flange."""
from collections import defaultdict
from math import atan2, cos, dist, isclose, pi, radians, sin, tau
from typing import NamedTuple

from process_chain import fields, require
from process_compare import EPS, _axis, _read, _vector, geometry_signature
from process_facets import _faces


class Arc(NamedTuple):
    level: float
    mid: float
    sweep: float
    plane: str

    def crosses(self, theta):
        # The seam of a full circle is arbitrary and may lie at the test angle.
        return self.sweep == tau or abs((theta-self.mid+pi) % tau-pi) < self.sweep/2


class Cylinder(NamedTuple):
    xy: tuple
    radius: float

    def point(self, t):
        return self.xy[0]+self.radius*cos(t), self.xy[1]+self.radius*sin(t)


def transverse(p, axis):
    return tuple(x for j, x in enumerate(p) if j != axis)


def _arc(row, face, axis, ends):
    fields(row, ('ends', 'mid', 'length', 'supports', 'faces', 'center', 'normal', 'diameter', 'sweep'))
    center = _vector(row['center'], 3)
    normal = _vector(row['normal'], 3)
    mid = _vector(row['mid'], 3)
    diameter, angle = _vector([row['diameter'], row['sweep']], 2)
    require(_axis(normal) == axis and abs(abs(normal[axis])-1) <= 1e-7 and diameter > 0
            and 0 < angle <= 360, '法兰孔口圆边的方向、直径或转角无效')
    sweep = radians(angle)
    wall = Cylinder(transverse(center, axis), diameter/2)
    props = face['props']
    require(_axis(props[3:6]) == axis and dist(transverse(props[:3], axis), wall.xy) <= EPS
            and abs(props[6]-wall.radius) <= EPS, '法兰实边与圆柱面不对应')
    require(abs(row['length']-wall.radius*sweep) <= 1e-6 and
            all(abs(p[axis]-center[axis]) <= 1e-7 for p in [mid, *ends]), '法兰孔口弧长或高度不符')
    m = transverse(mid, axis)
    t = atan2(m[1]-wall.xy[1], m[0]-wall.xy[0])
    actual = [transverse(p, axis) for p in ends]
    expected = [wall.point(t+d*sweep/2) for d in (-1, 1)]
    require(dist(wall.point(t), m) <= 1e-6 and
            any(all(dist(p, q) <= 1e-6 for p, q in zip(actual, order))
                for order in (expected, expected[::-1])), '法兰孔口两端与中点不能同时复原实际圆弧')
    return wall, Arc(center[axis], t, sweep, '')


def read(report, axis):
    info, _, _ = _read(report)
    require(report.get('solid_count') == 1 and not info['source_issues'] and
            not info['unsupported_faces'] and not report['holes'] and not report.get('wizards'),
            '仅适用单实体直台肩及独立圆柱切除，孔向导和其他工艺另核')
    data = report.get('flange_edges')
    require(isinstance(data, dict), '需要当前 inspect 读回法兰各层圆弧、交线与相邻面')
    fields(data, ('volume_mm3', 'area_mm2', 'edges'))
    mass = _vector([data['volume_mm3'], data['area_mm2']], 2)
    require(min(mass) > 0 and isinstance(data['edges'], list), '缺少法兰面积、体积或实体边数据')
    faces = report['faces']
    require(all(type(f.get('j')) is int and f['j'] >= 0 for f in faces), '缺少扫描面号')
    lookup = _faces(faces)
    specs = {lookup[f['j']]: f for f in faces}
    walls, planes, arcs, seams = {}, {}, defaultdict(list), []
    for row in data['edges']:
        require(isinstance(row, dict), '法兰边记录无效')
        adj = row.get('supports')
        require(isinstance(adj, list) and len(adj) == 2 and adj[0] != adj[1] and
                all(isinstance(k, str) and k in specs for k in adj), '法兰边相邻面缺失')
        ends = row.get('ends')
        require(isinstance(ends, list) and len(ends) == 2, '法兰边两端缺失')
        p, q = [_vector(x, 3) for x in ends]
        length, = _vector([row.get('length')], 1)
        require(length > 0, '法兰边长度无效')
        a, b = sorted(adj, key=lambda k: specs[k]['code'][0])
        for key in adj:
            box = specs[key]['code'][2]
            require(all(box[j]-EPS <= x <= box[j+3]+EPS for end in ends for j, x in enumerate(end)),
                    '法兰边端点越出相邻面范围')
        if 'mid' not in row:
            fields(row, ('ends', 'length', 'supports'))
            require(all(specs[k]['code'][0] == 4002 for k in adj) and
                    dist(transverse(p, axis), transverse(q, axis)) <= 1e-7 and
                    abs(abs(p[axis]-q[axis])-length) <= 1e-7, '缺口交线未沿轴向或长度不符')
            seams.append((a, b, transverse(p, axis), *sorted((p[axis], q[axis]))))
            continue
        plane, side = specs[a], specs[b]
        require(plane['code'][0] == 4001 and side['code'][0] == 4002 and
                _axis(plane['props']) == axis and row.get('faces') == geometry_signature([plane, side]),
                '法兰圆弧未对应实际台面与孔壁或外壁')
        wall, arc = _arc(row, side, axis, ends)
        require(planes.setdefault(a, arc.level) == arc.level and walls.setdefault(b, wall) == wall,
                '同一面重复读回的轴线、直径或台面高度不符')
        arcs[b].append(arc._replace(plane=a))
    require(walls.keys() | planes.keys() == specs.keys() and
            all(len(edges) >= 2 for edges in arcs.values()), '法兰存在尚未核实的面或单边孔壁')
    source = {k: info[k] for k in ('config', 'model_digest', 'geometry_signature')}
    return dict(source=source, mass=mass, specs=specs, walls=walls, planes=planes,
                arcs=arcs, seams=seams)


def _breaks(values):
    """Unroll the wall at all ends of circular trims, retaining long arcs."""
    stops = [0.]
    for v in sorted(values):
        if v-stops[-1] > 1e-10 and tau-v > 1e-10:
            stops.append(v)
    stops.append(tau)
    return stops


def _integral(wall, origin, a, b):
    """Signed area swept by a CCW circular arc about the part axis."""
    x, y = (p-q for p, q in zip(wall.xy, origin))
    r = wall.radius
    return r*(r*(b-a) + x*(sin(b)-sin(a)) + y*(cos(a)-cos(b)))/2


def patches(data, levels, origin, axis):
    """Pair the levels at which a generator crosses the actual boundary."""
    sections = [defaultdict(list) for _ in levels[1:]]
    index = {z: j for j, z in enumerate(levels)}
    specs, sides = data['specs'], data['walls']
    areas = defaultdict(float)
    for key, wall in sides.items():
        edges = data['arcs'][key]
        stops = _breaks((r.mid+s*r.sweep/2) % tau for r in edges if r.sweep < tau for s in (-1, 1))
        sign = -1 if specs[key]['rev'] else 1
        for a, b in zip(stops, stops[1:]):
            rows = sorted(r for r in edges if r.crosses((a+b)/2))
            require(len(rows) % 2 == 0 and len({r.level for r in rows}) == len(rows),
                    '沿圆柱母线的边界未成对闭合')
            for lo, hi in zip(rows[::2], rows[1::2]):
                areas[key] += (hi.level-lo.level)*(b-a)*wall.radius
                delta = sign*_integral(wall, origin, a, b)
                for r, direction in ((lo, -1), (hi, 1)):
                    normal = 1 if specs[r.plane]['props'][axis] > 0 else -1
                    areas[r.plane] += direction*normal*delta
                for j in range(index[lo.level], index[hi.level]):
                    sections[j][key].append((a, b))
    for key, face in specs.items():
        require(areas[key] > 0 and isclose(areas[key], face['code'][1], rel_tol=1e-6, abs_tol=2e-5),
                '逐段积分与实面面积不符')
    v, surface = data['mass']
    volume = sum((z-levels[0])*areas[k]*(1 if specs[k]['props'][axis] > 0 else -1)
                 for k, z in data['planes'].items())
    require(isclose(surface, sum(areas.values()), rel_tol=2e-8, abs_tol=.0001)
            and isclose(volume, v, rel_tol=2e-8, abs_tol=.0001), '法兰圆边复算与实体体积或面积不符')
    _seams(data, levels, sections)
    return sections


def _seams(data, levels, sections):
    """Every exposed angular endpoint needs a physical line shared with the other wall."""
    walls = data['walls']
    by_slice = [[] for _ in sections]
    for a, b, p, z0, z1 in data['seams']:
        require(a in walls and b in walls and data['specs'][a]['rev'] != data['specs'][b]['rev'],
                '缺口母线须同时连接外壁和内壁')
        indices = [[j for j, z in enumerate(levels) if abs(z-level) <= 1e-7] for level in (z0, z1)]
        require(all(len(items) == 1 for items in indices) and indices[0][0] < indices[1][0],
                '缺口交线两端与实际台面不符')
        for j in range(indices[0][0], indices[1][0]):
            by_slice[j].extend([(a, p), (b, p)])
    for boundaries, edges in zip(sections, by_slice):
        for face, spans in boundaries.items():
            # Adjacent spans cancel. Zero and 2*pi denote the same generator.
            ends = set()
            for span in spans:
                if span != (0., tau):
                    ends.symmetric_difference_update(t % tau for t in span)
            for t in ends:
                p = walls[face].point(t)
                hits = [i for i, (key, q) in enumerate(edges) if key == face and dist(p, q) <= 1e-6]
                require(len(hits) == 1, '弧端缺少唯一的缺口交线')
                edges.pop(hits[0])
        require(not edges, '存在没有对应弧端的缺口交线')
