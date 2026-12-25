"""Reconstruct a rectangular plate with a through channel and one round recess."""
from dataclasses import dataclass
from math import acos, dist, isclose, pi, sqrt

from process_chain import require
from process_compare import AXES, EPS, _axis, _read, geometry_signature
from process_edge_projection import project_point
from process_projection import frames


@dataclass(frozen=True)
class Face:
    name: str
    normal: tuple | None
    area: float
    bounds: tuple
    circle: tuple | None = None


@dataclass(frozen=True)
class Side:
    at: float
    offset: float
    half_chord: float
    arc: float
    segment: float


@dataclass(frozen=True)
class Channel:
    basis: tuple
    source: dict
    outside: tuple
    opening: float
    sign: int
    x: float
    y: float
    radius: float
    depth: float
    floor: float
    near: Side
    far: Side

    def z(self, depth):
        return self.opening+self.sign*depth


def _side(at, center, radius):
    gap = abs(at-center)
    require(gap > EPS and abs(gap-radius) > EPS, '轴线或相切处落在槽壁上，请单独复核')
    if gap > radius:
        return Side(at, gap, 0., 0., 0.)
    angle = acos(gap/radius)
    half = sqrt((radius-gap)*(radius+gap))
    return Side(at, gap, half, 2*radius*angle, radius**2*angle-gap*half)


def _faces(report, basis):
    # Local axes are paper right, away from the viewer and paper up.
    right, up, eye = basis
    axes = (right, ('+' if eye[0] == '-' else '-')+eye[1], up)
    for f in report['faces']:
        kind, area, box = f['code']
        ends = [project_point(p, axes) for p in (box[:3], box[3:])]
        ranges = tuple(tuple(sorted(pair)) for pair in zip(*ends))
        name = geometry_signature([f])
        props = f['props']
        if kind == 4001:
            require(_axis(props) is not None, '仅支持正交板面和槽壁')
            normal = project_point(props, axes)
            yield Face(name, normal, area, ranges)
        else:
            require(kind == 4002 and f.get('rev') is True and
                    _axis(props[3:6]) == AXES.index(up[1]), '只接受图面竖向的圆凹内壁')
            x, y, _ = project_point(props[:3], axes)
            yield Face(name, None, area, ranges, (x, y, props[6]))


def _orient(faces, opening, sign):
    for f in faces:
        a, b, z = f.bounds
        w = tuple(sorted(sign*(v-opening) for v in z))
        normal = f.normal
        if normal:
            x, y, k = normal
            normal = (x, y, sign*k)
        yield Face(f.name, normal, f.area, (a, b, w), f.circle)


def _recognize(report, setup):
    info = _read(report)[0]
    require(not info['source_issues'] and not info['unsupported_faces'] and not report['holes']
            and not report.get('wizards'), '需要无其他孔或冲突的直槽圆凹实体')
    basis = frames(setup)['F']
    rows = list(_faces(report, basis))
    require(len({f.name for f in rows}) == len(rows), '槽壁或圆凹来源不唯一')
    (l, r), (n, f), (low, high) = [(min(row.bounds[i][0] for row in rows),
                                     max(row.bounds[i][1] for row in rows)) for i in range(3)]
    base = [row for row in rows if row.normal and abs(row.normal[2]) > .9999999 and
            isclose(row.area, (r-l)*(f-n), abs_tol=.0001, rel_tol=1e-7)]
    require(len(base) == 1, '需有唯一完整的背面')
    sign = 1 if base[0].normal[2] > 0 else -1
    entry = low if sign > 0 else high
    rows = list(_orient(rows, entry, sign))
    walls = [row for row in rows if row.normal and abs(row.normal[1]) > .9999999
             and n+EPS < row.bounds[1][0] < f-EPS]
    planes = sorted(set(row.bounds[1][0] for row in walls))
    require(len(planes) == 2, '主视须沿槽宽方向，且仅有一条贯穿两端的直槽')
    depth = max(w.bounds[2][1] for w in walls)
    bores = [row for row in rows if row.circle]
    require(1 <= len(bores) <= 2 and len({row.circle for row in bores}) == 1, '需一个确定的圆凹')
    x, y, radius = bores[0].circle
    floor = max(row.bounds[2][1] for row in bores)
    t = high-low
    require(planes[0]+EPS < y < planes[1]-EPS and
            EPS < radius < min(x-l, r-x, y-n, f-y)-EPS and
            EPS < min(depth, floor) and max(depth, floor) < t-EPS,
            '圆心须在槽内且圆凹不得切穿板边或板底')
    near, far = [_side(v, y, radius) for v in planes]
    require(bool(near.arc) == bool(far.arc), '圆凹只跨一侧槽壁，需单独核实')
    require(depth == floor or abs(depth-floor) > EPS, '槽底与凹底过近，请核实实际台阶')
    source = {k: info[k] for k in ('model_digest', 'config', 'geometry_signature')}
    return Channel(basis, source, (l, r, n, f, t), entry, sign, x, y, radius,
                   depth, floor, near, far), rows



def _match(ch, faces):
    """Account for every surviving plane or partial cylinder individually."""
    l, r, n, f, t = ch.outside
    x, y, a = ch.x, ch.y, ch.radius
    d, h = ch.depth, ch.floor
    width, length = ch.far.at-ch.near.at, r-l
    span, across = (l, r), (n, f)
    assigned = {}

    def face(label, normal, area, xs, ys, zs):
        bounds = tuple((v, v) if type(v) in (int, float) else v for v in (xs, ys, zs))
        matches = [row for row in faces if
                   ((normal is None and row.normal is None) or
                    (normal and row.normal and dist(row.normal, normal) < 1e-7))
                   and isclose(row.area, area, abs_tol=.0001, rel_tol=1e-6)
                   and all(abs(b-c) <= EPS for actual, expected in zip(row.bounds, bounds)
                           for b, c in zip(actual, expected))]
        require(area > 0 and len(matches) == 1 and matches[0].name not in assigned.values(),
                '实面范围、法向或面积与槽凹不符 '+label)
        assigned[label] = matches[0].name

    face('base', (0, 0, 1), length*(f-n), span, across, t)
    for label, at, sign in (('left', l, -1), ('right', r, 1)):
        face(label, (sign, 0, 0), (f-n)*t-width*d, at, across, (0, t))
    upper = (0, 0, -1)
    sides = (('near', ch.near, n, -1), ('far', ch.far, f, 1))
    for name, side, out, sign in sides:
        v, b = side.at, side.half_chord
        face(name, (0, sign, 0), length*t, span, out, (0, t))
        face(name+'_land', upper, length*abs(out-v)-side.segment, span, sorted((out, v)), 0)
        wall = (0, -sign, 0)
        if b and h >= d:
            face(name+'_left', wall, (x-b-l)*d, (l, x-b), v, (0, d))
            face(name+'_right', wall, (r-x-b)*d, (x+b, r), v, (0, d))
        else:
            face(name+'_wall', wall, length*d-2*b*h, span, v, (0, d))
        if h <= d:
            require(b, '圆凹已被槽完全切除')
            bounds = sorted((v, y+sign*a))
            face(name+'_arc', None, side.arc*h, (x-b, x+b), bounds, (0, h))
            if h < d:
                face(name+'_floor', upper, side.segment, (x-b, x+b), bounds, h)

    disc = pi*a*a
    caps = ch.near.segment+ch.far.segment
    slot = (ch.near.at, ch.far.at)
    if h > d:
        area = 2*pi*a*(h-d)+(ch.far.arc+ch.near.arc)*d
        z = 0 if caps else d
        face('recess_wall', None, area, (x-a, x+a), (y-a, y+a), (z, h))
        face('recess_floor', upper, disc, (x-a, x+a), (y-a, y+a), h)
        if caps:
            half = (disc-caps)/2
            b = min(ch.near.half_chord, ch.far.half_chord)
            face('floor_left', upper, (x-l)*width-half, (l, x-b), slot, d)
            face('floor_right', upper, (r-x)*width-half, (x+b, r), slot, d)
        else:
            face('slot_floor', upper, length*width-disc, span, slot, d)
    else:
        face('slot_floor', upper, length*width+(caps if h == d else 0),
             span, (y-a, y+a) if h == d else slot, d)
    require(len(assigned) == len(faces), '槽凹以外仍有未解释的实面')
    return assigned


def channel(report, setup):
    part, faces = _recognize(report, setup)
    return part, _match(part, faces)
